"""The verdict on a version of the AI trader: at 100, 200 and 300 closed trades and once at the deadline (wiki/fx_gold/prereg_20261229_ai_trader.md).

A trade's points = its R minus the mean R of the same trade (side, distance of stop and target, longest holding time,
costs) begun at the same clock on the business days around it, held by the first stop and target: what the trader did on
the way (own close, nearer stop) is not copied. Trades that began on one server day count as one piece."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import book, clock
from .market import Lake
from .paper import Quotes, fill, walk
from .settings import OVER, Paths

WIDEST = 30                                      # business days on each side, at most, for a trade with too few usable ones
REACH_DAYS = 50                                  # calendar days that hold them
MAX_LEFT_OUT = 0.1                               # of the trades of a look; above it the collected data are broken
AHEAD_MS, NEAR_MS = 4 * 3_600_000, 600_000       # of the stated chance: four hours, and how old a quote may be


def baseline_times(at_ms: int, n: int, rule: str, beyond: int = 0) -> list[int]:
    """The same Tokyo time on the business days `beyond`+1 .. n before and after. The days are the server's: Monday 8:45 in
    Tokyo is still Sunday in UTC, and Saturday 1:45 is still Friday's session."""
    day = pd.Timestamp(clock.server_day(at_ms, rule))
    return [at_ms + (day + pd.offsets.BDay(k) - day).days * clock.DAY_MS for k in [*range(-n, -beyond), *range(beyond + 1, n + 1)]]


def baseline(lake: Lake, trade: dict, c: dict, lim: dict, windows_at, now_ms: int) -> list[float] | None:
    """The comparison trades that the rules would have allowed at their time. When fewer than `baseline_days` of them can
    be used (the PC was off, holidays), one more business day on each side is taken at a time, WIDEST at most. None: such
    a day is still to come."""
    n, rule = c["judge"]["baseline_days"], c["data"]["server_time"]
    out = _held_at(lake, trade, c, lim, windows_at, baseline_times(trade["answered"], n, rule))
    for k in range(n, WIDEST):
        if len(out) >= n:
            break
        more = baseline_times(trade["answered"], k + 1, rule, beyond=k)
        if more[-1] + 5 * clock.DAY_MS > now_ms:
            return None
        out += _held_at(lake, trade, c, lim, windows_at, more)
    return out


def _held_at(lake: Lake, trade: dict, c: dict, lim: dict, windows_at, times: list[int]) -> list[float]:
    side, hold = trade["side"], int(c["rules"]["max_hold_h"] * 3_600_000)
    sd, td = (trade["entry"] - trade["stop"]) * side, (trade["target"] - trade["entry"]) * side
    out = []
    for at in times:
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


def verdict(n: int, mean: float, t: float, c: dict, last: bool = False) -> str:
    """last: the one look at the deadline."""
    j = c["judge"]
    k = j["looks"].index(n) if n in j["looks"] and not last else len(j["looks"]) - 1
    if k == 0 and mean <= j["min_mean"][0] or 0 < k < len(j["min_mean"]) and mean < j["min_mean"][k]:
        return "ended"
    if t >= j["pass_t"]:
        return "passed"
    return "ended" if k == len(j["looks"]) - 1 else "goes on"


class Held:
    """The quotes of the whole count, read once; `gold` cuts a piece out like Lake.gold."""

    def __init__(self, lake: Lake, from_ms: int, to_ms: int):
        self.q = lake.gold(from_ms, to_ms)

    def gold(self, a: int, b: int) -> Quotes:
        i, j = np.searchsorted(self.q.ts, a), np.searchsorted(self.q.ts, b, side="right")
        return Quotes(self.q.ts[i:j], self.q.mid[i:j], self.q.half[i:j])


def untouched(lake, e: dict, c: dict, lim: dict) -> float | None:
    """R of the same trade without what the trader did on the way: first stop and target, 24 hours, forced closes."""
    hold = int(c["rules"]["max_hold_h"] * 3_600_000)
    t = walk(lake.gold(e["answered"] - clock.MIN_MS, e["answered"] + hold + 4 * clock.DAY_MS), e["side"], e["answered"], e["stop"], e["target"],
             clock.forced_close(e["answered"], c, lim["early_closes"]), hold, c["costs"]["stop_slip"])
    return t.r if t.state == "closed" else None


def went_up(q: Quotes, at: int) -> bool | None:
    """Was gold higher four hours after `at`? None when one of the two moments has no quote (a closed market)."""
    px = []
    for x in (at, at + AHEAD_MS):
        i = int(np.searchsorted(q.ts, x, side="right")) - 1
        if i < 0 or x - q.ts[i] > NEAR_MS:
            return None
        px.append(q.mid[i])
    return bool(px[1] > px[0])


def chance_points(q: Quotes, slots: list[dict], c: dict) -> dict:
    """The stated chance that gold is higher in four hours: (chance - 50 %) x (1 or 0 - how often it was, at the same clock
    on the business days around). A moment whose four hours end in a closed market is left out."""
    x, days = [], []
    for e in slots:
        up = went_up(q, e["at"])
        around = [u for t in baseline_times(e["at"], c["judge"]["baseline_days"], c["data"]["server_time"]) if (u := went_up(q, t)) is not None]
        if up is None or len(around) < c["judge"]["baseline_days"]:
            continue
        x.append((e["answer"]["up_4h"] / 100 - 0.5) * (up - np.mean(around)))
        days.append(clock.server_day(e["at"], c["data"]["server_time"]))
    return {"n": len(x), "left_out": len(slots) - len(x), "mean": float(np.mean(x)) if x else None, "t": t_by_day(np.array(x), np.array(days)) if x else None}


def reference(lake, use: list[dict], x: np.ndarray, base: np.ndarray, slots: list[dict], c: dict, lim: dict) -> dict:
    """Shown with a verdict and never part of it (preregistration)."""
    r, side = np.array([e["r"] for e in use]), np.array([e["side"] for e in use])
    alone = np.array([np.nan if (v := untouched(lake, e, c, lim)) is None else v for e in use])
    ok = np.isfinite(alone)
    mean = lambda v: float(np.mean(v)) if len(v) else None
    of = lambda m: {"n": int(m.sum()), "points_mean": mean(x[m]), "r_mean": mean(r[m])}
    return {"entry_part": mean((alone - base)[ok]), "own_actions_part": mean((r - alone)[ok]), "without_untouched": int((~ok).sum()),
            "buys": of(side > 0), "sells": of(side < 0), "up_4h": chance_points(lake.gold(0, 1 << 62), slots, c)}


def look(p: Paths, lake: Lake, c: dict, lim: dict, windows_at, now_ms: int) -> dict:
    """The next look, once. Until it is due only the counts are told."""
    before = book.read_looks(p.looks) or {"looks": [], "verdict": None}
    if before["verdict"] in OVER:
        return {"due": False, "why": "this version has its verdict", **before}
    j, events = c["judge"], book.read(p.events)
    end = clock.end_of_count([e["exit_ts"] for e in book.closed(events)], now_ms, c)
    trades = [e for e in book.closed(events) if e["exit_ts"] < end]
    seen = before["looks"][-1]["n"] if before["looks"] else 0
    n, last = j["looks"][len(before["looks"])], False
    if len(trades) < n:
        if now_ms < end:
            return {"due": False, "why": f"{len(trades)} of {n} closed trades", **before}
        # the deadline: one last look with everything there is, when it can add something
        if len(trades) < j["last_look_min"] or len(trades) - seen < j["last_look_new"]:
            before["verdict"] = "undecided" if len(trades) < j["last_look_min"] else "ended"
            book.write_looks(p.looks, before)
            return {"due": False, "why": f"the deadline with {len(trades)} closed trades", **before}
        n, last = len(trades), True
    use = trades[:n]                                  # exactly n: the moment of the look cannot be chosen
    ready = max(baseline_times(e["answered"], j["baseline_days"], c["data"]["server_time"])[-1] for e in use) + 5 * clock.DAY_MS
    if now_ms < ready:
        return {"due": False, "why": f"the comparison days end on {pd.Timestamp(ready, unit='ms'):%Y-%m-%d}", **before}
    held = Held(lake, min(e["answered"] for e in use) - REACH_DAYS * clock.DAY_MS, now_ms)
    each = [baseline(held, e, c, lim, windows_at, now_ms) for e in use]
    if any(b is None for b in each):
        return {"due": False, "why": "some trades need comparison days that are still to come", **before}
    enough = [len(b) >= j["baseline_days"] for b in each]
    left_out = enough.count(False)
    if left_out > MAX_LEFT_OUT * n:
        raise RuntimeError(f"{left_out} trades have too few comparison days: nothing was judged")
    use = [e for e, ok in zip(use, enough) if ok]
    base = np.array([np.mean(b) for b, ok in zip(each, enough) if ok])
    r = np.array([e["r"] for e in use])
    x = r - base
    t = t_by_day(x, np.array([clock.server_day(e["entry_ts"], c["data"]["server_time"]) for e in use]))
    slots = [e for e in book.slots(events) if e["outcome"] in book.ANSWERED and e["at"] <= trades[n - 1]["exit_ts"]]
    res = {"n": n, "left_out": left_out, "at": now_ms, "points_mean": float(x.mean()), "t": t, "r_mean": float(r.mean()), "baseline_mean": float(base.mean()),
           "reference_only": reference(held, use, x, base, slots, c, lim)}
    out = {"looks": [*before["looks"], res], "verdict": verdict(n, res["points_mean"], t, c, last)}
    book.write_looks(p.looks, out)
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
