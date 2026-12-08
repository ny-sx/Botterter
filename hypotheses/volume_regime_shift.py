"""Attention / narrative regime shift (new mechanism A1). When a coin's 3-day quote volume is >= 4x its average
3-day volume over the prior 30 days, new participants and a new narrative have arrived. Information about the
narrative diffuses slowly (investors and funds take days to notice, size and buy), so the 3-day move continues.
Expected: follow the 3-day hedged move over the next 24 h. Who loses: holders who sell into the new demand too
early / shorts anchored to the old regime. Differs from volume_spike (1h spike, 4-24h fade) by scale: a multi-day
regime change, not a burst."""
import numpy as np
import pandas as pd

NAME = "volume_regime_shift"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 3 * 1440
WARMUP_DAYS = 34
CONFIRM = None

RATIO = 4.0
W3 = 3 * 1440
W30 = 30 * 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    qv = bars["quote_volume"].fillna(0.0)
    v3 = qv.rolling(W3, min_periods=W3 // 2).sum()
    base = qv.shift(W3).rolling(W30, min_periods=W30 // 2).sum() / 10.0
    r = (bars["close"] / bars["close"].shift(W3)) - (bars["btc_close"] / bars["btc_close"].shift(W3))
    hit = (v3 >= RATIO * base) & (base > 0) & (r.abs() >= 0.05)
    return pd.DataFrame({"direction": np.sign(r[hit])}, index=bars.index[hit])
