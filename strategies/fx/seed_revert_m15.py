"""PLUMBING SEED, NO CLAIMED EDGE: a faster book next to seed_trend_h4, so the engine nets two strategies with
different timeframes on the same symbols (EURUSD) on the DEMO account (human decision 2026-12-18: test freely on
demo). Not validated, not a hypothesis; it never goes near real money. Delete or replace it once real strategies
exist.

Rule: M15 mean reversion during the London / New York overlap only (12:00-16:00 UTC, the tightest spreads): fade the
distance from the 32-bar (8 h) mean in units of its standard deviation, capped at +-1; flat outside the window.
"""
from __future__ import annotations

import pandas as pd

from botterter.fx.strategy import FxBars, FxStrategy


class SeedRevertM15(FxStrategy):
    SYMBOLS = ["EURUSD", "EURGBP"]
    TIMEFRAME = "M15"
    LOOKBACK = 200
    PARAMS = {"n": 32, "z_full": 2.0, "hours": (12, 16)}

    def weights(self, bars: FxBars) -> pd.DataFrame:
        c = bars.close.ffill()
        m = c.rolling(self.params["n"]).mean()
        s = c.rolling(self.params["n"]).std()
        w = (-(c - m) / s / self.params["z_full"]).clip(-1, 1) / len(self.SYMBOLS)
        h = bars.hour_utc()
        lo, hi = self.params["hours"]
        on = (h >= lo) & (h < hi)
        return w.where(on, 0.0, axis=0).reindex(columns=self.SYMBOLS)
