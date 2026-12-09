"""Delisting forced sellers (counterparty map L3, wiki/methods/counterparty_map.md). When Binance announces that it
will delist a coin's spot pairs or its USD-M perp, holders there must sell, withdraw or close before the effective
date (often 1-2 weeks later). Many funds and custodial holders cannot hold an asset without a major venue, so the
selling is forced and spread over the days up to the effective date, while the coin loses its main source of
liquidity and attention. The first drop happens within minutes; we enter at the first HH:11 after the notice and
short for 1-7 days. Who loses: holders forced (by mandate, custody or margin) to exit before the deadline, and dip
buyers who treat the first drop as an overreaction. Survivorship: perps that stop trading before the exit drop out
of the markout (a perp delisting within 3-7 days removes exactly the worst cases), so 3-7 day results for
binance_futures_delist are pessimistic for the short."""
import numpy as np
import pandas as pd

NAME = "ann_delist_follow"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 1
CONFIRM = None
MECHANISM = {
    "counterparty": "holders forced to exit before a Binance delisting deadline, and dip buyers of the first drop",
    "why_they_lose": "their selling is price-insensitive and spread over the days before the effective date",
    "why_not_arbitraged": "the coins are illiquid and leaving the largest venue; shorting them is capacity-limited "
                          "and the perp itself may be delisted, so large capital stays away",
    "cost_budget_bps": "25 bps round trip (worst tier) + funding; short-side funding may be strongly negative",
    "kill_rule": "forward ledger: mean net < 0 after 20 HL events; or HL delists such coins at the same time "
                 "(nothing left to trade)",
}

KINDS = ("binance_delist", "binance_futures_delist")


def events(bars: pd.DataFrame) -> pd.DataFrame:
    k = bars["ann_kind"].dropna()                     # only the minutes with a notice (joined by "," if several)
    hit = k.index[[any(x in KINDS for x in str(v).split(",")) for v in k]]
    return pd.DataFrame({"direction": -1}, index=hit)
