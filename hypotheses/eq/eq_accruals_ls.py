r"""Accruals (E10, Sloan 1996): rank stocks by TTM operating accruals = (net income - operating cash flow) / total
assets, point in time. Low accruals (earnings backed by cash) long, high accruals (earnings made of accounting
estimates) short, rebalanced monthly. Counterparty: investors who fixate on reported earnings and do not separate the
cash and accrual parts; accrual-heavy earnings mean-revert at the next reports. Survivorship hurts the short leg's
evidence less than a growth tilt would (accruals are not a 'past winner' screen), but today's names were mostly
healthy: the high-accrual failures that drove the original anomaly are missing.

Equity cross-sectional hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

NAME = "eq_accruals_ls"
KIND = "cross"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": 'investors and quant screens that price reported earnings without separating the accrual component',
    "why_they_lose": 'accrual earnings are less persistent; the market overestimates their persistence and is surprised at the next reports',
    "why_not_arbitraged": 'well known since 1996 and decayed; the residual survives in a long-short book with monthly turnover where costs are small',
    "cost_budget_bps": 'monthly rebalance, ~50 % of names change per month: ~15-20 bps per month per side plus short borrow ~12 bps/month',
    "kill_rule": 'stop if the 12-month rolling net long-short return is <= 0 on paper / live',
}


def scores(md) -> pd.DataFrame:
    acc = (md.fund("net_income") - md.fund("ocf")) / md.fund("assets")
    return -acc
