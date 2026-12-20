"""Index CFD dip buying: long an equity index CFD after RSI(14) falls below a level, kept a few days, inverse-volatility
sized across nine index CFDs. Long only.

Classic method: short-term mean reversion in equity indices (Connors-style "buy the pullback"): when a widely watched
index is oversold on the daily RSI, discretionary and systematic dip buyers, buyback flow and short covering tend to
lift it over the following days; rallies do not reverse the same way (indices drift up), so only the long side is used.
The rule-sweep portfolio lead (2026-12-20: rsi_14_contra / bollinger / cci contrarian on the index basket, D1, 5 days,
t +3.8, q 0.02) points the same way, but its long/short form loses on the short leg in absolute terms after 2021
(research/fx/idxrev.py), so this strategy keeps the long leg only.
What the AI adds: breadth (nine indices in one basket, no single chart decides) and inverse-volatility sizing, so a
calm index and a wild one carry the same risk; sum |w| = the volatility-weighted share of indices that are in a dip
(more indices oversold at once = more conviction).
Why the edge must beat the swap: holding an index CFD long at XM Standard pays ~2.5 bps a day, about the whole index
drift (always long nets Sharpe ~0.07 in research), so the strategy holds only after dips (~6-9 bps a day gross then).
Research measurement (2011-2025 view, spreads floored and x1.5, XM long swaps): rsi<35 hold 5 Sharpe +0.33,
4 of 5 three-year eras positive (2020-2022 -0.20). Grid chosen before any gate run (textbook RSI levels 30 / 35 / 40,
one or two trading weeks).
Universe rule (before testing): the index CFDs with long D1 history whose XM Standard spread is <= 8 bps (HK50Cash,
17 bps, left out).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.fx import indicators as ta
from botterter.fx.strategy import FxBars, FxStrategy


class IndexDipBuy(FxStrategy):
    """Long each index CFD for `hold` days after its RSI(14) closes below `level`; weights = inverse 60-day volatility
    shares of the whole basket, so sum |w| is the risk share of indices currently in a dip."""
    SYMBOLS = ["US500Cash", "US100Cash", "US30Cash", "GER40Cash", "UK100Cash", "FRA40Cash", "EU50Cash", "JP225Cash",
               "AUS200Cash"]
    TIMEFRAME = "D1"
    LOOKBACK = 400                   # RSI 14 (Wilder) forgets its start within ~10x; vol 60; hold <= 10
    FAMILY = "fx_reversion"
    PARAMS = {"level": 35, "hold": 5}
    PARAM_GRID = {"level": [30, 35, 40], "hold": [5, 10]}

    def weights(self, bars: FxBars) -> pd.DataFrame:
        c = bars.close
        entry = (ta.rsi(c, 14) < self.params["level"]).astype(float).where(c.notna(), 0.0)
        pos = ta.hold(entry, self.params["hold"])
        inv = 1.0 / ta.realized_vol(c, 60).replace(0.0, np.nan)
        share = inv.div(inv.sum(axis=1), axis=0)            # inverse-vol share of every index with a vol estimate
        return (pos * share).fillna(0.0)
