"""Hyperliquid funding carry (hand-written pipeline smoke test, family funding_oi).

Hypothesis: when HL funding is extreme, the crowded side pays heavily; taking the other side
collects funding and may also benefit from the crowded positioning unwinding.
Enter when |annualised funding| > entry_apr, exit when it falls below exit_apr or flips sign.
Equal weight 1/max_names per position, at most max_names concurrent positions (largest |apr| first).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.backtest.data import MarketData
from botterter.strategy import Strategy


class FundingCarry(Strategy):
    NAME = "funding_carry"
    FAMILY = "funding_oi"
    TIMEFRAME = "1h"
    PARAM_GRID = {
        "entry_apr": [0.5, 1.0, 2.0],   # 50% / 100% / 200% annualised
        "exit_apr": [0.1, 0.3],
        "smooth": [1, 8],               # bars of averaging on the funding signal
        "max_names": [5],
    }
    LOOKBACK_BARS = 24

    def weights(self, md: MarketData) -> pd.DataFrame:
        p = self.params
        apr = md.funding_rate_hourly() * 24 * 365
        a = apr.rolling(int(p["smooth"]), min_periods=1).mean().to_numpy()
        n, m = a.shape
        state = np.zeros(m)
        out = np.zeros((n, m))
        k = int(p["max_names"])
        for t in range(n):
            row = a[t]
            valid = ~np.isnan(row)
            mag = np.where(valid, np.abs(row), 0.0)
            sgn = np.sign(np.where(valid, row, 0.0))
            # exits: weak signal, sign flip, or missing data
            exit_ = (state != 0) & ((mag < p["exit_apr"]) | (sgn == state) | ~valid)
            state[exit_] = 0
            # entries: take the side that RECEIVES funding (short when longs pay)
            enter = (state == 0) & (mag > p["entry_apr"])
            state[enter] = -sgn[enter]
            active = np.flatnonzero(state)
            if len(active) > k:  # keep the k strongest
                keep = active[np.argsort(-mag[active])[:k]]
                state[np.setdiff1d(active, keep)] = 0
            out[t] = state / k
        return pd.DataFrame(out, index=md.index, columns=md.close.columns)
