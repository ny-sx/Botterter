"""Nominal price illusion / unit bias (cross, new mechanism): rank coins by the log of their unit price (k-prefixed
HL coins are quoted per 1000 units: divided back). Long expensive-looking coins, short cheap-looking ones.

Who loses: retail buyers who prefer coins with a tiny unit price ("I can own a million of them", "it only needs to
reach $1") and overpay for them; documented in equities (Birru & Wang 2016, nominal price illusion) and the basis of
meme-coin marketing. Their demand inflates cheap coins, whose later returns are lower.
Different from tested ideas: price level is neither return, volume, vol nor age. Expected confound: price correlates
with size (BTC/ETH expensive, memes cheap) and the sweep's size_liquidity factor; checked if it looks promising.
"""
import numpy as np
import pandas as pd

NAME = "xs_unit_bias"
KIND = "cross"
FAMILY = "other"
BAR_MINUTES = 1440
HORIZONS = [1440, 4320, 10080]
QUANTILE = 0.2
WEIGHTING = "inv_vol"
MIN_COINS = 10
WARMUP_DAYS = 30
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long high unit price, short low
MECHANISM = {
    "counterparty": "retail buyers with unit bias who overpay for coins with a tiny nominal price",
    "why_they_lose": "a cognitive bias: low unit price feels cheap and 'room to run', so demand overprices them",
    "why_not_arbitraged": "shorting meme coins is squeeze-prone; the bias is persistent and slow",
    "cost_budget_bps": "score almost static: turnover < 0.1 per 7d, ~2 bps; funding on the short leg matters",
    "kill_rule": "mean net <= 0 over 30 forward weeks",
}


def scores(panel: dict[str, pd.DataFrame]) -> pd.DataFrame:
    close = panel["close"]
    scale = pd.Series([1000.0 if (c.startswith("k") and c[1:2].isupper()) else 1.0 for c in close.columns],
                      index=close.columns)
    unit = close / scale
    qv = panel["quote_volume"].rolling(7, min_periods=5).mean()
    return np.log(unit).where(qv > 5e6)
