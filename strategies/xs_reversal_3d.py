"""Cross-sectional multi-day reversal on Hyperliquid perps (family other / price mean reversion).

Hypothesis: over 2-5 day horizons, altcoin perps overshoot relative to each other. Momentum chasers
and liquidations push the biggest winners too high and the biggest losers too low, and the move
partly reverses. Buying the bottom quantile of trailing `lookback`-hour returns and shorting the top
quantile, dollar-neutral, earns that reversal while market beta cancels.
Research check (2026-12-06, 94 coins, ~200d): the momentum long-short over a 72h lookback and 24h
hold is -22 bps/day (t=-1.46), with the same sign in both halves of the sample. Reversal is the
mirror image, so it is weak but consistent.

Other side: trend/breakout followers and over-levered traders who are forced out at extremes; we
act as a slow liquidity provider to them.

Known bias: survivorship. Coins that collapsed and were delisted are missing from the universe,
which flatters a buy-the-losers leg. Treat a pass with suspicion.

Rebalance every `hold` hours on a fixed UTC clock. Each leg has gross 0.5 and is equal-weighted.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.backtest.data import MarketData
from botterter.strategy import Strategy


class XsReversal3d(Strategy):
    NAME = "xs_reversal_3d"
    FAMILY = "other"
    TIMEFRAME = "1h"
    PARAM_GRID = {
        "lookback": [48, 72, 120],  # hours of trailing return
        "hold": [24, 72],           # rebalance period in hours
        "q": [0.2],
    }
    LOOKBACK_BARS = 120
    MIN_NAMES = 10

    def weights(self, md: MarketData) -> pd.DataFrame:
        p = self.params
        lp = np.log(md.close)
        sig = lp - lp.shift(int(p["lookback"]))
        hold = int(p["hold"])
        epoch = pd.Timestamp("1970-01-01", tz="UTC")
        hours = np.asarray((md.index - epoch) // pd.Timedelta(hours=1), dtype=np.int64)
        rebal = (hours % hold) == 0
        a = sig.to_numpy()
        valid_px = md.close.notna().to_numpy()
        n, m = a.shape
        out = np.zeros((n, m))
        cur = np.zeros(m)
        q = float(p["q"])
        for t in range(n):
            row = a[t]
            valid = ~np.isnan(row)
            if rebal[t]:
                cur = np.zeros(m)
                nv = int(valid.sum())
                if nv >= self.MIN_NAMES:
                    k = max(1, int(np.floor(nv * q)))
                    idx = np.flatnonzero(valid)
                    order = idx[np.argsort(row[idx], kind="stable")]
                    cur[order[:k]] = 0.5 / k      # biggest losers: long
                    cur[order[-k:]] = -0.5 / k    # biggest winners: short
            cur = np.where(valid_px[t] | (cur == 0), cur, 0.0)
            out[t] = cur
        return pd.DataFrame(out, index=md.index, columns=md.close.columns)
