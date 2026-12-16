r"""Gross profitability (Novy-Marx 2013): gross profit / assets predicts returns because the market underprices the
durable earning power of profitable firms (and overprices unprofitable growth stories). Long-short within today's
universe (stocks with fundamentals only), ranked by TTM gross profit / total assets as known at each close (SEC, point
in time). The signal changes only at filings, so a weekly rebalance costs almost nothing and gives ~50 batches a year.
Survivorship note: today's large names that were unprofitable in the past (growth stories that worked) favour the
SHORT leg, so the screen is conservative against the hypothesis.

Equity cross hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_gross_profitability_weekly"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'investors who pay up for unprofitable growth stories and under-weight boring, highly profitable firms (lottery / story preference)',
    "why_they_lose": 'they extrapolate narratives and anchor on net income (after expensed investment) rather than gross profitability, the better measure of earning power',
    "why_not_arbitraged": 'the premium is slow (a few bps per week) with long periods of underperformance (growth rallies); career risk for managers',
    "cost_budget_bps": 'turnover only at filings: ~3-5 % one-side per week ~ 2 bps per week + borrow (~1.5 bps per week on the short half)',
    "kill_rule": 'stop if 52 weeks of paper / live trading net <= 0',
}


def scores(md) -> pd.DataFrame:
    s = F.build(md, ["gp_assets"])["gp_assets"].reindex(columns=md.symbols)
    s.loc[:, [c for c in md.symbols if c in F.ETFS]] = np.nan
    return s
