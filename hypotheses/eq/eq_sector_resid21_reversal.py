r"""Slow sector-relative reversal, rebalanced weekly (E1, Jegadeesh 1990 / Da, Liu & Schaumburg 2014 at a monthly
look-back; the next-run note of 2026-12-16: the 5-day residual reversal had gross +19.5 bps/week but costs 25.9).
Rank stocks (no ETFs) by minus their 21-day return in excess of their sector ETF's (stocks that lagged their
sector over a month long, those that ran ahead short). The 21-day signal changes slowly, so a weekly rebalance turns
over roughly a quarter of the book per week: the gross per week needs to beat ~8-10 bps instead of ~30.
Who pays: liquidity demanders (fund flows, single-name rebalancing, news over-reaction) whose sector-relative price
pressure reverts over weeks; market makers and stat-arb absorb it at a price.

Equity cross hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_sector_resid21_reversal"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'liquidity demanders (flows, rebalancing, over-reaction) who push single names away from their sector for weeks',
    "why_they_lose": 'they demand immediacy; the sector-relative price concession reverts as liquidity providers absorb it',
    "why_not_arbitraged": 'a well-known but low-Sharpe effect with sector/factor risk; in large caps costs eat the fast version',
    "cost_budget_bps": 'weekly rebalance of a 21-day signal: ~25 % one-side turnover per week x 2 legs x ~15 bps per side ~ 8-10 bps per week + borrow',
    "kill_rule": 'stop if 26 weeks of paper / live trading net <= 0',
}


def scores(md) -> pd.DataFrame:
    x = F.build(md, ["ret_21"])["ret_21"]
    ctx = F.Ctx(md)
    sec = ctx.sector_of(ctx.ret(21), "r21")
    s = -(x - sec).reindex(columns=md.symbols)
    s.loc[:, [c for c in md.symbols if c in F.ETFS]] = np.nan
    return s
