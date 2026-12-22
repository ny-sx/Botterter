"""Bitcoin CFD channel breakout, long only: buy when the daily close leaves the prior 20- (or 55-) day range upward,
keep it 10 or 20 days after the last new breakout, and hold less when Bitcoin is wild.

Classic method: the turtle / Donchian channel breakout. Why it might work here: Bitcoin has no cash flows to anchor a
price, new buyers arrive because the price rose (attention, media, fund inflows), and that demand spreads over weeks;
a new 20- / 55-day high is the moment everybody watching the same chart sees. Downward breakouts do not run the same
way, and holding short fights the long-run rise, so the short side is left out (flat instead).
What is added: conviction = min(1, 40 % / the 30-day annualised volatility), so a quiet breakout is traded at full size
and a frenzied one at a fraction, and flat time, which saves the CFD's long swap (~3.7 bps a night on XM Standard).

Research (view up to 2025-12, XM D1, XM spreads and swaps; research/fx/run5.py, oilbtc.py, btcclean.py): the bars
before 2014-03-03 follow another feed (February 2014 collapses to 84 and jumps +426 % on 2014-03-02), so only 2014-10
onward is quoted: net Sharpe 1.1 .. 1.3 for the four grid points against 0.73 for always long at the same volatility
sizing. Channels 10 .. 100, moving averages 20 .. 200 and holds 5 .. 40 days were looked at and all are positive over
the whole view, so the result is not one lucky setting.
KNOWN WEAKNESS, written before the gate: most of the gain is 2013-2020; from 2021 the Sharpe is ~0.4-0.7 and the gain
beyond holding is not significant (t <= 0.9). One instrument, no breadth. The long side of a market known to have risen
is itself a choice made with hindsight, and the gate's trial count does not include that.
Grid (before any gate run): the two turtle channels and two / four trading weeks.
"""
from __future__ import annotations

import pandas as pd

from botterter.fx import indicators as ta
from botterter.fx.strategy import FxBars, FxStrategy


class BtcBreakout(FxStrategy):
    """Long BTCUSD for `hold` bars after a close above the prior `channel`-day high; size min(1, 40 % / vol30)."""
    SYMBOLS = ["BTCUSD"]
    TIMEFRAME = "D1"
    LOOKBACK = 200                   # channel 55 + hold 20, volatility 30: nothing recursive
    FAMILY = "fx_trend"
    PARAMS = {"channel": 20, "hold": 20}
    PARAM_GRID = {"channel": [20, 55], "hold": [10, 20]}

    def weights(self, bars: FxBars) -> pd.DataFrame:
        c = bars.close
        up = ta.channel_breakout(bars.high, bars.low, c, self.params["channel"]).clip(lower=0.0).fillna(0.0)
        pos = ta.hold(up, self.params["hold"])
        vol = c.pct_change(fill_method=None).rolling(30).std() * 365 ** 0.5
        return (pos * (0.40 / vol.where(vol > 0)).clip(upper=1.0)).fillna(0.0)
