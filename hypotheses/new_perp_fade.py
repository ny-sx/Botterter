"""New perpetual fade (counterparty map L2, wiki/methods/counterparty_map.md). When Binance launches a USD-M perp
for a coin, holders who could not short before -- airdrop recipients, early investors with unlocks, spot holders
-- can finally hedge or sell short, while launch-day longs chase the listing and pay funding. Supply of shorts
arrives over the first days, so the coin underperforms the market after the launch. We skip the first 24 hours
(chaotic price discovery, squeezes on thin books) and short from the first HH:11 after day 1, hold 1-7 days.
Who loses: launch-week longs who buy the listing story (and pay for being early). Related evidence: the factor
sweep's young_listing fade 7d (t 1.86, coins >= 30 days only), which this tests per event on the first days."""
import numpy as np
import pandas as pd

NAME = "new_perp_fade"
FAMILY = "listing_event"
UNIVERSE = "all"                 # ~550 extra coins incl. delisted: the extended universe holds most launches
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 30 * 1440   # one event per coin
WARMUP_DAYS = 0
CONFIRM = None
MECHANISM = {
    "counterparty": "launch-week longs of a newly listed perp (listing-story buyers, funding payers)",
    "why_they_lose": "the perp releases pent-up hedging / short supply from airdrop, unlock and spot holders "
                     "over the first days, while their demand is front-loaded into the launch",
    "why_not_arbitraged": "new perps have low OI caps, violent squeezes and often negative funding for shorts; "
                          "large funds cannot size into them, so the drift survives at small size",
    "cost_budget_bps": "25 bps round trip (worst tier) + funding; extra-universe coins have no funding data here "
                       "(counted as 0, optimistic for shorts when funding is negative) -- check the HL subset",
    "kill_rule": "forward ledger: mean net < 0 after 20 HL launches, or launches move to pre-market contracts "
                 "where the supply arrives before the perp",
}


def events(bars: pd.DataFrame) -> pd.DataFrame:
    ld = bars["listed_days"]
    hit = (ld >= 1.0) & (ld.shift(1) < 1.0)
    return pd.DataFrame({"direction": -1}, index=bars.index[hit.to_numpy()])
