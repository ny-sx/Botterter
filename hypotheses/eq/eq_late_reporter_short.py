r"""Late earnings reporters (Johnson & So 2018, "Time will tell"; Bagnoli et al.): firms delay earnings releases when
the news is bad. When a stock passes the date implied by its own same-quarter schedule a year earlier (last
release + the gap that ended at the same fiscal quarter's release last year) by 3 trading days without a release,
short it against the universe for 5 days (the late release usually lands in that window). The date is predicted only
from past release days (md.earnings()), never from the actual future date.
"""
import numpy as np
import pandas as pd

NAME = "eq_late_reporter_short"
KIND = "event"
HORIZONS = [5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 5, "side": "follow"}
LATE_DAYS = 3
MECHANISM = {
    "counterparty": "holders who do not infer bad news from a missing release (silence is not salient)",
    "why_they_lose": "managers delay bad news (more time to manage the message, strategic timing); the release "
                     "that finally comes is worse than average",
    "why_not_arbitraged": "needs a per-firm schedule; few events per year in large caps; shorting before an "
                          "unknown release date carries event risk",
    "cost_budget_bps": "one round trip ~29 bps plus borrow ~0.3 bps over 5 days",
    "kill_rule": "5 d net < 0 over 24 months of events, or confirm fails",
}


def events(md):
    e = md.earnings()
    out = pd.DataFrame(0.0, index=e.index, columns=e.columns)
    n = len(e)
    for c in e.columns:
        k = np.flatnonzero(e[c].to_numpy() > 0)
        if len(k) < 6:
            continue
        col = np.zeros(n)
        for j in range(4, len(k)):
            exp_gap = k[j - 3] - k[j - 4]           # same fiscal quarter's gap a year earlier
            if not 40 <= exp_gap <= 90:
                continue
            t = k[j] + exp_gap + LATE_DAYS
            nxt = k[j + 1] if j + 1 < len(k) else n
            if t < n and t < nxt:
                col[t] = -1.0
        out[c] = col
    return out
