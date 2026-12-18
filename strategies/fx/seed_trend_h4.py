"""PLUMBING SEED, NO CLAIMED EDGE: makes the FX engine trade on the DEMO account so orders, netting, sizing, stops and
the ledger are exercised with real fills (human decision 2026-12-18: test freely on demo). Not validated, not a
hypothesis; it never goes near real money. Delete or replace it once real strategies exist.

Rule: textbook time-series momentum on four FX majors, H4 bars: the sign of the last 30 bars' (~1 week) return,
each symbol 1/4 of the strategy's capital, scaled down when its recent volatility is above its 6-month median (keeps
the four legs comparable in risk).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.fx.strategy import FxBars, FxStrategy


class SeedTrendH4(FxStrategy):
    SYMBOLS = ["EURUSD", "USDJPY", "GBPUSD", "AUDUSD"]
    TIMEFRAME = "H4"
    LOOKBACK = 800
    PARAMS = {"n": 30, "vol_n": 60}

    def weights(self, bars: FxBars) -> pd.DataFrame:
        c = bars.close.ffill()
        mom = np.sign(c / c.shift(self.params["n"]) - 1)
        vol = c.pct_change(fill_method=None).rolling(self.params["vol_n"]).std()
        ref = vol.rolling(len(c), min_periods=self.params["vol_n"]).median()      # expanding median: causal
        damp = (ref / vol).clip(upper=1.0)
        return (mom * damp / len(self.SYMBOLS)).reindex(columns=self.SYMBOLS)
