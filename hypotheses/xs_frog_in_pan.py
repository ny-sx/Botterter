"""Frog in the pan / information discreteness (cross; Da, Gurun & Warachka 2014). Score = number of up-days minus
down-days over the last 28 daily returns, each demeaned across coins (market move removed). Long coins that rose on
many small days, short coins that fell on many small days.
Mechanism: attention is limited. A move that arrives as a string of small, unremarkable days is not noticed and is
under-reacted to (holders anchor on yesterday's price); a move made of one or two jumps is noticed and fully priced
(or over-priced). So gradual winners keep drifting up and gradual losers keep drifting down over the next week.
This is not plain momentum (mom_28d in reports/factors.md: t 1.2): the score ignores the size of the move and
counts only its continuity. Who loses: inattentive holders of slow losers who do not sell, and sellers of slow
winners who think nothing has happened.
Thresholds fixed from the mechanism before exploring: 28 days (the paper's 12-month window scaled to crypto
speed), liquid coins only (>= $5M 7-day mean daily quote volume, >= 30 days listed), weekly hold pre-registered.
"""
import numpy as np
import pandas as pd

NAME = "xs_frog_in_pan"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "equal"
MIN_COINS = 15
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long many-up-day coins, short many-down-day coins
MECHANISM = {
    "counterparty": "inattentive holders of gradual losers who do not sell, and early sellers of gradual winners",
    "why_they_lose": "limited attention: a move made of many small days is not noticed, so it is under-reacted to and keeps drifting",
    "why_not_arbitraged": "weekly holding in mid/small caps, low per-coin Sharpe, crowded momentum funds use return size not continuity",
    "cost_budget_bps": "28-day signal changes slowly: turnover ~0.5-0.8 per week x ~10 bps; needs > 20 bps gross per week",
    "kill_rule": "mean net <= 0 over 20 forward weeks, or 3-year Binance history negative at the gate",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    r = np.log(close / close.shift(D))
    r = r.sub(r.mean(axis=1), axis=0)                  # market move removed (same bar only)
    s = np.sign(r)
    count = sum(s.shift(D * k) for k in range(28))      # 28 non-overlapping daily returns ending now
    qv_day = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D
    age = panel["age_days"]
    old = (age >= 30) | age.isna() & close.notna().rolling(30 * D).sum().ge(30 * D)
    return count.where((qv_day >= 5e6) & old)
