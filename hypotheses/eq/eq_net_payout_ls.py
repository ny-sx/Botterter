r"""Net payout yield (E11, Boudoukh et al. 2007; issuance anomaly): rank by (TTM dividends + TTM buybacks) / market
cap minus the one-year change in shares outstanding. Firms returning cash and shrinking their share count long,
issuers (secondary offerings, heavy stock compensation) short, monthly. Counterparty: buyers of new shares and holders
diluted by stock-based compensation; management times issuance when its stock is rich and buys back when cheap; the
buyback itself is a steady, price-insensitive bid. Note: the factor sweep found share_change (high) positive at 5 d:
in a survivorship universe the opposite sign can win (growers issue); the pre-registered side is the textbook one.

Equity cross-sectional hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

NAME = "eq_net_payout_ls"
KIND = "cross"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.2
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": 'buyers of newly issued shares and holders diluted by stock compensation; the corporate buyback desk as a price-insensitive bid on the long side',
    "why_they_lose": 'managers issue when the stock is overvalued and repurchase when undervalued (market timing); investors underreact to payout changes',
    "why_not_arbitraged": 'slow, low-turnover signal with modest spread; capital-intensive to arbitrage; dominated by size/value exposures that arbitrageurs avoid',
    "cost_budget_bps": 'monthly rebalance with low turnover (~25 % of names change): ~10 bps per month + borrow ~12 bps/month on the short half',
    "kill_rule": 'stop if the 12-month rolling net long-short return is <= 0 on paper / live',
}


def scores(md) -> pd.DataFrame:
    cap = md.market_cap()
    pay = (md.fund("dividends").abs().fillna(0) + md.fund("buybacks").abs().fillna(0)) / cap
    dsh = md.fund("shares") / md.fund("shares_prev") - 1
    s = pay - dsh.clip(-0.5, 0.5)
    return s.where(cap.notna() & dsh.notna())
