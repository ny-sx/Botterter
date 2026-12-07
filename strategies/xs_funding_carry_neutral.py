"""Market-neutral cross-sectional funding carry on Hyperliquid (family funding_oi).

Hypothesis: coins whose HL funding is persistently the highest are crowded with leveraged longs who
pay to keep exposure; the lowest-funding coins are crowded shorts (or receive funding). Shorting the
top quantile and buying the bottom quantile, dollar-neutral, collects the funding spread while the
market beta largely cancels. That beta was what sank the directional `funding_carry` (-42% DD).
Research check (2026-12-06, 64 coins, ~200d): the long-short funding spread is ~0.39 APR and earns
~9 bps/day in funding; the price leg is noise (|t|<1).

Other side: leveraged retail directional traders on HL who pay hourly funding for exposure, plus
HL-specific crowding that CEX arbitrage does not fully close because HL capital is siloed.

Signal: rolling mean of the settled HL hourly funding rate over `smooth` bars. Rebalance every `hold`
hours, on a fixed UTC clock so truncated data gives identical weights. Each leg has gross 0.5 and is
equal-weighted.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.backtest.data import MarketData
from botterter.strategy import Strategy


class XsFundingCarryNeutral(Strategy):
    NAME = "xs_funding_carry_neutral"
    FAMILY = "funding_oi"
    TIMEFRAME = "1h"
    PARAM_GRID = {
        "smooth": [8, 24, 72],   # bars of funding averaging
        "hold": [24, 72],        # rebalance period in hours
        "q": [0.2],              # quantile per leg
    }
    LOOKBACK_BARS = 72
    MIN_NAMES = 10

    def weights(self, md: MarketData) -> pd.DataFrame:
        p = self.params
        fr = md.funding_rate_hourly()
        sig = fr.rolling(int(p["smooth"]), min_periods=int(p["smooth"])).mean()
        sig = sig.where(md.close.notna())
        hold = int(p["hold"])
        epoch = pd.Timestamp("1970-01-01", tz="UTC")
        hours = np.asarray((md.index - epoch) // pd.Timedelta(hours=1), dtype=np.int64)
        rebal = (hours % hold) == 0
        a = sig.to_numpy()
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
                    cur[order[:k]] = 0.5 / k      # lowest funding: long (receive / pay least)
                    cur[order[-k:]] = -0.5 / k    # highest funding: short (receive)
            # drop names that lose data between rebalances
            cur = np.where(valid | (cur == 0), cur, 0.0)
            out[t] = cur
        return pd.DataFrame(out, index=md.index, columns=md.close.columns)
