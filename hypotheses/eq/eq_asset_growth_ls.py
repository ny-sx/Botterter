r"""Asset growth / investment (Cooper, Gulen & Schill 2008; the CMA factor): rank by total assets / assets a year
earlier; low growers long, high growers (acquisitions, capex binges, equity- and debt-financed expansion) short,
monthly. Counterparty: investors who extrapolate past growth and pay for empire building; managers invest most when
their cost of capital looks low. Survivorship cuts against this test (fast growers made today's list), so a pass would
be conservative.

Equity cross-sectional hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

NAME = "eq_asset_growth_ls"
KIND = "cross"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": 'investors who extrapolate past growth and fund expansion (equity / debt buyers of growing firms)',
    "why_they_lose": 'growth by investment and acquisition earns less than priced; empire-building managers overinvest when capital is cheap',
    "why_not_arbitraged": 'slow annual signal, crowded into value-like books that arbitrageurs avoid in growth markets; drawdowns last years',
    "cost_budget_bps": 'monthly rebalance, low turnover: ~10 bps per month + borrow on the short half',
    "kill_rule": 'stop if 12-month rolling net long-short return <= 0',
}


def scores(md) -> pd.DataFrame:
    g = md.fund("assets") / md.fund("assets_prev") - 1
    return -g.clip(-0.9, 5)
