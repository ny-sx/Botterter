"""Time-series momentum on BTC and ETH perps (family other / trend).

Hypothesis: the majors trend over 1-7 day horizons. Information diffuses slowly, and systematic trend
followers and leverage-driven flows (liquidations, funding-chasing) extend moves, so the sign of the
trailing `lookback`-hour return predicts the next day's return. Hold sign(past return) * 0.5 in each of
BTC and ETH (two names, each above the $10 live minimum at $25 per bot).
Research check (2026-12-06, research/chk_tsmom.py, gross, 1-bar delay, 6 majors): L24/H24 +33 bps per
day (t~1.95, both halves +34/+31, 5 of 6 coins positive); L168/H72 +85 bps per 3 days (t~2.0).

Other side: mean-reversion traders and liquidity providers who fade moves, and late hedgers who must
trade with the trend. Costs are low (BTC/ETH spreads ~1 bps), and a position only changes on sign flips.
Risk: choppy regimes whipsaw; the sample (~200d) contains one big decline, which flatters the short side.

Signal is evaluated every `hold` hours on a fixed UTC clock and held until the next evaluation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.backtest.data import MarketData
from botterter.strategy import Strategy


class TsmomMajors(Strategy):
    NAME = "tsmom_majors"
    FAMILY = "other"
    TIMEFRAME = "1h"
    PARAM_GRID = {
        "lookback": [24, 72, 168],  # hours of trailing return
        "hold": [24, 72],           # re-evaluation period in hours
    }
    LOOKBACK_BARS = 168
    NAMES = ("BTC", "ETH")
    W = 0.5

    def weights(self, md: MarketData) -> pd.DataFrame:
        p = self.params
        cols = md.close.columns
        lp = np.log(md.close)
        sig = np.sign(lp - lp.shift(int(p["lookback"])))
        hold = int(p["hold"])
        epoch = pd.Timestamp("1970-01-01", tz="UTC")
        hours = np.asarray((md.index - epoch) // pd.Timedelta(hours=1), dtype=np.int64)
        rebal = pd.Series((hours % hold) == 0, index=md.index)
        out = pd.DataFrame(0.0, index=md.index, columns=cols)
        for s in self.NAMES:
            if s not in cols:
                continue
            w = (sig[s] * self.W).where(rebal).ffill().fillna(0.0)
            w = w.where(md.close[s].notna(), 0.0)
            out[s] = w
        return out
