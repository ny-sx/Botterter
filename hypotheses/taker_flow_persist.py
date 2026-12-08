"""Order-flow persistence (C3). Large parent orders are worked over time (TWAP, iceberg). A 30-minute window where takers
bought >= 65 % (sold >= 65 %) of quote volume on >= 2x normal volume is a footprint of such a parent order; it is
likely to continue, and its price impact to keep building. Who loses: liquidity providers / mean-reverters who sell
into an informed or persistent buyer. Direction = taker side; expected: FOLLOW at 15-240m."""
import numpy as np
import pandas as pd

NAME = "taker_flow_persist"
FAMILY = "other"
HORIZONS = [15, 60, 240]
REFRACTORY_MINUTES = 120
WARMUP_DAYS = 2
CONFIRM = None

SHARE = 0.65
VOL_MULT = 2.0


def events(bars: pd.DataFrame) -> pd.DataFrame:
    qv = bars["quote_volume"].rolling(30).sum()
    tb = bars["taker_buy_quote_volume"].rolling(30).sum()
    share = tb / qv
    vavg = bars["quote_volume"].rolling(1440, min_periods=1400).sum().shift(30) / 48.0
    big = qv >= VOL_MULT * vavg
    up = big & (share >= SHARE)
    dn = big & (share <= 1 - SHARE)
    d = pd.Series(0, index=bars.index)
    d[up] = 1
    d[dn] = -1
    d = d[d != 0]
    return pd.DataFrame({"direction": d.astype(int)}, index=d.index)
