"""Concentrated "fade the pump": short the 2 biggest trailing winners, hedged with a BTC long (family other / reversal).

Hypothesis: the PnL of xs_reversal_3d came almost entirely from its short leg (fading the top-quintile
72h winners). Altcoins that pumped hardest over the last 1-5 days are crowded with late momentum
longs (often visible as oi_surge "new longs, OI up, price up" hits, e.g. candidate 138 XTEN). They
underperform BTC over the next 1-3 days as those longs take profit or get liquidated. Shorting only
the top-2 winners (0.5 each) against a 1.0 BTC long isolates that leg and keeps each position above the
$10 live minimum at $25 per bot, which a 38-name basket cannot do.
Research check (2026-12-06, research/chk_fade_topk.py, gross, 1-bar delay): short top-2 vs BTC,
L72/H24 +113 bps per hold (t~2.0), L24/H72 +235 bps (t~1.5), positive in both halves of the sample.

Other side: late momentum chasers and leveraged longs in freshly pumped small caps.
Risk: squeezes. A single name can keep running (short tail risk), and the BTC hedge leaves residual
alt-vs-BTC beta (alts fell vs BTC in Oct-Dec, which flatters this backtest). Survivorship bias also
helps shorts less than longs here, but the universe is still today's survivors.

Rebalance every `hold` hours on a fixed UTC clock. BTC is never a short candidate.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.backtest.data import MarketData
from botterter.strategy import Strategy


class FadePumpTop2(Strategy):
    NAME = "fade_pump_top2"
    FAMILY = "other"
    TIMEFRAME = "1h"
    PARAM_GRID = {
        "lookback": [24, 72, 120],  # hours of trailing return used to rank winners
        "hold": [24, 72],           # rebalance period in hours
    }
    LOOKBACK_BARS = 120
    MIN_NAMES = 20
    K = 2
    SHORT_W = 0.5
    HEDGE = "BTC"

    def weights(self, md: MarketData) -> pd.DataFrame:
        p = self.params
        cols = md.close.columns
        lp = np.log(md.close)
        sig = lp - lp.shift(int(p["lookback"]))
        hold = int(p["hold"])
        epoch = pd.Timestamp("1970-01-01", tz="UTC")
        hours = np.asarray((md.index - epoch) // pd.Timedelta(hours=1), dtype=np.int64)
        rebal = (hours % hold) == 0
        a = sig.to_numpy()
        valid_px = md.close.notna().to_numpy()
        n, m = a.shape
        hidx = int(np.flatnonzero(cols == self.HEDGE)[0])
        out = np.zeros((n, m))
        cur = np.zeros(m)
        for t in range(n):
            row = a[t].copy()
            row[hidx] = np.nan  # BTC is the hedge, never a short candidate
            valid = ~np.isnan(row)
            if rebal[t]:
                cur = np.zeros(m)
                if valid.sum() >= self.MIN_NAMES and valid_px[t, hidx]:
                    idx = np.flatnonzero(valid)
                    top = idx[np.argsort(-row[idx], kind="stable")[: self.K]]
                    cur[top] = -self.SHORT_W
                    cur[hidx] = self.SHORT_W * self.K
            # drop a short whose price disappears; keep the hedge only while some short is on
            cur = np.where(valid_px[t] | (cur == 0), cur, 0.0)
            if not (cur < 0).any():
                cur[hidx] = 0.0
            else:
                cur[hidx] = -cur[cur < 0].sum()
            out[t] = cur
        return pd.DataFrame(out, index=md.index, columns=cols)
