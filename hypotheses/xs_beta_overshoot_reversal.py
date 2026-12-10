r"""Systematic-overshoot reversal (cross): only after BTC has moved >= 5 % over 3 days (either way), rank coins by
minus (30-day beta to BTC x BTC's 3-day return): after a BTC drop, long the high-beta coins (they were dumped most by
market-wide flows) and short the low-beta ones; after a BTC rally the reverse. Inverse-vol legs, hold 3 days.
Scores are NaN (no book) when |BTC 3 d| < 5 %.

Mechanism (F5 generalised from crash days to a continuous book, both directions). Market-wide leveraged flows,
liquidations and cross-margin deleveraging in a sell-off, leveraged beta-chasing in a rally, hit high-beta coins
hardest and price-insensitively; market makers are constrained exactly then. The beta-driven part of the move should
partly revert over the next days, while coin-specific news does not (this run's `capitulation_low_long` explore:
isolated coin-specific capitulations kept falling at the batch level, crowded market-wide crash batches rebounded).
Who loses: liquidated / de-risking holders of high-beta alts in sell-offs, leveraged beta-chasers in rallies.
How it differs: `crash_overshoot_rebound` is an event on crash days only, ranks by realised excess drop (which mixes
coin news with beta); `xs_stress_reversal` ranked by the coin's own -24 h return in high-vol regimes (gross ~ 0);
`xs_bab_leverage_price` is a static low-beta tilt. This ranks by the beta-IMPLIED move only, so coin news cannot enter
the score.
Thresholds before looking: |BTC 3 d| >= 5 % (roughly the top third of 3-day moves), 30-day hourly beta, 3-day hold,
top / bottom 20 %, >= $20M daily volume. Stated caveat: active periods are clustered in a few market episodes.
"""
import numpy as np
import pandas as pd

NAME = "xs_beta_overshoot_reversal"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 60
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 32
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long the coins whose beta-implied move was most negative
MECHANISM = {
    "counterparty": "holders of high-beta alts forced to de-risk in market sell-offs (liquidations, cross-margin "
                    "calls) and leveraged beta-chasers in market rallies",
    "why_they_lose": "market-wide flows move high-beta coins further than their information warrants; the "
                     "beta-implied overshoot reverts as books refill",
    "why_not_arbitraged": "liquidity providers are capital-constrained across all coins at once during market moves; "
                          "buying the highest-beta coins after a crash is the riskiest trade on the board",
    "cost_budget_bps": "book active only after big BTC moves; turnover ~1 per 3 d x HL taker ~12 bps; needs > 30 bps",
    "kill_rule": "confirm-year mean net per active period <= 0, or 30 forward active periods with mean <= 0",
}
D = 24


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    lr = np.log(close).diff()
    if "BTC" not in lr:
        return pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    btc = lr["BTC"]
    n = 30 * D
    beta = lr.rolling(n, min_periods=n // 2).cov(btc).div(btc.rolling(n, min_periods=n // 2).var(), axis=0)
    btc3 = close["BTC"] / close["BTC"].shift(3 * D) - 1
    s = -beta.mul(btc3, axis=0)
    liquid = panel["quote_volume"].rolling(7 * D, min_periods=3 * D).mean() * D >= 20e6
    s = s.where(liquid)
    s["BTC"] = np.nan
    s.loc[~(btc3.abs() >= 0.05).fillna(False).to_numpy()] = np.nan
    return s
