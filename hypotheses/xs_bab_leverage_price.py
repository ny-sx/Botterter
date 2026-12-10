r"""Betting against beta when leverage is expensive (cross): only when the market's price of leverage is high (the
cross-coin median of 7-day mean funding is above its own 90-day median), long the low-beta coins and short the
high-beta coins (minus 30-day beta to BTC of hourly returns), hold 3 days. Flat otherwise (scores NaN).

Mechanism (Frazzini-Pedersen 2014, with crypto's observable funding cost). Traders who want more market exposure
than their capital allows either pay for leverage or buy high-beta coins instead. Perp funding IS the price of
leverage: when longs pay a lot, levering BTC is expensive, so exposure-seekers tilt into high-beta alts and bid them
above what their risk justifies; low-beta coins are left cheap. Who loses: leverage-constrained retail buying beta
through alts instead of paying funding. The premium should be largest exactly when funding is high, which is what this
file tests; the factor sweep's unconditional `low_beta` (@3d t 1.23, @7d t 1.17) averages over calm and costly regimes.
Thresholds before looking: regime = median funding above its trailing 90-day median (about half the time, no tuning);
30-day beta, 3-day hold (the sweep's), top / bottom 20 %, inverse-volatility legs (so the book is not just long low-vol).
"""
import numpy as np
import pandas as pd

NAME = "xs_bab_leverage_price"
KIND = "cross"
FAMILY = "funding_oi"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 100
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long high score = long low beta
MECHANISM = {
    "counterparty": "leverage-constrained traders who buy high-beta alts instead of paying perp funding to lever",
    "why_they_lose": "they bid high-beta coins above their risk-adjusted value when funding makes leverage costly; "
                     "the overpricing unwinds as funding normalises",
    "why_not_arbitraged": "shorting high-beta alts in a bull market with expensive funding is painful and margin-"
                          "intensive; the arbitrageurs are the same constrained capital",
    "cost_budget_bps": "beta ranks move slowly: turnover ~0.3-0.5 per 3 d x HL taker ~12 bps = ~5 bps; needs > 15",
    "kill_rule": "confirm-year mean net per active period <= 0, or 60 forward active periods with mean <= 0",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    lr = np.log(close).diff()
    btc = lr["BTC"] if "BTC" in lr else lr.mean(axis=1)
    n = 30 * D
    beta = lr.rolling(n, min_periods=n // 2).cov(btc).div(btc.rolling(n, min_periods=n // 2).var(), axis=0)
    fund7 = panel["funding_h"].rolling(7 * D, min_periods=3 * D).mean().median(axis=1)
    regime = (fund7 > fund7.rolling(90 * D, min_periods=60 * D).median()).fillna(False)
    liquid = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6
    s = (-beta).where(liquid)
    if "BTC" in s:
        s["BTC"] = np.nan
    s.loc[~regime.to_numpy()] = np.nan
    return s
