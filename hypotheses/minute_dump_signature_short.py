r"""Minute-scale informed dump in small coins (new P7, run 20261215-160108; UNIVERSE all). Event: a coin listed
>= 90 days with < $20M mean daily quote volume over the prior 30 days makes a 5-minute move of <= -8 % vs BTC on
5-minute quote volume >= 30x its prior-24 h 5-minute average, and had NOT risen >= 8 % vs BTC over the 24 h before
the burst (so the crash is not the distribution leg of a P6 pump). Short (follow) from the first HH:11 >= 15 min
later (hourly runtime), BTC-hedged, hold 3 days; one event per coin per 7 days.
Mechanism (who pays): a one-sided seller who must or wants to leave a thin coin NOW - a team / backer / market maker
unloading an unlocked or returned allocation, an exploit or bridge drain being sold, an exchange or MM pulling its
book - sells through the book in minutes. Such a seller is informed (it knows the reason, the market does not yet)
and rarely finished after one burst (the remaining inventory and the news follow over days). Who loses: dip buyers
and rebound bots that buy the minute crash as an "overshoot" in a coin without depth.
Different from P6 `minute_pump_signature_short` (upward burst, organisers distribute into chasers) - the counterparty
here is the buyer of the crash, not the chaser of a pump; dumps right after a pump are excluded so the two events do
not share episodes. Different from `minute_dump_absorption` (95 liquid coins, 1-minute taker-sell block, LONG at 1 d:
one-off block sellers on liquid coins revert) - here the coins are thin and the side is short. The side is informed
by P4 `zombie_dump_follow` (24 h -25 % crashes in < $5M coins kept falling, 26 events: too few to confirm); stated as
post hoc for the side, while the minute definition and thresholds are copied from P6 unchanged (no new parameters).
Read the same-age excess first: on UNIVERSE "all" small old coins bleed anyway (`delist_risk_short`, `wash_volume_short`).
HL tradability (counted before the first explore, `research/chk_minute_dump_count.py`): see wiki/hypotheses.md.
"""
import numpy as np
import pandas as pd

NAME = "minute_dump_signature_short"
FAMILY = "other"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "dip buyers and rebound bots that buy a minute crash in a thin coin as an overshoot; the seller is a team / backer / MM / exploiter leaving with inventory left",
    "why_they_lose": "the seller is informed and not finished after one burst; the reason (unlock, exploit, MM exit, delisting risk) becomes public over the following days",
    "why_not_arbitraged": "thin books and borrow-free perp-only shorting after a crash (shorts fear the rebound squeeze), an hourly entry, capacity too small for funds",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip plus funding paid by shorts after a crash (negative funding); needs > 80 bps gross at 3 d",
    "kill_rule": "same-age excess t < 2 at 3 d in the explore, or fewer than 10 HL-tradable events a year, or forward mean net < 0 after 20 HL events",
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
    pre24 = np.exp(rel.shift(5) - rel.shift(5 + DAY)) - 1                     # move before the burst
    hit = ((bars["listed_days"] >= 90) & (base30 > 0) & (base30 < 20e6) & (base5 > 0)
           & (v5 >= 30 * base5) & (ex5 <= -0.08) & (pre24 < 0.08))
    hit = hit.fillna(False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
