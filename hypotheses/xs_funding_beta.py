r"""Funding beta: coins whose funding jumps when BTC rallies are held by leverage-chasing clientele and are overpriced.

Score: minus the 30-day slope of a coin's daily change in mean funding on BTC's daily return (how strongly leveraged
long demand for the coin reacts to market rallies), residualised each hour across coins on the coin's 30-day price
beta to BTC (so it is not the low-beta factor again). Follow = long coins whose funding does not react (spot /
hedged holders), short coins whose funding spikes with BTC (perp speculators pile in on up days). 7-day hold,
inverse-volatility legs.

Mechanism (Frazzini-Pedersen with funding as the observable): investors who want market exposure but are capital-
or leverage-constrained concentrate in the coins they can lever most cheaply and that move most on BTC up days.
Funding sensitivity measures that clientele directly: funding rises when longs pay up for leverage. Their demand
pushes those coins above fair value; the excess return reverts as funding mean-reverts and positions are cut.
Who loses: the leverage-seeking perp longs (they pay funding and buy high). Distinct from the funding level /
change factors in reports/factors.md (dead: they measure today's crowding, not the clientele's reaction) and from
`xs_bab_leverage_price` (price beta, regime-gated): here price beta is regressed out and the signal is always on.

Thresholds: 30-day windows, $20M/day liquidity floor, 20 % quantiles, all chosen before exploring (the house
defaults). Binance funding settles every 4h or 8h; the daily mean of the per-hour rate removes the interval.
"""
import numpy as np
import pandas as pd

NAME = "xs_funding_beta"
KIND = "cross"
FAMILY = "funding_oi"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 70
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long low (residual) funding beta
MECHANISM = {
    "counterparty": "leverage-seeking perp longs who crowd into the coins whose leverage demand jumps on BTC "
                    "rallies (the funding-sensitive clientele)",
    "why_they_lose": "constrained demand for cheap market exposure bids those coins above fair value and they pay "
                     "rising funding to hold them; the premium reverts as funding normalises and positions are cut",
    "why_not_arbitraged": "shorting the most speculative coins means paying squeezes in rallies; the arbitrage "
                          "capital is itself leverage-constrained, and the clientele is measured only from funding",
    "cost_budget_bps": "funding-beta ranks move slowly: turnover ~0.4 per week x ~12 bps = ~5 bps; needs > 20 bps "
                       "net per week",
    "kill_rule": "confirm-year mean net per period <= 0, or 26 forward weeks with mean <= 0",
}
D = 24


def _row_resid(y: pd.DataFrame, x: pd.DataFrame) -> pd.DataFrame:
    ok = y.notna() & x.notna()
    yy, xx = y.where(ok), x.where(ok)
    xm, ym = xx.mean(axis=1), yy.mean(axis=1)
    xc, yc = xx.sub(xm, axis=0), yy.sub(ym, axis=0)
    slope = (xc * yc).sum(axis=1) / (xc * xc).sum(axis=1).replace(0, np.nan)
    return yc - xc.mul(slope, axis=0)


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    n = 30 * D
    fd = panel["funding_h"].rolling(D, min_periods=8).mean()
    dfund = fd - fd.shift(D)                                   # 24h change of the daily mean funding
    r1d = np.log(close / close.shift(D))
    b1d = r1d["BTC"] if "BTC" in r1d else r1d.mean(axis=1)
    fbeta = dfund.rolling(n, min_periods=n // 2).cov(b1d).div(b1d.rolling(n, min_periods=n // 2).var(), axis=0)
    lr = np.log(close).diff()
    b1h = lr["BTC"] if "BTC" in lr else lr.mean(axis=1)
    pbeta = lr.rolling(n, min_periods=n // 2).cov(b1h).div(b1h.rolling(n, min_periods=n // 2).var(), axis=0)
    liquid = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6
    fb = fbeta.where(liquid)
    pb = pbeta.where(liquid)
    if "BTC" in fb:
        fb["BTC"] = np.nan
    return -_row_resid(fb, pb)
