r"""Taker flow not yet in the price (cross; new X1b, 2026-12-15). Score = the coin's 7-day net taker-buy fraction
(sum(2 x taker_buy_quote - quote_volume) / sum(quote_volume) over 168 hourly bars, minus the coin's own 60-day mean
of the same fraction, which removes venue / bot biases that make some coins sit at 48 % forever), residualised
cross-sectionally on the 7-day market-relative return (row-wise z-scores: resid = z(flow) - rho x z(ret), rho the
same-row correlation). Long coins whose takers kept buying while the price lagged, short coins whose takers kept
selling while the price held.
Mechanism: aggressive (taker) flow that persists for a week is the footprint of a motivated, often informed,
trader working an order. Passive liquidity (market makers, grid bots, resting limit orders of distributors) absorbs
it at first, so the price lags the flow; when the passive side's inventory limits bind, or the absorber is filled,
the price catches up. Who loses: the passive sellers (buyers) who were adversely selected by the informed flow.
Evidence that motivated the direction (post hoc, stated): the event test `absorption` (2026-12-09) found that when
24 h taker flow disagreed with the price, the price later moved toward the FLOW (follow-price t -3.4), i.e. the
absorber lost. That test was 4 h and single-coin; this is the slow, cross-sectional version, residualised on the
return so it is not plain momentum (`taker_buy_share` in the factor sweep: follow 7d t 1.5, short leg only).
Thresholds fixed from the mechanism before exploring: 7-day flow window (a metaorder of days), 60-day bias window,
liquid coins (>= $5M 7-day mean daily quote volume, >= 30 days listed), equal risk per leg, 3-day hold.
"""
import numpy as np
import pandas as pd

NAME = "xs_flow_residual"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 15
WARMUP_DAYS = 61
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long net-buying coins whose price lagged the flow
MECHANISM = {
    "counterparty": "passive liquidity (market makers, grid bots, resting distributor orders) that absorbs a week of one-sided informed taker flow",
    "why_they_lose": "adverse selection: the absorber's inventory fills against a motivated trader; the price catches up to the flow once the absorber stops",
    "why_not_arbitraged": "flow is noisy, coin-specific biases (bots, venue mix) hide it, multi-day holding in mid caps; Binance taker data is public but rarely residualised on price",
    "cost_budget_bps": "7-day signal re-ranked every 3 days: turnover ~1 x ~10 bps round trip; needs > 15 bps gross per 3-day period",
    "kill_rule": "mean net <= 0 over 30 forward periods, or the gate's 3-year Binance history negative",
}
D = 24


def _z(x: pd.DataFrame) -> pd.DataFrame:
    return x.sub(x.mean(axis=1), axis=0).div(x.std(axis=1), axis=0)


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    qv = panel["quote_volume"]
    net = 2 * panel["taker_buy_quote_volume"] - qv
    w = 7 * D
    flow7 = net.rolling(w, min_periods=5 * D).sum() / qv.rolling(w, min_periods=5 * D).sum()
    flow60 = net.rolling(60 * D, min_periods=30 * D).sum() / qv.rolling(60 * D, min_periods=30 * D).sum()
    flow = flow7 - flow60
    r = np.log(close / close.shift(w))
    qv_day = qv.rolling(w, min_periods=3 * D).mean() * D
    age = panel["age_days"]
    old = (age >= 30) | age.isna() & close.notna().rolling(30 * D).sum().ge(30 * D)
    ok = (qv_day >= 5e6) & old & flow.notna() & r.notna()
    zf = _z(flow.where(ok))
    zr = _z(r.where(ok))
    rho = (zf * zr).sum(axis=1) / (zf.notna() & zr.notna()).sum(axis=1).sub(1).clip(lower=1)
    return zf.sub(zr.mul(rho, axis=0))
