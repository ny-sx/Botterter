"""Leverage crowding (cross, new mechanism): rank coins by open interest relative to trading activity,
OI_usd / (7-day mean daily quote volume). High = positions are large and held (leveraged holders who sit in the
trade), low = churn without a book of open bets. Short the most crowded, long the least crowded.

Who loses: on alts the standing perp OI is dominated by leveraged directional retail (mostly long, they pay funding
and are the forced sellers in every deleveraging); a high OI/volume ratio means a large book of such holders relative
to the liquidity that can absorb their exit, so deleveragings hit those coins harder and their funding drags.
Different from tested ideas: oi_change (sweep) is a flow, funding carry (failed) is the price of leverage; this is
the stock of leverage relative to liquidity. Data: oi_usd from Binance metrics, 2024-12 onwards (about 1 year of
exploration).
"""
import numpy as np
import pandas as pd

NAME = "xs_leverage_crowding"
KIND = "cross"
FAMILY = "funding_oi"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long low OI/volume, short high
MECHANISM = {
    "counterparty": "leveraged directional holders (mostly retail longs) in coins whose OI is large vs liquidity",
    "why_they_lose": "they are the forced sellers in deleveragings and pay funding; a big book vs thin liquidity "
                     "makes the exit costly for them",
    "why_not_arbitraged": "shorting crowded alts carries squeeze risk; the ratio moves slowly so it looks like nothing",
    "cost_budget_bps": "inv-vol book, slow score: turnover ~0.3-0.5/period x ~15 bps; needs > 20 bps per 3d",
    "kill_rule": "mean net <= 0 over 60 forward periods, or HL/Binance OI caps change the meaning of OI",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    qv = panel["quote_volume"].rolling(24 * 7, min_periods=24 * 5).mean() * 24
    ratio = panel["oi_usd"] / qv
    liquid = qv > 5e6
    return (-np.log(ratio)).where(liquid & (ratio > 0))
