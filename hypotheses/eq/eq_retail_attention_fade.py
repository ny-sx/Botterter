r"""Attention-driven retail buying (Barber & Odean 2008): individual investors buy stocks that catch their attention
and the price premium reverts. Extended-hours trading (pre-market and after-hours) is dominated by retail and news
reaction; a stock's extended-hours share of volume rising above its own norm marks attention. Score = minus the 5-day
mean of ext_vol_shock ((pre + post share of volume) / its 63-day median); long the quiet names, short the
attention names, weekly. Data since ~2019 (all-session bars). Survivorship note: today's retail favourites that
survived (TSLA, PLTR, ...) favour the SHORT leg, so the screen is conservative.

Equity cross hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_retail_attention_fade"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'retail investors who buy what is in the news (extended-hours activity is their footprint)',
    "why_they_lose": 'attention-driven net buying pushes prices above value for days; the premium reverts once attention fades',
    "why_not_arbitraged": 'shorting hot names is risky (squeezes), borrow can be expensive; the signal is noisy',
    "cost_budget_bps": 'weekly rebalance of a 5-day-smoothed signal: ~50 % one-side turnover per week ~ 15 bps per week + borrow',
    "kill_rule": 'stop if 26 weeks of paper / live trading net <= 0',
}


def scores(md) -> pd.DataFrame:
    x = F.build(md, ["ext_vol_shock"])["ext_vol_shock"]
    s = -(x.rolling(5, min_periods=3).mean()).reindex(columns=md.symbols)
    s.loc[:, [c for c in md.symbols if c in F.ETFS]] = np.nan
    return s
