"""The one judge of the Nikkei lane: an idea file -> trades -> a verdict on fixed bars.

An idea (strategies/jp225/jp_<name>.py) says when it enters; costs, fills, the exits' order and the pass lines are here, so
no idea brings its own. Everything is pessimistic where M1 bars cannot tell: the stop comes before the target in a bar.
Positions are closed before the daily break (no swap, no dividend adjustment).

test_idea (research eras) and seal_idea (2021-2023, once per idea) never see the newest hidden days.
"""
from __future__ import annotations

import ast
import hashlib
import io
from collections.abc import Callable
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import market as mk

KINDS = ("us_close_to_tokyo", "residual", "cash_close", "lunch", "boj", "other")
COLUMNS = ["ts", "dir", "stop", "target", "hold_min"]
IMPORTS = {"__future__", "math", "datetime", "numpy", "pandas"}
BANNED_NAMES = {"open", "exec", "eval", "compile", "globals", "locals", "vars", "getattr", "setattr", "input", "print",
                "breakpoint"}
BANNED_ATTRS = {"load", "loadtxt", "genfromtxt", "fromfile", "memmap", "tofile", "save", "savez", "savetxt", "io",
                "eval", "query", "ctypeslib", "lib", "sys", "os"}
ENTRY_WITHIN_MS = 10 * mk.MIN_MS
MIN_STOP_COSTS = 3.0             # a stop closer than this many spreads is decided by the cost model, not by the market
LEAK_POINTS = 12                 # moments per era at which the signals are computed again without the future
PLACEBO_PER_TRADE = 20
PLACEBO_DRAWS = 1000


class IdeaError(ValueError):
    """The file is not a valid idea. Nothing was measured and nothing is counted."""


@dataclass(frozen=True)
class Idea:
    name: str
    kind: str
    reason: str
    version: str
    signals: Callable[[mk.Market], pd.DataFrame]


# ------------------------------------------------------------------ the file
def lint(source: str) -> None:
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or "."]
            bad = [n for n in names if n.split(".")[0] not in IMPORTS or (n.startswith(("numpy.", "pandas.")))]
            if bad:
                raise IdeaError(f"line {node.lineno}: import of {bad} (allowed: {sorted(IMPORTS)})")
        elif isinstance(node, ast.Name) and (node.id in BANNED_NAMES or node.id.startswith("__")):
            raise IdeaError(f"line {node.lineno}: {node.id} is not allowed")
        elif isinstance(node, ast.Attribute) and (
                node.attr in BANNED_ATTRS or node.attr.startswith(("read_", "to_csv", "to_parquet", "to_pickle", "to_sql",
                                                                   "to_json", "to_excel", "to_feather", "to_hdf", "__"))):
            raise IdeaError(f"line {node.lineno}: .{node.attr} is not allowed")


def load_idea(path: Path) -> Idea:
    path = Path(path)
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    source = raw.decode("utf-8")
    try:
        lint(source)
        ns: dict[str, Any] = {"__name__": f"jp225_idea_{path.stem}"}
        exec(compile(source, str(path), "exec"), ns)  # noqa: S102 - linted above: no imports or files
    except IdeaError:
        raise
    except Exception as e:  # noqa: BLE001 - whatever the file does wrong is the author's to read
        raise IdeaError(f"{path.name}: {type(e).__name__}: {e}") from e
    if ns.get("NAME") != path.stem or not path.stem.startswith("jp_"):
        raise IdeaError(f"NAME must be the file name jp_<idea>, got {ns.get('NAME')!r}")
    if ns.get("KIND") not in KINDS:
        raise IdeaError(f"KIND must be one of {KINDS}")
    if len(str(ns.get("REASON") or "")) < 40:
        raise IdeaError("REASON: say in a sentence who must trade then and why the price should move")
    if not callable(ns.get("signals")):
        raise IdeaError("signals(m) is missing")
    return Idea(path.stem, ns["KIND"], str(ns["REASON"]), hashlib.sha256(raw).hexdigest()[:12], ns["signals"])


# ------------------------------------------------------------------ signals
def signals(idea: Idea, m: mk.Market) -> pd.DataFrame:
    """The idea's entries, checked: ts (decided at this instant), dir (+1 / -1), stop and target (points from the entry;
    no target: NaN), hold_min."""
    try:
        s = idea.signals(m)
    except Exception as e:  # noqa: BLE001 - as in load_idea
        raise IdeaError(f"signals(m): {type(e).__name__}: {e}") from e
    if not isinstance(s, pd.DataFrame) or list(s.columns) != COLUMNS:
        raise IdeaError(f"signals(m) must return a DataFrame with the columns {COLUMNS}")
    s = s.astype({"ts": "int64", "dir": "int64", "stop": float, "target": float, "hold_min": "int64"})
    if not (s["dir"].isin((-1, 1)).all() and (s["stop"] > 0).all() and (s["hold_min"] > 0).all()
            and (s["target"].isna() | (s["target"] > 0)).all()):
        raise IdeaError("dir must be 1 or -1; stop, hold_min and target (or NaN) above 0")
    if s["ts"].duplicated().any():
        raise IdeaError("two signals at the same instant")
    return s.sort_values("ts").reset_index(drop=True)


def check_no_future(idea: Idea, m: mk.Market, full: pd.DataFrame) -> None:
    """The signals up to a moment must be the same when nothing after it exists. Checked at signals and between."""
    if full.empty:
        return
    rng = np.random.default_rng(int(idea.version, 16))
    bars = m.jp["ts"].to_numpy()
    n = LEAK_POINTS * 2 // 3
    at = np.concatenate([rng.choice(full["ts"].to_numpy(), n), rng.choice(bars[len(bars) // 10:], LEAK_POINTS - n)])
    for now in sorted({int(x) for x in at}):
        part, want = signals(idea, m.until(now)), full[full["ts"] <= now].reset_index(drop=True)
        part = part[part["ts"] <= now].reset_index(drop=True)
        same = len(part) == len(want) and np.allclose(part.to_numpy(float), want.to_numpy(float), rtol=1e-6, equal_nan=True)
        if not same:
            raise IdeaError(f"looks into the future: at {pd.Timestamp(now, unit='ms')} UTC there were {len(part)} signals "
                            f"so far, with the later data {len(want)} (or other stops or targets)")


# ------------------------------------------------------------------ trades
@dataclass(frozen=True)
class Tape:
    """Arrays of an era that every simulated trade reads."""
    ts: np.ndarray
    o: np.ndarray
    h: np.ndarray
    lo: np.ndarray
    c: np.ndarray
    spread: np.ndarray
    slip: np.ndarray
    end: np.ndarray

    @classmethod
    def of(cls, m: mk.Market, j: dict, era: str) -> Tape:
        jp = m.jp
        spread, slip = mk.spread_and_slippage(jp, j["costs"], era)
        ts = jp["ts"].to_numpy("int64")
        return cls(ts, *(jp[k].to_numpy(float) for k in ("open", "high", "low", "close")), spread, slip,
                   mk.session_ends(ts, j["server_time"]))


def trade(t: Tape, e: int, d: int, stop: float, target: float, hold_min: int, cost: float = 1.0) -> tuple[int, float]:
    """(exit bar, points) of a position opened at the open of bar e. Bars are bid prices: a long pays the spread at the
    entry, a short at the exit."""
    last = min(int(np.searchsorted(t.ts, t.ts[e] + hold_min * mk.MIN_MS)) - 1, int(t.end[e]))
    last = max(last, e)
    w = slice(e, last + 1)
    ask = t.spread[w] * cost
    slip = t.slip[e] * cost
    if d > 0:
        entry = t.o[e] + ask[0] + slip
        sl, tp = entry - stop, entry + target
        hit_s, hit_t = t.lo[w] <= sl, t.h[w] >= tp
    else:
        entry = t.o[e] - slip
        sl, tp = entry + stop, entry - target
        hit_s, hit_t = t.h[w] + ask >= sl, t.lo[w] + ask <= tp
    i_s = int(np.argmax(hit_s)) if hit_s.any() else len(ask)
    i_t = int(np.argmax(hit_t)) if hit_t.any() else len(ask)
    if i_s <= i_t and i_s < len(ask):
        k = e + i_s
        if d > 0:
            px = min(t.o[k], sl) if i_s else sl
        else:
            px = max(t.o[k] + ask[i_s], sl) if i_s else sl
        return k, d * (px - entry) - slip
    if i_t < len(ask):
        return e + i_t, target
    px = t.c[last] + (0.0 if d > 0 else ask[-1])
    return last, d * (px - entry) - slip


def simulate(t: Tape, s: pd.DataFrame, cost: float = 1.0) -> pd.DataFrame:
    """One position at a time, entered at the first bar that opens at or after the signal."""
    out, free = [], -1
    for ts, d, stop, target, hold in s.itertuples(index=False):
        e = int(np.searchsorted(t.ts, ts))
        if e >= len(t.ts) or e <= free or t.ts[e] - ts > ENTRY_WITHIN_MS or t.end[e] == e:
            continue
        if stop < MIN_STOP_COSTS * t.spread[e]:
            continue
        x, pts = trade(t, e, d, stop, target, hold, cost)
        out.append((e, x, d, stop, target, hold, pts, pts / stop))
        free = x
    return pd.DataFrame(out, columns=["e", "x", "dir", "stop", "target", "hold_min", "points", "r"])


def daily_t(r: pd.Series, day: np.ndarray) -> float:
    """t value of the mean of the days with trades: the trades of one day are not independent."""
    x = r.groupby(np.asarray(day)).sum()
    return float(x.mean() / x.std(ddof=1) * len(x) ** 0.5) if len(x) > 2 and x.std(ddof=1) > 0 else 0.0


def placebo(t: Tape, m: mk.Market, tr: pd.DataFrame, seed: int) -> np.ndarray:
    """Mean R of PLACEBO_DRAWS sets of trades like these on other days: the same Tokyo time and direction, stop and
    target as the same share of the price, the same holding time."""
    rng = np.random.default_rng(seed)
    hm, close = m.jp["hm"].to_numpy(), t.c
    rows = np.full((len(tr), PLACEBO_PER_TRADE), np.nan)
    pools: dict[int, np.ndarray] = {}
    for i, (e, d, stop, target, hold) in enumerate(tr[["e", "dir", "stop", "target", "hold_min"]].itertuples(index=False)):
        if hm[e] not in pools:
            pools[hm[e]] = np.where((hm == hm[e]) & (t.end > np.arange(len(hm))))[0]
        for k, b in enumerate(rng.choice(pools[hm[e]], PLACEBO_PER_TRADE)):
            f = close[b] / close[e]
            rows[i, k] = trade(t, int(b), int(d), stop * f, target * f, int(hold))[1] / (stop * f)
    pick = rng.integers(0, PLACEBO_PER_TRADE, (PLACEBO_DRAWS, len(tr)))
    return rows[np.arange(len(tr)), pick].mean(axis=1)


def shadow(t: Tape, m: mk.Market, tr: pd.DataFrame) -> float:
    """Mean R before costs of the same positions in the S&P 500, held from the same entry to the same exit and scaled to
    JP225's volatility: an idea that earns no more than this is a US stock trade."""
    us_ts, us = m.us500["ts"].to_numpy(), m.us500["close"].to_numpy(float)

    def price(ts: np.ndarray) -> np.ndarray:           # the last close known at ts
        return us[np.clip(np.searchsorted(us_ts, ts - mk.MIN_MS, side="right") - 1, 0, None)]

    grid = t.ts[::60]
    both = np.log(price(grid))
    vol = np.nanstd(np.diff(np.log(t.o[::60]))) / max(float(np.nanstd(np.diff(both))), 1e-12)
    e, x = tr["e"].to_numpy(), tr["x"].to_numpy()
    ret = np.log(price(t.ts[x] + mk.MIN_MS) / price(t.ts[e]))
    return float((tr["dir"].to_numpy() * ret * vol * t.o[e] / tr["stop"].to_numpy()).mean())


# ------------------------------------------------------------------ verdicts
def _era(idea: Idea, j: dict, era: str, data_dir: Path | None) -> tuple[mk.Market, Tape, pd.DataFrame]:
    m = mk._load(era, data_dir)
    idea_view = replace(m, jp=m.jp.drop(columns="spread"))
    s = signals(idea, idea_view)
    check_no_future(idea, idea_view, s)
    return m, Tape.of(m, j, era), s


def test_idea(idea: Idea, j: dict, data_dir: Path | None = None) -> dict:
    """The research verdict: every figure of both eras and the checks they pass. Raises IdeaError before anything was
    measured."""
    b, seed = j["bars"], int(idea.version, 16) % 2**32
    eras: dict[str, dict] = {}
    pooled, days, draws, ghosts = [], [], [], []
    for era in mk.ERAS:
        m, t, s = _era(idea, j, era, data_dir)
        tr = simulate(t, s)
        if tr.empty:
            eras[era] = {"trades": 0, "mean_r": 0.0, "stressed_r": 0.0, "by_year": {}}
            continue
        day = m.jp["day"].to_numpy()[tr["e"]]
        eras[era] = {"trades": len(tr), "mean_r": float(tr["r"].mean()), "win": float((tr["r"] > 0).mean()),
                     "stressed_r": float(simulate(t, s, b["cost_stress"])["r"].mean()),
                     "by_year": {int(y): [len(g), round(float(g.mean()), 3)]
                                 for y, g in tr["r"].groupby(pd.DatetimeIndex(day).year)}}
        pooled.append(tr["r"])
        days.append(day)
        draws.append(placebo(t, m, tr, seed) * len(tr))
        ghosts.append(shadow(t, m, tr) * len(tr))
    n = sum(e["trades"] for e in eras.values())
    r = pd.concat(pooled, ignore_index=True) if pooled else pd.Series(dtype=float)
    mean = float(r.mean()) if n else 0.0
    res = {"eras": eras, "trades": n, "mean_r": mean, "t": daily_t(r, np.concatenate(days)) if n else 0.0,
           "placebo": float((sum(draws) / n < mean).mean()) if n else 0.0, "us500_r": sum(ghosts) / n if n else 0.0}
    res["checks"] = {
        f"at least {b['min_trades_per_era']} trades in each era":
            all(e["trades"] >= b["min_trades_per_era"] for e in eras.values()),
        "above 0 after costs in both eras": all(e["mean_r"] > 0 for e in eras.values()),
        f"above 0 at {b['cost_stress']} times the costs in both eras": all(e["stressed_r"] > 0 for e in eras.values()),
        f"t of the days at least {b['min_t']}": res["t"] >= b["min_t"],
        f"better than {b['min_placebo']:.0%} of the same trades on other days": res["placebo"] >= b["min_placebo"],
        "better than the same trades in the S&P 500": n > 0 and mean > res["us500_r"]}
    res["passed"] = all(res["checks"].values())
    return res


def seal_idea(idea: Idea, j: dict, data_dir: Path | None = None) -> bool:
    """True when the idea holds on the sealed years. No figure leaves this function, and what the idea prints or raises
    is swallowed."""
    b = j["bars"]
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        m, t, s = _era(idea, j, mk.SEALED, data_dir)
        tr, hard = simulate(t, s), simulate(t, s, b["cost_stress"])
        if len(tr) < b["seal_min_trades"]:
            return False
        day = m.jp["day"].to_numpy()[tr["e"]]
        return bool(tr["r"].mean() > 0 and hard["r"].mean() > 0 and daily_t(tr["r"], day) >= b["seal_min_t"])
