"""Post-attention decay (cross; POST HOC: the factor sweep's best cell, volume_shock follow @7d, t 3.15, Sharpe 2.24,
3/3 years, legs +19 / +95 bps, reports/factors.md 2026-12-09). Score = 1-day quote volume / its 30-day mean daily
volume, exactly the sweep's definition and universe (>= $20M 7-day mean daily volume, >= 30 days listed, equal
weight, 20 % quantiles). Long coins whose volume today is high vs the month, short coins whose volume has faded.

Mechanism (the short leg carries ~80 %): a coin trading far below its 30-day mean volume had an attention burst in
the past month that is over. The buyers it attracted are now the holders; with no new flow arriving they exit
slowly (and unlock / farm supply keeps coming), so the coin bleeds vs the market for days. Coins with a fresh
volume shock still have new participants arriving (information is absorbed over days).
Who loses: late buyers of faded attention bursts who hold while the flow dries up.

Honest caveats, stated BEFORE exploring this file: (1) post hoc, the best of 114 sweep cells; under pure noise the
best |t| of 114 cells is about 3, so t 3.15 is weak evidence; (2) xs_attention_decay (7d/60d, a slower cousin) was
t 2.81 @3d / 2.2 @7d. Decision rule fixed now: request a confirmation only if this file's explore e >= 10 (the pilot
bar); otherwise record it and leave the confirmation budget alone (same reasoning as the human's hold of L1, e 5.7).
"""
import numpy as np
import pandas as pd

NAME = "xs_volume_shock_follow"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "equal"
MIN_COINS = 20
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long high volume shock, short faded volume
MECHANISM = {
    "counterparty": "late buyers of an attention burst who hold after the flow dries up (short leg); sellers into "
                    "fresh news flow that is absorbed over days (long leg)",
    "why_they_lose": "no new buyers arrive once attention fades while holders and unlock supply keep exiting",
    "why_not_arbitraged": "weekly holding, small caps, squeeze risk on the short leg; low Sharpe per coin",
    "cost_budget_bps": "turnover ~1.3 per 7d x ~10 bps = ~13 bps; needs > 40 bps gross per 7d",
    "kill_rule": "mean net <= 0 over 20 forward weeks, or the gate's 3-year Binance history negative",
}
H = 1
D = 24 * H


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    qv = panel["quote_volume"]
    qv_day = qv.rolling(7 * D, min_periods=3 * D).mean() * D
    age = panel["age_days"]
    old = (age >= 30) | age.isna() & panel["close"].notna().rolling(30 * D).sum().ge(30 * D)
    liquid = (qv_day >= 20e6) & old
    shock = qv.rolling(D).sum() / (qv.rolling(30 * D, min_periods=10 * D).mean() * D)
    return shock.where(liquid)
