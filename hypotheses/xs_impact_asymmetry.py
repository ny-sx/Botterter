r"""Buy/sell price-impact asymmetry (cross; new X4, 2026-12-15). For each coin, over the last 7 days of hourly bars,
regress the market-relative hourly log return on the hour's signed taker imbalance, split into its buy part and its
sell part, with an intercept (r = a + b_buy x max(imb, 0) + b_sell x min(imb, 0); imb = (2 x taker_buy_quote -
quote_volume) / quote_volume minus the coin's own 7-day mean imbalance). Score = (b_buy - b_sell) / (|b_buy| +
|b_sell|): high = taker buying moves the price much more than taker selling (thin offers, deep bids).
Mechanism: the passive side reveals its inventory and its view through where it quotes. Market makers and patient
holders who expect the price to rise (or are short inventory) keep deep bids and thin offers, so selling is absorbed
cheaply and buying lifts the price; holders who want out (unlock recipients, treasuries, distributors) stack offers,
so buying is absorbed and selling falls through. Follow = long coins whose offers are thin, short coins whose bids
are thin. Who loses: takers who trade against an informed or motivated passive side (they buy into the distributor's
offers that make the price look stable). Not plain momentum: the intercept absorbs the coin's 7-day drift, and the
score is a ratio of slopes, not a return.
Thresholds fixed from the mechanism before exploring: 7-day window (one inventory cycle), liquid coins (>= $5M
7-day mean daily quote volume, >= 30 days listed), equal risk per leg, 3-day hold.
"""
import numpy as np
import pandas as pd

NAME = "xs_impact_asymmetry"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 15
WARMUP_DAYS = 31
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long coins where buying moves price more than selling
MECHANISM = {
    "counterparty": "takers trading against a motivated passive side: buyers absorbed by a distributor's stacked offers, sellers absorbed by an accumulator's deep bids",
    "why_they_lose": "the passive side's quoting reveals its inventory / view; the price drifts toward the side the passive book protects",
    "why_not_arbitraged": "needs signed flow per coin and a noisy slope estimate; mid/small caps, multi-day holds, no textbook factor",
    "cost_budget_bps": "7-day estimate re-ranked every 3 days: turnover ~1-1.5 x ~10 bps; needs > 15 bps gross per period",
    "kill_rule": "mean net <= 0 over 30 forward periods, or the gate's 3-year Binance history negative",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    qv = panel["quote_volume"]
    w = 7 * D
    mp = 5 * D
    r = np.log(close / close.shift(1))
    r = r.sub(r.mean(axis=1), axis=0)                       # market move removed (same bar only)
    imb = (2 * panel["taker_buy_quote_volume"] - qv) / qv.where(qv > 0)
    imb = imb - imb.rolling(w, min_periods=mp).mean()
    valid = r.notna() & imb.notna()
    r = r.where(valid)
    p = imb.clip(lower=0).where(valid)
    q = imb.clip(upper=0).where(valid)

    def S(x):
        return x.rolling(w, min_periods=mp).sum()

    n = valid.astype(float).rolling(w, min_periods=mp).sum()
    Sp, Sq, Sr = S(p), S(q), S(r)
    Spp, Sqq = S(p * p), S(q * q)
    Srp, Srq = S(r * p), S(r * q)
    # normal equations of r = a + bp p + bq q (p * q = 0 everywhere), Cramer's rule
    det = n * Spp * Sqq - Sp * Sp * Sqq - Sq * Sq * Spp
    bp = (Srp * (n * Sqq - Sq * Sq) - Sp * (Sr * Sqq - Sq * Srq)) / det
    bq = (Srq * (n * Spp - Sp * Sp) - Sq * (Sr * Spp - Sp * Srp)) / det
    asym = (bp - bq) / (bp.abs() + bq.abs())
    qv_day = qv.rolling(w, min_periods=3 * D).mean() * D
    age = panel["age_days"]
    old = (age >= 30) | age.isna() & close.notna().rolling(30 * D).sum().ge(30 * D)
    return asym.where((qv_day >= 5e6) & old & (det.abs() > 0)).replace([np.inf, -np.inf], np.nan)
