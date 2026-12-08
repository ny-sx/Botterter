"""Funding settlement flows (F3). Before a Binance settlement (00/08/16 UTC) with a large premium, holders of the
paying side close to avoid the payment, pushing the price toward them; right after the settlement they reopen.
So at the settlement minute the price is temporarily depressed (premium > 0: longs paying closed) and rebounds.
Who loses: traders who close/reopen around settlement and pay spread + impact twice. Event at the close of the
bar ending at the settlement time when |premium| >= 0.05 %; direction = sign(premium) (= side that pays and
temporarily closed); expected: FOLLOW at 15-240m (they come back)."""
import numpy as np
import pandas as pd

NAME = "settlement_rebound"
FAMILY = "funding_oi"
HORIZONS = [15, 60, 240]
REFRACTORY_MINUTES = 240
WARMUP_DAYS = 1
CONFIRM = None

PREM = 0.0005


def events(bars: pd.DataFrame) -> pd.DataFrame:
    idx = bars.index
    at = ((idx.hour % 8) == 7) & (idx.minute == 59)
    prem = bars["premium"].rolling(60, min_periods=30).mean()     # average premium over the last hour
    hit = pd.Series(at, index=idx) & (prem.abs() >= PREM)
    d = np.sign(prem[hit]).astype(int)
    return pd.DataFrame({"direction": d}, index=d.index)
