r"""P7b: a minute crash in a thin, old coin while BTC is calm (a coin-specific informed exit) continues; short 3 d.

Event: an old (>= 90 d) coin trading < $20M/day on Binance falls >= 8 % vs BTC within 5 minutes on >= 30x its usual
5-minute volume, without a >= 8 % pump in the 24 h before (not a P6 round trip), AND BTC was calm: no 1-minute BTC
move above 0.3 % in the 60 minutes before the burst and |BTC 24 h| <= 4 %.

Why a new file (post hoc, stated): P7 `minute_dump_signature_short` (same trigger without the BTC filter) died because
619 events fell on 91 batches: thin-coin minute crashes are mostly market-wide liquidation minutes (2025-10-10 and
similar), where thin coins rebound per event but carry no coin-specific drift. The calm-BTC filter is the condition the
2026-12-16 run named as the way to isolate the coin-specific dumps. It is motivated by P7's result, so this is a
revision with a post-hoc filter, not an independent idea; P7's thresholds are kept unchanged and only the filter is new
(chosen from the mechanism: a market-wide cascade moves BTC on the minute scale; 0.3 % / 1 min is about 3x BTC's typical
1-minute range).

Counterparty: dip buyers and rebound bots who buy a thin-coin crash as an overshoot, while the seller (team, backer,
market maker leaving, exploiter) is informed and not finished. Expected: continued decline over days as the reason
becomes public. Limitation: the BTC filter cannot see alt-market-wide moves while BTC sits still (bars carry only BTC).
"""
import numpy as np
import pandas as pd

NAME = "thin_dump_calm_short"
FAMILY = "other"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "dip buyers and rebound bots buying a coin-specific minute crash in a thin old coin; the seller is a team / backer / departing MM / exploiter with inventory left",
    "why_they_lose": "the seller is informed and sells in several bursts; the reason (unlock, exploit, MM exit, delisting risk) becomes public over days while buyers anchor on the pre-crash price",
    "why_not_arbitraged": "thin books, shorts fear rebound squeezes after a crash, entry only from the next HH:11, capacity far too small for funds",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip plus funding paid by shorts after a crash; needs > 80 bps gross at 3 d",
    "kill_rule": "same-age excess t < 2 at 3 d in the explore, fewer than 10 HL-tradable events a year, or forward mean net < 0 after 20 HL events; our fills being front-run (adverse 60 s markout) retires it",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    v5 = qv.rolling(5, min_periods=5).sum()
    base5 = qv.rolling(DAY, min_periods=DAY).sum().shift(5) / (DAY / 5)       # prior-24 h mean 5-min volume
    base30 = qv.rolling(DAY, min_periods=DAY).sum().shift(DAY).rolling(30 * DAY, min_periods=29 * DAY).mean()
    rel = np.log(bars["close"] / bars["btc_close"])
    ex5 = np.exp(rel - rel.shift(5)) - 1
    pre24 = np.exp(rel.shift(5) - rel.shift(5 + DAY)) - 1                     # move before the burst
    lb = np.log(bars["btc_close"])
    btc_1m_max = lb.diff().abs().rolling(60, min_periods=55).max().shift(5)   # 60 min before the burst
    btc_24h = np.exp(lb - lb.shift(DAY)) - 1
    hit = ((bars["listed_days"] >= 90) & (base30 > 0) & (base30 < 20e6) & (base5 > 0)
           & (v5 >= 30 * base5) & (ex5 <= -0.08) & (pre24 < 0.08)
           & (btc_1m_max <= 0.003) & (btc_24h.abs() <= 0.04))
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
