r"""Earnings-announcement return persistence (Chang, Hartzmark, Solomon & Soltes 2017 "Being surprised by the
unsurprising"; Aboody, Lehavy & Trueman 2010): firms whose past announcements were reliably good news (management
guides low and beats) keep earning abnormal returns around their next scheduled release, and habitual
disappointers keep lagging; investors do not extrapolate the firm's own announcement history. The next release is
predicted from last year's: a reaction day exactly 246 trading days ago and none in the last 40 days (the release is
~5 days ahead; the actual future date is never read). History = the mean excess return (vs SPY) of the stock's last
4 earnings reaction days known at t (no fewer than 3). +1 if it is >= +1 %, -1 if <= -1 %. Follow from the close of
t+1 for 5 days (spanning the predicted release), relative to the universe.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

from botterter.equity import features as F

NAME = "eq_habitual_beater_premium"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'investors and option sellers who price each release as a fresh coin flip around consensus, ignoring the firm\'s own habit of beating / missing',
    "why_they_lose": 'guidance management makes beats predictable per firm; the market under-weights this seasonal, firm-specific pattern',
    "why_not_arbitraged": 'event risk over the release, small per-event edge, needs a release calendar; consensus-based quants trade surprises not habits',
    "cost_budget_bps": 'one round trip ~28-30 bps per event over 5 days (+ ~2 bps borrow on shorts)',
    "kill_rule": 'stop if 12 months of paper events have net 5-day excess return <= 0',
}


def events(md) -> pd.DataFrame:
    r = md.returns()
    spy = r["US.SPY"]
    e = md.earnings().reindex(index=r.index, columns=r.columns).fillna(0.0)
    react = r.sub(spy, axis=0).where(e > 0)
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    for c in r.columns:
        if c in F.ETFS:
            continue
        v = react[c].dropna()
        if len(v) < 3:
            continue
        m = v.rolling(4, min_periods=3).mean()                   # known at each reaction day's close
        hist = m.reindex(r.index).ffill()
        out[c] = np.where(hist >= 0.01, 1.0, np.where(hist <= -0.01, -1.0, 0.0))
    pred = (e.shift(246) > 0) & (e.rolling(40, min_periods=1).max() == 0)
    return out.where(pred, 0.0)
