"""The verdict on a version of the AI trader, only at 100, 200 and 300 closed trades (wiki/fx_gold/prereg_20261229_ai_trader.md).

A trade's points = its R minus the mean R of the same trade (side, distance of stop and target, longest holding time,
costs) begun at the same clock on the business days around it. Trades that began on one server day count as one piece."""
from __future__ import annotations

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from ...fsutil import read_json, write_json
from . import book, clock
from .market import Lake
from .paper import fill, walk
from .settings import Paths


def baseline_times(at_ms: int, n: int) -> list[int]:
    """The same clock (UTC) on the n business days before and after."""
    day = pd.Timestamp(at_ms, unit="ms")
    return [int((day + pd.offsets.BDay(k)).value // 1_000_000) for k in [*range(-n, 0), *range(1, n + 1)]]


def baseline(lake: Lake, trade: dict, c: dict, lim: dict, windows_at) -> list[float]:
    """The comparison trades that the rules would have allowed at their time."""
    side, hold = trade["side"], int(c["rules"]["max_hold_h"] * 3_600_000)
    sd, td = (trade["entry"] - trade["stop"]) * side, (trade["target"] - trade["entry"]) * side
    out = []
    for at in baseline_times(trade["answered"], c["judge"]["baseline_days"]):
        if clock.no_entry(at, c, lim, windows_at(at)):
            continue
        q = lake.gold(at, at + hold + 4 * clock.DAY_MS if pd.Timestamp(at, unit="ms").weekday() == 4 else at + hold + 3_600_000)
        f = fill(q, side, at)
        if f is None or isinstance(f, str):
            continue
        t = walk(q, side, at, f[1] - side * sd, f[1] + side * td, clock.forced_close(at, c, lim["early_closes"]), hold, c["costs"]["stop_slip"])
        if t.state == "closed":
            out.append(t.r)
    return out


def t_by_day(x: np.ndarray, days: np.ndarray) -> float:
    """Mean over its standard error with the trades of one day as one piece."""
    g = pd.Series(x - x.mean()).groupby(days).sum().to_numpy()
    k = len(g)
    if k < 2:
        return 0.0
    se = np.sqrt(k / (k - 1) * (g ** 2).sum()) / len(x)
    return float(x.mean() / se) if se > 0 else 0.0


def verdict(n: int, mean: float, t: float, c: dict) -> str:
    looks = c["judge"]["looks"]
    if t >= c["judge"]["pass_t"]:
        return "passed"
    if (n == looks[0] and mean <= 0) or n == looks[-1]:
        return "ended"
    return "goes on"


def look(p: Paths, lake: Lake, c: dict, lim: dict, windows_at, now_ms: int) -> dict:
    """The next look, once. Until it is due only the counts are told."""
    before = read_json(p.looks) or {"looks": [], "verdict": None}
    trades = book.closed(book.read(p.events))
    if before["verdict"] in ("passed", "ended"):
        return {"due": False, "why": "this version has its verdict", **before}
    n = c["judge"]["looks"][len(before["looks"])]
    if len(trades) < n:
        over = (pd.Timestamp(now_ms, unit="ms").date() - date.fromisoformat(str(c["count_from"]))).days >= 7 * c["judge"]["max_weeks"]
        if over:
            before["verdict"] = "ended"
            write_json(p.looks, before)
        return {"due": False, "why": "the time is over before this look" if over else f"{len(trades)} of {n} closed trades", **before}
    use = trades[:n]                                  # exactly n: the moment of the look cannot be chosen
    ready = max(baseline_times(e["answered"], c["judge"]["baseline_days"])[-1] for e in use) + 5 * clock.DAY_MS
    if now_ms < ready:
        return {"due": False, "why": f"the comparison days end on {pd.Timestamp(ready, unit='ms'):%Y-%m-%d}", **before}
    base = [baseline(lake, e, c, lim, windows_at) for e in use]
    if any(len(b) < c["judge"]["baseline_days"] for b in base):
        raise RuntimeError(f"{sum(len(b) < c['judge']['baseline_days'] for b in base)} trades have too few comparison days: nothing was judged")
    r = np.array([e["r"] for e in use])
    x = r - np.array([np.mean(b) for b in base])
    t = t_by_day(x, np.array([clock.server_day(e["entry_ts"], c["data"]["server_time"]) for e in use]))
    res = {"n": n, "at": now_ms, "points_mean": float(x.mean()), "t": t, "r_mean": float(r.mean()), "baseline_mean": float(np.mean([np.mean(b) for b in base]))}
    out = {"looks": [*before["looks"], res], "verdict": verdict(n, res["points_mean"], t, c)}
    write_json(p.looks, out)
    return {"due": True, **out}


def calendar_windows(lake_dir: Path, lim: dict, from_ms: int, to_ms: int):
    """windows_at(ms) from the calendar history in the lake (releases.ahead's rule)."""
    from ...data.query import duck
    from ..gold.releases import ahead

    con = duck()
    try:
        cal = con.execute(f"select * from read_parquet('{(lake_dir / 'fx_calendar' / 'calendar.parquet').as_posix()}') where currency = 'USD' and ts between {from_ms} and {to_ms}").df()
    finally:
        con.close()
    if cal.empty or cal.ts.max() < to_ms - 10 * clock.DAY_MS:
        raise RuntimeError("the calendar history does not cover the comparison days")
    return lambda at: ahead(cal[(cal.ts > at - clock.DAY_MS) & (cal.ts < at + clock.DAY_MS)], lim, at / 1000, 3)
