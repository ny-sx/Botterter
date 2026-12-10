r"""Coin-specific long flush: in a calm market (BTC 24 h >= -3 %), a coin falls >= 10 points more than BTC over 24 h
while its open interest (in coins) drops >= 20 %: the leveraged longs have been liquidated or forced out. Buy it
(BTC-hedged), hold 3 days. Event file, HL coins (OI data from 2024-12), entry hourly.

Mechanism (F1 at the scale the hourly runtime can trade, restricted to coin-specific flushes). A 20 % OI drop during a
10 % relative fall is the footprint of a long-liquidation cascade and margin-call closing, i.e. price-insensitive
selling, in one coin while the market is calm (so market makers are not capital-constrained everywhere at once and the
move is not market news). Once the levered longs are gone, the forced supply is over, funding resets, and the coin
should recover part of the concession over days.
Who loses: liquidated and margin-called longs (and the liquidation engine's market orders).
How it differs: `liq_overshoot` (15 m, OI -3 %, fade @4 h t 2.3) and `squeeze_exhaustion` (4 h, both directions,
t ~ 0) were fast and mixed squeezes of shorts with flushes of longs; `crash_overshoot_rebound` needs a BTC crash. This
is long-only, coin-specific (BTC calm), a large OI flush, held 3 days. Same F1 counterparty, a different scale and
filter: recorded as an F1 variant, not a new mechanism.
Thresholds before looking: 24 h, OI -20 %, excess -10 %, BTC >= -3 %; one event per coin per 3 days.
"""
import numpy as np
import pandas as pd

NAME = "long_flush_rebound"
FAMILY = "funding_oi"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 3 * 1440
WARMUP_DAYS = 2
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = long the flushed coin
MECHANISM = {
    "counterparty": "levered longs liquidated or margin-called in a coin-specific drop, and the liquidation engine "
                    "selling their positions at market",
    "why_they_lose": "forced, price-insensitive closing concentrated in hours; the concession reverts once the "
                     "leveraged supply is exhausted",
    "why_not_arbitraged": "buying a coin that just dropped 10 % on its own looks like catching bad news; small coins, "
                          "small size, rare events",
    "cost_budget_bps": "HL taker ~15-30 bps round trip + 3 d funding (often received after a flush); needs > 60 bps",
    "kill_rule": "confirm-year mean <= 0 at 3 d, or 50 forward HL events with mean <= 0",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    c = bars["close"]
    b = bars["btc_close"]
    oi = bars["oi"]
    if oi.notna().sum() < 3 * DAY:
        return empty
    rb = b / b.shift(DAY) - 1
    exc = (c / c.shift(DAY) - 1) - rb
    doi = oi / oi.shift(DAY) - 1
    cond = (doi <= -0.20) & (exc <= -0.10) & (rb >= -0.03)
    cond = cond.fillna(False)
    hit = cond & ~cond.shift(1, fill_value=False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit.to_numpy()])
