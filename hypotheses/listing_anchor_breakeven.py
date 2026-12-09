"""Listing-day breakeven sellers (disposition effect at the listing price). Event: a coin listed on Binance USD-M
30-365 days ago, which traded at least 25 % below its listing-day VWAP (first 24 h of perp trading) during the last
30 days, closes back above that VWAP. Short it for 1-7 days.
Mechanism: the listing day has by far the largest volume of a coin's life, so the listing-day VWAP is the cost basis
of the largest cohort of holders (listing buyers, airdrop recipients' first buyers). After a deep drawdown those
holders are under water; the disposition effect (Shefrin & Statman 1985) and "get out at breakeven" make them sell
as the price returns to their entry, capping the rally. Who loses: the buyers of the rally into the overhead supply
(momentum chasers, short covering).
Caveat stated before exploring: short-side multi-day screens of young coins carry the alt-bleed base rate
(+250..680 bps / 7d, wiki/research_log.md); a result must beat same-age alts before it means anything.
Fixed before exploring: 24 h VWAP, 25 % drawdown, 30-365 days, short @3d pre-registered, hourly entry.
"""
import numpy as np
import pandas as pd

NAME = "listing_anchor_breakeven"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 1
CONFIRM = {"horizon": 4320, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "buyers of the rally back to the listing price (chasers, short covering) facing the listing cohort's breakeven supply",
    "why_they_lose": "the largest holder cohort sells at its cost basis (disposition effect), capping the rally",
    "why_not_arbitraged": "young thin coins, squeeze risk, a level nobody publishes; capacity is small",
    "cost_budget_bps": "~25-40 bps round trip (worst HL tier) + funding over 3 d; needs > 150 bps gross plus the alt-bleed base rate",
    "kill_rule": "same-age excess <= 0 or forward ledger mean net < 0 after 30 events",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    ld = bars["listed_days"]
    first = ld.first_valid_index()
    if first is None or ld.loc[first] > 1.5:
        return empty                                  # listing day not in the data: no anchor
    i0 = bars.index.get_loc(first)
    day1 = bars.iloc[i0:i0 + DAY]
    vol = day1["volume"].sum()
    if not vol > 0 or len(day1) < DAY:
        return empty
    anchor = day1["quote_volume"].sum() / vol
    c = bars["close"]
    low30 = c.rolling(30 * DAY, min_periods=10 * DAY).min().shift(1)
    hit = (ld >= 30) & (ld <= 365) & (c >= anchor) & (c.shift(1) < anchor) & (low30 <= 0.75 * anchor)
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.fillna(False).to_numpy()])
