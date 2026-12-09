"""Upbit BTC/USDT-market listing fade (new row next to L1). Upbit lists a coin on its BTC and/or USDT markets only
(신규 거래지원 안내 (BTC, USDT 마켓)), not on KRW. Korean retail reads Upbit notices and many treat a BTC/USDT-market
listing as a step towards a KRW listing, so the coin pumps on the notice, but the market itself is tiny (KRW holds
almost all Upbit volume) and the new buyers have no lasting demand behind them. Same counterparty as L1 (late
chasers of an attention shock), a smaller and possibly more irrational shock.
Kind used: upbit_listing (the rule-based label for non-KRW Upbit listings; titles checked: "(BTC, USDT 마켓)").
Expected: short from the first HH:11 after the notice, hold 1-7 days, BTC-hedged. Must beat same-age alts
(alt-bleed base rate, research_log 2026-12-09) before it means anything."""
import numpy as np
import pandas as pd

NAME = "upbit_usdt_market_fade"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 1
CONFIRM = None
MECHANISM = {
    "counterparty": "Korean retail chasing an Upbit BTC/USDT-market listing notice as a KRW-listing precursor",
    "why_they_lose": "one-off attention shock on a market with little real KRW demand behind it",
    "why_not_arbitraged": "shorting fresh pumps is squeeze-prone, small caps, drift over days",
    "cost_budget_bps": "25 bps round trip + funding; needs > 75 bps gross @3d",
    "kill_rule": "forward ledger: mean net < 0 after 20 events; Upbit stops listing BTC/USDT-only markets",
}


def events(bars: pd.DataFrame) -> pd.DataFrame:
    k = bars["ann_kind"].dropna()
    hit = k.index[["upbit_listing" in str(v).split(",") for v in k]]
    return pd.DataFrame({"direction": -1}, index=hit)
