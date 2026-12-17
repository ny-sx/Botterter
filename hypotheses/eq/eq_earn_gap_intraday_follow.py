r"""Intraday follow-through after an after-hours earnings move (E12, intraday only). When a release is accepted after
the close of t (md.pending_earnings() at EXECUTION "open") and the last after-hours trade of t is more than 4 % away
from the close of t, buy (sell) at the open of t+1 in the direction of that move and close at the close of t+1
(EXIT "close": the position is held only in the regular session). Measured relative to the universe's open-to-close.

Mechanism: institutions cannot trade size in the thin after-hours book; they rebalance after an earnings surprise in
the regular session and spread the order over the day (VWAP / participation algorithms), so the opening print, set by
the overnight and pre-market crowd and the opening auction, leaves part of the institutional repricing to the session.
Earlier: eq_ah_earnings_fade_intraday (pre-market -> close fade) lost every year (t -3.24), i.e. the move continued;
eq_ah_earnings_follow (pre -> 5 d) was flat. This file isolates the regular session with cheaper open fills (spread
x2 instead of x4). Threshold 4 % is the one of the earlier E12 files.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_earn_gap_intraday_follow"
KIND = "event"
HORIZONS = [1]
EXECUTION = "open"
EXIT = "close"
CONFIRM = {"horizon_days": 1, "side": "follow"}
MECHANISM = {
    "counterparty": "the opening price-setters (overnight / pre-market traders and the opening auction) who price the "
                    "release before institutional order flow arrives",
    "why_they_lose": "institutional rebalancing after an earnings surprise is executed through the regular session, "
                     "pushing the price further in the direction of the news after the open",
    "why_not_arbitraged": "one-day event risk on a stock that just gapped; intraday continuation is a crowded but "
                          "capacity-limited trade; shorts need a locate the same morning",
    "cost_budget_bps": "open round trip ~ 2 x 13.2 bps commission + 2x spread ~ 30-35 bps; needs > 40 bps gross per "
                       "event",
    "kill_rule": "stop if 6 months of paper events have net open-to-close excess return <= 0",
}


def events(md) -> pd.DataFrame:
    pend = md.pending_earnings() > 0
    post = md.day_prices("post")                       # last after-hours trade of day t (known before 06:30 t+1)
    post = post.where(post > 0)                         # zero-price ext bars exist (research_log 2026-12-16)
    mv = post / md.close - 1
    out = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
    out[pend & (mv > 0.04)] = 1.0
    out[pend & (mv < -0.04)] = -1.0
    return out
