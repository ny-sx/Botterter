r"""Downside-beta asymmetry premium (cross): rank coins by (beta to BTC on BTC-down hours) minus (beta on BTC-up
hours) over 30 days; long the most crash-sensitive coins, short the least, hold 7 days.

Mechanism (new; Ang-Chen-Xing 2006 "Downside risk"). Holders dislike assets that fall harder in market sell-offs
than they rise in rallies, so those coins must offer a higher expected return to be held; coins that look like
"safe havens" in sell-offs are overpaid for. In crypto the forced flow is concrete: in a deleveraging the
liquidation engines dump the crash-sensitive alts first (see `crash_overshoot_rebound`: alts that over-fall vs BTC
rebound over the next day, t 2.5), so market makers price a crash premium into them. Who loses: holders who pay up
for downside protection in the "resilient" coins and sell the crash-sensitive ones after sell-offs.
Differs from the sweep's low_beta (total beta, follow = long low beta, t 1.2): this is the asymmetry, with the
opposite prediction (long high downside sensitivity), pre-registered before exploring.

Hourly returns, 30-day window, BTC-down hours = BTC hourly return < 0. Liquid coins (>= $5M daily) only.
"""
import numpy as np
import pandas as pd

NAME = "xs_downside_asymmetry"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [4320, 10080]
QUANTILE = 0.2
WEIGHTING = "equal"
MIN_COINS = 15
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long high downside-minus-upside beta
MECHANISM = {
    "counterparty": "holders who overpay for coins that hold up in sell-offs and dump the crash-sensitive ones",
    "why_they_lose": "crash risk is priced: coins that the liquidation engines hit first must pay a premium to be held",
    "why_not_arbitraged": "harvesting it means holding the crash-sensitive alts through deleveragings (fat left tail, "
                          "drawdowns at the worst time); funds' risk limits prevent it",
    "cost_budget_bps": "30d window, slow turnover ~0.3-0.5 per week x ~10-15 bps; needs > 20 bps gross per week",
    "kill_rule": "mean net <= 0 over 20 forward weeks, or Binance 3-year history negative at the gate",
}
D = 24
W = 30 * D


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    r = np.log(close / close.shift(1))
    rb = r["BTC"] if "BTC" in r.columns else r.mean(axis=1)
    dn = (rb < 0).astype(float)
    up = (rb > 0).astype(float)

    def beta(mask: pd.Series) -> pd.DataFrame:
        x = rb * mask
        mx = mask.rolling(W, min_periods=W // 2).sum()
        sx = x.rolling(W, min_periods=W // 2).sum()
        sxx = (x * x).rolling(W, min_periods=W // 2).sum()
        y = r.mul(mask, axis=0)
        sy = y.rolling(W, min_periods=W // 2).sum()
        sxy = y.mul(x, axis=0).rolling(W, min_periods=W // 2).sum()
        cov = sxy.sub(sy.mul(sx / mx, axis=0))
        var = sxx - sx * sx / mx
        return cov.div(var, axis=0)

    s = beta(dn) - beta(up)
    qv_day = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D
    s = s.where(qv_day >= 5e6)
    if "BTC" in s.columns:
        s["BTC"] = np.nan
    return s
