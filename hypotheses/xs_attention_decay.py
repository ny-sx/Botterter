r"""Attention decay (A1 as a book; mechanism for the factor sweep's near-candidate volume_shock follow 7d, t 3.15,
whose short leg carries most of it). Small-cap holders are attention-driven: when a coin's trading volume fades
relative to its recent past, new buyers stop arriving while holders slowly leave (unlocks, farmers, bored
retail), so the coin bleeds vs the market; coins gaining attention keep a bid. Score = log(7-day mean quote volume
/ 60-day mean quote volume) - slower than the sweep's 1d/30d so that it measures the attention trend, not a
one-day spike. Follow: long rising attention, short fading attention. Who is on the other side: holders of
forgotten coins who sell late into a thinning bid. Survivorship: delisted coins are missing, which is
pessimistic for the short leg (forgotten coins that died are not shorted here)."""
import numpy as np
import pandas as pd

NAME = "xs_attention_decay"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 1440
HORIZONS = [4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 60
CONFIRM = None
MECHANISM = {
    "counterparty": "holders of coins losing attention who sell late into a thinning bid",
    "why_they_lose": "attention-driven demand: without new buyers the slow outflow dominates",
    "why_not_arbitraged": "short leg is in small, fading coins (thin borrow / OI); slow multi-day drift",
    "cost_budget_bps": "low turnover (volume trends change slowly); needs > 40 bps per 3d period",
    "kill_rule": "gate failure; or the long leg is negative (a pure short-leg alt bleed is not a spread)",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    qv = panel["quote_volume"]
    s = np.log(qv.rolling(7, min_periods=7).mean() / qv.rolling(60, min_periods=45).mean())
    liquid = qv.rolling(7, min_periods=3).mean() > 2e6
    return s.where(liquid)
