r"""Minute-scale pump-and-dump signature in small coins (new P6, 2026-12-15; UNIVERSE all). Event: a coin listed
>= 90 days with < $20M mean daily quote volume over the prior 30 days makes a 5-minute move of >= +8 % vs BTC on
5-minute quote volume >= 30x its prior-24 h 5-minute average (the textbook coordinated-pump footprint: Kamps &
Kleinberg 2018, La Morgia et al. 2020: a burst of market buys within minutes of a signal). Short from the first
HH:11 >= 15 min later (the hourly runtime), BTC-hedged, hold 3 days; one event per coin per 7 days.
Mechanism: a pump group (or a single operator) buys a thin coin within minutes, followers and momentum bots chase,
and the organisers sell into them. The coin has no news, so once the burst is distributed the demand falls back to
its old level and the price round-trips over the following days. Who loses: late chasers who bought the minute
spike or the first hours after it (they hold an asset whose only buyer has left).
Different from `zombie_pump_fade` (P3: 24 h volume >= 8x AND +25 % over 24 h in < $5M coins, 94 events, too few):
the minute signature selects the coordinated burst itself, in a wider band of coins ($20M), so it should fire more
often, including pumps that fade within the day (then the hourly entry is late and the edge must come from the
multi-day round trip). Not `lottery_fade` (24 h +15 %, any coin, no volume burst) and not `minute_dump_absorption`
(the downside mirror, long). Thresholds fixed from the P&D literature before exploring.
Read the same-age excess first: on UNIVERSE "all" small old coins bleed anyway (`delist_risk_short`, `wash_volume_short`).
"""
import numpy as np
import pandas as pd

NAME = "minute_pump_signature_short"
FAMILY = "other"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "late chasers (followers, momentum bots, retail) who buy a coordinated minute burst in a thin coin; the organisers distribute into them",
    "why_they_lose": "the burst carries no information; once the organisers have sold, demand falls back to its old level and the price round-trips",
    "why_not_arbitraged": "thin books (funds cannot size), squeeze risk of a second wave, perp-only shorting, an hourly entry most bots do not wait for",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip, short funding usually received after a pump; needs > 80 bps gross at 3 d",
    "kill_rule": "same-age excess t < 2 at 3 d in the explore, or forward mean net < 0 after 20 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    v5 = qv.rolling(5, min_periods=5).sum()
    base5 = qv.rolling(DAY, min_periods=DAY).sum().shift(5) / (DAY / 5)       # prior-24 h mean 5-min volume
    base30 = qv.rolling(DAY, min_periods=DAY).sum().shift(DAY).rolling(30 * DAY, min_periods=29 * DAY).mean()
    rel = np.log(bars["close"] / bars["btc_close"])
    ex5 = np.exp(rel - rel.shift(5)) - 1
    hit = ((bars["listed_days"] >= 90) & (base30 > 0) & (base30 < 20e6) & (base5 > 0)
           & (v5 >= 30 * base5) & (ex5 >= 0.08))
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
