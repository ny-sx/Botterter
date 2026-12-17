r"""Earnings-announcement premium concentrated in high-attention names (E9, Frazzini & Lamont 2007 "The earnings
announcement premium and trading volume"): the premium is earned mostly by stocks whose PAST announcements drew
large abnormal trading volume, because the predictable surge of attention-driven buying at the next release pushes
the price up around it.

Event: last year's same-quarter earnings reaction day was exactly 249 trading days ago (the next release is expected
~3 rows after t; release dates repeat each year within a few days), the stock has not reported for 40+ trading days,
and the mean abnormal dollar volume of its last 4 reaction days (reaction-day dollar volume / median of the 20 days
before) is in the top third of all stocks on that day. Long from the close of t+1 for 5 days (covers rows t+2..t+6,
around the predicted release), measured against the equal-weighted universe. The actual future release date is never
used. Earlier E9 files (eq_earnings_announcement_premium, eq_habitual_beater_premium, eq_event_risk_premium) found a
gross ~26-35 bps per 5 days for all names; this file tests the documented concentration in high-volume names, the
only angle that could lift gross above one round trip (~30 bps).

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_announcement_volume_premium"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": "attention-driven (mostly retail) buyers who arrive at the release of stocks that drew heavy "
                    "trading at earlier releases, and holders who demand a premium for the announcement risk",
    "why_they_lose": "net buying pressure concentrates on predictable dates in stocks that grab attention "
                     "(Barber-Odean); liquidity providers sell to them at a premium that is partly anticipated",
    "why_not_arbitraged": "the premium per event (~30-60 bps) is small versus the event's idiosyncratic risk; exploiting "
                          "it needs many events and holding through the release",
    "cost_budget_bps": "one round trip ~30 bps per event over 5 days; long only (no borrow)",
    "kill_rule": "stop if 12 months of paper events have net 5-day excess return <= 0",
}

LAG = 249          # rows since last year's same-quarter reaction day when the event fires


def _last4_mean(ratio: pd.DataFrame) -> pd.DataFrame:
    out = {}
    for c in ratio.columns:
        s = ratio[c].dropna()
        if s.empty:
            out[c] = pd.Series(np.nan, index=ratio.index)
            continue
        m = s.rolling(4, min_periods=3).mean()
        out[c] = m.reindex(ratio.index).ffill()
    return pd.DataFrame(out, index=ratio.index)[ratio.columns]


def events(md) -> pd.DataFrame:
    e = md.earnings().fillna(0)
    dv = md.dollar_volume
    base = dv.rolling(20, min_periods=10).median().shift(1)
    ratio = (dv / base).where(e > 0)                       # abnormal volume on each reaction day (known at its close)
    att = _last4_mean(ratio)
    rank = att.rank(axis=1, pct=True)
    d = md.days_since_earnings()
    ev = (e.shift(LAG) > 0) & (d >= 40) & (rank >= 2.0 / 3.0)
    return ev.astype(float)
