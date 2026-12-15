r"""<One paragraph: what event you detect, which way the stock should move afterwards relative to other stocks, and
WHO IS ON THE OTHER SIDE (a forced, constrained or one-off flow you can date).>

Equity event hypothesis (moomoo domain, KIND = "event"). events(md) marks +1 (expect the stock to beat the
equal-weighted universe) or -1 (expect it to lag) at the close of day t. Each event is measured from the close of
t+1 to the close of t+1+h as the stock's return minus the universe's; follow trades the sign, fade the opposite.
Costs: round trip (2 x commission 0.132% + spread tier) plus borrow when the traded side is short. A symbol's next
event counts only after the previous one's horizon ended. Batches = blocks of h decision days.
Shorts are tradable (allow_short true since 2026-12-15) and pay borrow; keep short legs on liquid names.

Copy to hypotheses/eq/<name>.py (NAME = file name), then:
  .venv\Scripts\botterter.exe eq screen hypotheses/eq/<name>.py            explore (repeatable, logged)
  .venv\Scripts\botterter.exe eq screen hypotheses/eq/<name>.py --confirm  ONCE per file version, newest year
"""
import numpy as np
import pandas as pd

NAME = "_template_event"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"         # when it trades after the close of t: close (t+1 close) | post (19-20 h ET of t) |
                            # pre (08-09 h ET of t+1) | open (t+1 open); entry and exit at that point.
                            # post / pre / open may use md.pending_earnings(); pre / post: data since ~2019
EXIT = None                 # session holding: exit at the next EXIT point after entry (close + "open" = overnight
                            # only, open + "close" = intraday only); needs HORIZONS = [1]. None = hold h days.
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
