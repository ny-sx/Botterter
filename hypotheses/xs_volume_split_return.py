"""Informed vs noise returns (cross; new mechanism, Llorente-Michaely-Saar-Wang 2002 applied to hours): split each
coin's last 7 days of market-relative hourly returns into the part earned in hours with ABOVE its own median volume
(heavy hours) and the part earned in light hours. Score = heavy-hour return - light-hour return. Long coins that
rose on heavy volume and/or fell on light volume, short coins that rose on light volume and/or fell on heavy volume.

Mechanism: a price move made on heavy volume is mostly informed or committed flow (news, accumulation, large
holders exiting) and is absorbed slowly, so it continues; a move made in light hours is mostly a thin book being
walked by small orders or by a market maker leaning (noise, spoofing, drift in illiquid hours) and is given back
when depth returns. The usual momentum / reversal factors mix both parts and cancel; the split should not.
Who loses: traders who chase light-volume drifts (they buy moves nobody committed capital to) and who fade
heavy-volume moves as "overreaction".

Choices made before exploring: hourly bars, 7-day window, the coin's own 7-day rolling median hourly volume as the
heavy / light split, returns relative to the equal-weight cross-sectional mean (removes the market), sweep universe
(>= $20M mean daily volume, >= 30 days listed), equal weight, 20 % quantiles. CONFIRM 3 days follow (the predicted
continuation / reversal is expected within days, not weeks).
"""
import numpy as np
import pandas as pd

NAME = "xs_volume_split_return"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "equal"
MIN_COINS = 20
WARMUP_DAYS = 31
CONFIRM = {"horizon": 4320, "side": "follow"}
MECHANISM = {
    "counterparty": "chasers of light-volume drifts and faders of heavy-volume (informed) moves",
    "why_they_lose": "light-hour moves are a thin book walked by small orders and revert when depth returns; "
                     "heavy-hour moves carry committed flow that is absorbed over days",
    "why_not_arbitraged": "needs per-coin intraday volume decomposition across ~100 alts; small caps, squeeze risk, "
                          "dollar-neutral alt book with low per-coin Sharpe",
    "cost_budget_bps": "turnover ~1.0-1.5 per 3d x ~10 bps = ~10-15 bps; needs > 30 bps gross per 3d",
    "kill_rule": "mean net <= 0 over 30 forward 3-day periods, or the gate's 3-year Binance history negative",
}

H = 1
D = 24 * H


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    qv = panel["quote_volume"]
    close = panel["close"]
    qv_day = qv.rolling(7 * D, min_periods=3 * D).mean() * D
    age = panel["age_days"]
    old = (age >= 30) | age.isna() & close.notna().rolling(30 * D).sum().ge(30 * D)
    liquid = (qv_day >= 20e6) & old
    r = np.log(close / close.shift(1))
    r_ex = r.sub(r.mean(axis=1), axis=0)
    heavy = qv > qv.rolling(7 * D, min_periods=3 * D).median()
    r_heavy = r_ex.where(heavy, 0.0).where(r_ex.notna())
    r_light = r_ex.where(~heavy, 0.0).where(r_ex.notna())
    s = r_heavy.rolling(7 * D, min_periods=5 * D).sum() - r_light.rolling(7 * D, min_periods=5 * D).sum()
    return s.where(liquid)
