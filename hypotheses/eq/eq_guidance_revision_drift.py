r"""Management guidance revision drift (E8 with the guidance text; Kasznik & Lev 1995, Rogers & Stocken 2005,
"post-management-forecast drift"). On the reaction day of an earnings release (8-K 2.02) whose press release RAISES
the company's own outlook (EPS + revenue direction `md.guidance("dir")` = +1) mark +1; LOWERS or WITHDRAWS it
(`dir` = -1) mark -1. Expect the stock to beat (lag) the equal-weighted universe over the next 21 trading days,
entered at the close of t+1.

Who pays: holders and sell-side analysts who anchor on the headline quarter (EPS vs consensus) and revise their own
forecasts toward the new outlook over weeks; the price follows their revisions. Guidance is in the body of the
release, not the headline, and the first-day move is driven by the headline number (the 2026-12-18 run found the
reaction-day price beats the filed EPS surprise, consistent with guidance being priced, but only partly on day 1).

Pre-registered before any look at guidance returns (run eq-20261219-130108). Thresholds come from the label itself
(direction only, no magnitude cut). NOT explored at registration: only 107 releases had been read by the LLM in the
research view (32 with a direction). Explore once the view holds >= 500 releases with dir != 0 (power: 21-d excess
noise ~8 % per name, a 1 % drift needs ~250 independent events for t 2; overlap and the short side's survivorship
roughly double that). Survivorship: lowered-guidance shorts in today's 250 survivors are biased against us (they
recovered); the long side is the cleaner test and the per-side lines must be read.
"""
import numpy as np
import pandas as pd

NAME = "eq_guidance_revision_drift"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "holders and sell-side analysts who anchor on the headline quarter and revise their forecasts toward management's new outlook over the following weeks",
    "why_they_lose": "limited attention and anchoring: guidance sits in the body of the release, the day-1 move prices the headline EPS, and analyst revisions (and the flows that follow them) arrive with a lag",
    "why_not_arbitraged": "per-name idiosyncratic risk over 21 days (~8 %) is large relative to a ~1 % drift; quants without parsed guidance text cannot condition on it; large caps reduce but do not remove it",
    "cost_budget_bps": "one round trip ~30 bps per event (+ borrow ~6 bps over 21 days on shorts); drift must exceed ~40 bps",
    "kill_rule": "stop if the 21-day follow return net of costs is <= 0 over 12 months of paper / live events, or if the LLM labels change model / prompt hash without a re-check",
}


def events(md) -> pd.DataFrame:
    d = md.guidance("dir")                       # reaction day of the release, NaN elsewhere / unread
    e = md.earnings() > 0
    out = pd.DataFrame(0.0, index=d.index, columns=d.columns)
    out[e & (d > 0)] = 1.0
    out[e & (d < 0)] = -1.0
    return out
