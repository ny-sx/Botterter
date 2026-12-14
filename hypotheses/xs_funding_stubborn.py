r"""Funding that does not fit the price path (C15, cross): rank coins by how much more (or less) their longs paid in
funding over 14 days than coins with the same 14-day return. Every hour, across liquid coins (>= $20M/day, >= 60
days listed), regress the rank of the 14-day mean funding on the rank of the 14-day return; the residual is the
funding the coin's longs pay beyond what its performance explains. Short high residuals (stubborn levered longs:
they keep paying carry into a coin that is not rewarding them), long low residuals (shorts paying into a coin that
holds up, or longs that already left).

Who loses: leveraged holders who keep a position against the coin's own price path (anchoring / averaging down
with leverage) and pay for it every hour; when they give up, their closing flow moves the price. This differs
from plain funding carry (`xs_funding_carry_neutral`, rejected: ranks the funding level, which is mostly
momentum: winners pay more) and from `trapped_longs_short` (an event on falling price + rising OI): here the
return part is regressed out cross-sectionally, so the score is orthogonal to 14-day momentum by construction.
Thresholds (14 days, 20 % quantiles, liquidity floor) are the factor sweep's defaults, chosen before exploring.
"""
import numpy as np
import pandas as pd

NAME = "xs_funding_stubborn"
KIND = "cross"
FAMILY = "funding_oi"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long low residual funding, short high residual
MECHANISM = {
    "counterparty": "leveraged holders who keep paying funding into a coin whose price does not reward them "
                    "(stubborn longs), and shorts paying into a coin that holds up",
    "why_they_lose": "anchoring and averaging down with leverage: the carry bleeds their margin until they close, "
                     "and the closing flow pushes the price in the direction the residual predicts",
    "why_not_arbitraged": "the residual is a cross-coin construct over 14 days, invisible on any single chart; "
                          "carry traders look at the funding level, which is dominated by momentum",
    "cost_budget_bps": "14-day ranks turn over slowly (~0.5-0.8 per week) x HL taker ~12-20 bps = ~10-15 bps; "
                       "needs > 40 bps per 7 d period incl. funding",
    "kill_rule": "confirm-year mean net <= 0 at 7 d, or one leg negative over 30 forward weekly periods",
}
D = 24


def _rank(df: pd.DataFrame) -> pd.DataFrame:
    return df.rank(axis=1, pct=True)


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    fund = panel["funding_h"].rolling(14 * D, min_periods=12 * D).mean()
    ret = np.log(close / close.shift(14 * D))
    liquid = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6
    ok = liquid & (panel["age_days"] >= 60) & fund.notna() & ret.notna()
    fr = _rank(fund.where(ok))
    rr = _rank(ret.where(ok))
    fr_c = fr.sub(fr.mean(axis=1), axis=0)
    rr_c = rr.sub(rr.mean(axis=1), axis=0)
    beta = (fr_c * rr_c).sum(axis=1) / (rr_c ** 2).sum(axis=1)
    resid = fr_c - rr_c.mul(beta, axis=0)
    return (-resid).where(ok)
