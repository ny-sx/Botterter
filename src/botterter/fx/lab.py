"""The demo lab (human decision 2026-12-18, option A): FX demo accounts are free, so everything not proven yet trades
forward on a SECOND demo account, apart from the main one.

Two lanes, two engines (fx/engine.py `lane`), two DEMO accounts:
- main (config engine.bridge; a balance like the real plan): versions that passed the FX gate (the gate's params at
  its Sharpe x haircut, portfolio Kelly), the plumbing seeds (`lab.main_patterns`) and lab files a human promoted
  (`lab.promoted`: name -> version, at the probe Sharpe).
- lab (config lab.bridge; a large balance): every other file of strategies/fx/ (never gated, or failed / rejected by
  the gate: their forward record goes on) and every file of strategies/fx/lab/ (research drafts, M5 .. M30 strategies
  the gate cannot judge, variants, and `sweep_*` files generated from the rule sweep). Each strategy's full book
  (sum |w| = 1) is `lab.strategy_leverage` x the lab equity, times its conviction: no Kelly, the same size for every
  strategy, so their results compare.
A version moves between the lanes by itself: a gate PASS takes it to main; a changed file (a new version) starts over
in the lab. A lab file with the name of a file in strategies/fx/ is skipped (one name, one strategy).

Judging (pre-registered 2026-12-18): per strategy version, the daily sums (server day = the FX day) of its shadow
returns (unlevered, half the spread on every change; swaps are NOT included) -> a sequential e-value that the mean is
positive (discovery/estats.py self_scaled_e: valid whenever it is looked at). ALARM = e >= eval_e_alarm with
>= eval_min_days days and >= eval_min_trades trades (entries and reversals): one Discord message per version. e-BH at
eval_fdr_alpha over EVERY version the lab ever ran says whether it also survives the many-strategies correction. A
human decides what an alarm leads to: H1 .. D1 -> the FX gate (a lab file is first moved unchanged to strategies/fx/;
the same name and content keep its lab record); M5 .. M30 (the gate needs years of history the M1 data lacks) ->
`lab.promoted`, only if it survives e-BH. The gate's holdout (the newest 365 days) overlaps the lab's period, so for a
strategy chosen by a lab alarm the holdout check is not independent: its evidence is the lab e-value plus the
walk-forward years.
Research sessions see the lab's counts and alarms only (reports/fx_lab.md): choosing what to gate from unalarmed lab
results would select on the gate's holdout period. `botterter fx lab` outside a research session shows everything.

Sweep cells (`sync_sweep`, after each `botterter fx sweep`): the strongest single-instrument cells of the rule sweep
(leads first, then by |t|; net > 0, the same sign in >= 2/3 of >= 3 years; one per rule x instrument x timeframe, at
most sweep_per_rule per rule) become `strategies/fx/lab/sweep_*.py` (SweepRule: the rule as the sweep tested it), at
most sweep_top_n at a time. A file stays at least sweep_min_days, leaves when it is out of the top after that or at
sweep_max_days (unless it raised an alarm: then a human decides), and a cell that left is never generated again (one
forward test per cell). state/fx/lab/sweep_manifest.json records every cell.
Portfolio cells of the sweep (one rule on a basket of instruments, design review C 2026-12-19) are picked the same
way (ranked with the single cells, the same per-rule cap) and generated as BasketRule files: every member's signal
sized by its inverse 100-bar volatility, the book's gross = 1.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import math
import re
import sqlite3
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT
from ..fsutil import replace_atomic, write_json
from . import indicators as ta
from .servertime import utc_to_server_ms
from .strategy import FxBars, FxStrategy, StrategyError, align_to, discover
from .symbols import fx_pair
from .sweep import HTF, apply_filter, rules, time_rules
from .xm_history import XM_FOR_DUKA

MAIN, LAB = "main", "lab"
DAY_MS = 86_400_000
LAB_ONLY_TFS = ("M5", "M15", "M30")          # the FX gate cannot judge these (M1 history since 2024 only)
MULTI_SYMBOL = ("pair_spread_contra", "currency_strength_20")
TIME_PREFIXES = ("hour_", "weekday_", "month_end")
EVAL_FILE = "lab_eval.json"
MANIFEST_FILE = "sweep_manifest.json"


def lab_dir(root: Path) -> Path:
    return Path(root) / "state" / "fx" / "lab"


def lab_on(cfg: dict) -> bool:
    return bool(cfg["lab"]["bridge"])


# ------------------------------------------------------------------ lanes
@dataclass(frozen=True)
class Candidate:
    path: Path
    name: str
    version: str                 # sha256 of the file, 12 hex (= LoadedStrategy.version)
    top: bool                    # strategies/fx/<name>.py; False = strategies/fx/lab/<name>.py


def version_of(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12]


def candidates(root: Path, cfg: dict) -> tuple[list[Candidate], list[str]]:
    """Every strategy file of both folders (the lab folder only with a lab), and notes on skipped files."""
    root = Path(root)
    out, notes = [], []
    top = {p.stem: p for p in discover(root / cfg["engine"]["strategies_dir"])}
    folders = [(top.values(), True)]
    if lab_on(cfg):
        folders.append((discover(root / cfg["lab"]["strategies_dir"]), False))
    for paths, is_top in folders:
        for p in paths:
            if not is_top and p.stem in top:
                notes.append(f"{cfg['lab']['strategies_dir']}/{p.name} is skipped: strategies/fx/{p.name} has the "
                             "same name")
                continue
            try:
                out.append(Candidate(p, p.stem, version_of(p), is_top))
            except OSError:                       # deleted while listed
                continue
    return out, notes


def lane_of(c: Candidate, cfg: dict, verdicts: dict) -> str:
    """main or lab for one file version (fx/gate.py gate_verdicts). Without a lab everything is main."""
    lab = cfg["lab"]
    if not lab["bridge"]:
        return MAIN
    if str(lab["promoted"].get(c.name) or "")[:12] == c.version:
        return MAIN
    if c.top:
        v = verdicts.get(c.name)
        if v and str(v.get("code_hash") or "").startswith(c.version):      # the gate judged THIS version
            return MAIN if v.get("validated") else LAB
        if any(fnmatch.fnmatchcase(c.name, p) for p in lab["main_patterns"]):
            return MAIN
    return LAB


# ------------------------------------------------------------------ sweep cells as strategies
def rules_code() -> str:
    """Hash of the code that defines the rules: a change makes every generated file a new version."""
    here = Path(__file__).parent
    return hashlib.sha256((here / "sweep.py").read_bytes() + (here / "indicators.py").read_bytes()).hexdigest()[:12]


def rule_signal(d: pd.DataFrame, tf: str, rule: str) -> pd.Series:
    sigs = time_rules(d, tf) if rule.startswith(TIME_PREFIXES) else rules(d, tf)
    if rule not in sigs:
        raise StrategyError(f"rule {rule!r} is not computed for these bars (fx/sweep.py; volume rules need tick "
                            "volume on most bars)")
    return sigs[rule]


class SweepRule(FxStrategy):
    """One rule-sweep cell traded as the sweep tested it (fx/sweep.py): the rule's signal at the close of bar t,
    inside its filter, times SIDE, kept for `hold` bars (a newer signal replaces it). Generated files only set the
    class attributes."""
    RULE = ""
    FILTER = "-"                  # - | htf | high_vol | low_vol (fx/sweep.py FILTERS)
    SIDE = 1                      # -1: the sweep found the rule working against its stated direction
    SOURCE = ""                   # the Dukascopy instrument the sweep tested
    RULES_CODE = ""               # rules_code() when the file was written
    PARAMS = {"hold": 1}

    def weights(self, bars: FxBars) -> pd.DataFrame:
        sym = self.SYMBOLS[0]
        return pd.DataFrame({sym: self._signal(bars, sym)})

    def _signal(self, bars: FxBars, sym: str) -> pd.Series:
        """The rule's held position on one symbol, as SweepRule trades it (reindexed to bars.index, 0 when absent)."""
        if sym not in bars.close.columns:
            return pd.Series(0.0, index=bars.index)
        d = pd.DataFrame({k: getattr(bars, k)[sym] for k in ("open", "high", "low", "close")}).dropna()
        if d.empty:
            return pd.Series(0.0, index=bars.index)
        if not bars.volume.empty and sym in bars.volume.columns:
            d["volume"] = bars.volume[sym].reindex(d.index)
        if self.RULE.startswith("tsmom_"):
            n = int(self.RULE.split("_")[1])
            lr = np.log(d["close"])
            sig = np.sign(lr - lr.shift(n)).to_numpy(dtype=float)
        else:
            sig = rule_signal(d, self.TIMEFRAME, self.RULE).to_numpy(dtype=float)
        n = len(d)
        trend = self._trend(bars, sym, d.index) if self.FILTER == "htf" else np.full(n, np.nan)
        vr = (ta.vol_ratio(d["high"], d["low"], d["close"], 14, 100).to_numpy(dtype=float)
              if self.FILTER in ("high_vol", "low_vol") else np.full(n, np.nan))
        x = np.nan_to_num(apply_filter(sig, self.FILTER, trend, vr)) * float(self.SIDE)
        return ta.hold(pd.Series(x, index=d.index), int(self.params["hold"])).reindex(bars.index).fillna(0.0)

    def _trend(self, bars: FxBars, sym: str, index: pd.Index) -> np.ndarray:
        htf, n = HTF[self.TIMEFRAME]
        b = bars.tf_bars(htf)
        c = b.close[sym].dropna() if sym in b.close.columns else pd.Series(dtype=float)
        if c.empty:
            return np.full(len(index), np.nan)
        return align_to(np.sign(c - ta.sma(c, n)), htf, index, self.TIMEFRAME).to_numpy(dtype=float)


class BasketRule(SweepRule):
    """One portfolio cell of the rule sweep (fx/sweep.py `_Baskets`): the rule on every member, each position sized
    by the inverse of its 100-bar volatility, gross 1 over the members with a position. Generated files only set the
    class attributes (SYMBOLS = the members on XM)."""
    VOL_N = 100

    def weights(self, bars: FxBars) -> pd.DataFrame:
        pos = pd.DataFrame({s: self._signal(bars, s) for s in self.SYMBOLS})
        inv = pd.DataFrame({s: (1.0 / bars.close[s].pct_change(fill_method=None)
                                .rolling(self.VOL_N, min_periods=self.VOL_N // 2).std()).reindex(bars.index)
                            if s in bars.close.columns else pd.Series(np.nan, index=bars.index) for s in self.SYMBOLS})
        raw = (pos * inv.replace([np.inf, -np.inf], np.nan)).fillna(0.0)
        gross = raw.abs().sum(axis=1)
        return raw.div(gross.where(gross > 0), axis=0).fillna(0.0)


def family_of(rule: str) -> str:
    if rule.startswith("tsmom_"):
        return "fx_trend"
    if rule.endswith("_contra"):
        return "fx_reversion"
    if rule.startswith(TIME_PREFIXES) or rule.startswith("tokyo"):
        return "fx_session"
    if rule.startswith(("momentum", "ma_cross", "macd", "donchian", "adx", "ichimoku", "parabolic", "supertrend",
                        "heikin", "aroon")):
        return "fx_trend"
    if rule.startswith(("head_", "double_", "triangle", "trendline", "swing", "rsi_div", "engulfing", "pin_bar",
                        "star", "three_", "inside_")):
        return "fx_pattern"
    return "fx_other"


def cell_name(rule: str, filt: str, xm: str, tf: str, h: int, side: int) -> str:
    raw = f"sweep_{rule}_{'all' if filt == '-' else filt}_{xm}_{tf}_h{h}" + ("" if side > 0 else "_rev")
    return re.sub(r"[^a-z0-9_]", "_", raw.lower())


def pick_cells(df: pd.DataFrame, cfg: dict) -> list[dict]:
    """The sweep's single-instrument cells in rank order (leads first, then |t|), one per rule x instrument x
    timeframe, at most sweep_per_rule per rule, on instruments the XM account has (fx pairs by name, others through
    dukascopy.xm_map)."""
    if df is None or df.empty:
        return []
    d = df[~df["symbol"].astype(str).str.contains("/") & ~df["symbol"].astype(str).str.startswith("basket:")
           & ~df["rule"].isin(MULTI_SYMBOL) & df["tf"].isin(list(HTF))]
    d = d[(d["net_bps"] > 0) & (d["years_same_sign"] >= 2 / 3) & (d["n_years"] >= 3)]
    if "kind" in df.columns:                          # portfolio cells (one rule on a basket) join the ranking
        b = df[(df["kind"] == "portfolio") & df["tf"].isin(list(HTF))]
        d = pd.concat([d, b[(b["net_bps"] > 0) & (b["years_same_sign"] >= 2 / 3) & (b["n_years"] >= 3)]])
    lead = d["lead"].astype(bool) if "lead" in d.columns else pd.Series(False, index=d.index)
    d = d.assign(is_lead=lead, abs_t=d["t"].abs()).sort_values(["is_lead", "abs_t"], ascending=[False, False],
                                                                kind="stable")
    to_xm = {v: k for k, v in (cfg["dukascopy"].get("xm_map") or {}).items()}
    per_rule: Counter = Counter()
    seen, out = set(), []
    for r in d.itertuples(index=False):
        if str(r.symbol).startswith("basket:"):
            members = sorted({to_xm.get(m) or (m if fx_pair(m) else XM_FOR_DUKA.get(m))
                              for m in str(getattr(r, "members", "") or "").split(",") if m} - {None})
            xm = ",".join(members) if len(members) >= 3 else None
        else:
            xm = to_xm.get(r.symbol) or (r.symbol if fx_pair(r.symbol) else XM_FOR_DUKA.get(r.symbol))
        if xm is None or (r.rule, r.symbol, r.tf) in seen or per_rule[r.rule] >= int(cfg["lab"]["sweep_per_rule"]):
            continue
        seen.add((r.rule, r.symbol, r.tf))
        per_rule[r.rule] += 1
        side = 1 if r.side == "as signed" else -1
        out.append({"key": f"{r.rule}|{r.filter}|{r.symbol}|{r.tf}|{int(r.h)}|{side}",
                    "name": cell_name(r.rule, r.filter, xm if "," not in xm else r.symbol.replace(":", "_"),
                                      r.tf, int(r.h), side),
                    "rule": r.rule, "filter": r.filter, "source": r.symbol, "xm": xm, "tf": r.tf, "h": int(r.h),
                    "side": side, "t": round(float(r.t), 2), "q": round(float(r.q), 4),
                    "net_bps": round(float(r.net_bps), 2), "n": int(r.n), "lead": bool(r.is_lead)})
    return out


GENERATED = '''"""Demo lab: generated by `botterter fx sweep` (fx/lab.py sync_sweep) from the rule sweep; do not edit or copy it:
it is replaced or retired automatically. To gate it after a lab alarm, a human moves it unchanged to strategies/fx/.
Sweep cell {key} (generated {day}): t {t:+.2f}, q {q:.3f}, net {net_bps:+.2f} bps per sample, {n} samples{lead}.
Traded as tested: the signal of `{rule}`{filt_txt} on {xm} {tf} at each close{side_txt}, kept for {h} bar(s)."""
from botterter.fx.lab import SweepRule


class {cls}(SweepRule):
    RULE = "{rule}"
    FILTER = "{filter}"
    SIDE = {side}
    SOURCE = "{source}"
    SYMBOLS = ["{xm}"]
    TIMEFRAME = "{tf}"
    LOOKBACK = {lookback}
    EXTRA_TIMEFRAMES = {extra}
    PARAMS = {{"hold": {h}}}
    FAMILY = "{family}"
    RULES_CODE = "{code}"
'''


GENERATED_BASKET = GENERATED.replace("from botterter.fx.lab import SweepRule", "from botterter.fx.lab import BasketRule") \
    .replace("({cls}(SweepRule)", "({cls}(BasketRule)").replace("class {cls}(SweepRule):", "class {cls}(BasketRule):") \
    .replace('SYMBOLS = ["{xm}"]', "SYMBOLS = {members}") \
    .replace("on {xm} {tf} at each close", "on each member of {source} {tf} at each close (inverse-volatility sized)")


def render(cell: dict, code: str, created_ms: int) -> str:
    htf = HTF[cell["tf"]][0]
    extra = {htf: 300} if cell["filter"] == "htf" and htf != cell["tf"] else {}
    basket = str(cell.get("source", "")).startswith("basket:")
    return (GENERATED_BASKET if basket else GENERATED).format(**{
        "members": repr(cell["xm"].split(",")),
        **cell, "code": code, "day": time.strftime("%Y-%m-%d", time.gmtime(created_ms / 1000)),
        "cls": "".join(p.capitalize() for p in cell["name"].split("_")),
        "lead": ", a sweep lead" if cell.get("lead") else "",
        "filt_txt": "" if cell["filter"] == "-" else f" inside the filter `{cell['filter']}`",
        "side_txt": "" if cell["side"] > 0 else ", REVERSED (the sweep found it working against its direction)",
        "lookback": 750 if cell["tf"] == "D1" else 1500, "extra": repr(extra), "family": family_of(cell["rule"])})


def _read_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_json(p: Path, obj) -> None:
    write_json(p, obj)


def _write_text(p: Path, text: str) -> None:
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    replace_atomic(tmp, p)


def sync_sweep(df: pd.DataFrame, cfg: dict, root: Path = PROJECT_ROOT, now_ms: int | None = None) -> dict:
    """Create, rewrite and retire strategies/fx/lab/sweep_*.py from the sweep's table (see the module docstring)."""
    if not lab_on(cfg):
        return {"lab": "off"}
    root = Path(root)
    lab = cfg["lab"]
    now = int(now_ms or time.time() * 1000)
    folder = root / lab["strategies_dir"]
    folder.mkdir(parents=True, exist_ok=True)
    top_dir = root / cfg["engine"]["strategies_dir"]
    man_p = lab_dir(root) / MANIFEST_FILE
    man = _read_json(man_p)
    cells: dict = man.setdefault("cells", {})
    alarmed = {f"{r['name']}" for r in (_read_json(lab_dir(root) / EVAL_FILE).get("rows") or []) if r.get("alarm")}
    top_n = int(lab["sweep_top_n"])
    top, created, retired = [], [], []
    for c in pick_cells(df, cfg):
        m = cells.get(c["key"])
        if (m and m.get("retired_ms")) or (top_dir / f"{c['name']}.py").exists():
            continue
        top.append(c)
        if len(top) >= top_n:
            break
    top_keys = {c["key"] for c in top}
    live = [k for k, m in cells.items() if not m.get("retired_ms")]
    for k in live:                                     # retire first: a slot it frees can take a new cell
        m = cells[k]
        age = (now - int(m["created_ms"])) / DAY_MS
        why = None
        if (top_dir / f"{m['name']}.py").exists():
            why = "moved to strategies/fx/ by a human"
        elif m["name"] in alarmed:
            m["kept"] = "lab alarm: a human decides"
        elif age >= int(lab["sweep_max_days"]):
            why = f"{lab['sweep_max_days']} days"
        elif k not in top_keys and age >= int(lab["sweep_min_days"]):
            why = "left the sweep's top"
        if why:
            (folder / f"{m['name']}.py").unlink(missing_ok=True)
            m.update(retired_ms=now, retired_why=why)
            retired.append(m["name"])
    n_live = sum(1 for m in cells.values() if not m.get("retired_ms"))
    for c in top:
        m = cells.get(c["key"])
        if m is None:
            if n_live >= top_n:
                continue                                   # waits for a slot (min_days protects the running ones)
            m = cells[c["key"]] = {**c, "created_ms": now}
            n_live += 1
            created.append(c["name"])
        m["last_top_ms"] = now
    code = rules_code()
    rewritten = 0
    for m in cells.values():
        if m.get("retired_ms"):
            continue
        p = folder / f"{m['name']}.py"
        cell = {k: m[k] for k in ("key", "name", "rule", "filter", "source", "xm", "tf", "h", "side", "t", "q",
                                  "net_bps", "n", "lead")}
        text = render(cell, code, int(m["created_ms"]))
        old = p.read_text(encoding="utf-8") if p.exists() else None
        if old != text:
            _write_text(p, text)
            rewritten += old is not None
    man.update(updated_ms=now, rules_code=code)
    _write_json(man_p, man)
    return {"live": sum(1 for m in cells.values() if not m.get("retired_ms")), "created": created,
            "retired": retired, "rewritten": rewritten}


# ------------------------------------------------------------------ evaluation
def _max_dd(r: np.ndarray) -> float:
    if not len(r):
        return 0.0
    eq = np.cumprod(1 + r)
    return float((eq / np.maximum.accumulate(np.r_[1.0, eq])[1:] - 1).min())


def _daily(ts_ms: list[int], rets: list[float], rule: str) -> np.ndarray:
    """One version's hourly shadow sums -> its daily sums on the server clock (oldest first)."""
    day = utc_to_server_ms(np.array(ts_ms, dtype="int64"), rule) // DAY_MS
    return pd.Series(rets).groupby(day).sum().sort_index().to_numpy(dtype=float)


def daily_returns(con: sqlite3.Connection, rule: str) -> dict[tuple, np.ndarray]:
    """(name, version) -> daily shadow returns. The hourly sums come from SQL in (name, version, hour) order and are
    read as a stream, one version at a time (2026-12-20, operating-PC memory work: the lab engine fetched the hours of
    every version ever run at once, every hour). The sums and their order are those of before, so the e-values are
    identical (tests/test_memory_light.py)."""
    out: dict[tuple, np.ndarray] = {}
    key, ts_l, r_l = None, [], []
    for n, v, h, r in con.execute("select name, version, ts / 3600000, sum(ret) from shadow group by 1, 2, 3 "
                                  "order by 1, 2, 3"):
        if (n, v) != key:
            if key is not None:
                out[key] = _daily(ts_l, r_l, rule)
            key, ts_l, r_l = (n, v), [], []
        ts_l.append(int(h) * 3_600_000)
        r_l.append(float(r or 0.0))
    if key is not None:
        out[key] = _daily(ts_l, r_l, rule)
    return out


def evaluate(con: sqlite3.Connection, cfg: dict, now_ms: int | None = None, current: dict | None = None) -> dict:
    """Every strategy version of the lab ledger (state/fx/lab/engine.sqlite): days, trades, daily mean, Sharpe,
    cumulative return, max drawdown, the e-value, alarm and e-BH. current: name -> version the lab runs now."""
    from ..discovery.estats import e_bh, self_scaled_e

    lab = cfg["lab"]
    now = int(now_ms or time.time() * 1000)
    current = current or {}
    strat = con.execute("select name, version, status, started_ms, reason, trades from strategies").fetchall()
    tfs = dict(((n, v), tf) for n, v, tf in con.execute(
        "select name, version, max(tf) from decisions group by 1, 2").fetchall())
    by = daily_returns(con, cfg["server_time"])
    rows = []
    for n, v, status, started, reason, trades in strat:
        daily = by.get((n, v))
        if daily is None:
            daily = np.array([], dtype=float)
        k = len(daily)
        sd = float(daily.std(ddof=1)) if k >= 2 else 0.0
        tf = tfs.get((n, v))
        rows.append({"name": n, "version": v, "tf": tf, "status": status, "reason": reason,
                     "started_ms": started, "current": current.get(n) == v, "days": k, "trades": int(trades or 0),
                     "mean_bps": float(daily.mean() * 1e4) if k else 0.0,
                     "sharpe": float(daily.mean() / sd * math.sqrt(260)) if sd > 0 else 0.0,
                     "cum_ret": float(np.prod(1 + daily) - 1) if k else 0.0, "max_dd": _max_dd(daily),
                     "e": self_scaled_e(daily) if k else 1.0, "lab_only": tf in LAB_ONLY_TFS})
    tested = [r for r in rows if r["days"] > 0]
    for r, ok in zip(tested, e_bh([r["e"] for r in tested], float(lab["eval_fdr_alpha"]))):
        r["survives_bh"] = bool(ok)
    for r in rows:
        r.setdefault("survives_bh", False)
        r["eligible"] = r["days"] >= int(lab["eval_min_days"]) and r["trades"] >= int(lab["eval_min_trades"])
        r["alarm"] = r["eligible"] and r["e"] >= float(lab["eval_e_alarm"])
    rows.sort(key=lambda r: (-r["e"], r["name"]))
    return {"ts": now, "versions": len(rows), "tested": len(tested), "current": len(current),
            "alarms": sum(r["alarm"] for r in rows), "rules": {k: lab[k] for k in (
                "eval_min_days", "eval_min_trades", "eval_e_alarm", "eval_fdr_alpha", "strategy_leverage")},
            "rows": rows}


def next_step(r: dict) -> str:
    if not r["alarm"]:
        return ""
    if r["lab_only"]:
        return ("survives e-BH: a human may promote it (lab.promoted)" if r["survives_bh"] else
                "does not survive e-BH yet: keep running (a promotion of M5 .. M30 needs it)")
    return "H1 .. D1: a human decides whether it goes to the FX gate (a lab file is moved unchanged to strategies/fx/)"


def _table(rows: list[dict]) -> list[str]:
    out = ["| strategy | version | tf | days | trades | mean / day | Sharpe | return | max DD | e | e-BH | now |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append(f"| {r['name']} | {r['version']} | {r['tf'] or '-'} | {r['days']} | {r['trades']} | "
                   f"{r['mean_bps']:+.1f} bps | {r['sharpe']:.2f} | {r['cum_ret']:+.2%} | {r['max_dd']:.1%} | "
                   f"{r['e']:.2f} | {'yes' if r['survives_bh'] else 'no'} | "
                   f"{'running' if r['current'] else r['status']} |")
    return out


def report_text(ev: dict, full: bool) -> str:
    """full: every version (humans: `botterter fx lab`); otherwise the counts and the alarms (reports/fx_lab.md,
    research sessions)."""
    ru = ev.get("rules") or {}
    stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(ev.get("ts", 0) / 1000))
    lines = [f"# FX demo lab ({stamp})", "",
             f"- {ev.get('current', 0)} strategies running now; {ev.get('versions', 0)} versions ever, "
             f"{ev.get('tested', 0)} with results; each at {ru.get('strategy_leverage', '?')}x the lab equity per "
             "full book (no Kelly)",
             f"- alarm = e >= {ru.get('eval_e_alarm', '?')} with >= {ru.get('eval_min_days', '?')} days and >= "
             f"{ru.get('eval_min_trades', '?')} trades; e-BH at {ru.get('eval_fdr_alpha', '?')} over every version "
             "ever run. Daily shadow returns: unlevered, half the spread per change, swaps not included.",
             "- an alarm goes to a human: H1 .. D1 -> the FX gate; M5 .. M30 -> promotion (lab.promoted) only if it "
             "survives e-BH", ""]
    alarms = [r for r in ev.get("rows") or [] if r["alarm"]]
    lines += [f"## Alarms ({len(alarms)})", ""]
    lines += (_table(alarms) + [""] + [f"- `{r['name']}` v{r['version']}: {next_step(r)}" for r in alarms]) \
        if alarms else ["none"]
    if full:
        lines += ["", "## Every version", ""] + _table(ev.get("rows") or [])
    else:
        lines += ["", "Results of strategies without an alarm are not shown here: they cover the FX gate's holdout "
                  "period, and choosing what to gate from them would bias it. `botterter fx lab` outside a research "
                  "session shows every version."]
    return "\n".join(lines) + "\n"


def write_eval(ev: dict, root: Path = PROJECT_ROOT) -> None:
    """state/fx/lab/lab_eval.json every time; reports/fx_lab.md only when more than its time stamp changed (the
    operating PC commits reports/: no hourly noise)."""
    _write_json(lab_dir(root) / EVAL_FILE, ev)
    p = Path(root) / "reports" / "fx_lab.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    text = report_text(ev, full=False)
    old = p.read_text(encoding="utf-8") if p.exists() else ""
    if old.split("\n", 1)[-1] != text.split("\n", 1)[-1]:
        _write_text(p, text)


def evaluate_file(cfg: dict, root: Path = PROJECT_ROOT, now_ms: int | None = None) -> dict:
    """evaluate() on the lab ledger, read-only (the CLI; the lab engine passes its own connection)."""
    db = lab_dir(root) / "engine.sqlite"
    if not db.exists():
        return {"ts": int(now_ms or time.time() * 1000), "versions": 0, "tested": 0, "current": 0, "alarms": 0,
                "rules": {}, "rows": []}
    st = _read_json(lab_dir(root) / "engine_status.json")
    current = {n: b.get("version") for n, b in (st.get("books") or {}).items()}
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        return evaluate(con, cfg, now_ms, current)
    finally:
        con.close()
