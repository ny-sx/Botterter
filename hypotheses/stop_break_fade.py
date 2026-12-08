"""Stop clusters beyond the 24h extreme (F2). When the close breaks the prior 24h high (low) by >= 0.5 % on a burst of
volume (last 15m volume >= 3x its 24h average per 15m), resting stops and breakout entries just beyond the obvious
level fire together. That flow is price-insensitive and one-off: after the burst there is nobody left to buy (sell),
so the move partly reverts over the next hours. Who loses: traders whose stops / breakout orders sit at the obvious
level and get filled at the worst price. Direction = break direction; expected: follow very short, FADE at 4-24h."""
import numpy as np
import pandas as pd

NAME = "stop_break_fade"
FAMILY = "other"
HORIZONS = [15, 60, 240, 720, 1440]
REFRACTORY_MINUTES = 240
WARMUP_DAYS = 2
CONFIRM = None

BREAK = 0.005      # close beyond the prior 24h extreme by at least 0.5 %
VOL_MULT = 3.0     # 15m volume >= 3x the 24h average per 15m


def events(bars: pd.DataFrame) -> pd.DataFrame:
    c = bars["close"]
    hi = bars["high"].rolling(1440, min_periods=1400).max().shift(15)   # 24h extreme ending before the burst window
    lo = bars["low"].rolling(1440, min_periods=1400).min().shift(15)
    v15 = bars["quote_volume"].rolling(15).sum()
    vavg = bars["quote_volume"].rolling(1440, min_periods=1400).sum().shift(15) / 96.0
    burst = v15 >= VOL_MULT * vavg
    up = (c >= hi * (1 + BREAK)) & burst
    dn = (c <= lo * (1 - BREAK)) & burst
    d = pd.Series(0, index=bars.index)
    d[up] = 1
    d[dn] = -1
    d = d[d != 0]
    return pd.DataFrame({"direction": d.astype(int)}, index=d.index)
