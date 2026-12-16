r"""Predicted ex-dividend window premium (E5, Hartzmark & Solomon 2013, redone with the correct ex-date source
md.dividends() after the 2026-12-16 data fix; the earlier files eq_dividend_month_premium / eq_post_exdiv_dump used a
broken adj_factor detector). Regular quarterly payers (>= 3 ex-dates in the last 260 trading days) go ex again about
63 trading days after the last ex-date. On the day the last ex-date is exactly 58 trading days old (none since), the
next ex-date is predicted ~5 days ahead: long at the close of t+1 for 5 days, through the predicted ex-date, relative
to the equal-weighted universe. Returns are total returns (the ex-date drop is added back), so the dividend itself is
not counted as alpha. Only the predicted date is used (the declaration date is not in the data and the actual next
ex-date is never read). Who pays: income buyers who want to own the stock on the record date.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_div_quarter_premium"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'income investors, dividend funds and capture traders who buy ahead of the ex-date regardless of price',
    "why_they_lose": 'they treat dividends as income separate from price (free-dividend fallacy); their predictable, price-insensitive demand lifts the price before the ex-date',
    "why_not_arbitraged": 'small per-event premium, one round trip of cost, the date must be predicted; quarterly dates drift by a few days',
    "cost_budget_bps": 'one round trip ~28-30 bps per event over 5 days, long only',
    "kill_rule": 'stop if 12 months of paper events have net 5-day excess return <= 0',
}


def events(md) -> pd.DataFrame:
    d = md.dividends()
    ex = (d.fillna(0.0) > 0).astype(float)
    n = pd.DataFrame(np.arange(len(ex), dtype=float)[:, None].repeat(ex.shape[1], 1), index=ex.index,
                     columns=ex.columns)
    last = n.where(ex > 0).ffill()
    age = n - last
    regular = ex.rolling(260, min_periods=200).sum() >= 3
    return ((age == 58) & regular).astype(float)
