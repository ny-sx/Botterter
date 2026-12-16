r"""Dividend change drift (Michaely, Thaler & Womack 1995; Benartzi et al.): a regular payer whose dividend steps up
(>= +5 % after two equal payments) beats the universe over the next month, one that cuts (<= -10 %) lags. The
declaration date is not in the data, so the event is the EX-DATE of the changed dividend (always after the
declaration: the change is public, we trade the drift after it, never before). Managers raise dividends only when
they expect lasting cash flow (a costly signal) and investors underweight the signal; dividend-mandate funds must
sell after a cut (forced flow over weeks).
"""
import numpy as np
import pandas as pd

NAME = "eq_dividend_change_drift"
KIND = "event"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who underreact to the dividend-change signal; income / dividend-mandate funds that "
                    "must sell after a cut",
    "why_they_lose": "the raise is a costly signal of persistent cash flow that is priced slowly; mandate selling "
                     "after a cut is price-insensitive",
    "why_not_arbitraged": "small, slow drift on a few events per stock per year; attention goes to earnings",
    "cost_budget_bps": "one round trip ~29 bps per event (plus borrow on cuts) over 21 days",
    "kill_rule": "21 d net < 0 over 24 months of events on paper, or confirm fails",
}


def events(md):
    d = md.dividends()
    out = pd.DataFrame(0.0, index=d.index, columns=d.columns)
    for c in d.columns:
        s = d[c].dropna()
        s = s[s > 0]
        if len(s) < 3:
            continue
        p1, p2 = s.shift(1), s.shift(2)
        stable = (p1 / p2 - 1).abs() <= 0.02
        rr = s / p1
        up = stable & (rr >= 1.05) & (rr <= 1.6)
        cut = stable & (rr <= 0.9)
        v = pd.Series(0.0, index=s.index)
        v[up] = 1.0
        v[cut] = -1.0
        out.loc[v.index, c] = v.to_numpy()
    return out
