"""Nikkei idea, rule fixed 2026-12-30 before any result. Queue and results: wiki/jp225/ideas.md."""
import numpy as np
import pandas as pd

NAME = "jp_europe_arrives"
KIND = "residual"
REASON = ("European funds cannot trade Japanese shares while Tokyo is open. What moved the Nikkei alone during Tokyo's day "
          "(not the S&P 500, not USDJPY) is news about Japan that they answer only when their own day begins at 08:00 London "
          "time; their orders go in the direction of the news, so the price goes on in their morning.")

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
    """08:00 London (16:00 or 17:00 in Tokyo): with the part of the move since 09:00 Tokyo that S&P 500 and USDJPY do not
    explain, when it is above its usual size; for three hours."""
    jp = m.jp[m.jp.cash_day]
    days = jp.groupby("day").cash_close.first().index
    london = (days + pd.Timedelta(hours=8)).tz_localize("Europe/London").tz_convert("UTC").tz_localize(None)
    at = london.to_numpy().astype("datetime64[ms]").astype("int64")
    nine = instants(days, 900)
    y, us, fx = (np.log(price(f, at) / price(f, nine)) for f in (m.jp, m.us500, m.usdjpy))
    rest = unexplained(y, [us, fx])
    start = pd.Series((at - nine) // MIN + 540, index=days)
    stop = usual_range(jp, days, lambda j: j.day.map(start).to_numpy(), lambda j: j.day.map(start).to_numpy() + 180)
    return result(at, rest, stop, 180, np.abs(rest) > usual_size(rest))
