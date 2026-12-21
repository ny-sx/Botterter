r"""Industry 1-month momentum on sector ETFs (Moskowitz & Grinblatt 1999: unlike single stocks, which reverse at a
one-month lag, INDUSTRY returns continue at a one-month lag; Hou 2007: industry news diffuses slowly from leaders to
followers). Universe = the 13 sector / industry ETFs of `eq_sector_etf_momentum` (XLK XLF XLE XLV XLI XLP XLU XLY XLC
SMH XBI KRE GDX; survivorship-free). Score = last 21-day return. Long the top quarter, short the bottom quarter
(3 ETFs each, 0.5 gross per side), held 21 days (monthly rebalance).

New angle vs `eq_sector_etf_momentum` (6-1 month, weekly, follow @5d -5.8 t -0.81, @21d +0.9): the 1-month lag is a
different claim (the short-term industry continuation, which single-stock reversal tests cannot see). Pre-registered
before any look: 21 d follow. Run eq-20261221-010107.
Equity cross hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

NAME = "eq_sector_etf_1m_momentum"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.25
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
UNIV = ("US.XLK", "US.XLF", "US.XLE", "US.XLV", "US.XLI", "US.XLP", "US.XLU", "US.XLY", "US.XLC", "US.SMH", "US.XBI",
        "US.KRE", "US.GDX")
MECHANISM = {
    "counterparty": "investors and analysts who update on industry-wide news (demand, input prices, regulation) stock by stock and late, and allocators who rebalance sector weights monthly or quarterly",
    "why_they_lose": "industry news is absorbed first by the leaders and only weeks later by the rest of the industry; the sector price keeps moving in the direction of last month's news",
    "why_not_arbitraged": "sector bets carry large tracking risk; a 3 vs 3 ETF book is volatile (~3 % a month) relative to a ~0.5 % monthly continuation",
    "cost_budget_bps": "ETF spreads ~1 bp + commission 13.2 bps per side; a 1-month signal turns over roughly half the book each month: ~15-20 bps a month + borrow on ETF shorts",
    "kill_rule": "stop if 12 months of paper / live trading net <= 0",
}


def scores(md) -> pd.DataFrame:
    c = md.close
    s = c / c.shift(21) - 1
    keep = [x for x in md.symbols if x in UNIV]
    out = pd.DataFrame(np.nan, index=s.index, columns=md.symbols)
    out[keep] = s[keep]
    return out
