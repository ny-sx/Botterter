r"""Stress-conditional liquidity provision (cross): only when the market is stressed (BTC's 3-day realised volatility
of hourly returns >= 1.25x its 60-day level), rank coins by minus their 24 h return: long the 1-day losers, short the
1-day winners, hold 1 day. In calm markets the book is flat (scores NaN).

Mechanism (Nagel 2012, "Evaporating liquidity": short-term reversal returns are the price of liquidity provision and
rise when volatility spikes). In a vol spike, deleveraging and stop flows hit alts price-insensitively while market
makers' risk budgets shrink, so the cross-section of 1-day moves contains more temporary price pressure than usual;
whoever supplies liquidity then is paid when it reverts. Who loses: forced sellers / buyers in a stressed tape
(liquidated accounts, stop orders, cross-margin collateral calls) and the momentum chasers on the other leg.
Differs from tested ideas: unconditional 3-day reversal (`xs_reversal_3d`, rejected) mixes calm periods where the
reversal is weak and costs dominate; `crash_overshoot_rebound` (F5) is a one-sided event on BTC crash days with only
67 days (t 2.5, sign consistent): this is a dollar-neutral book over every stressed day, both directions of BTC,
so more independent periods and no market exposure. The universe floor is low ($20M/day, the sweep's) because the
liquidity premium is largest in the smaller coins that big providers cannot size into.
Thresholds before looking: 3 d / 60 d vol ratio 1.25 (round; a clear spike), 1 day hold, top / bottom 20 %.
"""
import numpy as np
import pandas as pd

NAME = "xs_stress_reversal"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 60
CONFIRM = {"horizon": 1440, "side": "follow"}   # follow = long high score = long the 1-day losers
MECHANISM = {
    "counterparty": "forced sellers / buyers in a stressed tape (liquidations, stops, margin calls) and momentum "
                    "chasers on the winners' side",
    "why_they_lose": "they demand immediacy exactly when liquidity providers are scarce, so their 1-day price "
                     "pressure is larger than in calm markets and reverts as books refill",
    "why_not_arbitraged": "providers' own risk limits bind in vol spikes (Nagel 2012); funds avoid catching knives, "
                          "and the small coins carry the most premium but take little size",
    "cost_budget_bps": "daily full turnover ~1.0-1.6 x HL taker ~10-15 bps = 15-25 bps per active day; needs > 30",
    "kill_rule": "confirm-year mean net per active period <= 0, or 40 forward stressed days with mean <= 0",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    lr = np.log(close).diff()
    btc = lr["BTC"] if "BTC" in lr else lr.mean(axis=1)
    v3 = btc.rolling(3 * D, min_periods=2 * D).std()
    v60 = btc.rolling(60 * D, min_periods=30 * D).std()
    stressed = (v3 >= 1.25 * v60).fillna(False)
    ret_1d = close / close.shift(D) - 1
    liquid = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6
    s = (-ret_1d).where(liquid)
    if "BTC" in s:
        s["BTC"] = np.nan
    s.loc[~stressed.to_numpy()] = np.nan
    return s
