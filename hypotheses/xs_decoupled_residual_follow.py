r"""D5 (new, 2026-12-17): follow a coin's 7-day residual (BTC-hedged) move, but only to the extent that the coin has
DECOUPLED from BTC over the same week (its 7 d hourly correlation with BTC fell below its own 60 d correlation).

Mechanism. Most alt flow is beta flow: market makers, basket traders and residual-reversion (pairs / stat-arb) bots
quote and trade an alt as "beta x BTC + noise" and fade deviations from that relation. When the deviation is noise
(the relation holds) fading earns; when the deviation comes WITH a break in the relation (correlation drops: the coin
is now driven by its own news, unlock, narrative or a one-sided holder), the faders are providing liquidity against
information and the coin keeps drifting in the residual direction while attention catches up (Da-Gurun-Warachka
"frog in the pan" / slow diffusion of idiosyncratic news). Score = z(7 d residual return) x (0.05 + max(0, corr60 -
corr7)): the small constant only orders the coins that did not decouple, the decoupled ones dominate both legs.

Who loses: residual-reversion bots and beta-quoting market makers that fade the residual of a coin whose beta relation
just broke. Difference from the dead families: `resid_mom_7d` (factor sweep, t 1.13) follows every residual; this file
claims the residual carries information only when the coin decoupled. Thresholds fixed before looking: 7 d / 60 d
windows (one week vs two months), >= $20M/day, >= 60 days listed, inv-vol legs, 7 d hold.
"""
import numpy as np
import pandas as pd

NAME = "xs_decoupled_residual_follow"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 60
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long decoupled coins with a positive residual
MECHANISM = {
    "counterparty": "residual-reversion (pairs / stat-arb) bots and beta-quoting market makers that fade an alt's "
                    "deviation from its BTC beta relation",
    "why_they_lose": "when the deviation comes with a broken relation (7 d correlation far below the 60 d one) it is "
                     "coin-specific information, not noise; fading it supplies liquidity to informed / one-sided flow "
                     "while the news diffuses over days",
    "why_not_arbitraged": "telling a regime break from noise needs judgement and accepts single-coin news risk; "
                          "residual books are sized for many small mean-reverting deviations, not for trends in a few "
                          "names, and the decoupled names are usually mid caps",
    "cost_budget_bps": "residuals turn over: ~1.0-1.5 per 7 d x HL taker ~12 bps = ~15 bps; needs > 30 bps gross per "
                       "week",
    "kill_rule": "explore excess t < 2 at 7 d, or confirm-year mean net per week <= 0",
}

D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    lr = np.log(close).diff()
    btc = lr["BTC"] if "BTC" in lr else lr.mean(axis=1)
    n60, n7 = 60 * D, 7 * D
    var60 = btc.rolling(n60, min_periods=n60 // 2).var()
    beta60 = lr.rolling(n60, min_periods=n60 // 2).cov(btc).div(var60, axis=0)
    resid = lr - beta60.mul(btc, axis=0)
    r7 = resid.rolling(n7, min_periods=n7 // 2).sum()
    sd = resid.rolling(n60, min_periods=n60 // 2).std() * np.sqrt(n7)
    z = r7 / sd
    corr60 = lr.rolling(n60, min_periods=n60 // 2).corr(btc)
    corr7 = lr.rolling(n7, min_periods=n7 // 2).corr(btc)
    dec = (corr60 - corr7).clip(lower=0)
    liquid = (panel["quote_volume"].rolling(n7, min_periods=3 * D).mean() * D >= 20e6) & (panel["age_days"] >= 60)
    s = (z * (0.05 + dec)).where(liquid)
    if "BTC" in s:
        s["BTC"] = np.nan
    return s
