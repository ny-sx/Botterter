"""Participation shock (cross; A1 robustness, NOT a new mechanism): the attention story behind xs_volume_shock_follow
says the bleed of faded coins comes from participants leaving, not from dollar volume as such. Measure participation
by the NUMBER OF TRADES (one trade ~ one decision, so large block trades of a few funds weigh less): score = 1-day
trade count / its 30-day mean daily trade count. Long coins whose participation today is high vs the month, short
coins whose participants have left.
Stated before exploring: this is the same mechanism as xs_volume_shock_follow measured differently (correlated by
construction). It is explored to see whether the attention result holds on a second measure; it would only be
confirmed instead of (never in addition to) the volume version.
Who loses: late buyers of a faded attention burst who hold while the participants leave (short leg).
"""
import numpy as np
import pandas as pd

NAME = "xs_participation_shock"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "equal"
MIN_COINS = 20
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}
MECHANISM = {
    "counterparty": "late buyers of an attention burst who hold after participants leave (short leg)",
    "why_they_lose": "no new buyers arrive once attention fades while holders and unlock supply keep exiting",
    "why_not_arbitraged": "weekly holding, small caps, squeeze risk on the short leg; low Sharpe per coin",
    "cost_budget_bps": "turnover ~1.3 per 7d x ~10 bps = ~13 bps; needs > 40 bps gross per 7d",
    "kill_rule": "mean net <= 0 over 20 forward weeks, or the gate's 3-year Binance history negative",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    tr = panel["trades"]
    qv_day = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D
    age = panel["age_days"]
    old = (age >= 30) | age.isna() & panel["close"].notna().rolling(30 * D).sum().ge(30 * D)
    shock = tr.rolling(D).sum() / (tr.rolling(30 * D, min_periods=10 * D).mean() * D)
    return shock.where((qv_day >= 20e6) & old)
