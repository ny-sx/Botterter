r"""Residual reversal when liquidity is scarce (E1, Nagel 2012; Da, Liu & Schaumburg 2014): rank stocks (no ETFs) by
minus their 5-day return in excess of their sector ETF, but only in stressed weeks: when SPY's 21-day realised
volatility is above its trailing one-year 70th percentile. Otherwise no position. Long the sector-relative losers,
short the winners, 5 days. Counterparty: liquidity demanders in a stressed market (deleveraging funds, redemptions)
whose sector-relative price pressure reverts; liquidity providers' capital is scarce in stress, so the reversal
premium is larger exactly then. Costs decide: the book turns over weekly.

Equity cross hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_stress_residual_reversal"
KIND = "cross"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'forced sellers / buyers in stressed markets (deleveraging, redemptions, risk-limit cuts) who move single names away from their sector',
    "why_they_lose": 'they demand immediacy when market-making capital is scarce; the price concession is larger and reverts over days',
    "why_not_arbitraged": 'stat-arb capital itself shrinks in stress (funding, risk limits), so the premium is highest when few can supply it',
    "cost_budget_bps": 'weekly near-full turnover: ~30 bps round trip per side per week + borrow; the reversal must exceed ~35 bps per week',
    "kill_rule": 'stop if 26 stressed weeks of paper / live trading net <= 0',
}


def scores(md) -> pd.DataFrame:
    stocks = [c for c in md.symbols if c not in F.ETFS]
    x = F.build(md, ["sector_resid_5"])["sector_resid_5"]
    spy = md.market("US.SPY").pct_change(fill_method=None)
    vol = spy.rolling(21, min_periods=15).std()
    thr = vol.rolling(252, min_periods=126).quantile(0.7)
    stress = vol > thr
    s = -x.reindex(columns=md.symbols)
    s.loc[:, [c for c in md.symbols if c not in stocks]] = np.nan
    return s.where(stress, axis=0)
