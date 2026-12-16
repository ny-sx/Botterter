r"""Pre-market overshoot after an after-hours earnings move, faded intraday (E12). Same event as eq_ah_earnings_follow
(release after the close of t, last after-hours trade > 4 % from the close), but the position is opened against the
move at the pre-market of t+1 (08-09 h ET) and closed at the regular close of t+1 (EXIT = "close"): the thin
extended-hours book overshoots on the headline and the full-information regular session pulls part of it back.
Counterparty: retail and headline algos who trade the first prints with market orders in a thin book.
Pre-registered side is fade; follow in the screen is the continuation reading.

Equity event hypothesis (moomoo domain, KIND = "event").
"""
import numpy as np
import pandas as pd

NAME = "eq_ah_earnings_fade_intraday"
KIND = "event"
HORIZONS = [1]
EXECUTION = "pre"
EXIT = "close"
CONFIRM = {"horizon_days": 1, "side": "fade"}
MECHANISM = {
    "counterparty": "retail and headline-driven algos that hit the thin after-hours / pre-market book right after the release",
    "why_they_lose": "they demand immediacy when liquidity providers have widened; prices overshoot and the regular session (full information, deep book) partly reverts",
    "why_not_arbitraged": "pre-market liquidity is thin and costly (spread x4), shorting pre-market may be refused; capacity is tiny",
    "cost_budget_bps": "pre entry + close exit: 2 x 13.2 bps commission + spread (pre x4) ~ 35-50 bps; the intraday reversal must exceed that",
    "kill_rule": "stop if net intraday fade <= 0 over 12 months of paper events",
}


def events(md) -> pd.DataFrame:
    pend = md.pending_earnings() > 0
    post = md.day_prices("post")                      # last after-hours trade of day t (known before the pre cut)
    mv = post / md.close - 1                           # both adjusted with the same day factor
    out = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
    out[pend & (mv > 0.04)] = 1.0
    out[pend & (mv < -0.04)] = -1.0
    return out
