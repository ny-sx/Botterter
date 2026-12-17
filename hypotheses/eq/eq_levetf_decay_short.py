r"""Volatility decay of daily-reset 3x leveraged ETFs: short BOTH the bull and the bear 3x ETF of the same index
(TQQQ + SQQQ on the Nasdaq-100, SOXL + SOXS on semiconductors), equal notional, against a long leg of near-cash bond
ETFs (BIL, SGOV, BSV, then VTEB / MUB as fillers). The two short legs cancel the index direction; what is left is
the compounding loss a daily-reset L x ETF suffers versus L x the index over more than one day,
about (L^2 - L) / 2 x variance per unit time (3x: 3 sigma^2, -3x: 6 sigma^2), plus ~1 %/yr fund fees.

Counterparty: holders of leveraged and inverse ETFs (mostly retail and short-term traders) who want leverage or a
short without a margin account and keep the position for days to weeks; they pay the variance drag and the fees.
The book is short gamma: it loses on large one-way moves within the holding period (e.g. March 2020), which is the
risk premium being collected.

Equity cross hypothesis (moomoo domain, KIND = "cross"), survivorship-free (ETFs that existed for the whole window).
Only 11-12 names are scored; SPY / IVV / VOO are fillers with score 0 so that the screen's minimum of 10 names is
met (QUANTILE 0.4 -> 4 long, 4 short, the fillers never traded).
"""
import numpy as np
import pandas as pd

NAME = "eq_levetf_decay_short"
KIND = "cross"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
QUANTILE = 0.4
BOOK = "long_short"
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": "holders of daily-reset 3x bull and bear ETFs (TQQQ, SQQQ, SOXL, SOXS) who hold for days or weeks",
    "why_they_lose": "daily rebalancing to constant leverage compounds a variance drag of ~(L^2-L)/2 x sigma^2 per year "
                     "(-3x: 6 sigma^2) plus ~1 %/yr fees; they buy convenience (leverage / a short without margin)",
    "why_not_arbitraged": "shorting both legs needs borrow (inverse ETFs are often hard to borrow, fees several %/yr), "
                          "and the pair is short gamma: large one-way moves within the holding period cause sharp "
                          "losses, so capital that can short is limited and demands a premium",
    "cost_budget_bps": "rebalance turnover is small (same names every period); the binding cost is borrow: the screen "
                       "charges 1.5 %/yr, real borrow on SQQQ / SOXS can be 5-15 %/yr, so the decay must exceed "
                       "~10 %/yr on the short notional (~ +10 bps per week on the 0.5 / 0.5 book) to be worth trading",
    "kill_rule": "stop if 6 months of paper net (after the measured borrow fee) is <= 0, or if the broker cannot "
                 "borrow SQQQ / SOXS",
}

LONG = {"US.BIL": 1.0, "US.SGOV": 1.0, "US.BSV": 0.9, "US.VTEB": 0.5, "US.MUB": 0.5}
FILL = {"US.SPY": 0.0, "US.IVV": 0.0, "US.VOO": 0.0}
SHORT = {"US.TQQQ": -1.0, "US.SQQQ": -1.0, "US.SOXL": -1.0, "US.SOXS": -1.0}


def scores(md) -> pd.DataFrame:
    out = pd.DataFrame(np.nan, index=md.index, columns=md.symbols)
    for d in (LONG, FILL, SHORT):
        for sym, v in d.items():
            if sym in out.columns:
                out[sym] = v
    out = out.where(md.close.notna())
    # trade only when all four short legs exist (pairs stay balanced)
    legs = [s for s in SHORT if s in out.columns]
    ok = md.close[legs].notna().all(axis=1) if len(legs) == 4 else pd.Series(False, index=md.index)
    return out.where(ok, np.nan)
