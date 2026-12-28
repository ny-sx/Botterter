"""Nikkei idea, rule fixed 2026-12-29 before any result. Queue and results: wiki/jp225/ideas.md."""
import numpy as np
import pandas as pd

NAME = "jp_after_close"
KIND = "cash_close"
REASON = ("Index funds and leveraged funds must trade at the cash close at any price. A last half hour far larger than "
          "usual that the S&P 500 does not share is the pressure of these orders; dealers who took the other side want "
          "to be paid for it, and when the orders are gone the price comes back in the evening.")

DAY, MIN = 86_400_000, 60_000


def instants(days, hm):
    """UTC ms of a Tokyo clock time (hhmm, one value or one per day) on these Tokyo dates."""
    hm = np.asarray(hm)
    return days.to_numpy().astype("datetime64[ms]").astype("int64") + (hm // 100 * 60 + hm % 100 - 540) * MIN


def price(f, at):
    """The last close known at each instant; NaN when it is older than 10 minutes."""
    ts = f.ts.to_numpy()
    i = np.searchsorted(ts, at - MIN, side="right") - 1
    k = np.clip(i, 0, None)
    return np.where((i >= 0) & (at - MIN - ts[k] <= 10 * MIN), f.close.to_numpy(float)[k], np.nan)


def usual_range(jp, days, start, end):
    """Median high - low of start..end (minutes of the day) over the 20 cash days before."""
    mins = jp.hm.to_numpy() // 100 * 60 + jp.hm.to_numpy() % 100
    w = jp[(mins >= start(jp)) & (mins < end(jp))].groupby("day")
    r = (w.high.max() - w.low.min()).reindex(days)
    return r.rolling(20, min_periods=15).median().shift(1).to_numpy()


def usual_size(x):
    return pd.Series(np.abs(x)).rolling(60, min_periods=40).median().shift(1).to_numpy()


def unexplained(y, xs):
    """y minus what the xs explain, with the weights of the 60 cash days before."""
    x = np.column_stack([np.ones(len(y)), *xs])
    ok = np.isfinite(y) & np.isfinite(x).all(axis=1)
    out = np.full(len(y), np.nan)
    for i in range(40, len(y)):
        past = np.arange(max(0, i - 60), i)
        past = past[ok[past]]
        if ok[i] and len(past) >= 40:
            out[i] = y[i] - x[i] @ np.linalg.lstsq(x[past], y[past], rcond=None)[0]
    return out


def result(at, side, stop, hold, use):
    s = pd.DataFrame({"ts": at, "dir": np.sign(side), "stop": stop, "target": np.nan, "hold_min": hold})
    return s[use & np.isfinite(side) & (side != 0) & (stop > 0)]


def signals(m):
    """At the cash close: against the last 30 minutes that the S&P 500 does not explain, when they are above 1.5 times their
    usual size; for two hours."""
    jp = m.jp[m.jp.cash_day]
    close = jp.groupby("day").cash_close.first()
    days = close.index
    at = instants(days, close.to_numpy())
    y, us = (np.log(price(f, at) / price(f, at - 30 * MIN)) for f in (m.jp, m.us500))
    rest = unexplained(y, [us])
    stop = usual_range(jp, days, lambda j: j.cash_close // 100 * 60 + j.cash_close % 100,
                       lambda j: j.cash_close // 100 * 60 + j.cash_close % 100 + 120)
    return result(at, -rest, stop, 120, np.abs(rest) > 1.5 * usual_size(rest))
