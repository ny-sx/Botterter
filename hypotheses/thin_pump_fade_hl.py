r"""Thin-coin pump fade on HL-tradable coins: P3 (`zombie_pump_fade`) carried to the coins we can trade. Short a coin
listed >= 365 days whose 30-day mean daily volume is < $20M, the first time its last-24h volume is >= 8x that mean
while it is up >= 25 % vs BTC over the same 24 h. Event file, HL universe, entry hourly, short, 3 days.

Why this file exists (stated, post hoc): `zombie_pump_fade` (UNIVERSE all, < $5M/day) found the cleanest effect so far
(+1089 bps @3d, t 4.8, excess over old coins t 5.3) but only 1 of its 69 coins trades on HL. The question for the
human is whether the same pump-and-distribute pattern exists in the thinnest coins HL lists. The only change is the
volume ceiling: $5M -> $20M, because the HL universe has almost no coin below $5M/day on Binance; $20M was chosen as
"the thin end of the HL list" before looking at any HL result. Everything else is the original definition.

Who loses: late buyers chasing a coordinated burst in a thin, newsless old coin; organisers distribute into them.
Why it is not arbitraged: second-wave squeeze risk; thin books; funds do not short 25 % pumps.
Difference from the dead `lottery_fade` (24h >= +15 % vs BTC on all HL coins): the zombie conditions (old coin, thin
volume, an 8x volume burst) select pumps without news, which is where the squeeze tail should be smaller.
"""
import numpy as np
import pandas as pd

NAME = "thin_pump_fade_hl"
FAMILY = "other"
UNIVERSE = "hl"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 14 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "late buyers chasing a coordinated volume burst in an old, thin coin; the pump organisers "
                    "distribute into them",
    "why_they_lose": "the burst carries no news; once organisers have sold, demand falls back to its old level",
    "why_not_arbitraged": "second-wave squeeze risk, thin books, funds do not short 25 % pumps",
    "cost_budget_bps": "HL taker round trip ~20-30 bps on thin coins, funding usually in favour of shorts after a pump; "
                       "needs > 80 bps gross",
    "kill_rule": "confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 20 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    v24 = qv.rolling(DAY, min_periods=DAY).sum()
    base = v24.shift(DAY).rolling(30 * DAY, min_periods=29 * DAY).mean()
    rel = np.log(bars["close"] / bars["btc_close"])
    ex24 = np.exp(rel - rel.shift(DAY)) - 1
    hit = (bars["listed_days"] >= 365) & (base < 20e6) & (base > 0) & (v24 >= 8 * base) & (ex24 >= 0.25)
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
