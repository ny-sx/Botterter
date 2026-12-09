"""Low-volume reversal (cross; Campbell, Grossman & Wang 1993, Llorente et al. 2002). Among coins whose last 3 days
traded at or below their normal volume (3-day quote volume <= 1.0x the 30-day mean 3-day volume), rank by minus the
3-day return demeaned across coins: long the quiet losers, short the quiet winners.
Mechanism: a price move on low volume is mostly a liquidity move (a few impatient traders pushing a thin book, no
new information arriving), so the liquidity providers who absorbed it are paid back as it reverts. A move on high
volume carries information and does not revert. The plain 3-day reversal (xs_reversal_3d, wiki/failed) mixed both
and failed out of sample; this file keeps only the quiet half, which the mechanism says should carry the reversal.
Who loses: impatient traders who push thin books on no news (stop-outs, small-account liquidations, rebalancers).
Thresholds fixed before exploring: 3-day move, 1.0x volume (at or below normal), >= $5M daily volume, >= 30 days.
"""
import numpy as np
import pandas as pd

NAME = "xs_quiet_reversal"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 15
WARMUP_DAYS = 31
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long quiet losers, short quiet winners
MECHANISM = {
    "counterparty": "impatient traders who push thin books without news (stop-outs, small liquidations, rebalancers)",
    "why_they_lose": "they demand immediacy in a thin market and pay the liquidity provider a temporary price concession",
    "why_not_arbitraged": "small and mid caps, 3-day holding, capital-constrained liquidity providers, squeeze risk",
    "cost_budget_bps": "turnover ~1 per 3 days x ~10 bps; needs > 25 bps gross per 3 days",
    "kill_rule": "mean net <= 0 over 30 forward rebalances, or the gate's long history negative",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    r3 = np.log(close / close.shift(3 * D))
    r3 = r3.sub(r3.mean(axis=1), axis=0)
    qv = panel["quote_volume"]
    vol3 = qv.rolling(3 * D, min_periods=2 * D).sum()
    norm3 = qv.rolling(30 * D, min_periods=10 * D).mean() * 3 * D
    quiet = vol3 <= 1.0 * norm3
    qv_day = qv.rolling(7 * D, min_periods=3 * D).mean() * D
    age = panel["age_days"]
    old = (age >= 30) | age.isna() & close.notna().rolling(30 * D).sum().ge(30 * D)
    return (-r3).where(quiet & (qv_day >= 5e6) & old)
