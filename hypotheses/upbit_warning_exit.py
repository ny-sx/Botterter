"""Upbit warning exit (counterparty map L4 widened). Upbit designates a coin a "trading caution" item (거래 유의 종목
지정) or announces the end of trading support (거래지원 종료). Korean retail holds a large share of many small caps and
can often only sell them on Upbit; a caution designation is usually followed by delisting within weeks, and a
delisting notice gives a fixed deadline. Holders who cannot or will not move coins to another exchange sell on
Upbit before the deadline, and the selling spills over to every venue through arbitrage.
Kinds used: upbit_caution (designation; extensions are labelled the same), upbit_delist. Not used:
upbit_caution_lifted (opposite sign, 2 events), upbit_other (mixed: rebrands, swaps, "유의 촉구" urges).
Expected: short from the first HH:11 after the notice, hold 1-7 days, BTC-hedged. Who loses: Korean holders forced
or frightened to exit through one venue, and dip buyers who treat the drop as a bargain. L4 alone had 8 explore
events on the HL list; UNIVERSE "all" plus delist notices should give ~30-40."""
import numpy as np
import pandas as pd

NAME = "upbit_warning_exit"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 1
CONFIRM = None
MECHANISM = {
    "counterparty": "Korean retail holders of a coin flagged or delisted by Upbit, and dip buyers on other venues",
    "why_they_lose": "forced / fear-driven selling through one venue before a dated deadline; price-insensitive",
    "why_not_arbitraged": "small illiquid caps, short supply on perps is thin, drift lasts days, Korean notices are "
                          "not read by most global desks",
    "cost_budget_bps": "25 bps round trip (worst HL tier) + funding over 1-7 days; needs > 100 bps gross @3d",
    "kill_rule": "forward ledger on HL: mean net < 0 after 20 events, or Upbit stops pre-announcing delistings",
}
KINDS = {"upbit_caution", "upbit_delist"}


def events(bars: pd.DataFrame) -> pd.DataFrame:
    k = bars["ann_kind"].dropna()
    hit = k.index[[bool(KINDS & set(str(v).split(","))) for v in k]]
    return pd.DataFrame({"direction": -1}, index=hit)
