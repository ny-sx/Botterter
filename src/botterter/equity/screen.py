"""Equity hypothesis screens: `botterter eq screen hypotheses/eq/<name>.py [--confirm]` (stage 2, 2026-12-15).

The HL discipline on daily US stocks:
- explore (free, logged): every horizon x side on data up to `explore_end` = now - research.confirm_days, fixed at the
  file version's first exploration (re-running an unchanged file reproduces its numbers).
- confirm (once per file version): the pre-registered CONFIRM horizon / side on the decisions after explore_end only
  (the newest year, hidden from research sessions). PASSED when its e-value >= research.confirm_e (20): a false
  hypothesis passes with probability <= 1/20. It needs explore net > 0 with t >= research.min_explore_t there first.
- gate-direct (2026-12-20, human decision after the design re-review): hypotheses a human lists in
  research.gate_direct are never confirmed (the newest year holds too few events for e >= 20 at the effect size they
  expect); one strategy for each, its docstring saying `hypothesis: <name> gate-direct (unconfirmed)`, goes to the
  equity gate instead. A hypothesis named that way by any strategy file is refused a confirmation afterwards (the
  gate has seen its newest year), as on HL (discovery/queue.py).
Records: state/eq_hypotheses.sqlite (screens, confirmations: append-only, verified after agent runs).

A hypothesis file (templates hypotheses/eq/_template_cross.py, _template_event.py) has KIND, HORIZONS (days, from
research.horizons_days), CONFIRM = {"horizon_days": h, "side": "follow" | "fade"} and a MECHANISM memo, plus:
- KIND "cross": scores(md) -> DataFrame (days x symbols), higher = expected to do better. BOOK "long_short": the top
  QUANTILE long and the bottom short, 0.5 gross each; "long_only": the top QUANTILE minus the equal-weighted universe
  (only the long leg is traded and charged). fade = the mirror book (long_only: bottom minus universe).
- KIND "event": events(md) -> DataFrame of +1 (expect up) / -1 (expect down) / 0. Each event is measured as the
  symbol's return minus the equal-weighted universe's over the same days; follow trades the sign, fade the opposite.
  A symbol's next event counts only after the previous one's horizon ended.
Timing (both): decision at the close of day t, entry at the close of t+1, exit at the close of t+1+h. With
EXECUTION = "post" | "pre" | "open" (equity/sessions.py): entry at that point's fill after the close of t, exit at
the same point h days later; pre / post start with the all-session history (~2019). Costs per config/moomoo.yaml
(commission + point-in-time spread tier x the session multiplier per side, borrow on short legs for the calendar
days held).
Batches: one per rebalance (cross) or per block of h decision days (event); evidence = estats.evidence_path with
the batch SE predicted from each name's trailing 60-day volatility.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import time
import types
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT
from ..discovery import estats
from ..strategy import file_hash
from . import sessions
from .costs import per_side_bps

DB_FILE = "eq_hypotheses.sqlite"
SCHEMA = """
create table if not exists screens (
    id integer primary key autoincrement, name text, file_hash text, ts real, mode text,
    window_start text, window_end text, result_json text);
create table if not exists confirmations (
    seq integer primary key autoincrement, name text, file_hash text, ts real, horizon integer, side text,
    e real, passed integer, detail_json text);
create table if not exists windows (
    name text, file_hash text, explore_end text, ts real, primary key (name, file_hash));
"""
MECHANISM_KEYS = ("counterparty", "why_they_lose", "why_not_arbitraged", "cost_budget_bps", "kill_rule")
MIN_NAMES = 10
VOL_DAYS = 60


def db(root: Path | None = None) -> sqlite3.Connection:
    p = (root or PROJECT_ROOT) / "state" / DB_FILE
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p, timeout=60)
    con.executescript(SCHEMA)
    return con


def hypothesis_path(path: str | Path, root: Path | None = None) -> Path:
    base = ((root or PROJECT_ROOT) / "hypotheses" / "eq").resolve()
    p = Path(path)
    p = (p if p.is_absolute() else (root or PROJECT_ROOT) / p).resolve()
    if p.parent != base or p.suffix != ".py" or p.name.startswith("_"):
        raise ValueError(f"equity hypotheses must be files hypotheses/eq/<name>.py, got {path}")
    return p


def load_hypothesis(path: str | Path, root: Path | None = None) -> tuple[types.ModuleType, str]:
    p = hypothesis_path(path, root)
    src = p.read_bytes()
    mod = types.ModuleType(f"hypotheses.eq.{p.stem}")
    mod.__file__ = str(p)
    exec(compile(src, str(p), "exec"), mod.__dict__)
    mod.NAME = getattr(mod, "NAME", p.stem)
    return mod, file_hash(src)


def validate(mod, rcfg: dict) -> list[int]:
    kind = getattr(mod, "KIND", None)
    if kind not in ("cross", "event"):
        raise ValueError("KIND must be 'cross' or 'event'")
    allowed = [int(h) for h in rcfg.get("horizons_days", [1, 5, 21])]
    hz = sorted({int(h) for h in getattr(mod, "HORIZONS", allowed)})
    if not hz or any(h not in allowed for h in hz):
        raise ValueError(f"HORIZONS must be a subset of {allowed} (days)")
    c = getattr(mod, "CONFIRM", None)
    if not isinstance(c, dict) or int(c.get("horizon_days", -1)) not in hz or c.get("side") not in ("follow", "fade"):
        raise ValueError("CONFIRM = {'horizon_days': <one of HORIZONS>, 'side': 'follow' | 'fade'} is required "
                         "before the first explore (pre-registration)")
    m = getattr(mod, "MECHANISM", None)
    if not isinstance(m, dict) or any(not str(m.get(k, "")).strip() for k in MECHANISM_KEYS):
        raise ValueError(f"MECHANISM memo with {MECHANISM_KEYS} is required (who pays, and why)")
    if kind == "cross":
        if not callable(getattr(mod, "scores", None)):
            raise ValueError("cross hypotheses need scores(md)")
        if not 0.05 <= float(getattr(mod, "QUANTILE", 0.2)) <= 0.5:
            raise ValueError("QUANTILE must be between 0.05 and 0.5")
        if getattr(mod, "BOOK", "long_short") not in ("long_short", "long_only"):
            raise ValueError("BOOK must be 'long_short' or 'long_only'")
    elif not callable(getattr(mod, "events", None)):
        raise ValueError("event hypotheses need events(md)")
    ex = sessions.check_exit(sessions.check_point(getattr(mod, "EXECUTION", "close")), getattr(mod, "EXIT", None))
    if ex is not None and hz != [1]:
        raise ValueError("EXIT (session holding) needs HORIZONS = [1]: the book is closed at EXIT every day")
    return hz


def at_point(mod, md):
    """md at the hypothesis' EXECUTION point (pre / post: from the first day with fill prices)."""
    md = md.for_execution(getattr(mod, "EXECUTION", "close"), getattr(mod, "EXIT", None))
    if md.execution in ("pre", "post") or md.exit in ("pre", "post"):
        start = md.fill_start()
        if start is None:
            raise ValueError(f"{mod.NAME}: no {md.execution}-market prices yet (eq_klines ktype=60m_ext)")
        md = md.window(start, None)
    return md


class _Fwd:
    """Forward returns of decision row i: held h rows at md.execution, or (md.exit) one session trip."""

    def __init__(self, md):
        self.idx = md.index
        self.rt = getattr(md, "exit", None) is not None
        if self.rt:
            self.E, self.X = md.round_trip()
            self.off = sessions.ENTRY_DAY[md.execution]
            self.off_x = self.off + (0 if sessions.ORDER[md.exit] > sessions.ORDER[md.execution] else 1)
        else:
            self.P, self.off = _prices(md)

    def end(self, i: int, h: int) -> int:
        """Row of the exit day."""
        return i + (self.off_x if self.rt else self.off + h)

    def ret(self, i: int, h: int) -> pd.Series:
        if self.rt:
            return self.X.iloc[i] / self.E.iloc[i] - 1.0
        return self.P.iloc[i + self.off + h] / self.P.iloc[i + self.off] - 1.0

    def days(self, i: int, h: int) -> float:
        d = _days(self.idx, i + self.off, self.end(i, h))
        return max(d, 1.0) if self.rt else d


def _prices(md) -> tuple[pd.DataFrame, int]:
    """(price frame, offset): entry of decision row i at P.iloc[i + off], exit h rows later."""
    fills = md.fill_prices() if hasattr(md, "fill_prices") else None
    if fills is None:
        return md.close, 1
    return fills.ffill(limit=2).where(md.close.notna()), 0


# ------------------------------------------------------------------------------------------------ measurement
def _setup(md, mcfg: dict):
    ccfg, gcfg = mcfg.get("costs") or {}, mcfg.get("gate") or {}
    ps = per_side_bps(md, ccfg)
    trad = md.tradable(float(gcfg.get("min_day_dollar_volume", 2e7)))
    vol = md.returns().rolling(VOL_DAYS, min_periods=20).std()
    return ps, trad, vol, float(ccfg.get("borrow_annual", 0.015))


def _days(idx: pd.DatetimeIndex, a: int, b: int) -> float:
    return (idx[b] - idx[a]).total_seconds() / 86400.0


def measure_cross(mod, md, h: int, mcfg: dict, start=None, end=None) -> pd.DataFrame:
    ps, trad, vol, borrow = _setup(md, mcfg)
    S = mod.scores(md).reindex(index=md.index, columns=md.symbols).astype(float).where(trad)
    q = float(getattr(mod, "QUANTILE", 0.2))
    book = getattr(mod, "BOOK", "long_short")
    fw = _Fwd(md)
    off = fw.off
    idx = md.index
    n_idx = len(idx)
    lo = 0 if start is None else int(idx.searchsorted(pd.Timestamp(start), side="right"))
    hi = n_idx - 1 if end is None else int(idx.searchsorted(pd.Timestamp(end), side="right")) - 1
    rows, prev = [], {"follow": pd.Series(dtype=float), "fade": pd.Series(dtype=float)}
    last_end = None                     # row of the previous batch's exit (a later entry = the book went flat)
    i = lo
    while i <= hi and fw.end(i, h) < n_idx:
        s = S.iloc[i].dropna()
        if len(s) < MIN_NAMES:
            i += 1
            continue
        r = fw.ret(i, h).reindex(s.index)
        s = s[r.notna()]
        r = r[s.index]
        if len(s) < MIN_NAMES:
            i += h
            continue
        k = max(1, int(math.floor(q * len(s))))
        order = s.sort_values(kind="mergesort")
        top, bot = order.index[-k:], order.index[:k]
        c = ps.iloc[i + off].reindex(s.index).fillna(8.0 + 13.2)
        sig = vol.iloc[i].reindex(s.index).fillna(vol.iloc[i].median())
        days = fw.days(i, h)
        if rows and not fw.rt and last_end is not None and i + off != last_end:
            # The book was flat between the previous batch's exit and this entry (calendar or sparse scores): the
            # previous batch pays its exit at its exit row, and this batch pays a full entry (prev is reset).
            cx = ps.iloc[last_end]
            for side in ("follow", "fade"):
                p = prev[side]
                rows[-1][f"{side}_cost"] += float((p.abs() * cx.reindex(p.index).fillna(21.2)).sum())
                prev[side] = pd.Series(dtype=float)
        out = {"t": idx[i], "names": len(s)}
        for side in ("follow", "fade"):
            if book == "long_short":
                w = pd.Series(0.0, index=s.index)
                w[top if side == "follow" else bot] += 0.5 / k
                w[bot if side == "follow" else top] -= 0.5 / k
                traded = w
                brw = 0.5 * borrow * days / 360.0 * 1e4
            else:
                leg = top if side == "follow" else bot
                w = pd.Series(-1.0 / len(s), index=s.index)
                w[leg] += 1.0 / k
                traded = pd.Series(1.0 / k, index=leg)
                brw = 0.0
            dw = 2 * traded.abs() if fw.rt else traded.sub(prev[side], fill_value=0.0).abs()
            out[f"{side}_gross"] = float((w * r).sum() * 1e4)
            out[f"{side}_cost"] = float((dw * c.reindex(dw.index).fillna(21.2)).sum() + brw)
            out[f"{side}_se"] = float(math.sqrt(float(((w ** 2) * (sig ** 2)).sum() * h)) * 1e4)
            prev[side] = traded
        rows.append(out)
        last_end = fw.end(i, h)
        i += h
    return pd.DataFrame(rows)


def measure_event(mod, md, h: int, mcfg: dict, start=None, end=None) -> pd.DataFrame:
    ps, trad, vol, borrow = _setup(md, mcfg)
    E = mod.events(md).reindex(index=md.index, columns=md.symbols).fillna(0.0).astype(float)
    E = np.sign(E).where(trad, 0.0)
    fw = _Fwd(md)
    off = fw.off
    idx = md.index
    n_idx = len(idx)
    lo = 0 if start is None else int(idx.searchsorted(pd.Timestamp(start), side="right"))
    hi = n_idx - 1 if end is None else int(idx.searchsorted(pd.Timestamp(end), side="right")) - 1
    free_at = {}
    ev = []
    for i in range(lo, hi + 1):
        if fw.end(i, h) >= n_idx:
            break
        row = E.iloc[i]
        hits = row[row != 0]
        if hits.empty:
            continue
        r_all = fw.ret(i, h).where(trad.iloc[i])
        r_u = float(r_all.mean())
        days = fw.days(i, h)
        bps = borrow * days / 360.0 * 1e4
        for sym, side in hits.items():
            if free_at.get(sym, -1) > i or not np.isfinite(r_all.get(sym, np.nan)):
                continue
            free_at[sym] = fw.end(i, h)
            ex = float(r_all[sym] - r_u) * 1e4
            c2 = 2.0 * float(ps.iloc[i + off].get(sym, 21.2))
            sg = float(vol.iloc[i].get(sym, np.nan))
            ev.append({"i": i, "t": idx[i], "symbol": sym, "side": side, "follow": side * ex,
                       "follow_cost": c2 + (bps if side < 0 else 0.0), "fade_cost": c2 + (bps if side > 0 else 0.0),
                       "var": (sg * 1e4) ** 2 * h if np.isfinite(sg) else np.nan})
    if not ev:
        return pd.DataFrame()
    e = pd.DataFrame(ev)
    e["var"] = e["var"].fillna(e["var"].median())
    e["block"] = e["i"] // max(1, h)
    g = e.groupby("block")
    out = pd.DataFrame({"t": g["t"].first(), "names": g.size(),
                        "follow_gross": g["follow"].mean(), "follow_cost": g["follow_cost"].mean(),
                        "fade_gross": -g["follow"].mean(), "fade_cost": g["fade_cost"].mean(),
                        "longs": g["side"].apply(lambda s: int((s > 0).sum()))})
    se = np.sqrt(g["var"].sum()) / g.size()
    out["follow_se"] = se
    out["fade_se"] = se
    return out.reset_index(drop=True)


def side_stats(b: pd.DataFrame, side: str) -> dict:
    if b is None or b.empty:
        return {"batches": 0}
    g, c, se = (b[f"{side}_gross"].to_numpy(), b[f"{side}_cost"].to_numpy(), b[f"{side}_se"].to_numpy())
    ef, _, n_used = estats.evidence_path(g, c, se)
    net = g - c
    return {"batches": int(len(b)), "positions": int(b["names"].sum()), "gross_bps": float(np.mean(g)),
            "cost_bps": float(np.mean(c)), "net_bps": float(np.mean(net)), "t": float(estats.naive_t(net)),
            "e": float(ef[-1]) if len(ef) else 1.0, "e_batches": int(n_used)}


def per_year(b: pd.DataFrame, side: str) -> dict[str, float]:
    if b is None or b.empty:
        return {}
    net = b[f"{side}_gross"] - b[f"{side}_cost"]
    return {str(y): float(v) for y, v in net.groupby(pd.to_datetime(b["t"]).dt.year).mean().items()}


def check_causality(mod, md, fracs=(0.5, 0.75, 0.9), tail: int = 3) -> tuple[bool, str]:
    """scores / events recomputed on data cut at a few points must equal the full run on the rows up to the cut."""
    fn = mod.scores if mod.KIND == "cross" else mod.events
    n = len(md.index)
    if n < 100:
        return True, "skipped (too little data)"
    full = fn(md).reindex(index=md.index, columns=md.symbols).astype(float)
    for f in fracs:
        cut = md.index[int(n * f)]
        part = fn(md.truncated(cut)).reindex(index=md.index[: int(n * f) + 1], columns=md.symbols).astype(float)
        a = full.loc[:cut].iloc[-tail:].fillna(0.0).to_numpy()
        b = part.iloc[-tail:].fillna(0.0).to_numpy()
        if a.shape != b.shape or not np.allclose(a, b, atol=1e-9, equal_nan=True):
            return False, f"look-ahead: {mod.KIND} output changes when data after {cut.date()} is removed"
    return True, f"ok ({len(fracs)} cut points)"


def _measure(mod, md, h, mcfg, start=None, end=None):
    f = measure_cross if mod.KIND == "cross" else measure_event
    return f(mod, md, h, mcfg, start, end)


# ------------------------------------------------------------------------------------------------ commands
def explore_end_for(con, name: str, fh: str, now_ms: int, rcfg: dict) -> str:
    row = con.execute("select explore_end from windows where name = ? and file_hash = ?", (name, fh)).fetchone()
    if row:
        return row[0]
    end = (datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc)
           - timedelta(days=int(rcfg.get("confirm_days", 365)))).date().isoformat()
    con.execute("insert into windows (name, file_hash, explore_end, ts) values (?,?,?,?)", (name, fh, end, time.time()))
    con.commit()
    return end


def explore(path, mcfg: dict, md=None, now_ms: int | None = None, root: Path | None = None) -> tuple[str, dict]:
    from .data import EqMarketData

    mod, fh = load_hypothesis(path, root)
    rcfg = mcfg.get("research") or {}
    hz = validate(mod, rcfg)
    now_ms = now_ms or int(time.time() * 1000)
    con = db(root)
    end = explore_end_for(con, mod.NAME, fh, now_ms, rcfg)
    end_ms = int(pd.Timestamp(end, tz="UTC").value // 1_000_000) + 86_400_000 - 1
    full = md if md is not None else EqMarketData.load(respect_cutoff=False)
    md_x = full.truncated(pd.Timestamp(end, tz="UTC")) if md is not None else EqMarketData.load(end_ms=end_ms)
    md_x = at_point(mod, md_x)
    ok, msg = check_causality(mod, md_x)
    if not ok:
        raise ValueError(f"{mod.NAME}: {msg}. Fix the hypothesis: row t may use only data up to the close of day t.")
    res = {"kind": mod.KIND, "explore_end": end, "confirm": mod.CONFIRM, "horizons": {}, "causality": msg,
           "execution": md_x.execution}
    for h in hz:
        b = _measure(mod, md_x, h, mcfg)
        res["horizons"][str(h)] = {s: side_stats(b, s) for s in ("follow", "fade")}
        if h == int(mod.CONFIRM["horizon_days"]):
            res["per_year"] = per_year(b, mod.CONFIRM["side"])
    con.execute("insert into screens (name, file_hash, ts, mode, window_start, window_end, result_json) "
                "values (?,?,?,?,?,?,?)", (mod.NAME, fh, time.time(), "explore", str(md_x.index[0].date()), end,
                                           json.dumps(res)))
    con.commit()
    txt = _explore_text(mod, fh, res)
    note = route_note(mod.NAME, rcfg, root)
    return (txt + f"\n  route: {note}" if note else txt), res


def _explore_text(mod, fh, res) -> str:
    c = res["confirm"]
    lines = [f"{mod.NAME} ({res['kind']}, version {fh}): explore window ends {res['explore_end']} "
             f"(the newest year is kept for --confirm); pre-registered: {c['horizon_days']} d {c['side']}",
             "  h(d) side    batches positions  gross   cost    net(bps)  t      e"]
    for h, sides in res["horizons"].items():
        for s, v in sides.items():
            if not v.get("batches"):
                lines.append(f"  {h:>4} {s:<7} no batches")
                continue
            mark = " <- CONFIRM" if int(h) == int(c["horizon_days"]) and s == c["side"] else ""
            lines.append(f"  {h:>4} {s:<7} {v['batches']:>7} {v['positions']:>9} {v['gross_bps']:>7.1f} "
                         f"{v['cost_bps']:>6.1f} {v['net_bps']:>8.1f} {v['t']:>6.2f} {v['e']:>7.2f}{mark}")
    if res.get("per_year"):
        lines.append("  per year (pre-registered side, net bps): "
                     + ", ".join(f"{y} {v:+.1f}" for y, v in res["per_year"].items()))
    lines.append("  survivorship: today's most traded names only; buying past winners / large caps looks better "
                 "than it was.")
    return "\n".join(lines)


GATE_DIRECT_RE = re.compile(r"hypothesis:\s*([A-Za-z0-9_]+)\s+gate-direct")


def gate_direct(rcfg: dict) -> dict[str, str]:
    """{hypothesis: reason} a human routed to the equity gate instead of a confirmation (config/moomoo.yaml
    research.gate_direct; 2026-12-20, human decision after the design re-review): the confirmation year holds about a
    tenth of the explore window's events, so an effect of the size these files expect cannot reach e >= confirm_e
    there, while the gate judges ~12 years walk-forward plus that year as its holdout."""
    g = rcfg.get("gate_direct") or {}
    if isinstance(g, (list, tuple)):
        return {str(n): "" for n in g}
    return {str(k): str(v or "") for k, v in g.items()}


def gated(root: Path | None = None) -> dict[str, str]:
    """{hypothesis: strategy file} for equity strategies that say `hypothesis: <name> gate-direct` (as on HL): the
    gate has seen the newest year of that idea, so it can no longer be confirmed cleanly."""
    base = root or PROJECT_ROOT
    out: dict[str, str] = {}
    for p in sorted((base / "strategies" / "eq").glob("*.py")):
        if p.name.startswith("_"):
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except OSError:
            continue
        for m in GATE_DIRECT_RE.finditer(text):
            out.setdefault(m.group(1), p.relative_to(base).as_posix())
    return out


def route_note(name: str, rcfg: dict, root: Path | None = None) -> str | None:
    """Why `name` is not confirmed (gated / routed to the gate by a human), or None."""
    g = gated(root)
    if name in g:
        return (f"{g[name]} was written for it gate-direct: the gate has seen the newest year, so it can no longer "
                "be confirmed cleanly")
    gd = gate_direct(rcfg)
    if name in gd:
        why = f" ({gd[name]})" if gd[name] else ""
        return (f"routed to the equity gate by a human (config/moomoo.yaml research.gate_direct{why}): once the explore "
                "at the pre-registered horizon / side has net > 0 and t >= research.min_explore_t, implement ONE "
                f"strategy with `hypothesis: {name} gate-direct (unconfirmed)` in its docstring and run "
                "`botterter eq backtest` on it; never --confirm")
    return None


def confirm(path, mcfg: dict, md=None, now_ms: int | None = None, root: Path | None = None) -> tuple[str, dict]:
    from .data import EqMarketData

    mod, fh = load_hypothesis(path, root)
    rcfg = mcfg.get("research") or {}
    validate(mod, rcfg)
    note = route_note(mod.NAME, rcfg, root)
    if note:
        raise ValueError(f"{mod.NAME}: not eligible for a confirmation: {note}")
    con = db(root)
    x = con.execute("select result_json from screens where name = ? and file_hash = ? and mode = 'explore' "
                    "order by id desc limit 1", (mod.NAME, fh)).fetchone()
    if x is None:
        raise ValueError(f"{mod.NAME}: explore this version first (botterter eq screen {path})")
    if con.execute("select 1 from confirmations where name = ? and file_hash = ?", (mod.NAME, fh)).fetchone():
        raise ValueError(f"{mod.NAME}: this version was already confirmed once; a confirmation is never repeated")
    ex = json.loads(x[0])
    h, side = int(mod.CONFIRM["horizon_days"]), mod.CONFIRM["side"]
    st = ex["horizons"][str(h)][side]
    min_t = float(rcfg.get("min_explore_t", 2.0))
    if not st.get("batches") or st["net_bps"] <= 0 or st["t"] < min_t:
        raise ValueError(f"{mod.NAME}: not eligible: explore at {h} d {side} has net {st.get('net_bps', 0):+.1f} bps, "
                         f"t {st.get('t', 0):.2f} (needs net > 0 and t >= {min_t})")
    full = md if md is not None else EqMarketData.load(respect_cutoff=False)
    full = at_point(mod, full)
    b = _measure(mod, full, h, mcfg, start=pd.Timestamp(ex["explore_end"], tz="UTC"))
    v = side_stats(b, side)
    bar = float(rcfg.get("confirm_e", 20))
    passed = bool(v.get("batches") and v["e"] >= bar)
    detail = {"explore": st, "confirm": v, "bar": bar, "window_start": ex["explore_end"]}
    con.execute("insert into confirmations (name, file_hash, ts, horizon, side, e, passed, detail_json) "
                "values (?,?,?,?,?,?,?,?)", (mod.NAME, fh, time.time(), h, side, float(v.get("e", 1.0)),
                                             int(passed), json.dumps(detail)))
    con.commit()
    txt = (f"{mod.NAME} confirm {h} d {side} on decisions after {ex['explore_end']}: "
           f"{'PASSED' if passed else 'FAILED'} (e {v.get('e', 1.0):.2f} vs bar {bar:g}; net {v.get('net_bps', 0):+.1f} bps, "
           f"t {v.get('t', 0):.2f}, {v.get('batches', 0)} batches). Recorded; this version cannot be confirmed again.")
    return txt, detail


def status_text(root: Path | None = None, rcfg: dict | None = None) -> str:
    con = db(root)
    rows = con.execute("select name, file_hash, count(*), max(ts) from screens where mode = 'explore' "
                       "group by name, file_hash order by max(ts) desc").fetchall()
    conf = {(r[0], r[1]): (r[2], r[3]) for r in con.execute("select name, file_hash, passed, e from confirmations")}
    if rcfg is None:
        try:
            from .settings import load_moomoo_settings

            rcfg = load_moomoo_settings(root).get("research") or {}
        except (OSError, ValueError):
            rcfg = {}
    gd, gt = gate_direct(rcfg), gated(root)
    out = []
    if rows:
        out.append("name                         version           explores  confirmation")
        for name, fh, n, _ in rows:
            c = conf.get((name, fh))
            cs = "-" if c is None else f"{'PASSED' if c[0] else 'failed'} (e {c[1]:.2f})"
            route = "  gated" if name in gt else "  gate-direct" if name in gd else ""
            out.append(f"{name:<28} {fh:<17} {n:>8}  {cs}{route}")
    else:
        out.append("no equity hypotheses explored yet")
    if gd or gt:
        out.append("gate-direct (never confirmed; one strategy `hypothesis: <name> gate-direct (unconfirmed)` -> "
                   "`botterter eq backtest`): "
                   + ", ".join(f"{n} ({'gated: ' + gt[n] if n in gt else 'no strategy yet'})"
                               for n in sorted(set(gd) | set(gt))))
    return "\n".join(out)
