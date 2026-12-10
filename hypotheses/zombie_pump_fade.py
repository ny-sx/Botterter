r"""Zombie-coin pump fade: short an old, illiquid Binance perp (listed >= 365 days, 30-day mean daily volume < $5M)
the first time its last-24h volume is >= 8x that mean while it is up >= 25 % vs BTC over the same 24 h. Event file,
UNIVERSE all (incl. delisted coins), entry hourly, short, 3 days.

Mechanism (new angle on B1/P2, restricted to where pump groups operate). Old coins in Binance's delisting zone have
small floats on the order book, perps with leverage, and no fundamental news flow; they are the classic targets of
coordinated pumps (organisers accumulate quietly, pump with a volume burst, distribute into the late buyers and the
liquidated shorts). The pump has no information behind it, so once the burst ends the organisers' distribution and
the return of the old (absent) demand level should take the price back. Earlier fades of large moves on the 95 HL
coins (`lottery_fade`, `stalled_pump_fade`) died on squeeze tails: those coins have real news. Zombie coins do not,
and that is the difference tested here.

Who loses: late buyers chasing the burst (retail, momentum bots) who buy the organisers' inventory.
Why it is not arbitraged: shorting a coin that just pumped 25 %+ on 8x volume risks a second leg (pumps often come in
waves); the coins are too thin for funds; borrowing spot is impossible, only the perp can be shorted.

Thresholds chosen from the mechanism before looking: age >= 365 d and < $5M/day (delisting-zone coins, cf.
`delist_risk_short`), 8x volume and +25 % vs BTC in 24 h (a clear coordinated burst, not drift), one event per coin per
14 days. Funding: shorts usually receive funding after a pump (positive funding), which helps.
"""
import numpy as np
import pandas as pd

NAME = "zombie_pump_fade"
FAMILY = "other"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 14 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "late buyers chasing a coordinated volume burst in an old, illiquid coin; the pump organisers "
                    "distribute into them",
    "why_they_lose": "the burst carries no information (no news flow in delisting-zone coins); once organisers have "
                     "sold, demand falls back to its old, tiny level",
    "why_not_arbitraged": "second-wave squeeze risk, perp-only shorting, books too thin for funds",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip, funding usually in favour of shorts; needs > 80 bps gross",
    "kill_rule": "confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 20 HL events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    v24 = qv.rolling(DAY, min_periods=DAY).sum()
    base = v24.shift(DAY).rolling(30 * DAY, min_periods=29 * DAY).mean()   # mean daily volume of the 30 days before
    rel = np.log(bars["close"] / bars["btc_close"])
    ex24 = np.exp(rel - rel.shift(DAY)) - 1
    hit = (bars["listed_days"] >= 365) & (base < 5e6) & (base > 0) & (v24 >= 8 * base) & (ex24 >= 0.25)
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
