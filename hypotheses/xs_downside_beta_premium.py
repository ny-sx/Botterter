r"""Relative downside beta premium (cross, new B9; Ang-Chen-Xing 2006 downside risk): rank liquid coins by downside
beta minus upside beta to BTC (30 days of hourly returns; downside = hours when BTC fell), long the coins that fall
hardest with BTC but rise least with it, short the opposite, inverse-volatility legs, hold 7 days.

Mechanism. A coin whose downside beta exceeds its upside beta is one whose holders are forced sellers in BTC
sell-offs (leveraged longs liquidated, vol-targeted and stop-loss holders cut) but who do not add in rallies. Holding
it means bearing crash co-movement exactly when capital is scarce; holders who cannot bear that (leveraged retail,
funds with drawdown limits) demand a discount, so the coin is priced cheap and earns a premium on average. The
opposite end (coins that rally with BTC but hold up in drops) is the "safe-feeling" alt that retail overpays for.
Who loses: holders whose leverage or drawdown limits force them to dump crash-prone coins in sell-offs and to overpay
for coins with a good crash record.

Different from what is on record: the factor sweep's `low_beta` (symmetric beta, follow = long low beta, @7d t 1.23),
`xs_bab_leverage_price` (B6, beta conditional on funding, t 1.33) and `xs_vol_target_pressure` (V1, vol spikes,
dead). This file ranks the ASYMMETRY of beta, which is close to orthogonal to the beta level by construction.
Thresholds before looking: 30-day hourly window (the BAB file's), BTC hour < 0 / > 0 split, >= $20M/day and >= 60
days listed (the sweep's liquidity floor plus a beta warm-up), 20 % legs, 7 d hold (slow characteristic, low turnover).
Risk stated before exploring: in a market-wide crash the long leg is exactly the crash-prone end, so drawdowns cluster.
"""
import numpy as np
import pandas as pd

NAME = "xs_downside_beta_premium"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 60
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long high (downside beta - upside beta)
MECHANISM = {
    "counterparty": "leveraged / drawdown-limited holders who are forced to dump crash-prone coins in BTC sell-offs "
                    "and overpay for coins that 'hold up'",
    "why_they_lose": "they sell the crash-co-moving coins at a discount to their expected return and accept a lower "
                     "return on coins with a good crash record; the bearer of crash risk earns the premium",
    "why_not_arbitraged": "the premium is compensation for real crash co-movement: a book long it loses precisely in "
                          "market-wide liquidations, when arbitrage capital is scarce",
    "cost_budget_bps": "beta asymmetry moves slowly: turnover ~0.3-0.5 per 7 d x HL taker ~12 bps = ~6 bps; needs a "
                       "gross spread > 20 bps per week",
    "kill_rule": "confirm-year mean net per week <= 0, or 26 forward weeks with mean <= 0",
}

D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    lr = np.log(close).diff()
    btc = lr["BTC"] if "BTC" in lr else lr.mean(axis=1)
    n = 30 * D
    mp = n // 4
    down = btc.where(btc < 0)
    up = btc.where(btc > 0)
    lr_d = lr.where(down.notna(), axis=0)
    lr_u = lr.where(up.notna(), axis=0)
    beta_d = lr_d.rolling(n, min_periods=mp).cov(down).div(down.rolling(n, min_periods=mp).var(), axis=0)
    beta_u = lr_u.rolling(n, min_periods=mp).cov(up).div(up.rolling(n, min_periods=mp).var(), axis=0)
    liquid = (panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6) & (panel["age_days"] >= 60)
    s = (beta_d - beta_u).where(liquid)
    if "BTC" in s:
        s["BTC"] = np.nan
    return s
