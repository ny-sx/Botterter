"""Airdrop supply overhang (new map row). Binance HODLer Airdrops, Launchpool and Megadrop notices (rule-based kind
binance_launchpool; titles checked: "Introducing X on Binance HODLer Airdrops!", "... Launchpool", "... Megadrop")
hand free tokens to BNB holders who did not choose the token and have zero cost basis; most sell soon after the
spot listing. When the token ALREADY trades as a perp at the notice (pre-market or Alpha perps; otherwise there is
no bar and no event), the notice dates a known block of price-insensitive supply.
Expected: short from the first HH:11 after the notice, hold 1-7 days, BTC-hedged. Who loses: perp longs and spot
buyers who absorb the airdropped supply. Must beat same-age alts (young coins bleed anyway, research_log)."""
import numpy as np
import pandas as pd

NAME = "airdrop_supply_fade"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 1
CONFIRM = None
MECHANISM = {
    "counterparty": "perp longs / spot buyers absorbing tokens airdropped to BNB holders with zero cost basis",
    "why_they_lose": "recipients are price-insensitive sellers of a token they never chose",
    "why_not_arbitraged": "new coins: thin OI, squeezes and negative funding for shorts",
    "cost_budget_bps": "25 bps round trip + funding; needs > 100 bps gross excess vs young alts @3d",
    "kill_rule": "forward ledger: mean net < 0 after 20 events; Binance changes airdrop vesting",
}


def events(bars: pd.DataFrame) -> pd.DataFrame:
    k = bars["ann_kind"].dropna()
    hit = k.index[["binance_launchpool" in str(v).split(",") for v in k]]
    return pd.DataFrame({"direction": -1}, index=hit)
