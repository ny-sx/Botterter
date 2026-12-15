r"""<One paragraph: what event you detect, which way the stock should move afterwards relative to other stocks, and
WHO IS ON THE OTHER SIDE (a forced, constrained or one-off flow you can date).>

Equity event hypothesis (moomoo domain, KIND = "event"). events(md) marks +1 (expect the stock to beat the
equal-weighted universe) or -1 (expect it to lag) at the close of day t. Each event is measured from the close of
t+1 to the close of t+1+h as the stock's return minus the universe's; follow trades the sign, fade the opposite.
Costs: round trip (2 x commission 0.132% + spread tier) plus borrow when the traded side is short. A symbol's next
event counts only after the previous one's horizon ended. Batches = blocks of h decision days.
Shorts cannot be traded today (allow_short false): a -1 event in "follow" is tradable only via an inverse view
(e.g. fade a +1 instead), so prefer hypotheses whose tradable side is long.

Copy to hypotheses/eq/<name>.py (NAME = file name), then:
  .venv\Scripts\botterter.exe eq screen hypotheses/eq/<name>.py            explore (repeatable, logged)
  .venv\Scripts\botterter.exe eq screen hypotheses/eq/<name>.py --confirm  ONCE per file version, newest year
"""
import numpy as np
import pandas as pd

NAME = "_template_event"
KIND = "event"
HORIZONS = [1, 5, 21]
CONFIRM = None              # REQUIRED before the first explore: e.g. {"horizon_days": 5, "side": "fade"}
MECHANISM = {
    "counterparty": "<who is on the other side>",
    "why_they_lose": "<the constraint, mistake or forced flow that makes them pay>",
    "why_not_arbitraged": "<friction, capital, capacity, risk or attention that keeps it alive>",
    "cost_budget_bps": "<round trip ~30 bps for liquid names, plus borrow if short>",
    "kill_rule": "<when you would stop trading it>",
}


def events(md) -> pd.DataFrame:
    """md: EqMarketData (see hypotheses/eq/_template_cross.py). Return days x symbols of +1 / -1 / 0, using rows <= t
    only for row t."""
    r = md.returns()
    z = r / r.rolling(60, min_periods=20).std().shift(1)
    return (z < -4).astype(float)                       # example only: a >4-sigma one-day drop, expect a rebound
