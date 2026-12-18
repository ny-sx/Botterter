"""TEMPLATE for an FX engine strategy (fx/engine.py; files starting with "_" are not traded). Copy to
strategies/fx/<name>.py; the file name is the strategy's name, and every change to the file is a new version that
starts afresh (its loss limit and evaluation restart).

What a strategy says: WHAT to hold, never how much money.
- SYMBOLS: canonical names as `botterter fx symbols` lists them (XM's names without account suffixes: EURUSD, GOLD,
  US500Cash, ...). A symbol the broker does not list disables the strategy.
- TIMEFRAME: one of M5, M15, M30, H1, H4, D1. The engine calls weights() right after each bar of it closes
  (server clock; D1 closes at the server's midnight = 17:00 New York).
- LOOKBACK: how many closed bars weights() gets (2 .. 5000).
- weights(bars) -> DataFrame, index = bars.index (bar open time, UTC ms), columns = a subset of SYMBOLS: signed,
  UNLEVERED exposure (notional / the strategy's capital). Only the last row is traded. Row t may use bars up to the
  close of bar t (the engine passes closed bars only; the FX gate will check the rule on history). NaN = 0 (flat).
- sum |w| is the strategy's CONVICTION: 1 = its full Kelly size, 0.3 = 30 % of it (capped at 1). Size by signal
  strength, scale in, or add to a losing position (bounded: a fixed number of adds and a stop) by changing it; the
  RELATIVE weights say how the book is split between symbols.

What the engine does with it: the allocator gives the strategy a Kelly multiplier from its Sharpe (the FX gate's,
haircut; until the gate exists every strategy trades on DEMO at the probe Sharpe of config/fx_risk_limits.yaml) and
the current volatility of what it holds, then the account caps; targets of all strategies are netted per symbol.

bars (fx/strategy.py FxBars): .open .high .low .close .spread (wide DataFrames: index = bar open UTC ms, columns =
symbols; MT5 bars are BID prices; spread = the bar's ask - bid in price units), .returns(), .hour_utc().
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.fx.strategy import FxBars, FxStrategy


class Template(FxStrategy):
    SYMBOLS = ["EURUSD"]
    TIMEFRAME = "H1"
    LOOKBACK = 100
    PARAMS = {"n": 24}

    def weights(self, bars: FxBars) -> pd.DataFrame:
        c = bars.close
        return np.sign(c / c.shift(self.params["n"]) - 1) / len(self.SYMBOLS)
