"""Binance spot listing, sell the news (counterparty map L5, wiki/methods/counterparty_map.md). When Binance
announces a spot listing for a coin that already has a perp (so the event bar exists in our data), retail buys the
announcement on every venue, expecting new Binance spot demand. The listing itself brings liquidity for early
holders, airdrop recipients and VCs to sell into, and the announcement pop fades over days ("sell the news").
Enter short at the first HH:11 after the notice, hold 1-7 days. Who loses: announcement chasers buying from
holders who were waiting for exactly this liquidity. Differs from ann_krw_listing_fade (Korean KRW demand) and
new_perp_fade (perp launch: short supply arrives); here the trigger is new spot access on Binance."""
import numpy as np
import pandas as pd

NAME = "ann_spot_listing_fade"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 1
CONFIRM = None
MECHANISM = {
    "counterparty": "announcement chasers buying a coin because Binance will list its spot pair",
    "why_they_lose": "the listing gives early holders (VCs, airdrop recipients) the liquidity they waited for; "
                     "the new demand is front-loaded into the announcement pop",
    "why_not_arbitraged": "the drift is slow and squeeze-prone in small caps; the trade is crowded only in the "
                          "first minutes, which we do not trade",
    "cost_budget_bps": "25 bps round trip (worst tier) + funding over 1-7 days",
    "kill_rule": "forward ledger: mean net < 0 after 20 HL events, or Binance changes listing format so that "
                 "spot listings coincide with token generation (no prior perp, no event here)",
}


def events(bars: pd.DataFrame) -> pd.DataFrame:
    k = bars["ann_kind"].dropna()                     # only the minutes with a notice (joined by "," if several)
    hit = k.index[["binance_spot_listing" in str(v).split(",") for v in k]]
    return pd.DataFrame({"direction": -1}, index=hit)
