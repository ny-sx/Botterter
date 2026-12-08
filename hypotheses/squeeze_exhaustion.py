"""Squeeze / forced-closing exhaustion at the 4h scale (F1, slower). A >= 5 % 4-hour move versus BTC while open
interest (coins) falls >= 5 % means the move was driven by positions being CLOSED (short squeeze on the way up,
long liquidations on the way down), not by new conviction. Forced closers are price-insensitive and once they
are flushed nobody is left to push the price: expected partial reversal over 4-24 h. Who loses: squeezed shorts /
liquidated longs and late momentum chasers buying the squeeze. Differs from liq_overshoot (15m cascades, faded
at 15m-4h, t 2.3): this is the slower, larger squeeze, measured 4-24h after it."""
import numpy as np
import pandas as pd

NAME = "squeeze_exhaustion"
FAMILY = "funding_oi"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 720
WARMUP_DAYS = 1
CONFIRM = None

MOVE = 0.05         # |4h return vs BTC| at least 5 %
OI_DROP = 0.05      # OI (coins) down at least 5 % over the same 4 hours


def events(bars: pd.DataFrame) -> pd.DataFrame:
    r = (bars["close"] / bars["close"].shift(240)) - (bars["btc_close"] / bars["btc_close"].shift(240))
    oi = bars["oi"] / bars["oi"].shift(240) - 1
    hit = (r.abs() >= MOVE) & (oi <= -OI_DROP)
    return pd.DataFrame({"direction": np.sign(r[hit])}, index=bars.index[hit])
