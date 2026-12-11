r"""Capital-gains overhang (Grinblatt & Han 2005) as a cross book: score = log(close / 90-day volume-weighted average
price), the average unrealised gain of the coin's recent buyers. Long the coins whose holders sit on the largest
gains, short those whose holders sit on the largest losses; hold 7 days, inverse-vol legs.

Mechanism (disposition effect; new as a construct here). Holders sell winners too early and hold losers too long.
In a coin whose recent buyers are mostly in profit, their eager selling holds the price below its value, and the
price drifts up as that selling is exhausted. In a coin whose buyers are mostly at a loss, they refuse to sell, so
the price is held above value, and every rally back towards their cost basis meets breakeven supply. The
volume-weighted reference price is the cost basis of the recent turnover. This differs from momentum (a return
over a fixed window) and from `xs_high_anchor` (the max, not the cost basis): two coins with the same 30-day return
can have very different overhangs depending on where the volume traded.

Who loses: disposition-driven holders (retail): winners sold too early, losers held too long.
Why it is not arbitraged: the reference price must be built from volume history; the spread is slow (weeks) and
carries momentum-crash risk.

Fixed before looking: 90-day VWAP from hourly bars (a quarter of turnover; typical holding period of retail alts),
7-day hold, top / bottom 20 %, coins with >= $2M/day.
"""
import numpy as np
import pandas as pd

NAME = "xs_capital_gains_overhang"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 20
WARMUP_DAYS = 90
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long large unrealised gains
MECHANISM = {
    "counterparty": "disposition-driven holders: they sell winners early (capping them) and hold losers (propping them)",
    "why_they_lose": "the overhang of eager winner-sellers and of breakeven loser-holders pushes prices away from "
                     "value until the selling is exhausted",
    "why_not_arbitraged": "needs the volume-weighted cost basis; slow (weeks) and exposed to momentum crashes",
    "cost_budget_bps": "weekly turnover ~0.5-1x at ~15-20 bps; needs > 30 bps per 7 d gross",
    "kill_rule": "confirm-year mean net <= 0 at 7 d, or gate OOS <= 0",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    qv = panel["quote_volume"]
    vol_base = (qv / close).where(close > 0)                      # base-asset volume per bar
    win = 90 * 24
    vwap = qv.rolling(win, min_periods=win // 2).sum() / vol_base.rolling(win, min_periods=win // 2).sum()
    liquid = qv.rolling(24 * 7, min_periods=24 * 3).mean() * 24 > 2e6
    return np.log(close / vwap).where(liquid)
