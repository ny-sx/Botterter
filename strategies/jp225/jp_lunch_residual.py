"""Nikkei idea, rule fixed 2026-12-28 before any result. Queue and results: wiki/jp225/ideas.md."""
import numpy as np
import pandas as pd

NAME = "jp_lunch_residual"
KIND = "lunch"
REASON = ("From 11:30 to 12:30 the cash market stands still and arbitrage between futures and stocks is "
          "impossible, so one large futures order moves the price further than usual. A lunch move the S&P 500 "
          "futures do not share is such pressure; when the stocks trade again at 12:30 arbitrageurs take it "
          "back. Not on days of a Bank of Japan decision, when the move is news. ")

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
    """12:30: against the part of the lunch move that the S&P 500 does not explain, when it is above its usual size; until 13:30."""
    jp = m.jp[m.jp.cash_day]
    days = jp.groupby("day").cash_close.first().index
    at, noon = instants(days, 1230), instants(days, 1130)
    y, us = (np.log(price(f, at) / price(f, noon)) for f in (m.jp, m.us500))
    rest = unexplained(y, [us])
    stop = usual_range(jp, days, lambda j: 750, lambda j: 810)
    boj = days.isin(m.schedule.day[m.schedule.code == "boj-interest-rate-decision"])
    return result(at, -rest, stop, 60, (np.abs(rest) > usual_size(rest)) & ~boj)
