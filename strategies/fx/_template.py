"""TEMPLATE for an FX engine strategy (fx/engine.py; files starting with "_" are not traded). Copy to
strategies/fx/<name>.py; the file name is the strategy's name, and every change to the file is a new version that
starts afresh (its loss limit and evaluation restart).

What a strategy says: WHAT to hold, never how much money.
- SYMBOLS: canonical names as `botterter fx symbols` lists them (XM's names without account suffixes: EURUSD, GOLD,
  US500Cash, ...). A symbol the broker does not list disables the strategy.
- TIMEFRAME: one of M5, M15, M30, H1, H4, D1. The engine calls weights() right after each bar of it closes
  (server clock; D1 closes at the server's midnight = 17:00 New York).
- LOOKBACK: how many closed bars weights() gets (2 .. 5000).
- EXTRA_TIMEFRAMES (optional): other timeframes the strategy reads -> their lookback, at most 3, e.g. {"D1": 200}
  for a D1 trend filter on an H1 entry. In weights(): `d1 = bars.tf_bars("D1").close`, and put any D1 value on the
  H1 rows with `bars.align(series_or_frame, "D1")` (row t sees only D1 bars closed by the close of bar t). Never
  reindex another timeframe by hand: that can look ahead.
- weights(bars) -> DataFrame, index = bars.index (bar open time, UTC ms), columns = a subset of SYMBOLS: signed,
  UNLEVERED exposure (notional / the strategy's capital). Only the last row is traded. Row t may use bars up to the
  close of bar t (the engine passes closed bars only; the FX gate will check the rule on history). NaN = 0 (flat).
- sum |w| is the strategy's CONVICTION: 1 = its full Kelly size, 0.3 = 30 % of it (capped at 1). Size by signal
  strength, scale in, or add to a losing position (bounded: a fixed number of adds and a stop) by changing it; the
  RELATIVE weights say how the book is split between symbols.

- FAMILY: one of fx_trend, fx_reversion, fx_carry, fx_session, fx_pattern, fx_pairs, fx_event, fx_ml, fx_other. The
  FX gate's deflated Sharpe counts every earlier trial of the family.
- PARAMS: the values the strategy trades before the gate. PARAM_GRID (optional, at most 24 combinations): the values
  the gate's walk-forward chooses from (each window trades the best on everything before it); keep it small, every
  combination is a trial.

The FX gate (`botterter fx backtest strategies/fx/<name>.py [--dry-run]`, fx/gate.py) judges one file version on
~12 years of Dukascopy history with XM-like spreads and swaps, costs x2 and the newest year held out. Use H1, H4 or D1:
M5 .. M30 have minute history since 2024 only, too short for the gate's 3 years.

What the engine does with it: the allocator gives the strategy a Kelly multiplier from its Sharpe (a version that
passed the FX gate: its out-of-sample Sharpe x sharpe_haircut with the gate's params; a never-gated file: the probe
Sharpe of config/fx_risk_limits.yaml, on DEMO; a version the gate failed is not traded) and the current volatility of
what it holds, then the account caps; targets of all strategies are netted per symbol.
Around high-importance economic releases the engine takes the symbols of that currency toward flat by itself
(config/fx_risk_limits.yaml event_*): a strategy does not need its own news filter, and its targets come back after
the window.

bars (fx/strategy.py FxBars): .open .high .low .close .spread .volume (wide DataFrames: index = bar open UTC ms,
columns = symbols; MT5 bars are BID prices; spread = the bar's ask - bid in price units; volume = tick volume, use it
only relative to its own average), .returns(), .hour_utc().

Build on long-used technical methods (human decision 2026-12-18) with fx/indicators.py (`from botterter.fx import
indicators as ta`: moving averages, MACD, RSI, stochastic, ADX, Ichimoku, Bollinger / Keltner, Donchian, parabolic
SAR, supertrend, Heikin-ashi, swings / trendlines / triangles / head-and-shoulders / double tops, Fibonacci, pivots,
candlesticks, divergence, sessions and fixes, currency strength, pairs z-scores; all causal and tested). The edge you
add is the combination: the higher timeframe's direction, the volatility regime, a second confirmation, conviction
from trend strength, the same rule on several instruments.

LOOKBACK must rebuild your last row: the FX gate recomputes it from LOOKBACK bars only and fails a strategy whose
weights then differ. Recursive indicators (ema, rsi, atr, adx, macd, SAR, supertrend, Heikin-ashi) need >= 10x their
longest period; positions held "until something happens" must be bounded (ta.hold(signal, n), ta.bars_since) so that
LOOKBACK bars contain the whole story.

Several timeframes: EXTRA_TIMEFRAMES = {"D1": 300} and in weights()
    d1 = bars.tf_bars("D1")
    up = bars.align(ta.supertrend(d1.high, d1.low, d1.close).direction, "D1")   # the D1 trend on H1 rows
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.fx import indicators as ta
from botterter.fx.strategy import FxBars, FxStrategy


class Template(FxStrategy):
    """Pullback in a trend: the 50 / 200 EMA gives the direction, RSI(14) crossing back through 50 in that direction
    is the entry, held `hold` bars; ADX sets the conviction."""
    SYMBOLS = ["EURUSD"]
    TIMEFRAME = "H1"
    LOOKBACK = 2000                  # EMA 200 forgets its start within ~10x its length
    FAMILY = "fx_trend"
    PARAMS = {"hold": 24}
    PARAM_GRID = {"hold": [12, 24, 48]}

    def weights(self, bars: FxBars) -> pd.DataFrame:
        c = bars.close
        trend = np.sign(ta.ema(c, 50) - ta.ema(c, 200))         # +1 up, -1 down
        cross = ta.crossover(ta.rsi(c, 14), 50)
        entry = cross.where(cross == trend, 0.0)                 # only in the trend's direction
        pos = ta.hold(entry, self.params["hold"])                # bounded hold: LOOKBACK rebuilds it
        conviction = (ta.adx(bars.high, bars.low, c, 14).adx / 40).clip(0.25, 1.0)   # a stronger trend, more size
        return pos * conviction / len(self.SYMBOLS)
