r"""Zombie-coin informed dump (P3 mirror, new mechanism P4): an old (>= 365 d), illiquid (30d mean < $5M/day) Binance
perp falls >= 25 % vs BTC within 24 h on >= 8x its usual daily volume. In delisting-zone coins there is almost no
public news flow, so a sudden one-sided volume burst DOWN is most often an informed exit: the team, an early backer
or the market maker leaving ahead of a listing-review decision, an exploit or an unannounced unlock. The other side
are dip buyers who anchor on the pre-crash price (and leveraged longs who average down); the informed seller is
usually not done after one day. Expected move: continuation (short, follow) over 1-7 d.

Distinct from `idio_crash_follow` (N1, HL coins of any liquidity, -20 % in 24 h on a calm BTC day: dead) by the
zombie filter (illiquid old coins, where a burst cannot be index or news flow), and the mirror of `zombie_pump_fade`
(P3, organised pumps, explore t 4.8). Thresholds copied from P3 before looking (mirror), refractory 14 d.
Caveat stated before looking: on UNIVERSE "all" old thin coins bleed ~100-150 bps / week vs BTC (L11 / L24), so
read the same-age excess, not the raw net. Survivorship: delisted coins are included (UNIVERSE all).
"""
import numpy as np
import pandas as pd

NAME = "zombie_dump_follow"
FAMILY = "other"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 14 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "dip buyers and averaging-down leveraged longs in an old, illiquid coin that just crashed on a "
                    "volume burst",
    "why_they_lose": "the burst is an informed exit (insider / market maker / backer ahead of a listing review, "
                     "exploit or unlock) that is not finished after one day; buyers anchor on the pre-crash price",
    "why_not_arbitraged": "books too thin for funds, short squeeze risk after a crash, perp-only shorting, and the "
                          "information is private",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip + funding (often negative after crashes, i.e. shorts "
                       "pay); needs > 100 bps gross excess at 3 d",
    "kill_rule": "confirm-year mean net <= 0 at 3 d or same-age excess t < 1; forward mean net < 0 after 20 HL "
                 "events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    v24 = qv.rolling(DAY, min_periods=DAY).sum()
    base = v24.shift(DAY).rolling(30 * DAY, min_periods=29 * DAY).mean()   # mean daily volume of the 30 days before
    rel = np.log(bars["close"] / bars["btc_close"])
    ex24 = np.exp(rel - rel.shift(DAY)) - 1
    hit = (bars["listed_days"] >= 365) & (base < 5e6) & (base > 0) & (v24 >= 8 * base) & (ex24 <= -0.25)
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
