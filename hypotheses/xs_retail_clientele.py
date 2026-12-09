r"""Retail clientele (weekend volume share). Institutions, market makers' hedging and US desks trade on weekdays;
retail trades every day. A coin whose volume share on Saturday/Sunday is high is held and traded mostly by retail,
which overpays for lottery-like coins and sells in panics; coins with institutional clientele are priced more
efficiently. Score = minus the share of the last 28 days' quote volume that traded on Sat/Sun UTC (1 = 2/7 if
volume were flat). Follow: long low-weekend-share (institutional) coins, short high-weekend-share (retail) coins,
hold 3-7 days. Who is on the other side: retail clienteles paying a lottery premium. Not in the factor sweep;
correlated with size, so read both legs."""
import numpy as np
import pandas as pd

NAME = "xs_retail_clientele"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 1440
HORIZONS = [4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = None
MECHANISM = {
    "counterparty": "retail-dominated holder bases paying a lottery premium",
    "why_they_lose": "skewness preference and attention trading; institutions avoid these coins",
    "why_not_arbitraged": "shorting retail favourites is squeeze-prone; slow factor",
    "cost_budget_bps": "very low turnover; needs > 30 bps per 3d period",
    "kill_rule": "gate failure; one-leg-only result",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    qv = panel["quote_volume"]
    wk = pd.Series(qv.index.dayofweek >= 5, index=qv.index)
    mask = pd.DataFrame(np.repeat(wk.to_numpy()[:, None], qv.shape[1], axis=1), qv.index, qv.columns)
    wkv = qv.where(mask, 0.0).where(qv.notna())
    share = wkv.rolling(28, min_periods=21).sum() / qv.rolling(28, min_periods=21).sum()
    liquid = qv.rolling(7, min_periods=3).mean() > 2e6
    return (-share).where(liquid)
