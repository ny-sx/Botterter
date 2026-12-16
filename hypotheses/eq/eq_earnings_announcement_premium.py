r"""Earnings-announcement premium (E9, Frazzini & Lamont 2007, Barber et al. 2013): a stock whose earnings reaction
day fell 247-251 trading days ago (the same week last year: release dates repeat each year) and that has not
reported for 40+ days is expected to report within the next ~1-6 trading days. Go long at the close of t+1 and hold
5 days (through the expected release), relative to the universe. The actual future date is never used.
Counterparty: holders who demand a premium for bearing announcement risk, and retail attention buying around the
release (Barber-Odean: attention-grabbing stocks are net bought).

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_earnings_announcement_premium"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
MECHANISM = {
    "counterparty": 'investors who sell or avoid stocks before scheduled announcements (risk aversion to the event), and the attention-driven buyers who arrive at the release',
    "why_they_lose": 'announcement risk is concentrated and priced: holders demand a premium; attention buying pushes prices up around the predictable date',
    "why_not_arbitraged": "the premium is per event small (~30-60 bps) versus the event's idiosyncratic risk; needs many events and low costs",
    "cost_budget_bps": 'one round trip ~30 bps per event over 5 days; long only (no borrow)',
    "kill_rule": 'stop if 12 months of paper events have net 5-day excess return <= 0',
}


def events(md) -> pd.DataFrame:
    e = md.earnings().fillna(0)
    past = e.shift(247).rolling(5, min_periods=1).max()     # reaction day 247..251 rows ago
    d = md.days_since_earnings()
    ev = (past > 0) & (d >= 40)
    return ev.astype(float)
