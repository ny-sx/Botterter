"""Binance new-liquidity exit, 2025 regime (counterparty map L5 + L6 + L7 pooled; REGIME file approved by the human
2026-12-09, research_log "Decision (human, 2026-12-09 evening)").

Event: a Binance notice that opens new Binance liquidity for a coin that already has a Binance USD-M perp: kinds
binance_listing_other (titles checked 2026-12-10: mostly "Notice on New Trading Pairs & Trading Bots Services on
Binance Spot", "Binance Margin Will Add New Pairs", "Binance Will Add X on Earn, Buy Crypto, Convert, Margin"),
binance_spot_listing ("Binance Will List X") and binance_launchpool (HODLer Airdrops / Launchpool / Megadrop).
Expected: the coin falls vs BTC over the next 7 days. Short from the first HH:11 >= 15 min after the notice.

Who loses: perp longs and new spot buyers who absorb the exit of zero-cost-basis holders (Binance Alpha buyers,
airdrop and HODLer recipients, early farmers) who use the new Binance liquidity to sell.
Why 2025: Binance Alpha launched 2024-12-17 and HODLer Airdrops in late 2024; since then most new tokens reach
Binance spot/margin after a phase on Alpha or as airdrops, so each new-liquidity notice dates a block of low-cost
supply. Before that, new pairs mostly followed organic demand.

POST HOC (stated as required): (1) the side was flipped after exploring: binance_access_follow (the LONG version
of L6) lost -2572 bps @7d; (2) the three kinds are pooled after seeing L6 (short excess +1571 bps @7d vs same-age
alts, t 5.4, 2024 -442 / 2025 +2443) and L7 (24 events, 2025 only); (3) the regime start was chosen knowing 2024 failed.
Bias: the screen hedges with BTC, not with same-age alts; young coins bleed ~+680 bps/7d vs BTC anyway (alt-bleed
base rate, research_log 2026-12-09), so a confirmation partly measures that base rate. The strategy must hedge it.
"""
import numpy as np
import pandas as pd

NAME = "binance_listing_exit_fade"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 1
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = trade `direction` = short
REGIME = {
    "since": "2025-01-01",
    "cause": "Binance Alpha (launched 2024-12-17) and HODLer Airdrops (late 2024) made most new Binance spot/margin "
             "notices the first big exit venue for zero-cost-basis holders",
    "earlier_years": "2024 negative in the L6 short excess (-442 bps @7d vs same-age alts); 2023 and earlier not "
                     "separately checked for the pooled kinds",
    "post_hoc": "side flipped from long (binance_access_follow) to short after exploring; kinds pooled after seeing "
                "L6 and L7; regime start chosen knowing 2024 failed",
}
MECHANISM = {
    "counterparty": "perp longs and fresh Binance spot buyers absorbing supply from Alpha buyers / airdrop recipients",
    "why_they_lose": "zero-cost-basis holders sell price-insensitively into the first deep Binance liquidity",
    "why_not_arbitraged": "young thin coins: squeeze risk, negative funding for shorts, low OI caps; small capacity",
    "cost_budget_bps": "~25-40 bps round trip (worst HL tier) + funding over 7d; needs > 300 bps gross vs BTC "
                       "(alt bleed alone gives ~250-680)",
    "kill_rule": "HL forward ledger mean net < 0 after 20 events, or Binance stops listing Alpha / airdrop tokens",
}
KINDS = {"binance_listing_other", "binance_spot_listing", "binance_launchpool"}


def events(bars: pd.DataFrame) -> pd.DataFrame:
    k = bars["ann_kind"].dropna()
    hit = k.index[[bool(KINDS & set(str(v).split(","))) for v in k]]
    return pd.DataFrame({"direction": -1}, index=hit)
