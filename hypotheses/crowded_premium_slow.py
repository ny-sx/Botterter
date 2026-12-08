"""Slow crowding via sustained premium (C1 at a multi-day scale). If the perp premium has averaged >= 5 bps (or
<= -5 bps) for 3 days, one side has been paying elevated funding (~0.05 %/8h, ~55 % APR) for days, yet the coin has
NOT moved in that side's favour versus BTC over the same 3 days. The crowd is paying to hold a losing position and
eventually capitulates. Expected: price moves against the crowd over the next 12-24 h (fade). Who loses: the
persistent crowded side (typically leveraged retail longs). Differs from premium_dislocation (fast 7d-z extremes,
15-240m) and funding_carry (no price condition, hourly rebalancing): multi-day persistence + unrewarded crowd."""
import numpy as np
import pandas as pd

NAME = "crowded_premium_slow"
FAMILY = "funding_oi"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 4
CONFIRM = None

PREM = 0.0005       # 3-day mean premium at least 5 bps in absolute value
WIN = 3 * 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    p = bars["premium"].rolling(WIN, min_periods=WIN // 2).mean()
    r = (bars["close"] / bars["close"].shift(WIN)) - (bars["btc_close"] / bars["btc_close"].shift(WIN))
    d = np.sign(p)
    hit = (p.abs() >= PREM) & (r * d <= 0)
    return pd.DataFrame({"direction": d[hit]}, index=bars.index[hit])
