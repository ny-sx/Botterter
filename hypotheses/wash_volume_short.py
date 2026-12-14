r"""Wash-volume campaign ahead of a listing review (new mechanism P5): an old (>= 365 d) Binance perp with a small
usual volume (30d mean < $20M/day) prints >= 10x its usual daily volume within 24 h while its price barely moves
(|24 h move vs BTC| <= 5 %). A tenfold volume burst with no price change is not news flow (news moves price) and
not a pump (P3 needs +25 %): it is two-sided volume, most often paid volume (the project's market maker or a volume
programme inflating liquidity metrics that exchanges score in listing reviews) or a one-off OTC cross. A project that
pays for volume is one that fears the review; the volume does not bring holders, and the review risk remains.
Who loses: holders and dip buyers who read the volume as renewed interest. Expected move: the old-coin bleed
accelerates; short, follow, 7 d.

Thresholds before looking (round numbers from the mechanism): age >= 365 d, 30d mean daily volume < $20M,
24 h volume >= 10x it, |24 h move vs BTC| <= 5 %; short, refractory 30 d, hourly entry, UNIVERSE all.
Caveat stated before looking: old thin coins bleed ~100-150 bps / week vs BTC on UNIVERSE all (L11 / L24); the
same-age excess is the result to read, not the raw net. Distinct from P2 (`xs_pump_footprint`, spiky volume as a
cross rank, dead) and P3 (pump with price, `zombie_pump_fade`).
"""
import numpy as np
import pandas as pd

NAME = "wash_volume_short"
FAMILY = "other"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 30 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "holders and buyers of an old small coin who read a sudden volume burst without a price move as "
                    "renewed interest",
    "why_they_lose": "the volume is paid or two-sided (market-maker / volume programme ahead of a listing review, "
                     "or an OTC cross), it brings no new holders, and the review risk that motivated it remains",
    "why_not_arbitraged": "small books, the signal is ambiguous (OTC crosses look the same), and funds do not trade "
                          "delisting-zone coins",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip + 7 d funding; needs > 100 bps gross same-age excess",
    "kill_rule": "confirm-year mean net <= 0 at 7 d or same-age excess t < 1; forward mean net < 0 after 20 HL "
                 "events",
}

DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    v24 = qv.rolling(DAY, min_periods=DAY).sum()
    base = v24.shift(DAY).rolling(30 * DAY, min_periods=29 * DAY).mean()
    rel = np.log(bars["close"] / bars["btc_close"])
    ex24 = np.exp(rel - rel.shift(DAY)) - 1
    hit = (bars["listed_days"] >= 365) & (base < 20e6) & (base > 0) & (v24 >= 10 * base) & (ex24.abs() <= 0.05)
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
