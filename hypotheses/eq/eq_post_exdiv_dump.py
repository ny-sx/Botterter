r"""Selling after the ex-dividend date (E5): dividend-capture holders who bought for the dividend sell once the stock
goes ex; the ex-date is observed (a dividend-sized adjustment step at the close of t). Short-side reading: the stock
lags the universe over the next 5 days (CONFIRM fade = short... the pre-registered side is follow of a -1 event).
Counterparty for us: the capture sellers who need to exit after the ex-date regardless of price.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_post_exdiv_dump"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'dividend-capture traders and income funds that rotate out right after the ex-date',
    "why_they_lose": 'their exit is calendar-forced and price-insensitive; it depresses the price for a few days after the ex-date',
    "why_not_arbitraged": 'small per-event effect, short side pays borrow; few desks care about single-stock ex-date flows in large caps',
    "cost_budget_bps": 'one round trip ~30 bps + borrow ~1 bps over 5 days',
    "kill_rule": 'stop if 12 months of paper events have net 5-day excess return <= 0',
}


def events(md) -> pd.DataFrame:
    f = np.log(md.close / md.raw_close)
    step = f.diff().abs()
    div = (step > 2e-4) & (step < 0.10)
    return -(div.astype(float))
