"""Leveraged chase (C1/C4 at the daily scale). A >= 10 % 24h move versus BTC accompanied by +20 % open interest
(coins) and a perp premium on the same side means new leveraged positions piled in after the move, with the perp
leading spot. That crowd pays funding and has stops/liquidations close by; when the move stalls they unwind.
Expected: fade over 4-24 h. Who loses: late leveraged momentum chasers (mostly retail). Differs from oi_buildup_break
(OI build-up BEFORE a break, followed) and squeeze_exhaustion (OI falling): here OI rises WITH the move."""
import numpy as np
import pandas as pd

NAME = "leveraged_chase"
FAMILY = "funding_oi"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 2
CONFIRM = None

MOVE = 0.10         # |24h return vs BTC| at least 10 %
OI_UP = 0.20        # OI (coins) up at least 20 % over 24h


def events(bars: pd.DataFrame) -> pd.DataFrame:
    r = (bars["close"] / bars["close"].shift(1440)) - (bars["btc_close"] / bars["btc_close"].shift(1440))
    oi = bars["oi"] / bars["oi"].shift(1440) - 1
    prem = bars["premium"].rolling(60, min_periods=30).mean()
    d = np.sign(r)
    hit = (r.abs() >= MOVE) & (oi >= OI_UP) & (np.sign(prem) == d)
    return pd.DataFrame({"direction": d[hit]}, index=bars.index[hit])
