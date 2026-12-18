r"""Fundamentals vs price disagreement after an earnings release, resolved toward the fundamentals.

Event: the first close at which the new quarter's EPS surprise (`eps_diluted_sue`) is known (the 10-Q / 10-K was
filed; within 30 trading days of an earnings reaction day). Compare it with the stock's cumulative move vs SPY from
the close before the reaction day to now (car). +1 when EPS SUE >= +1.5 but car <= -3 % (good numbers, price fell),
-1 when EPS SUE <= -1.5 but car >= +3 % (bad numbers, price rose). Follow 21 days vs the equal-weighted universe.

Who pays: the reaction-day crowd that traded on something other than the reported numbers (guidance tone, a whisper
number, a positioning unwind). When the statements confirm a surprise the price ignored, investors who read them
(quant screens on SUE, value funds) buy / sell over the following weeks; the screen's earlier SUE file could not see
this because its SUE was often stale (10-Q lag, median 2 days, >= 9 days in a quarter of cases).
Caveat: guidance (not in the data) is the usual reason for a disagreement, and guidance may be the better signal:
then this loses. Survivorship: the long side (beaten-down good reporters) has the survivor tailwind, the short side
(bad reporters that rallied) faces it.
"""
import numpy as np
import pandas as pd

NAME = "eq_10q_surprise_price_disagree"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "reaction-day traders whose move contradicts the reported surprise (positioning, tone), and who "
                    "are corrected as fundamental investors read the filed statements",
    "why_they_lose": "the filed numbers are what later estimates and screens use; a price that moved against them "
                     "drifts back as these investors trade",
    "why_not_arbitraged": "the disagreement usually has a reason (guidance) the data cannot show, so it looks risky; "
                          "21-day event noise; borrow on shorts",
    "cost_budget_bps": "one round trip ~30 bps per event over 21 days, plus ~13 bps borrow on shorts",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    eps = md.fund("eps_diluted_sue")
    new = eps.notna() & eps.shift(1).notna() & (eps != eps.shift(1))
    near = md.days_since_earnings() <= 30
    r = md.returns()
    ab = r.sub(r["US.SPY"], axis=0).fillna(0.0)
    a = ab.cumsum()
    e = md.earnings() > 0
    base = a.shift(1).where(e).ffill()
    car = (a - base).reindex_like(eps)
    trig = new & near
    out = pd.DataFrame(0.0, index=eps.index, columns=eps.columns)
    out[trig & (eps >= 1.5) & (car <= -0.03)] = 1.0
    out[trig & (eps <= -1.5) & (car >= 0.03)] = -1.0
    return out
