r"""Dividend-month premium (E5, Hartzmark & Solomon 2013): stocks earn abnormal returns in the weeks they are
predicted to go ex-dividend, because dividend-seeking investors (income funds, retail who treat dividends as free
money) buy ahead of the ex-date while sellers are scarce. The ex-date is predicted from last year's: an adjustment
factor jump (close / raw close changes, a dividend-sized step) 247-251 trading days ago and none in the last 40 days.
Long at the close of t+1, 5 days, relative to the universe. Splits (large steps) are excluded.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_dividend_month_premium"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'income investors and dividend-capture traders who buy ahead of the ex-date regardless of price',
    "why_they_lose": 'they treat the dividend as income separate from price (free-dividend fallacy); their predictable demand raises the price before the ex-date',
    "why_not_arbitraged": 'the per-event premium is small and costs one round trip; dividend dates must be predicted; capacity is limited',
    "cost_budget_bps": 'one round trip ~30 bps per event over 5 days, long only',
    "kill_rule": 'stop if 12 months of paper events have net 5-day excess return <= 0',
}


def events(md) -> pd.DataFrame:
    f = np.log(md.close / md.raw_close)
    step = f.diff().abs()
    div = (step > 2e-4) & (step < 0.10)                     # dividend-sized adjustment step on the ex-date
    past = div.astype(float).shift(247).rolling(5, min_periods=1).max()
    recent = div.astype(float).rolling(40, min_periods=1).max()
    return ((past > 0) & (recent == 0)).astype(float)
