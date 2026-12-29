"""An American release moved the dollar, one dollar pair has not followed: with the dollar in that pair."""
import numpy as np
import pandas as pd

NAME = "mj_us_news_laggard"
KIND = "spillover"
REASON = ("An American release changes what the dollar is worth against everyone. Fast traders move the pair they watch "
          "first; hedgers and funds whose exposure is in another currency adjust it over the next hours. The dollar pair "
          "that has done less than half of the group's move after an hour still has these orders ahead of it.")
PAIRS = ("USDJPY", "EURUSD", "GBPUSD")
MATERIAL = ()

LARGE = 1.5          # the middle one of the three moves, in usual one-hour moves of its pair (20 days)
BEHIND = 0.5         # the laggard: less than this share of the middle one
STOP = 3.0           # times the pair's usual four-hour move
HOLD = 240
HOUR = 3_600_000
DOLLAR = {"EURUSD": -1, "GBPUSD": -1, "USDJPY": 1}


def signals(m):
    p = np.log(m.closes(5)[list(DOLLAR)]).dropna() * 1e4
    hour = p.diff(12)
    z = hour / hour.abs().rolling(5760, min_periods=2880).median().shift(1) * pd.Series(DOLLAR)
    usual = p.diff(48).abs().rolling(5760, min_periods=2880).median()
    e = m.events
    at = np.unique(e.loc[(e.importance == 3) & (e.currency == "USD"), "ts"].to_numpy("int64"))
    ny = pd.to_datetime(at, unit="ms", utc=True).tz_convert("America/New_York")
    at = at[(ny.hour >= 7) & (ny.hour < 11)] + HOUR            # out again before New York's evening
    z = z.reindex(at).dropna()
    middle = z.median(axis=1)
    side = np.sign(middle)
    done = z.mul(side, axis=0)
    pick = (middle.abs() >= LARGE) & (done.min(axis=1) < BEHIND * middle.abs())
    z, done, side = z[pick], done[pick], side[pick]
    out = []
    for pair, sign in DOLLAR.items():
        last = done[pair] == done.min(axis=1)
        ts = z.index[last]
        out.append(pd.DataFrame({"pair": pair, "ts": ts, "dir": (sign * side[last]).astype(int).to_numpy(),
                                 "stop_bps": STOP * usual.loc[ts, pair].to_numpy(), "target_bps": np.nan,
                                 "hold_min": HOLD}))
    s = pd.concat(out, ignore_index=True)
    return s[s.stop_bps > 0].reset_index(drop=True)
