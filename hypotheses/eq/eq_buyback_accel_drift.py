r"""Drift after an acceleration (or cut) of actual share repurchases, dated at the 10-Q / 10-K that reveals it.
Event: the first close at which the latest quarter's buybacks (`buybacks_q`, cash paid for repurchases) change, i.e.
the filing day. Accelerated: quarter >= 2x the mean of the previous three quarters ((TTM - quarter) / 3) and >= 0.5 %
of market cap -> +1. Cut: the previous three quarters averaged >= 0.5 % of market cap per quarter and the new quarter
is <= 25 % of that mean -> -1. Follow 21 days vs the equal-weighted universe.
Mechanism (Ikenberry-Lakonishok-Vermaelen 1995; Peyer-Vermaelen 2009; Ben-Rephael-Oded-Wohl 2014: ACTUAL repurchases,
not announcements, predict returns): management buys more of its own stock when it believes it is cheap, and the
stepped-up program keeps a price-insensitive bid in the market for months under a 10b5-1 plan; a sharp cut reveals
the opposite (cash needed, or management sees no value). Investors read the 10-Q cash-flow statement slowly.
New angle vs eq_net_payout_ls (level of payout yield, reversed by survivorship: growers issue) and
eq_buyback_window_open (level >= 2 % at the blackout end): this is the CHANGE in a firm's own buying, at the date the
public learns it. Thresholds fixed from the mechanism (doubling, 0.5 % of cap per quarter is material), not returns.
Event count only before writing: 4,527 filing days with a buybacks_q update (2015-2025).
Survivorship: cutters that later collapsed are missing, so the cut side is biased against.
"""
import numpy as np
import pandas as pd

NAME = "eq_buyback_accel_drift"
KIND = "event"
HORIZONS = [1, 5, 21]
EXECUTION = "close"
EXIT = None
CONFIRM = {"horizon_days": 21, "side": "follow"}
MECHANISM = {
    "counterparty": "holders selling into the company's own stepped-up bid, and investors who ignore the cash-flow "
                    "statement of the 10-Q (the buyback amount is not in the earnings headline)",
    "why_they_lose": "insiders know more about value; an accelerated buyback both signals undervaluation and adds "
                     "price-insensitive demand for months",
    "why_not_arbitraged": "the information sits in the 10-Q cash-flow statement, not the release; quarterly events "
                          "with 21-day noise; small per-event edge after costs",
    "cost_budget_bps": "one round trip ~30 bps per event over 21 days (plus borrow on the cut side)",
    "kill_rule": "stop if 12 months of paper events have net 21-day excess return <= 0",
}


def events(md) -> pd.DataFrame:
    bq = md.fund("buybacks_q")
    ttm = md.fund("buybacks")
    mcap = md.market_cap()
    upd = bq.notna() & bq.ne(bq.shift(1))
    prior = (ttm - bq) / 3.0
    accel = upd & (bq >= 2.0 * prior) & (bq >= 0.005 * mcap) & (prior >= 0)
    cut = upd & (prior >= 0.005 * mcap) & (bq <= 0.25 * prior)
    out = pd.DataFrame(0.0, index=bq.index, columns=bq.columns)
    out[accel.fillna(False)] = 1.0
    out[cut.fillna(False)] = -1.0
    return out
