"""Spot-led vs leverage-led moves (cross). Score = cross-sectional rank of the 14-day return (demeaned across coins)
minus the rank of the 7-day mean funding rate. Long coins that went up while perp longs were NOT paying up (a
spot-led, unlevered rise), short coins that went down while longs still pay high funding (levered longs stuck in
a loser).
Mechanism: a move bought with spot money (holders who do not pay carry and cannot be liquidated) reflects demand
that stays; a move carried by perp leverage is held by traders who pay funding every hour and get liquidated on a
dip, so it fades. In losers, high funding means leveraged longs are averaging down: they pay carry and are forced
out over the next days. Both momentum (mom_28d, t 1.2) and funding carry (xs_funding_carry_neutral, rejected) were
weak alone; the claim here is about their combination (who holds the move), stated before exploring.
Who loses: leveraged perp longs who pay funding to hold losing coins and are liquidated out of them.
Fixed before exploring: 14 d return, 7 d mean funding, equal rank weights, >= $5M volume, weekly hold.
"""
import numpy as np
import pandas as pd

NAME = "xs_spot_led_momentum"
KIND = "cross"
FAMILY = "funding_oi"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 15
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long high-momentum / low-funding coins
MECHANISM = {
    "counterparty": "leveraged perp longs paying high funding to hold losers (short leg); sellers of spot-led winners (long leg)",
    "why_they_lose": "they pay carry every hour and are liquidated on dips, so levered positions in losers are forced out over days",
    "why_not_arbitraged": "two-signal book in mid/small caps, weekly holding, squeeze risk on the short leg",
    "cost_budget_bps": "turnover ~0.8 per week x ~10 bps + funding (the short leg receives it); needs > 25 bps gross per week",
    "kill_rule": "mean net <= 0 over 20 forward weeks, or HL funding behaves differently from Binance at the gate",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    r = np.log(close / close.shift(14 * D))
    r = r.sub(r.mean(axis=1), axis=0)
    f = panel["funding_h"].rolling(7 * D, min_periods=3 * D).mean()
    qv_day = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D
    age = panel["age_days"]
    old = (age >= 30) | age.isna() & close.notna().rolling(30 * D).sum().ge(30 * D)
    ok = (qv_day >= 5e6) & old & r.notna() & f.notna()
    r, f = r.where(ok), f.where(ok)
    return r.rank(axis=1, pct=True) - f.rank(axis=1, pct=True)
