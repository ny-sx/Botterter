"""Realized skewness (cross; Amaya, Christoffersen, Jacobs & Vasquez 2015). Score = minus the skewness of the last
7 days of hourly returns, each demeaned across coins. Long coins with negatively skewed recent returns, short coins
with positively skewed ones (lottery-like right tails), weekly hold.
Mechanism: retail traders pay for right-tail exposure (lottery preference); a coin whose recent hourly returns show
big up-jumps attracts them and trades rich, then drifts down as the jump buyers sell. Coins with left-skewed
returns (sharp drops) are avoided and trade cheap. This measures the shape of the whole return distribution, not
the single biggest day used by the failed MAX book (xs_max_lottery, t 0.36), so it is less dominated by one squeeze.
Who loses: lottery-seeking buyers of coins that just jumped.
Fixed before exploring: 7 days of hourly returns (168 values, as in the paper's weekly window), >= $5M volume.
"""
import numpy as np
import pandas as pd

NAME = "xs_realized_skew"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 15
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long low-skew coins, short high-skew coins
MECHANISM = {
    "counterparty": "retail buyers of right-tail (lottery) exposure in coins that just showed up-jumps",
    "why_they_lose": "they overpay for skewness; the price premium decays as the jump buyers exit",
    "why_not_arbitraged": "shorting right-skewed small caps is squeeze-prone; funds avoid that tail",
    "cost_budget_bps": "skew is noisy: turnover maybe 1.2 per week x ~10 bps; needs > 30 bps gross per week",
    "kill_rule": "mean net <= 0 over 20 forward weeks, or the gate's long history negative",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    r = np.log(close / close.shift(1))
    r = r.sub(r.mean(axis=1), axis=0)
    skew = r.rolling(7 * D, min_periods=5 * D).skew()
    qv_day = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D
    age = panel["age_days"]
    old = (age >= 30) | age.isna() & close.notna().rolling(30 * D).sum().ge(30 * D)
    return (-skew).where((qv_day >= 5e6) & old)
