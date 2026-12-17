r"""Cross-asset momentum on asset-class ETFs (Asness, Moskowitz & Pedersen 2013 "Value and momentum everywhere";
Moskowitz, Ooi & Pedersen 2012 time-series momentum). Rank 13 broad asset-class ETFs (US equity indices, Japan,
emerging markets, China, long Treasuries, investment-grade and high-yield credit, gold, silver, oil, gold miners) by
their 12-1 month return; long the top quarter, short the bottom quarter, 0.5 gross each, rebalanced weekly.

Why it may differ from eq_sector_etf_momentum (sector ETFs, failed: t -0.81): momentum across asset classes is driven
by macro trends (rates, commodities, FX) where hedgers and central-bank-anchored flows move slowly, and it is the
best documented form of momentum outside single stocks. The ETF set is fixed by asset class (not by past returns), so
there is little survivorship (all existed in 2015). Sector ETFs are left out on purpose (already tested).

Equity cross-sectional hypothesis (moomoo domain, KIND = "cross").
"""
import numpy as np
import pandas as pd

NAME = "eq_asset_class_etf_momentum"
KIND = "cross"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.25
BOOK = "long_short"
CONFIRM = {"horizon_days": 5, "side": "follow"}
UNIV = ("US.SPY", "US.QQQ", "US.IWM", "US.EWJ", "US.EEM", "US.FXI", "US.TLT", "US.LQD", "US.HYG", "US.GLD", "US.SLV",
        "US.USO", "US.GDX")
MECHANISM = {
    "counterparty": "hedgers (producers, insurers, pension liability hedgers) who trade against trends for non-price "
                    "reasons, and slow-moving allocators who rebalance against winners at fixed weights",
    "why_they_lose": "they accept a trend-following premium for risk transfer and rebalance mechanically; macro news "
                     "(policy rates, inflation, commodity supply) is absorbed gradually",
    "why_not_arbitraged": "trend crashes at turning points (2009, 2020) limit capital; asset-class momentum is a "
                          "risk premium earned slowly, not a free lunch",
    "cost_budget_bps": "weekly rebalance of a 12-1 m signal turns over little (~10-20 %/week x 30 bps ~ 3-6 bps/week); "
                       "shorts on liquid ETFs at 1.5 %/yr borrow",
    "kill_rule": "stop if 12 months of paper have net return <= 0 or a drawdown beyond 2x the backtest's",
}


def scores(md) -> pd.DataFrame:
    c = md.close
    s = c.shift(21) / c.shift(252) - 1
    keep = [x for x in md.symbols if x in UNIV]
    out = pd.DataFrame(np.nan, index=s.index, columns=md.symbols)
    out[keep] = s[keep]
    return out
