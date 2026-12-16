r"""Earnings surprise drift, cross-sectional (E8): among stocks that reported in the last 1-10 trading days, rank by
standardized unexpected EPS (seasonal random walk SUE, md.fund("eps_diluted_sue")); high SUE long, low SUE short,
held 21 days. Different from eq_pead_reaction_follow: it ranks the fundamental surprise, not the price reaction, so it
captures the part of the news the price has not absorbed. Counterparty: investors who anchor on last year's level and
underreact to earnings news. Large caps are well covered by analysts, so the drift may be weak; no consensus exists
in the data.

Equity cross-sectional hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

NAME = "eq_sue_recent_ls"
KIND = "cross"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.3
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": 'investors anchoring on the previous earnings level who underreact to the size of the surprise',
    "why_they_lose": 'slow incorporation of earnings news (limited attention, conservatism bias): prices drift toward the new level for ~60 days',
    "why_not_arbitraged": 'drift is weak in large caps; the trade carries idiosyncratic event risk per name and needs many names to diversify',
    "cost_budget_bps": 'names enter once after their report and rotate monthly: ~30 bps round trip per name per 21 days + borrow on shorts',
    "kill_rule": 'stop if 12 months of paper / live long-short returns net of costs are <= 0',
}


def scores(md) -> pd.DataFrame:
    sue = md.fund("eps_diluted_sue")
    d = md.days_since_earnings()
    return sue.where((d >= 1) & (d <= 10)).clip(-10, 10)
