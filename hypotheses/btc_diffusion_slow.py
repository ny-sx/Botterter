"""BTC -> alt diffusion at the hourly scale (D1, slow version). When BTC moves >= 2 % in 60 minutes and a coin has
moved less than 30 % of that in the same direction, slow alt traders (and alt market makers anchored to their own
order flow) have not yet repriced the coin to the new BTC level. Expected: the laggard catches up over the next
1-12 hours, i.e. its BTC-hedged return follows BTC's direction (the hedge is beta 1, so catching up toward a
typical alt beta >= 1 shows as a positive hedged markout). Who loses: resting alt liquidity priced off stale BTC.
Distinct from the lead_lag scanner (5m, forward ledger): this is a 60m trigger with 1-12h horizons."""
import numpy as np
import pandas as pd

NAME = "btc_diffusion_slow"
FAMILY = "lead_lag"
HORIZONS = [60, 240, 720]
REFRACTORY_MINUTES = 240
WARMUP_DAYS = 1
CONFIRM = None

BTC_MOVE = 0.02     # |BTC 60m return| at least 2 %
LAG_FRAC = 0.30     # coin moved less than 30 % of BTC's move in BTC's direction


def events(bars: pd.DataFrame) -> pd.DataFrame:
    rb = bars["btc_close"] / bars["btc_close"].shift(60) - 1
    rc = bars["close"] / bars["close"].shift(60) - 1
    d = np.sign(rb)
    hit = (rb.abs() >= BTC_MOVE) & (rc * d < LAG_FRAC * rb.abs())
    return pd.DataFrame({"direction": d[hit]}, index=bars.index[hit])
