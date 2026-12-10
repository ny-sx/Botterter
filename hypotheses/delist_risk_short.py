r"""Delisting risk: short an old Binance perp the first time its 30-day average daily volume falls below $3M.
Event file, UNIVERSE all (incl. ~135 delisted coins, so the coins that did get delisted are in the sample), entry
hourly, short, 7 days.

Mechanism (new; L3 one step earlier). Binance reviews listed coins periodically and delists those with low trading
volume and liquidity (its stated criteria); the notice itself costs holders 20-50 % (`ann_delist_follow`: +3053 bps
@7d after the notice, but only 1 of 48 notice coins trades on HL, so it cannot be traded after the notice). This
file trades the step before: a perp that has been listed for at least a year and whose 30-day mean daily quote
volume drops below $3M for the first time in 90 days has entered the zone the reviews pick from. Attentive holders,
market makers and projects' own treasuries reduce exposure before the notice; holders anchored to old prices do not.
Unlike `young_attention_exit` (alt bleed of coins < 90 days old, killed by the same-age control) these are old coins,
so the young-coin base rate does not apply; the honest control is "old coins in general", which the BTC hedge only
partly removes (stated, not tested here).

Threshold chosen before looking: $3M/day of perp volume ≈ the bottom of the Binance USD-M book in 2023-25 (perp
volume is several times spot volume, and the reviews look at spot). Age >= 365 days. One event per coin per 90 days.
"""
import numpy as np
import pandas as pd

NAME = "delist_risk_short"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 90 * 1440
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "holders of old, fading coins anchored to past prices who ignore Binance's periodic delisting "
                    "reviews; they sell after the notice instead of before",
    "why_they_lose": "low volume / liquidity is the stated delisting criterion; the notice gaps the price 20-50 %, "
                     "and attentive holders and market makers withdraw before it",
    "why_not_arbitraged": "illiquid coins, small capacity, short squeezes in thin books; big funds cannot size it",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip + 7 d funding; needs > 100 bps gross",
    "kill_rule": "confirm-year mean <= 0, or forward mean net < 0 after 30 HL events",
}
DAY = 1440


def events(bars: pd.DataFrame) -> pd.DataFrame:
    empty = pd.DataFrame({"direction": pd.Series(dtype=int)})
    qv = bars["quote_volume"].fillna(0.0)
    avg30 = qv.rolling(30 * DAY, min_periods=30 * DAY).sum() / 30.0
    low = (avg30 < 3e6) & (bars["listed_days"] >= 365)
    hit = low & ~low.shift(1, fill_value=False)
    if not hit.any():
        return empty
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
