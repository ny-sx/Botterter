r"""Revenue-confirmed earnings surprise, traded when the 10-Q / 10-K makes it public (Jegadeesh-Livnat 2006).

Event: the first close at which a stock's quarterly EPS surprise (`eps_diluted_sue`, seasonal random walk) changes
value, i.e. the new quarter's statements were filed, within 30 trading days of an earnings reaction day. +1 when
EPS SUE >= +1 AND revenue SUE >= +1 (both surprises agree upward), -1 when both <= -1. Follow 21 days vs the
equal-weighted universe.

New angle vs eq_sue_recent_ls (dropped 2026-12-16): that file ranked SUE on days 1-10 after the reaction day, but
the SUE fields come from the 10-Q XBRL, which in this data follows the 8-K release by a median 2 days and by
>= 9 days in a quarter of cases; on many of its days SUE was still the previous quarter's. Here the event is the
filing itself, and only surprises confirmed by revenue (harder to manage than EPS) count.

Who pays: investors who anchor on the headline EPS reaction and ignore the revenue line; revenue-confirmed surprises
are more persistent (sales growth persists, cost cuts do not), so the price keeps adjusting as the next quarter's
expectations are revised. Survivorship: the long side (persistent growers) has the survivor tailwind; the
universe-relative measure removes the average drift but not the selection of growers that kept growing.
"""
import numpy as np
import pandas as pd

NAME = "eq_10q_surprise_agree_drift"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "investors who anchor on headline EPS and the reaction-day move and underweight the revenue line "
                    "published with the full statements",
    "why_they_lose": "revenue-backed surprises persist into the next quarters; the price drifts as expectations are "
                     "revised, while EPS-only surprises (cost cuts, one-offs) do not",
    "why_not_arbitraged": "21 days of idiosyncratic risk per event, few analysts read the 10-Q line by line for every "
                          "name, shorts need borrow; in large caps the drift is small, so costs decide",
    "cost_budget_bps": "one round trip ~30 bps per event over 21 days, plus ~13 bps borrow on shorts",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    eps = md.fund("eps_diluted_sue")
    rev = md.fund("revenue_sue")
    new = eps.notna() & eps.shift(1).notna() & (eps != eps.shift(1))
    near = md.days_since_earnings() <= 30
    trig = new & near
    out = pd.DataFrame(0.0, index=eps.index, columns=eps.columns)
    out[trig & (eps >= 1) & (rev >= 1)] = 1.0
    out[trig & (eps <= -1) & (rev <= -1)] = -1.0
    return out
