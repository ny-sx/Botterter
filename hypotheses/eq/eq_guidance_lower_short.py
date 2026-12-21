r"""Lowered / withdrawn guidance drift, short side only (the other half of `eq_guidance_revision_drift`). On the
reaction day of an earnings release (8-K 2.02) whose press release LOWERS or WITHDRAWS the outlook
(`md.guidance("dir")` = -1: EPS + revenue direction) mark -1; nothing else. Expect the stock to lag the
equal-weighted universe over 21 trading days from the close of t+1 (follow = short it).

POST HOC, disclosed: written in run eq-20261221-010107 after reading (1) the combined pre-registered file
`eq_guidance_revision_drift` (follow @21d gross +22.0, net -12.5, t -0.20, 525 positions) and (2) its long half
`eq_guidance_raise_long` (follow @21d gross -56.4, 409 positions). By subtraction the lowered half carried a large
positive follow gross. The rule (direction only, no threshold, 21 d, close) is exactly the pre-registered one of
the combined file restricted to its -1 events; nothing else was chosen after looking. Because it was found by
decomposition, only the newest year (--confirm, e >= 20) or the gate can count as evidence.
Survivorship: today's 250 most traded names exclude firms that collapsed after a guidance cut, so the explore
UNDER-states this short side; borrow 1.5 %/yr (more for hard-to-borrow names) is charged. Event count: 145 lowered
releases in the research view (backfill still running), ~25 % of directional releases.
"""
import numpy as np
import pandas as pd

NAME = "eq_guidance_lower_short"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "holders who anchor on the headline quarter and on their own earlier forecasts, and sell-side analysts who cut estimates toward management's lower outlook only over the following weeks; long-only funds that exit after the next estimate cuts or the quarter end",
    "why_they_lose": "limited attention and anchoring plus conservatism: bad news in the body of the release (a lower or withdrawn outlook) is absorbed slowly (Kasznik & Lev 1995: the drift after bad-news forecasts is stronger than after good news; Hong, Lim & Stein 2000: bad news travels slowly)",
    "why_not_arbitraged": "short-sale costs and recall risk, 21-day idiosyncratic risk (~8 %), and the few events per quarter in large caps; parsing guidance text is not in standard quant feeds",
    "cost_budget_bps": "one round trip ~30 bps per event + borrow ~6 bps over 21 days (more if hard to borrow); drift must exceed ~40 bps",
    "kill_rule": "stop if the 21-day net return per event is <= 0 over 12 months of paper / live events, if borrow on the names exceeds 5 %/yr, or if the LLM labels change model / prompt hash without a re-check",
}


def events(md) -> pd.DataFrame:
    d = md.guidance("dir")                       # reaction day of the release, NaN elsewhere / unread
    e = md.earnings() > 0
    out = pd.DataFrame(0.0, index=d.index, columns=d.columns)
    out[e & (d < 0)] = -1.0
    return out
