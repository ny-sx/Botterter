r"""Long-term (3-year) mean reversion across sector and country equity ETFs (survivorship-free).

Rank 25 equity ETFs (11 US sectors / industries, 8 countries / regions, 6 broad US indices; listed since 2015, XLC
since 2018) by their return from 36 to 12 months ago (the 12-month momentum window is skipped). Long the quarter
with the worst past return, short the quarter with the best, 0.5 / 0.5, rebalanced every 21 days, held 21 days.

Who pays: return-chasing allocators. Flows into sector and country funds follow 1-5-year past returns (the classic
extrapolation of DeBondt-Thaler; at the country level Balvers-Wu-Gilliland 2000, Richards 1997: national indices
mean-revert over 3-5 years). Winners become expensive relative to fundamentals (valuation spread); losers cheap.
New angle in this repo: every earlier stock-level long-horizon signal was contaminated by the survivor list (losers
in today's top-250 recovered by selection); ETFs that existed in 2015 are kept whatever happened, so the reversal
here, if any, is not selection. Expected size is small and slow (a value premium, not a flow trade); turnover is
low (the 36-12 m rank changes slowly), so a monthly cost of a few bps is the budget. Caveat: 2015-2025 was a decade
of US / tech dominance (the losers kept losing), which works against this; explore data start ~2018 (3 years of
history needed), so the explore has ~85 monthly batches.
"""
import numpy as np
import pandas as pd

NAME = "eq_etf_long_reversal"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.25
BOOK = "long_short"
CONFIRM = {"horizon_days": 21, "side": "follow"}
UNIV = ("US.XLB", "US.XLE", "US.XLF", "US.XLI", "US.XLK", "US.XLP", "US.XLU", "US.XLV", "US.XLY", "US.XLC",
        "US.SMH", "US.XBI", "US.KRE", "US.GDX",
        "US.EWJ", "US.EWZ", "US.FXI", "US.EEM", "US.EFA", "US.VEA", "US.EWT", "US.EWY",
        "US.SPY", "US.QQQ", "US.IWM", "US.RSP", "US.DIA")
MECHANISM = {
    "counterparty": "return-chasing allocators and fund flows that buy sectors / countries after years of strong "
                    "returns and sell after years of weak ones",
    "why_they_lose": "extrapolation pushes winners' valuations above and losers' below fundamentals; over 3-5 years "
                     "relative valuations mean-revert",
    "why_not_arbitraged": "the horizon is long, the losing leg can keep losing for years (career risk for any "
                          "manager), and the premium is small relative to sector volatility",
    "cost_budget_bps": "low turnover: ~10-20 % of the book changes per month -> ~5 bps / month of a 0.5 / 0.5 book, "
                       "plus borrow on liquid ETFs (1.5 %/yr x 0.5 = ~6 bps / month)",
    "kill_rule": "stop if 24 months of paper / live alpha vs SPY is <= 0",
}


def scores(md) -> pd.DataFrame:
    c = md.close
    s = -(c.shift(252) / c.shift(756) - 1)
    keep = [x for x in md.symbols if x in UNIV]
    out = pd.DataFrame(np.nan, index=s.index, columns=md.symbols)
    out[keep] = s[keep]
    return out
