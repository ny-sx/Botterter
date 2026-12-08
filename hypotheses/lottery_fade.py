"""Lottery demand (new mechanism B4). A coin up >= 15 % versus BTC within 24 hours becomes a "lottery ticket":
retail traders with a preference for skewed payoffs buy it at any price (MAX effect in equities), pushing it above
fair value; the excess demand fades over the next day. Expected: fade the up-move over 4-24 h. Up-moves only (the
mechanism is demand for upside). Who loses: lottery-seeking retail buyers. Differs from xs_reversal_3d (cross-
sectional 72h ranks) and volume_spike (1h spike): an absolute 24h jump, per coin."""
import numpy as np
import pandas as pd

NAME = "lottery_fade"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 2
CONFIRM = None

JUMP = 0.15


def events(bars: pd.DataFrame) -> pd.DataFrame:
    r = (bars["close"] / bars["close"].shift(1440)) - (bars["btc_close"] / bars["btc_close"].shift(1440))
    hit = r >= JUMP
    return pd.DataFrame({"direction": np.sign(r[hit])}, index=bars.index[hit])
