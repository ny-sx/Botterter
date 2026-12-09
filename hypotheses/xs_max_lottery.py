r"""MAX effect / lottery demand, cross-sectional with equal risk (B4 as a book). Retail overpays for coins that just
had a huge up-day (they look like lottery tickets), so coins with the largest single-day return in the last week
underperform over the next days. The per-event fade (lottery_fade) had hit 56 % and a large positive median but a
squeeze tail; a dollar-neutral, inverse-volatility book over many names spreads that tail instead of betting on
single events. Score = max daily log return over the last 7 days; fade = short the high-MAX coins, long the low-MAX
coins. Who is on the other side: retail lottery buyers. Differs from xs_reversal_3d (3-day total return): a coin
that jumped once and gave it back still has a high MAX."""
import numpy as np
import pandas as pd

NAME = "xs_max_lottery"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 1440
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = None
MECHANISM = {
    "counterparty": "retail buyers of coins that just had a lottery-like up-day",
    "why_they_lose": "skewness preference: they pay for the chance of another jump",
    "why_not_arbitraged": "shorting recent jumpers is squeeze-prone; limited borrow in small caps",
    "cost_budget_bps": "turnover x 10-25 bps; needs > 40 bps per 3d period",
    "kill_rule": "gate failure; long-history walk-forward negative",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    r = np.log(close / close.shift(1))
    mx = r.rolling(7, min_periods=7).max()
    liquid = panel["quote_volume"].rolling(7, min_periods=3).mean() > 2e6
    return mx.where(liquid)
