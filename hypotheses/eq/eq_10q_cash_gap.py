r"""Cash-flow surprise at the 10-Q: the quarter's operating cash flow tells a different story from its earnings.

Earnings press releases (8-K 2.02) lead with EPS; many omit the full cash-flow statement, which arrives with the 10-Q /
10-K a median 2 days later (25 % >= 9 days, see wiki/methods/equity_research.md). Sloan (1996) / accruals: investors
fixate on reported earnings and underweight the cash component. Event = the first close at which the quarter's
operating cash flow (`ocf_q`) appears (the 10-Q / 10-K filing, within 30 trading days of the release). Gap = (yoy change
of quarterly OCF - yoy change of quarterly net income) / total assets.
  +1: gap >= +1 % of assets and OCF up yoy (cash improved more than earnings showed: under-appreciated quality)
  -1: gap <= -1 % of assets and net income up yoy (an earnings gain not backed by cash: accrual-driven beat)
Expect +1 to beat and -1 to lag the equal-weighted universe over the next month (follow, 21 d).
Thresholds fixed from the mechanism before exploring (1 % of assets per quarter is a large accrual change for a large
cap). The level accruals book (eq_accruals_ls) explored +34.9 bps / 21 d, t 2.34 but failed its confirmation (net
+65.9 bps, t 0.82): this file tests the same fixation at the moment the cash figure becomes public, not the level.
Survivorship: today's 250 names are mostly profitable growers; accrual-heavy growers that later failed are missing,
which works AGAINST the short side.
"""
import numpy as np
import pandas as pd

NAME = "eq_10q_cash_gap"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors and quant screens that anchor on the headline EPS of the release and do not re-read the "
                    "cash-flow statement filed days later with the 10-Q",
    "why_they_lose": "accrual-driven earnings gains reverse in later quarters (Sloan 1996); cash-backed improvements "
                     "persist, so prices set on EPS alone drift toward the cash figure as later quarters arrive",
    "why_not_arbitraged": "the cash statement comes days after the attention peak; 21 days of idiosyncratic risk per "
                          "event; in large caps the effect is small, so costs decide; shorts need borrow",
    "cost_budget_bps": "one round trip ~28-30 bps per event over 21 days, plus ~13 bps borrow on the short side",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    ocf_q = md.fund("ocf_q")
    ocf_y = md.fund("ocf_q_yoy")
    ni_y = md.fund("net_income_q_yoy")
    assets = md.fund("assets")
    new = ocf_q.notna() & ocf_q.shift(1).notna() & (ocf_q != ocf_q.shift(1))
    near = md.days_since_earnings() <= 30
    gap = (ocf_y - ni_y) / assets.where(assets > 0)
    trig = new & near & gap.notna()
    out = pd.DataFrame(0.0, index=ocf_q.index, columns=ocf_q.columns)
    out[trig & (gap >= 0.01) & (ocf_y > 0)] = 1.0
    out[trig & (gap <= -0.01) & (ni_y > 0)] = -1.0
    return out
