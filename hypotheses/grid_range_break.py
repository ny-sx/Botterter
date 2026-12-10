r"""Grid-bot range exit: after a quiet week (prior 7-day high/low range <= 15 %), the first hourly close >= 1 % beyond
that 7-day high (or low) is followed (long an upside break, short a downside break), BTC-hedged, hold 1 day.
Event file, HL coins, entry hourly.

Mechanism (new: grid bots as the liquidity providers of quiet ranges). Retail grid-trading bots (Binance spot and
futures grids are among its most used products; their suggested parameters are fitted on the recent range) post a
ladder of buys below and sells above the price inside a range set from the last days' high and low. Inside the range
they are short volatility: they sell every rally and buy every dip, which keeps quiet ranges quiet. When price leaves the
range they stop: an upside exit leaves them holding no coin (they sold it all on the way up, so no more resting supply),
a downside exit leaves them full of coin bought on the way down (no more resting demand, and their stop-losses sell).
So the resting liquidity that suppressed moves disappears exactly at the range edge, and the move should carry on until
new grids form around the new price.
Who loses: grid-bot users, who sell the breakout early and buy the breakdown (short gamma), and are stopped out beyond
the range.
How it differs from `stop_break_fade` (24 h high/low break by 0.5 % on 3x 15m volume, faded at 15m-24h: gross ~ 0):
this needs a compressed multi-day range (the regime where grids accumulate) and follows the break at 1-3 days; it does
not need a volume spike.
Thresholds before looking: 7 days (168 h of hourly highs/lows, current hour excluded), range <= 15 %, break by >= 1 %
on an hourly close; one event per coin and direction per 3 days.
"""
import numpy as np
import pandas as pd

NAME = "grid_range_break"
FAMILY = "other"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320]
REFRACTORY_MINUTES = 3 * 1440
WARMUP_DAYS = 9
CONFIRM = {"horizon": 1440, "side": "follow"}   # follow = trade in the direction of the range break
MECHANISM = {
    "counterparty": "retail grid-trading bots that sell rallies and buy dips inside the recent range and stop (or are "
                    "stopped out) when price leaves it",
    "why_they_lose": "they are short volatility: they sell all their coin before an upside break and hold a full bag "
                     "after a downside break; the liquidity they provided vanishes at the range edge",
    "why_not_arbitraged": "range breaks are noisy (many fail) and the edge per break is small vs taker costs; funds "
                          "cannot size into many small-coin breaks",
    "cost_budget_bps": "HL taker ~12-25 bps round trip + 1 d funding; needs gross > 40 bps at 1 d",
    "kill_rule": "confirm-year mean <= 0 at 1 d, or 200 forward HL events with mean <= 0",
}
H = 60


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    c = bars["close"].resample("1h").last()
    hi = bars["high"].resample("1h").max()
    lo = bars["low"].resample("1h").min()
    if len(c) < 10 * 24:
        return empty
    hi7 = hi.rolling(168, min_periods=160).max().shift(1)
    lo7 = lo.rolling(168, min_periods=160).min().shift(1)
    quiet = (hi7 / lo7 - 1) <= 0.15
    up = quiet & (c >= hi7 * 1.01)
    dn = quiet & (c <= lo7 * 0.99)
    d = pd.Series(0, index=c.index)
    d[up.fillna(False)] = 1
    d[dn.fillna(False)] = -1
    d = d[d != 0]
    if d.empty:
        return empty
    d.index = d.index + pd.Timedelta(minutes=H - 1)
    d = d[d.index.isin(bars.index)]
    if d.empty:
        return empty
    return pd.DataFrame({"direction": d.astype(int)}, index=d.index)
