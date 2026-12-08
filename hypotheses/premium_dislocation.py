"""Premium dislocation (F4). When the perp's premium over the index sits >= 3 sd above (below) its own trailing 7-day
distribution, one-sided leverage demand has pushed the perp away from spot. Arbitrageurs (cash-and-carry desks)
and funding pull it back, and the price move made by the leveraged crowd partly reverts. Who loses: late leveraged
longs (shorts) who pay up for immediacy at the extreme. Direction = sign of the premium deviation (perp rich = +1);
expected: FADE at 15-240m."""
import numpy as np
import pandas as pd

NAME = "premium_dislocation"
FAMILY = "funding_oi"
HORIZONS = [15, 60, 240, 720]
REFRACTORY_MINUTES = 240
WARMUP_DAYS = 8
CONFIRM = None

Z = 3.0
WIN = 7 * 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    p = bars["premium"].rolling(5, min_periods=3).mean()          # smooth 1m noise
    mu = p.rolling(WIN, min_periods=WIN // 2).mean().shift(1)
    sd = p.rolling(WIN, min_periods=WIN // 2).std().shift(1)
    z = (p - mu) / sd
    hit = (z.abs() >= Z) & (sd > 0)
    d = np.sign(z[hit]).astype(int)
    return pd.DataFrame({"direction": d}, index=d.index)
