"""Upbit KRW listing fade (counterparty map L1, wiki/methods/counterparty_map.md). When Upbit announces a KRW market
for a coin that already trades elsewhere, Korean retail -- who can only buy through KRW exchanges and chase listings
-- buys within minutes, and the coin jumps on every venue (the "Upbit pump"). We cannot catch the first minutes (the
hourly runtime acts at HH:11, at least 15 min after the notice), but the excess demand is one-off: after the burst,
arbitrageurs who moved coins to Upbit and early holders sell into it, and the coin drifts back over days.
Expected: short the coin from the first HH:11 after the notice, hold 1-7 days. Who loses: late Korean retail buyers
of the listing pump (they buy at the peak of a one-off attention shock). Differs from lottery_fade (any 24h jump)
and volume_spike: the trigger is the notice itself, independent of how far the price already moved."""
import numpy as np
import pandas as pd

NAME = "ann_krw_listing_fade"
FAMILY = "listing_event"
UNIVERSE = "all"                 # every Binance USDT perp incl. delisted ones: KRW listings are rare per coin
ENTRY = "hourly"                 # the signal worker acts at HH:11 on announcements refreshed every 15 min
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440    # follow-up notices about the same listing (order types, start time) count once
WARMUP_DAYS = 1
CONFIRM = None                   # HELD by human decision 2026-12-09: explore e only 5.7 (< pilot bar 10), so a
                                 # confirmation would likely fail and spend attempt #1. If ever confirmed, the spec
                                 # decided after exploration is {"horizon": 10080, "side": "follow"} (short, 7 days).
                                 # Do not confirm without asking the human.
MECHANISM = {
    "counterparty": "Korean retail buying a coin on its new Upbit KRW market (late chasers of the listing pump)",
    "why_they_lose": "a one-off attention shock: demand is front-loaded into the first hours, then fades while "
                     "arbitrageurs and early holders sell into the KRW premium",
    "why_not_arbitraged": "shorting right after a pump is squeeze-prone, borrow / perp OI is thin on small caps, and "
                          "the drift is slow (days), so fast arbitrage capital is not interested",
    "cost_budget_bps": "25 bps round trip (worst HL taker tier) + funding over 1-7 days; the effect must clear "
                       "~50 bps at 3 days to be worth it",
    "kill_rule": "forward ledger on HL: mean net < 0 after 30 events, or Upbit changes the listing procedure "
                 "(e.g. pre-announced listings with a delay that lets the pump happen before the notice)",
}


def events(bars: pd.DataFrame) -> pd.DataFrame:
    k = bars["ann_kind"].dropna()                     # only the minutes with a notice (joined by "," if several)
    hit = k.index[["upbit_krw_listing" in str(v).split(",") for v in k]]
    return pd.DataFrame({"direction": -1}, index=hit)
