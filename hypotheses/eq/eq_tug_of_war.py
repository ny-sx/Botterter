r"""Tug of war between overnight and intraday clienteles (Lou, Polk & Skouras 2019; Aboody, Even-Tov, Lehavy & Trueman
2018: overnight returns measure retail sentiment). Retail orders concentrate at the open (overnight return), while
institutions trade during the day (intraday return). Score = 21-day sum of intraday log returns minus 21-day sum of
overnight log returns (stocks only): long names that institutions bought during the day while the open was weak, short
names lifted at the open by retail demand but sold during the day. Weekly rebalance of a slow signal.
Who pays: sentiment-driven opening buyers (retail market orders pre-open / at the open) who overpay and whose
premium reverts as informed intraday flow prevails.

Equity cross hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_tug_of_war"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'retail / sentiment traders who buy at the open (overnight gains) against informed intraday sellers',
    "why_they_lose": 'opening demand driven by attention and sentiment pays a premium that institutions sell into during the day; the price follows the informed side over weeks',
    "why_not_arbitraged": 'the split needs open prices and patience; the effect is a few bps per week with factor risk',
    "cost_budget_bps": 'weekly rebalance of a 21-day signal: ~30 % one-side turnover per week ~ 10 bps per week + borrow',
    "kill_rule": 'stop if 26 weeks of paper / live trading net <= 0',
}


def scores(md) -> pd.DataFrame:
    f = F.build(md, ["intraday_sum_21", "overnight_sum_21"])
    s = (f["intraday_sum_21"] - f["overnight_sum_21"]).reindex(columns=md.symbols)
    s.loc[:, [c for c in md.symbols if c in F.ETFS]] = np.nan
    return s
