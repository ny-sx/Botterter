"""Binance retail access widening (new map row). "Binance Will Add X on Earn, Buy Crypto, Convert, Margin (&
Futures)" (rule-based kind binance_listing_other; titles checked) opens a coin that already trades (on Binance Alpha,
spot or perps) to Binance's retail channels: card purchases, one-click Convert, Simple Earn. These channels bring
small, price-insensitive buyers over the following days, and Earn locks part of the float. Margin also opens a
shorting route, which works the other way; we expect the retail channels to dominate in small caps.
Expected: follow (long) from the first HH:11 after the notice, hold 1-7 days, BTC-hedged.
Who loses: sellers (early holders, airdrop farmers) who sell before the new retail demand arrives. Long side:
UNIVERSE "all" includes delisted coins, so survivorship is limited; the alt-bleed base rate works AGAINST a long."""
import numpy as np
import pandas as pd

NAME = "binance_access_follow"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 1
CONFIRM = None
MECHANISM = {
    "counterparty": "early holders / farmers who sell before Binance retail channels (Buy Crypto, Convert, Earn) "
                    "deliver new buyers",
    "why_they_lose": "they underestimate the slow, price-insensitive demand of retail channels and Earn lock-ups",
    "why_not_arbitraged": "notice is low-salience boilerplate; the effect is small per event and slow",
    "cost_budget_bps": "25 bps round trip + funding (longs usually pay); needs > 75 bps gross @3d",
    "kill_rule": "forward ledger: mean net < 0 after 30 events",
}


def events(bars: pd.DataFrame) -> pd.DataFrame:
    k = bars["ann_kind"].dropna()
    hit = k.index[["binance_listing_other" in str(v).split(",") for v in k]]
    return pd.DataFrame({"direction": 1}, index=hit)
