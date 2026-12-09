r"""Anchoring to the recent high (52-week-high effect, George & Hwang 2004, adapted). Holders who bought near a
coin's recent high sell as the price comes back to it (disposition effect: they want out at breakeven), so coins
trading close to their 90-day high meet supply and underreact to good news; once through, they keep going. Coins far
below their high carry no such resistance but also no buyers. Score = close / 90-day high (1 = at the high).
Follow: long coins near their high, short coins far below it, hold 3-7 days.
Who is on the other side: breakeven sellers anchored to their entry price. The factor sweep's near_30d_high follow
(t 2.2 @3d, both legs positive, 3/3 years) is the 30-day cousin; 90 days was chosen from the mechanism (a quarter
of holders' entry prices), not from the sweep. Not a near-candidate in the sweep's sense; screened as a mechanism."""
import numpy as np
import pandas as pd

NAME = "xs_high_anchor"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 1440
HORIZONS = [4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 90
CONFIRM = None
MECHANISM = {
    "counterparty": "holders anchored to their entry price who sell at breakeven near the recent high",
    "why_they_lose": "disposition effect makes them supply the coin exactly where good news is underpriced",
    "why_not_arbitraged": "slow multi-day drift, crash risk in momentum-like books",
    "cost_budget_bps": "low turnover; needs > 40 bps per 3d period",
    "kill_rule": "gate failure or negative 3y long-history walk-forward",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    s = panel["close"] / panel["high"].rolling(90, min_periods=60).max()
    liquid = panel["quote_volume"].rolling(7, min_periods=3).mean() > 2e6
    return s.where(liquid)
