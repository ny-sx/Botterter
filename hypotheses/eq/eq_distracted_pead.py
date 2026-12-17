r"""Post-earnings drift on busy reporting days (E8, Hirshleifer, Lim & Teoh 2009 "Driven to distraction"): when many
firms report on the same day, investors' limited attention is spread thin, the immediate reaction to each release is
weaker and the drift afterwards stronger. Earlier PEAD files on all reaction days (eq_pead_reaction_follow,
eq_sue_recent_ls) found no drift after costs in large caps; this file tests only the distracted subset.

Event: an earnings reaction day (md.earnings()) whose abnormal move vs SPY exceeds 2 sigma (60-day std of the
abnormal return, known before the day), on a day when the number of reaction days across the universe is in the top
fifth of its trailing 250-day distribution (a busy day, known at the close of the day itself). Follow the reaction
sign from the close of t+1 for 21 days, relative to the equal-weighted universe.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_distracted_pead"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who underreact to earnings news released on days crowded with other releases "
                    "(limited attention), and who trade on it only weeks later",
    "why_they_lose": "with many simultaneous releases, attention per firm falls: the reaction-day price moves only "
                     "part of the way and the rest drifts in as attention catches up",
    "why_not_arbitraged": "drift is slow and noisy per event (21 days of idiosyncratic risk), the short side needs "
                          "borrow, and in large caps arbitrage capital already shrank the plain PEAD",
    "cost_budget_bps": "one round trip ~30 bps per event over 21 days, plus borrow ~13 bps per 21 d on shorts",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    r = md.returns()
    ab = r.sub(r["US.SPY"], axis=0)
    vol = ab.rolling(60, min_periods=30).std().shift(1)
    z = ab / vol
    e = md.earnings() > 0
    n = e.sum(axis=1).astype(float)
    hist = n.where(n > 0)
    thr = hist.rolling(250, min_periods=120).quantile(0.8).shift(1).ffill()
    busy = (n >= thr) & (n > 0)
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    out[e & (z > 2)] = 1.0
    out[e & (z < -2)] = -1.0
    return out.where(busy, 0.0)
