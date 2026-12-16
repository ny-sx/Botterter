r"""Earnings event-risk premium (E9; Savor & Wilson 2016, Frazzini & Lamont 2007): stocks earn a premium in the weeks
around scheduled earnings releases as compensation for the jump risk of the release. The premium should scale with
the size of that jump risk relative to the stock's normal volatility (holders who cannot diversify the event demand
more; vol sellers / market makers hedging short event straddles). Event: the release predicted from the stock's own
schedule (the same fiscal quarter's gap a year earlier) is 7 trading days ahead, and the mean |earnings-day return
minus SPY| over its last 4 releases is >= 3x its 63-day daily volatility (measured before each release). Long 21 days
(spanning the release). Using the ratio, not the raw jump size, keeps high-volatility names (a survivorship
tailwind in today's list) from driving the result.
"""
import numpy as np
import pandas as pd

NAME = "eq_event_risk_premium"
KIND = "event"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
LEAD = 7
RATIO = 3.0
MECHANISM = {
    "counterparty": "holders who sell or hedge ahead of a risky release (concentrated, risk-averse, mandate "
                    "limits) and option market makers hedging short event volatility",
    "why_they_lose": "they pay a premium to shed event risk that is predictable by date and size",
    "why_not_arbitraged": "bearing jump risk is costly for anyone with risk limits; the premium is a risk premium "
                          "that persists by design",
    "cost_budget_bps": "one round trip ~28 bps per event over 21 days",
    "kill_rule": "21 d net < 0 over 24 months of events, or confirm fails",
}


def events(md):
    e = md.earnings()
    r = md.returns()
    ex = r.sub(r["US.SPY"], axis=0)
    vol = r.rolling(63, min_periods=40).std().shift(1)
    jump = (ex.abs() / vol)
    out = pd.DataFrame(0.0, index=e.index, columns=e.columns)
    n = len(e)
    for c in e.columns:
        k = np.flatnonzero(e[c].to_numpy() > 0)
        if len(k) < 6:
            continue
        jc = jump[c].to_numpy()
        col = np.zeros(n)
        for j in range(4, len(k)):
            gap = k[j - 3] - k[j - 4]
            if not 40 <= gap <= 90:
                continue
            t = k[j] + gap - LEAD
            nxt = k[j + 1] if j + 1 < len(k) else n
            if not (k[j] < t < n and t < nxt):
                continue
            jr = jc[k[j - 3:j + 1]]
            if np.isfinite(jr).sum() >= 3 and np.nanmean(jr) >= RATIO:
                col[t] = 1.0
        out[c] = col
    return out
