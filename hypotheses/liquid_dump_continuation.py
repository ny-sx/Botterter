r"""Liquid-coin informed exit continues (event, new P4c: the HL-tradable transfer test of P4 / P7b): an established,
liquid coin (>= 90 days listed, Binance 30-day mean >= $20M/day) falls >= 12 % vs BTC within 24 h on >= 3x its usual
daily volume while BTC itself is calm (|BTC 24 h| <= 3 %): short vs BTC for 7 days, hourly entry, refractory 7 d.

Mechanism. A large coin-specific dump on heavy volume while the market is calm is an informed or forced exit that is
not finished: an unlock recipient or team distributing, a fund liquidating a position, a hack / exploit, a delisting or
regulatory rumour. Such sellers work their inventory over days; dip buyers who treat the drop as an overreaction
provide the liquidity and lose. On thin Binance coins this pattern continued strongly at 7 d (P4 `zombie_dump_follow`:
excess +1251 bps, t 2.95; P7b `thin_dump_calm_short`: excess +516 bps, t 2.79) but almost none of those coins list
on HL. This file asks whether the same continuation exists where we can trade it (P3b `thin_pump_fade_hl` showed the
pump side does NOT transfer, so the prior is weak; stated).

Thresholds chosen before looking (round numbers, scaled from P4's -25 % / 8x for liquid coins whose daily vol is ~3x
smaller): -12 % vs BTC over 24 h, 24 h volume >= 3x the prior 30-day mean, |BTC 24 h| <= 3 % (calm market: excludes
the market-wide liquidation days that killed P7), 7 d horizon (P4 / P7b's strongest), short only.
Overlap: F1 / F6 fade short-horizon liquidation overshoots (dead at the hourly runtime); this file trades the
opposite side at a week, conditioned on a calm market.
"""
import numpy as np
import pandas as pd

NAME = "liquid_dump_continuation"
FAMILY = "other"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 32
CONFIRM = {"horizon": 10080, "side": "follow"}
ENTRY = "hourly"
MECHANISM = {
    "counterparty": "dip buyers who treat a coin-specific dump in a liquid coin as an overreaction, against an "
                    "informed or forced seller (unlock recipient, team, liquidating fund, exploiter) still distributing",
    "why_they_lose": "the seller's inventory is not exhausted after day 1; they keep supplying for days",
    "why_not_arbitraged": "shorting after a -12 % day is squeeze-prone and feels late; events are rare per coin",
    "cost_budget_bps": "one HL round trip ~15-20 bps + 7 d funding on the hedged leg; needs > 100 bps per event",
    "kill_rule": "confirm-year mean <= 0 or same-age excess t < 1; forward: 30 HL events with mean <= 0",
}
UNIVERSE = "hl"

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    v24 = qv.rolling(DAY, min_periods=DAY).sum()
    base = v24.shift(DAY).rolling(30 * DAY, min_periods=29 * DAY).mean()
    rel = np.log(bars["close"] / bars["btc_close"])
    ex24 = np.exp(rel - rel.shift(DAY)) - 1
    btc24 = bars["btc_close"] / bars["btc_close"].shift(DAY) - 1
    hit = ((bars["listed_days"] >= 90) & (base >= 20e6) & (v24 >= 3 * base) & (ex24 <= -0.12)
           & (btc24.abs() <= 0.03))
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
