r"""Ex-dividend unwind (E5): after the ex-date, dividend-capture and income buyers who bought for the record date no
longer need the stock; their selling and the absence of income demand make the stock lag the universe over the next
week (Hartzmark & Solomon 2013 find the dividend-month premium reverses after the month). Event: the ex-date row of a
regular quarterly payer (>= 3 ex-dates in 260 days, dividend yield of the event >= 0.3 %), known at the close of the
ex-date from md.dividends(); short (-1) from the close of t+1, 5 days, relative to the universe. Returns are total
returns, so the ex-date drop itself is not counted.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_exdiv_unwind_short"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'dividend-capture traders and income buyers unwinding after the record date',
    "why_they_lose": 'their holding period is fixed by the dividend calendar, not by price: they sell into a market without the income bid',
    "why_not_arbitraged": 'small per-event effect, needs shorting liquid payers, borrow cost; capture flows are diffuse',
    "cost_budget_bps": 'one round trip ~28-30 bps + ~2 bps borrow per 5-day short',
    "kill_rule": 'stop if 12 months of paper events have net 5-day excess return <= 0',
}


def events(md) -> pd.DataFrame:
    d = md.dividends().fillna(0.0)
    ex = (d > 0).astype(float)
    regular = ex.rolling(260, min_periods=200).sum() >= 3
    yld = d / md.raw_close.shift(1)
    return -(((d > 0) & regular & (yld >= 0.003)).astype(float))
