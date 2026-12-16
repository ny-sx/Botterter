r"""Non-earnings news with volume: a day whose abnormal return (vs SPY) exceeds 3 sigma of its own 60-day history on
dollar volume >= 3x its 20-day median, and that is NOT an earnings reaction day (no release within +-1 day), is
followed for 21 days (E6, Chan 2003: news-driven moves drift, no-news moves reverse). Counterparty: investors slow to
process non-scheduled news (guidance, M&A, regulatory, product), who anchor on the old price.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_news_volume_drift"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": 'investors who react slowly to unscheduled firm news (limited attention, anchoring on the pre-news price)',
    "why_they_lose": 'unscheduled news is harder to process than scheduled earnings; the price completes its move over weeks',
    "why_not_arbitraged": 'each event is idiosyncratic and noisy; the strategy needs many events; large-cap news is well covered so the drift may be small',
    "cost_budget_bps": 'one round trip ~30 bps per event over 21 days + borrow on shorts ~6 bps',
    "kill_rule": 'stop if 12 months of paper events have net 21-day follow return <= 0',
}


def events(md) -> pd.DataFrame:
    r = md.returns()
    ab = r.sub(r["US.SPY"], axis=0)
    z = ab / ab.rolling(60, min_periods=30).std().shift(1)
    dvr = md.dollar_volume / md.dollar_volume.rolling(20, min_periods=10).median().shift(1)
    e = md.earnings().fillna(0)
    near = (e + e.shift(1).fillna(0) + e.shift(-0).fillna(0)) > 0       # reaction day or the day after
    near = near | (md.days_since_earnings() <= 1)
    ok = (dvr >= 3) & ~near
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    out[ok & (z > 3)] = 1.0
    out[ok & (z < -3)] = -1.0
    return out
