r"""Post-earnings drift on the reaction day's abnormal move (E8). On each earnings reaction day (md.earnings() == 1)
we measure the stock's return minus beta-free SPY return, scaled by its own 60-day volatility. A move beyond 2 sigma is
followed (+1 up, -1 down) from the close of the next day for 21 trading days, relative to the universe.
Counterparty: investors who anchor on the pre-release price and update slowly (limited attention, disposition
effect: holders of winners sell into the good news, holders of losers refuse to sell). Survivorship: today's names
had more good-news drift than the average stock; the down side is the cleaner test.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_pead_reaction_follow"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "holders and analysts who anchor on the pre-earnings price and update slowly after the release",
    "why_they_lose": "limited attention and the disposition effect: good news is sold into, bad news is held, so the price reaches the new value over weeks",
    "why_not_arbitraged": "drift is small relative to the event's idiosyncratic risk per name; large caps decayed but monthly holding keeps costs at ~30 bps per event",
    "cost_budget_bps": "one round trip ~30 bps per event (+ borrow ~6 bps over 21 days on shorts); drift must exceed ~40 bps",
    "kill_rule": "stop if the 21-day follow return net of costs is <= 0 over 12 months of live / paper events",
}


def events(md) -> pd.DataFrame:
    r = md.returns()
    spy = r["US.SPY"]
    ab = r.sub(spy, axis=0)
    vol = ab.rolling(60, min_periods=30).std().shift(1)
    z = ab / vol
    e = md.earnings() > 0
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    out[e & (z > 2)] = 1.0
    out[e & (z < -2)] = -1.0
    return out
