"""A paper trade walked through the collected quotes: entry at the first quote after the answer, costs always charged,
stop first. The judge walks its comparison trades with the same function."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

FILL_WAIT_MS = 300_000          # no quote for this long after the answer: there was no market to enter
GAP_MS = 900_000                # a hole in the quotes that is worth a note (the daily break is one)


@dataclass(frozen=True)
class Quotes:
    ts: np.ndarray              # UTC ms, rising
    mid: np.ndarray
    half: np.ndarray            # half of the charged spread, dollars


@dataclass
class Trade:
    state: str                  # waiting | void | open | closed
    why: str = ""
    entry_ts: int = 0
    entry: float = 0.0
    exit_ts: int = 0
    exit: float = 0.0
    r: float = 0.0              # of the first stop distance, costs included
    best_r: float = 0.0
    worst_r: float = 0.0
    stop: float = 0.0           # the stop now
    longest_gap_min: float = 0.0
    done: list = field(default_factory=list)        # the actions that took effect


def charged_half(bid: np.ndarray, ask: np.ndarray, costs: dict) -> np.ndarray:
    return np.maximum(costs["spread_min"], costs["spread_of_recorded"] * (ask - bid)) / 2


def fill(q: Quotes, side: int, after_ms: int) -> tuple[int, float] | str | None:
    """(index, price) of the entry; "no quote" when the market was away; None while the quotes do not reach there yet."""
    i = int(np.searchsorted(q.ts, after_ms, side="right"))
    if i >= len(q.ts):
        return None
    if q.ts[i] - after_ms > FILL_WAIT_MS:
        return "no quote"
    return i, float(q.mid[i] + side * q.half[i])


def walk(q: Quotes, side: int, after_ms: int, stop: float, target: float, end_ms: int, hold_ms: int, slip: float,
         actions: list[dict] | None = None, stop_range: tuple[float, float] | None = None) -> Trade:
    """stop_range: how far from the middle price at the entry the stop may be, else the trade is void. The price moves
    while the answer is awaited: a stop left a few cents away would make one trade count tens of R.
    actions: {"at": ms, "do": "close"} or {"at": ms, "do": "tighten", "stop": price}, in order. A stop only ever moves
    nearer; one that the price has already passed closes at the next quote like any stop."""
    f = fill(q, side, after_ms)
    if f is None:
        return Trade("waiting")
    if isinstance(f, str):
        return Trade("void", f)
    i, entry = f
    risk = (entry - stop) * side
    if risk <= 0 or (target - entry) * side <= 0:
        return Trade("void", "the price has passed the stop or the target")
    dist = (float(q.mid[i]) - stop) * side
    if stop_range and not stop_range[0] <= dist <= stop_range[1]:
        return Trade("void", "the stop is too near or too far from the price at the entry")
    t = Trade("open", entry_ts=int(q.ts[i]), entry=entry, stop=stop)
    px = q.mid - side * q.half                       # what a close would get
    last = min(end_ms, t.entry_ts + hold_ms)
    marks = [a for a in actions or [] if a["at"] >= after_ms]
    a = i + 1

    def close(j: int, price: float, why: str) -> Trade:
        seen = (px[i:j + 1] - entry) * side / risk
        gaps = np.diff(q.ts[i:j + 1])
        t.state, t.why, t.exit_ts, t.exit = "closed", why, int(q.ts[j]), float(price)
        t.r = (price - entry) * side / risk
        t.best_r, t.worst_r = float(max(seen.max(), t.r)), float(min(seen.min(), t.r))
        t.longest_gap_min = round(float(gaps.max()) / 60_000, 1) if len(gaps) and gaps.max() > GAP_MS else 0.0
        return t

    for act in [*marks, None]:
        until = last if act is None else min(last, act["at"])
        b = int(np.searchsorted(q.ts, until, side="left" if until == last else "right"))
        seg = px[a:b] * side
        s, g = np.nonzero(seg <= t.stop * side)[0], np.nonzero(seg >= target * side)[0]
        s, g = (int(s[0]) if len(s) else 1 << 60), (int(g[0]) if len(g) else 1 << 60)
        if s < g:
            j = a + s
            return close(j, min(px[j] * side, t.stop * side) * side - side * slip, "stop")
        if g < s:
            return close(a + g, target, "target")
        a = max(a, b)
        if until == last:
            return close(a, px[a], "time" if last < end_ms else "forced close") if a < len(px) else _open(t, px, i, side, risk)
        if a >= len(px):
            return _open(t, px, i, side, risk)
        if act["do"] == "close":
            t.done.append(act)
            return close(a, px[a], "own close")
        if (act["stop"] - t.stop) * side > 0:
            t.stop = float(act["stop"])
            t.done.append(act)
    raise AssertionError("unreachable")


def _open(t: Trade, px: np.ndarray, i: int, side: int, risk: float) -> Trade:
    seen = (px[i:] - t.entry) * side / risk
    t.r, t.best_r, t.worst_r = float(seen[-1]), float(seen.max()), float(seen.min())
    return t
