"""Token unlock cliff fade (new map row: scheduled supply). Most tokens launched since 2023 vest investor and team
allocations with a 6- or 12-month cliff after the token generation event (TGE), and Binance usually launches the
USD-M perp within days of the TGE. So the perp's age (listed_days) crossing 180 or 365 days marks the most common
cliff dates. At a cliff a large block becomes liquid at once; VCs and team members with near-zero cost basis sell
over the following days (often hedging with perp shorts first, which also pushes the perp down).
Expected: short from the first HH:11 after listed_days crosses 180 or 365, hold 1-7 days, BTC-hedged.
Who loses: holders and dip buyers who absorb the unlocked supply. Known noise: for old tokens the perp listing is
not the TGE, so their crossings are placebo-like and dilute the effect (pessimistic). Must beat same-age alts:
the alt-bleed base rate is ~+95 to +250 bps per 7 days for older alts (research_log 2026-12-09)."""
import numpy as np
import pandas as pd

NAME = "unlock_cliff_fade"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 30 * 1440
WARMUP_DAYS = 1
CONFIRM = None
MECHANISM = {
    "counterparty": "holders and dip buyers absorbing investor/team tokens released at a 6- or 12-month cliff",
    "why_they_lose": "a dated block of zero-cost-basis supply is sold over days; buyers do not price the timing",
    "why_not_arbitraged": "unlock calendars are public but noisy (cliff vs linear, OTC pre-sales, hedged early); "
                          "the perp-age proxy is free and the trade is small-cap and slow",
    "cost_budget_bps": "25 bps round trip + funding over 1-7 days; needs > 100 bps gross excess vs same-age alts",
    "kill_rule": "forward ledger: mean net < 0 after 30 events, or the same-age excess is not positive",
}
CLIFFS = (180.0, 365.0)


def events(bars: pd.DataFrame) -> pd.DataFrame:
    ld = bars["listed_days"]
    prev = ld.shift(1)
    hit = np.zeros(len(bars), dtype=bool)
    for c in CLIFFS:
        hit |= ((ld >= c) & (prev < c)).to_numpy()
    return pd.DataFrame({"direction": -1}, index=bars.index[hit])
