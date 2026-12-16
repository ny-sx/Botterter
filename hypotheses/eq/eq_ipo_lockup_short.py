r"""IPO lock-up expiry (Field & Hanka 2001; Ofek & Richardson 2000): insiders and pre-IPO investors may sell once the
standard 180-calendar-day lock-up ends; the date is known from the IPO date, yet prices fall around it (abnormal
-1 to -3 %) because the market under-estimates the supply and venture funds distribute. Event: a stock whose first
daily bar is after 2015-03-31 (an IPO / direct listing / SPAC listing inside the data) on the trading day ~172
calendar days after its first bar (5-6 trading days before day 180): -1, short from the close of t+1 for 5 days,
relative to the universe. Survivorship note: IPOs that are among today's most traded names are the successful ones,
which works against the short side: the screen is conservative. Few events (~5 a year): low power.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_ipo_lockup_short"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'buyers who absorb the insider / VC supply released at the lock-up expiry',
    "why_they_lose": 'they under-estimate the size of the supply overhang; VC distributions and insider sales are price-insensitive',
    "why_not_arbitraged": 'shorting fresh IPOs is expensive / hard to borrow; few events; event risk',
    "cost_budget_bps": 'one round trip ~30 bps + borrow (assume several % per year for fresh IPOs: ~5-10 bps for 5 days)',
    "kill_rule": 'stop if 20 paper events have net 5-day excess return <= 0',
}


def events(md) -> pd.DataFrame:
    c = md.close
    out = pd.DataFrame(0.0, index=c.index, columns=c.columns)
    cut = pd.Timestamp("2015-03-31", tz=c.index.tz)
    for s in c.columns:
        if s in F.ETFS:
            continue
        first = c[s].first_valid_index()
        if first is None or first <= cut:
            continue
        target = first + pd.Timedelta(days=172)
        pos = c.index.searchsorted(target)
        if pos < len(c.index):
            out.iloc[pos, out.columns.get_loc(s)] = -1.0
    return out
