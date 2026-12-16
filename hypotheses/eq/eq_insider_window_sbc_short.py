r"""Insider / employee selling window: company insiders and employees holding vested stock compensation may sell only
in the open trading window that starts a day or two after the earnings release; firms that pay heavily in stock
(shares outstanding up >= 2 % in a year, the stock-compensation and issuance footprint) see that supply arrive
right after each release. Event: the day after an earnings reaction day (days_since_earnings == 1) for such a stock:
-1, short from the close of t+1 for 5 days, relative to the universe. Survivorship note: issuers beat payers in the
2026-12-16 screens, which works against the short side.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_insider_window_sbc_short"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'buyers absorbing the insider / employee sales (10b5-1 plans, RSU sell-to-cover, diversification) concentrated in the open window',
    "why_they_lose": 'the supply is calendar-driven and price-insensitive; it is known to arrive after each release',
    "why_not_arbitraged": 'shorting growth names after earnings carries momentum / drift risk; the effect is small per event',
    "cost_budget_bps": 'one round trip ~28 bps + ~2 bps borrow per 5-day short',
    "kill_rule": 'stop if 12 months of paper events have net 5-day excess return <= 0',
}


def events(md) -> pd.DataFrame:
    sc = md.fund("shares") / md.fund("shares_prev") - 1
    dse = md.days_since_earnings()
    ev = -(((dse == 1) & (sc >= 0.02)).astype(float))
    ev.loc[:, [c for c in ev.columns if c in F.ETFS]] = 0.0
    return ev
