r"""Funding spike follow: long a coin (BTC-hedged) when its settled Binance funding first reaches 100 % a year
(>= 1.14 bp/h after normalising the interval) after 30 days without it. Event file, HL universe, hourly entry, 7 days.

Source: aobathree, Qiita botter Advent Calendar 2026 day 3 ("見えているエッジと、取れるエッジ"). On 12 coins
2019-2026 (Binance, daily) the author's short test of "funding overheated -> fade" failed the other way: on the first
day funding crossed 100 % a year the coin's 10-day mean return was +14.2 % vs +2.0 % unconditional (n = 244), although
only 44 % of events fell. Raw returns, no BTC hedge, a bull-heavy sample: it may be beta. Our own record agrees in
sign: `funding_carry` (short the payers) lost 64 %, `neg_funding_supply_short` (short at deep negative funding) lost.
This file asks the follow side as an event with a same-age market control (the screen's excess vs market).

Mechanism. A first funding spike marks the start of a demand shock that perp shorts are leaning against: spot buyers
(listing, narrative, Korean flow) push the perp above the index, and the shorts who sell into the premium are funding
the longs' leverage at 100 %+ a year. If the shock persists, shorts are squeezed out (stops, margin) and cover with
price-insensitive buying; the funding the long pays is the price of riding that.
Who loses: shorts who fade a fresh, still-growing demand shock because the funding looks "overheated".
Weakness stated before looking: `xs_spot_led_momentum` found that winners whose longs pay high funding do WORSE than
spot-led winners, i.e. crowded perp longs are the losers in a cross-section. The spike event may just be that crowd.
The fixed threshold (100 % a year) is the article's; 30 days of calm makes it a first spike, not a carry regime.
"""
import numpy as np
import pandas as pd

NAME = "funding_spike_follow"
FAMILY = "funding_oi"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 30 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = long
MECHANISM = {
    "counterparty": "perp shorts who fade a fresh demand shock because funding looks overheated (100 %+ a year)",
    "why_they_lose": "a persisting shock squeezes them (stops, margin calls); covering is price-insensitive buying",
    "why_not_arbitraged": "the long pays >= 1.14 bp/h (~190 bps a week) and rides squeeze-or-crash skew; most "
                          "carry traders take the other side for the funding",
    "cost_budget_bps": "HL taker ~12-25 bps round trip plus ~150-250 bps of funding over 7 d (coin minus BTC): needs "
                       "> 300 bps gross excess at 7 d",
    "kill_rule": "confirm-year mean net <= 0 at 7 d, a same-age excess t < 1 in the explore, or forward mean net < 0 "
                 "after 30 HL events",
}

DAY = 1440
THRESHOLD = 1.0 / (365 * 24)   # 100 % a year, per hour


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    f = bars["funding_rate_h"]
    if f.notna().sum() < 31 * DAY:
        return empty
    fh = f.resample("1h").max()                                    # settled rate, forward-filled per minute
    # max over the 30 days of COMPLETED hours before the current one (no use of the current hour's later minutes)
    prev_max = fh.shift(1).rolling(30 * 24, min_periods=29 * 24).max()
    prev_max_m = prev_max.reindex(bars.index.floor("1h")).to_numpy()
    above = (f >= THRESHOLD).to_numpy()
    hit = above & (prev_max_m < THRESHOLD)
    hit = hit & ~np.concatenate([[False], above[:-1]])             # the crossing minute only
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": 1}, index=bars.index[hit])
