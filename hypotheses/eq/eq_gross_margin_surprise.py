r"""Gross-margin surprise at the 10-Q (Abarbanell & Bushee 1997/1998, Lev & Thiagarajan 1993 "fundamental signals").
Event = the first close at which the quarter's gross profit (`gross_profit_q`) appears / changes (the 10-Q / 10-K
filing, within 30 trading days of the earnings release). Gross margin of the quarter vs the same quarter a year ago:
  +1: margin up >= 1.5 percentage points AND quarterly revenue up yoy (pricing power / operating leverage on growth)
  -1: margin down >= 1.5 percentage points (input-cost squeeze or discounting, whatever the revenue did)
Expect +1 to beat and -1 to lag the equal-weighted universe over the next month (follow, 21 d).

Who pays: holders who anchor on the headline EPS vs expectations and underweight the margin line, which predicts the
NEXT quarters' earnings (a gross-margin change is more persistent than one-off items: Abarbanell-Bushee find analysts
under-revise to it). The full income statement arrives with the 10-Q a median 2 days after the release (25 % >= 9 days).
Thresholds fixed from the mechanism before exploring: 1.5 pp yoy is a large move for an established large cap;
revenue growth on the long side separates operating leverage from a shrinking business cutting low-margin lines.
Survivorship: margin-squeezed names that later failed are missing from today's 250, which works AGAINST the short side;
read the per-side lines. Related failures: eq_10q_surprise_agree_drift (EPS + revenue SUE), eq_10q_cash_gap (cash vs
earnings): this file tests a different line of the statement, not a variant of those signals.
"""
import numpy as np
import pandas as pd

NAME = "eq_gross_margin_surprise"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "holders and analysts who anchor on the headline EPS of the release and under-revise to the "
                    "gross-margin change filed with the 10-Q",
    "why_they_lose": "gross-margin changes persist into the next quarters' earnings (pricing power, input costs); "
                     "forecasts and prices catch up over weeks as later data confirm it",
    "why_not_arbitraged": "the margin line is not the headline; 21 days of ~8 % idiosyncratic risk per event; large "
                          "caps shrink the effect, so costs decide; shorts need borrow",
    "cost_budget_bps": "one round trip ~28-30 bps per event over 21 days, plus ~13 bps borrow on the short side",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    gp = md.fund("gross_profit_q")
    gp_y = md.fund("gross_profit_q_yoy")
    rev = md.fund("revenue_q")
    rev_y = md.fund("revenue_q_yoy")
    new = gp.notna() & gp.shift(1).notna() & (gp != gp.shift(1))
    near = md.days_since_earnings() <= 30
    rev_prev = rev - rev_y
    ok = (rev > 0) & (rev_prev > 0)
    m_now = gp / rev.where(ok)
    m_prev = (gp - gp_y) / rev_prev.where(ok)
    dm = m_now - m_prev
    trig = new & near & dm.notna() & (m_now.abs() <= 1.5) & (m_prev.abs() <= 1.5)
    out = pd.DataFrame(0.0, index=gp.index, columns=gp.columns)
    out[trig & (dm >= 0.015) & (rev_y > 0)] = 1.0
    out[trig & (dm <= -0.015)] = -1.0
    return out
