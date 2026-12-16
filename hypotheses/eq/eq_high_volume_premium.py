r"""High-volume return premium (Gervais, Kaniel & Mingelgrin 2001): a stock with an extreme dollar-volume shock
(>= 2.5x its 50-day median) on an unremarkable price day (|abnormal return| < 1 sigma) and no earnings within 3 days
gains visibility; new investors who now notice it buy over the next weeks while short-sale constraints keep
pessimists out. Long at the close of t+1, 21 days, relative to the universe.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_high_volume_premium"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": 'investors who were not watching the stock and buy after the volume spike puts it on screens (attention-driven buyers)',
    "why_they_lose": 'visibility raises demand for the stock; with costly shorting, prices rise above what the unchanged fundamentals justify',
    "why_not_arbitraged": 'a slow, small premium per event; in large caps visibility is already high, so the effect may be weak',
    "cost_budget_bps": 'one round trip ~30 bps per event over 21 days, long only',
    "kill_rule": 'stop if 12 months of paper events have net 21-day excess return <= 0',
}


def events(md) -> pd.DataFrame:
    r = md.returns()
    ab = r.sub(r["US.SPY"], axis=0)
    z = ab / ab.rolling(60, min_periods=30).std().shift(1)
    dvr = md.dollar_volume / md.dollar_volume.rolling(50, min_periods=25).median().shift(1)
    d = md.days_since_earnings()
    ok = (dvr >= 2.5) & (z.abs() < 1) & ((d > 3) | d.isna())
    return ok.astype(float)
