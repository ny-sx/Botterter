"""Retail ticket size (cross, new angle on clientele): average trade size (quote volume / trades over 7 days),
residualised on log quote volume along each row (bigger coins have bigger tickets). A small residual ticket means
the coin's flow comes from small accounts. Long coins with large residual tickets, short small-ticket coins.

Who loses: small retail accounts concentrate in the coins they over-demand (lottery, narrative); their persistent
net buying overprices those coins, which then underperform coins traded by larger, more price-aware accounts.
Different from tested ideas: big_trade_size was an EVENT (a 1h jump in ticket size, dead); xs_retail_clientele used
weekend share (t 1.0). This is the level of ticket size, volume-neutral.
"""
import numpy as np
import pandas as pd

NAME = "xs_retail_ticket"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 1440
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long large residual ticket, short small
MECHANISM = {
    "counterparty": "small retail accounts who dominate the flow of the coins they over-demand",
    "why_they_lose": "persistent lottery / narrative demand overprices their coins",
    "why_not_arbitraged": "slow, small spread per coin; shorting retail favourites is squeeze-prone",
    "cost_budget_bps": "slow score, turnover ~0.2 per 7d (~3 bps); needs > 15 bps per 7d",
    "kill_rule": "mean net <= 0 over 30 forward weeks",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    qv = panel["quote_volume"].rolling(7, min_periods=5).sum()
    tr = panel["trades"].rolling(7, min_periods=5).sum()
    ok = (qv / 7 > 5e6) & (tr > 0)
    x = np.log(qv.where(ok))
    y = np.log((qv / tr).where(ok))
    xm = x.sub(x.mean(axis=1), axis=0)
    ym = y.sub(y.mean(axis=1), axis=0)
    beta = (xm * ym).sum(axis=1) / (xm * xm).sum(axis=1)
    return ym - xm.mul(beta, axis=0)
