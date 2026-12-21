"""LAB (forward measurement only, never gated as it stands): fade volatile H4 spikes on FX crosses.

Classic method: Bollinger-band range trading. When a cross closes outside its 20-bar Bollinger band (2 sigma) while
volatility is expanding (ATR(14) / ATR(100) > 1), sell the spike / buy the drop and keep the position one day (6 H4
bars). Crosses (pairs without the dollar: EURGBP, GBPJPY, AUDNZD, ...) have no single macro driver of their own; a sharp
move in a cross is usually one leg's dollar news or a thin-liquidity flow passing through, and market makers' inventory
in crosses is shallower than in the majors, so part of the move comes back within a day or two.

Research (run fx-20261221-220108, research/fx/run4.py, XM H4 bars 2021-12 .. 2025-12, XM Standard measured spreads,
XM swaps from reports/fx_symbols.md):
- first-entry gross +7.7 bps over 6 bars on 21 crosses (t +8, 19 of 21 crosses positive; 2024 only +0.6), the same
  rule on the 7 USD majors +2.8 bps (t +2): the reversion is a cross effect. It peaks at 6-12 bars and is not the
  rollover-spread artefact (the same without entries on the bar that closes at the rollover). On D1 it is weaker.
- this file's form (crosses with XM spread <= 3.5 bps, k 2, hold 6, equal weight): net Sharpe +0.70 at costs x1 but
  about 0 at costs x2 (gross +3.1 %/yr unlevered, spreads 1.1 %, swaps 0.4 %); years 2022 +1.1 %, 2023 +4.8 %,
  2024 -1.5 %, 2025 +2.0 %. The form was the best of 8 looked at (k 2 / 2.5, hold 6 / 12, 12 or 21 crosses).
Why the lab and not the gate: the gate's costs x2 would most likely fail it, and the form was picked after looking, so
only new data can judge it. NOTE for whoever reads a lab alarm: the lab's shadow returns exclude swaps (about 0.4 %/yr
here, about 1 bp per trade); a gate run charges them.
Universe rule: the 21 G10 crosses with XM Standard measured spread <= 3.5 bps (reports/fx_symbols.md, 2026-12-19);
the per-cross gross edge did not depend on the spread (correlation 0.06), so the cut is about cost only.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from botterter.fx import indicators as ta
from botterter.fx.strategy import FxBars, FxStrategy


class CrossSpikeFade(FxStrategy):
    """Each cross: -1 after a close above its Bollinger(20, k) upper band, +1 after a close below the lower band, only
    while ATR(14) / ATR(100) > 1, kept `hold` bars (a new signal renews it); equal weight 1/12 per cross, so sum |w| is
    the share of crosses currently in a spike."""
    SYMBOLS = ["GBPJPY", "EURJPY", "CHFJPY", "EURCAD", "GBPAUD", "EURAUD", "EURNZD", "EURGBP", "GBPCAD", "AUDJPY",
               "GBPNZD", "AUDNZD"]
    TIMEFRAME = "H4"
    LOOKBACK = 1500                  # ATR(100) Wilder forgets its start within ~10x; Bollinger 20; hold <= 6
    FAMILY = "fx_reversion"
    PARAMS = {"k": 2.0, "hold": 6}

    def weights(self, bars: FxBars) -> pd.DataFrame:
        c, k = bars.close, float(self.params["k"])
        bb = ta.bollinger(c, 20, k)
        vr = ta.vol_ratio(bars.high, bars.low, c, 14, 100)
        entry = pd.DataFrame(np.where(c > bb.upper, -1.0, np.where(c < bb.lower, 1.0, 0.0)),
                             index=c.index, columns=c.columns).where(vr > 1, 0.0)
        pos = ta.hold(entry, int(self.params["hold"]))
        return pos / len(self.SYMBOLS)
