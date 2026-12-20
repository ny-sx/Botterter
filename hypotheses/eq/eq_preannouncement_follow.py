r"""Drift after unscheduled earnings releases (pre-announcements / profit warnings).
Event: an 8-K item 2.02 reaction day that comes 5-40 trading days after the company's previous 2.02 (a regular
quarterly release comes ~63 days apart: a 2.02 this early is a pre-announcement, a warning or an off-cycle update),
for a regular quarterly reporter (3-5 earlier 2.02 reaction days in the previous 252 rows, which drops monthly-sales
reporters), with an abnormal move vs SPY beyond 2 sigma (60-day vol): +1 up, -1 down. Follow 21 days vs the
equal-weighted universe.
Mechanism (Soffer-Thiagarajan-Walther 2000, Kasznik-Lev 1995): firms pre-announce mostly to soften bad news (legal
duty and reputation) and the market underreacts to the voluntary, off-calendar disclosure; the scheduled release a few
weeks later then confirms it. New angle vs every earlier earnings file (scheduled releases only, no drift in large
caps): here the timing itself is the signal and nobody's calendar expected it.
Event count only before writing (2015-2025, research view): 650 unscheduled 2.02 days before the reporter and sigma
filters (~40-70 per year; 2015 higher because the history starts there). Thresholds (5-40 d, 3-5 releases, 2 sigma)
fixed from the mechanism and the earlier files' 2-sigma convention, not from returns.
Survivorship: warnings that ended in a collapse dropped out of today's list, so the down side is biased against.
"""
import numpy as np
import pandas as pd

NAME = "eq_preannouncement_follow"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who anchor on the regular earnings calendar and underreact to an off-cycle release "
                    "(pre-announcement / warning), mostly holders selling or buying late as analysts revise",
    "why_they_lose": "the pre-announcement carries most of the quarter's news; prices adjust over the following weeks "
                     "as estimates are cut / raised and the scheduled release confirms it",
    "why_not_arbitraged": "rare (~50 a year in 250 names), heterogeneous, 21-day event noise, borrow on the short side",
    "cost_budget_bps": "one round trip ~30 bps per event over 21 days, plus ~13 bps borrow on shorts",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    e = (md.earnings() > 0)
    dse = md.days_since_earnings()
    prev = dse.shift(1)
    n_prior = e.astype(float).shift(1).rolling(252, min_periods=200).sum()
    unsched = e & (prev >= 5) & (prev <= 40) & (n_prior >= 3) & (n_prior <= 5)
    r = md.returns()
    ab = r.sub(r["US.SPY"], axis=0)
    z = ab / ab.rolling(60, min_periods=30).std().shift(1)
    trig = unsched.reindex_like(z).fillna(False)
    out = pd.DataFrame(0.0, index=z.index, columns=z.columns)
    out[trig & (z > 2)] = 1.0
    out[trig & (z < -2)] = -1.0
    return out
