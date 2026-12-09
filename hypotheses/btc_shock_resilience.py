"""Relative strength under stress (new mechanism). When BTC falls >= 5 % in 24 hours, most alts fall more (high
beta, forced deleveraging). A coin that instead ROSE >= 5 % versus BTC over the same day has a buyer who does not
care about the market: real demand or news. Once the market-wide selling stops, that demand is still there and the
coin keeps outperforming. Mirror: BTC up >= 5 % in 24 h and the coin fell >= 5 % vs BTC (a seller who does not care,
e.g. unlocks), follow down. Who loses: traders who sell everything (or buy everything) by beta and ignore
coin-specific flow. Expected: follow the hedged move over 4-24 h."""
import numpy as np
import pandas as pd

NAME = "btc_shock_resilience"
FAMILY = "other"
HORIZONS = [240, 720, 1440]
REFRACTORY_MINUTES = 1440
WARMUP_DAYS = 2
CONFIRM = None

W = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    rb = bars["btc_close"] / bars["btc_close"].shift(W) - 1
    r = (bars["close"] / bars["close"].shift(W) - 1) - rb
    up = (rb <= -0.05) & (r >= 0.05)
    dn = (rb >= 0.05) & (r <= -0.05)
    d = pd.Series(np.where(up, 1, np.where(dn, -1, 0)), index=bars.index)
    d = d[d != 0]
    return pd.DataFrame({"direction": d})
