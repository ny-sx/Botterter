r"""P8: a smooth, burst-free markup in a thin old coin (tape painted by a market maker / team) is distributed; short 7 d.

Event: an old (>= 90 d) coin trading < $20M/day on Binance (mean of the prior 30 days) rises >= 40 % vs BTC over 7 days
with no burst: no 60-minute move vs BTC above +/- 6 % at any time in those 7 days, and at least 5 of the 7 days up vs
BTC (a staircase). Thresholds from the mechanism, not from data: 40 % / 7 d is a markup large enough to attract
momentum screens; 6 % per hour excludes P3 / P6 pump bursts (which are a different, already tested footprint).

Counterparty: momentum chasers and trend screens that buy a steady "organic-looking" uptrend. In a thin, low-float coin
a steady staircase without volume bursts is the footprint of a market maker or team marking the price up (each step
small enough not to trigger alerts) to distribute inventory later, as in low-float token markups. Expected: the coin
gives the markup back once the painter stops supporting the bid.

Competing hypothesis (stated before exploring): information discreteness (Da-Gurun-Warachka, our `xs_frog_in_pan`,
follow t 2.80 among liquid coins) predicts that smooth rises CONTINUE. The pre-registered side is the short (the
counterparty story); a strong follow result would support frog-in-pan in thin coins instead and is recorded as such.
"""
import numpy as np
import pandas as pd

NAME = "smooth_markup_short"
FAMILY = "other"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 30 * 1440
WARMUP_DAYS = 38
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "momentum chasers and trend screens buying a steady uptrend in a thin, low-float coin whose bid is held up by a market maker or team",
    "why_they_lose": "the rise is supported inventory, not new holders; once the painter stops bidding and distributes, there is no demand at the marked-up price",
    "why_not_arbitraged": "shorting a steady uptrend in a thin coin is squeeze-prone and borrow is scarce; the footprint is visible only on slow data; capacity is tiny",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip plus 7 d of funding (longs usually pay in markups, which helps the short); needs > 100 bps gross at 7 d",
    "kill_rule": "same-age excess t < 2 at 7 d in the explore, fewer than 10 HL-tradable events a year, or forward mean net < 0 after 20 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    base30 = qv.rolling(DAY, min_periods=DAY).sum().shift(7 * DAY).rolling(30 * DAY, min_periods=29 * DAY).mean()
    rel = np.log(bars["close"] / bars["btc_close"])
    r7 = np.exp(rel - rel.shift(7 * DAY)) - 1
    h1 = (rel - rel.shift(60)).abs()
    max_h1 = h1.rolling(7 * DAY, min_periods=7 * DAY - 60).max()
    up_days = sum(((rel.shift(k * DAY) - rel.shift((k + 1) * DAY)) > 0).astype(int) for k in range(7))
    hit = ((bars["listed_days"] >= 90) & (base30 > 0) & (base30 < 20e6)
           & (r7 >= 0.40) & (max_h1 <= np.log(1.06)) & (up_days >= 5))
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
