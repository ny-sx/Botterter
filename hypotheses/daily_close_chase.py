"""Daily-candle chasers (S1 intraday seasonality, a structural flow). Many traders only look at daily candles,
which close at 00:00 UTC. A UTC day that closes >= 7 % up (down) versus BTC near its high (low) — close in the top
(bottom) 10 % of the day's range — prints a "breakout candle" that these traders buy (sell) after the close.
Expected: follow over the next 4-24 h. Who loses: liquidity providers / mean-reverters facing the after-close
flow. Event only at the 23:59 bar (decision at the day's close)."""
import numpy as np
import pandas as pd

NAME = "daily_close_chase"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 2
CONFIRM = None

MOVE = 0.07
NEAR = 0.10


def events(bars: pd.DataFrame) -> pd.DataFrame:
    hi = bars["high"].rolling(1440, min_periods=1400).max()
    lo = bars["low"].rolling(1440, min_periods=1400).min()
    c = bars["close"]
    r = (c / c.shift(1440)) - (bars["btc_close"] / bars["btc_close"].shift(1440))
    pos = (c - lo) / (hi - lo)
    last = (bars.index.hour == 23) & (bars.index.minute == 59)
    up = last & (r >= MOVE) & (pos >= 1 - NEAR)
    dn = last & (r <= -MOVE) & (pos <= NEAR)
    hit = up | dn
    return pd.DataFrame({"direction": np.sign(r[hit])}, index=bars.index[hit])
