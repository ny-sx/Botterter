"""Underreaction on quiet volume (B2). A large 24h move (>= 3 sd of the coin's own 24h moves over the past 30 days,
measured against BTC) on BELOW-median volume is information being absorbed slowly, not a retail attention spike: few
traders have reacted yet, so the move continues as others catch up. (Loud-volume spikes tend to revert, see B1.)
Who loses: slow traders who reprice late. Checked once per hour at HH:59; direction = sign of the move;
expected: FOLLOW at 24h."""
import numpy as np
import pandas as pd

NAME = "quiet_momentum"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 32
CONFIRM = None

Z = 3.0


def events(bars: pd.DataFrame) -> pd.DataFrame:
    rel = np.log(bars["close"]) - np.log(bars["btc_close"])
    h = bars.index.minute == 59
    relh = rel[h]                                   # hourly samples at HH:59 closes
    volh = bars["quote_volume"].rolling(60).sum()[h]
    r24 = relh - relh.shift(24)
    sd = r24.rolling(720, min_periods=600).std().shift(1)
    v24 = volh.rolling(24).sum()
    vmed = v24.rolling(720, min_periods=600).median().shift(1)
    hit = (r24.abs() >= Z * sd) & (v24 < vmed)
    d = np.sign(r24[hit]).astype(int)
    return pd.DataFrame({"direction": d}, index=d.index)
