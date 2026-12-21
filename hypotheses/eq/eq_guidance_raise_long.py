r"""Raised-guidance drift, long side only (the clean half of `eq_guidance_revision_drift`). On the reaction day of an
earnings release (8-K 2.02) whose press release RAISES the outlook (`md.guidance("dir")` = +1: EPS + revenue
direction) mark +1; nothing else. Expect the stock to beat the equal-weighted universe over 21 trading days from the
close of t+1.

Why a separate file: `eq_guidance_revision_drift` (registered eq-20261219-130108) said in its docstring that the
lowered / withdrawn shorts are biased against us in today's 250 survivors and that "the long side is the cleaner test
and the per-side lines must be read". The screen prints only the combined +1 / -1 book, so this file reads the long
half. Written in run eq-20261221-010107 AFTER the combined explore (follow @21d gross +22.0, net -12.5, t -0.20,
525 positions); thresholds are unchanged (direction only), nothing tuned. Survivorship works FOR this long side
(raisers that later collapsed may have left the most-traded list), so a positive explore must be read with that bias.
Not gate-direct (config/moomoo.yaml names only the two original guidance files): a pass would need --confirm (e >= 20)
on the newest year, which holds roughly 150 raises.
"""
import numpy as np
import pandas as pd

NAME = "eq_guidance_raise_long"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "holders and sell-side analysts who anchor on the headline quarter and raise their own forecasts toward management's higher outlook only over the following weeks",
    "why_they_lose": "limited attention and anchoring: the outlook sits in the body of the release; analyst upgrades and the flows that follow them arrive with a lag",
    "why_not_arbitraged": "21-day idiosyncratic risk (~8 %) is large relative to a ~1 % drift; parsing guidance text is not in standard quant feeds",
    "cost_budget_bps": "one round trip ~30 bps per event, long only (no borrow); drift must exceed ~35 bps",
    "kill_rule": "stop if the 21-day net return per event is <= 0 over 12 months of paper / live events, or if the LLM labels change model / prompt hash without a re-check",
}


def events(md) -> pd.DataFrame:
    d = md.guidance("dir")                       # reaction day of the release, NaN elsewhere / unread
    e = md.earnings() > 0
    out = pd.DataFrame(0.0, index=d.index, columns=d.columns)
    out[e & (d > 0)] = 1.0
    return out
