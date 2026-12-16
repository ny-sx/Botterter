r"""No-news extreme moves reverse (E1, Chan 2003; liquidity provision): a day with an abnormal return beyond 2.5 sigma
of the stock's 60-day history but ordinary dollar volume (< 1.3x the 20-day median) and no earnings release within 5
days is a liquidity shock, not information. Fade it for 5 days. Counterparty: a liquidity demander (fund outflow,
margin call, index or ETF flow) who pushes the price without news and pays the market maker's premium.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_nonews_reversal"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "fade"}
MECHANISM = {
    "counterparty": 'uninformed liquidity demanders (fund flows, deleveraging, ETF creation/redemption) moving a stock without news',
    "why_they_lose": 'they need immediacy; liquidity providers charge a temporary price concession that reverts',
    "why_not_arbitraged": 'market makers and stat-arb capture most of it within a day; the residual over 5 days must beat ~30 bps',
    "cost_budget_bps": 'one round trip ~30 bps per event + borrow on shorts',
    "kill_rule": 'stop if 12 months of paper events have net 5-day fade return <= 0',
}


def events(md) -> pd.DataFrame:
    r = md.returns()
    ab = r.sub(r["US.SPY"], axis=0)
    z = ab / ab.rolling(60, min_periods=30).std().shift(1)
    dvr = md.dollar_volume / md.dollar_volume.rolling(20, min_periods=10).median().shift(1)
    d = md.days_since_earnings()
    quiet = (dvr < 1.3) & ((d > 5) | d.isna())
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    out[quiet & (z > 2.5)] = 1.0
    out[quiet & (z < -2.5)] = -1.0
    return out
