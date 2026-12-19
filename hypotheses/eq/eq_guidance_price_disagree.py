r"""Guidance vs first-day price disagreement: follow the guidance. On the reaction day of an earnings release whose
press release raises the outlook (`md.guidance("dir")` = +1) while the stock LAGGED SPY that day, mark +1; lowered or
withdrawn outlook (`dir` = -1) while the stock BEAT SPY that day, mark -1. Expect the stock to move toward the
guidance relative to the equal-weighted universe over 21 trading days from the close of t+1.

Who pays: day-1 traders who react to the headline (EPS / revenue vs consensus, which this data does not have) and
sell a stock that missed the quarter but raised the year, or buy one that beat the quarter but cut the year. The
forward-looking part (the outlook) is what analysts revise over the next weeks, so the price drifts toward it.
This is the other half of the 2026-12-18 finding (filed SUE vs price: the price won, gross +73 bps fade, t 0.67):
there the price knew something the statements did not; here the guidance is that something, read directly.

Overlaps `eq_guidance_revision_drift` (a subset of its events): the two are not independent tests; confirm at most
one of them, the one with the stronger pre-registered explore row. Pre-registered before any look at guidance
returns (run eq-20261219-130108); sign-only disagreement (no threshold) so the count stays usable. NOT explored at
registration (107 releases read in the view). Explore once the view holds >= 500 releases with dir != 0 (this file
keeps roughly a third to a half of them).
"""
import numpy as np
import pandas as pd

NAME = "eq_guidance_price_disagree"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "day-1 traders and algorithms that react to the headline quarter vs consensus and trade against a stock whose outlook moved the other way",
    "why_they_lose": "the headline is backward-looking; the outlook change drives the analyst forecast revisions and fund flows of the next weeks, so the day-1 move in the wrong direction is partly reversed",
    "why_not_arbitraged": "the guidance is in free text (not in the headline feeds most systematic traders parse); per-name 21-day risk is large; the events are few per quarter",
    "cost_budget_bps": "one round trip ~30 bps per event (+ borrow ~6 bps over 21 days on shorts); drift must exceed ~40 bps",
    "kill_rule": "stop if the 21-day follow return net of costs is <= 0 over 12 months of paper / live events",
}


def events(md) -> pd.DataFrame:
    r = md.returns()
    ab = r.sub(r["US.SPY"], axis=0)              # reaction-day return vs SPY (known at the close of t)
    d = md.guidance("dir")
    e = md.earnings() > 0
    out = pd.DataFrame(0.0, index=r.index, columns=r.columns)
    out[e & (d > 0) & (ab < 0)] = 1.0
    out[e & (d < 0) & (ab > 0)] = -1.0
    return out
