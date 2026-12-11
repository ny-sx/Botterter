r"""Delisting contagion: a Binance delisting notice for SOME coins makes holders of OTHER old, illiquid coins sell.

Event: a Binance spot or USD-M delisting notice (`binance_delist`, `binance_futures_delist`) is published. At that
minute, every OTHER coin that looks like the next delisting candidate - Binance perp >= 365 days old and 30-day mean
daily perp quote volume < $10M (Binance's stated criteria are low liquidity / volume and declining interest) - gets
an event. Coins named in the notice itself are excluded (that is L3, `ann_delist_follow`). Short for 7 days from the
first HH:11 >= 15 min later (the hourly runtime).

Why the peers should fall: Binance reviews listings periodically and announces delistings in batches. A batch notice
is public news about the review itself: holders of similar zombie coins update their own delisting probability, and
a delisting gaps the price 20-50 % (L3). Price-insensitive holders (exchange-custodied retail, funds with
listing-venue mandates, market makers who must exit inventory if the coin goes) sell pre-emptively over the
following days, while buyers of thin coins are few. Expected move: a few hundred bps down vs other old coins over
7 days, small per event, but many events per notice.

Who loses: late holders and dip buyers of the peer coins. Distinct from L3 (named coins, forced exit) and L11
(`delist_risk_short`: the volume-drop crossing itself, no notice), which were tested before: here the trigger is a
dated public notice about OTHER coins, and the control is the same coins on non-notice days.

Data / caveats: notices are read from data/announcements.parquet (kinds as labelled; ids filtered by publication
time <= the decision minute, so no look-ahead). Binance delistings come in batches of 2-10 coins on ~30-40 distinct
days per year; the day-clustered t therefore rests on few batches. UNIVERSE all (delisted coins included), worst-
tier HL costs. Thresholds ($10M, 365 d) chosen from the mechanism before exploring (round numbers; the delist_risk
file used $3M for the crossing itself, here the pool of plausible next candidates is wider by design).
"""
import numpy as np
import pandas as pd

NAME = "delist_peer_contagion"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440      # one event per coin per week (batches spread over several notices)
WARMUP_DAYS = 31
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = trade `direction` = short
MECHANISM = {
    "counterparty": "holders of other old, illiquid Binance coins (exchange-custodied retail, market makers with "
                    "listing-venue inventory) who reprice their own delisting risk only after a batch notice",
    "why_they_lose": "a delisting gaps the price 20-50 %; a batch notice is public evidence that the periodic "
                     "review is running, and peers that fit the criteria get sold pre-emptively into thin books "
                     "over the following days",
    "why_not_arbitraged": "illiquid coins (< $10M/day), squeeze-prone shorts, small capacity; large funds cannot "
                          "size it and the effect per coin is small next to its volatility",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip + 7 d funding (~10-30 bps); needs > 100 bps gross @7d",
    "kill_rule": "confirm-year mean <= 0 or same-age excess t < 1, or forward mean net < 0 after 50 HL events",
}
DAY = 1440
_NOTICES = None


def _notice_minutes() -> pd.DatetimeIndex:
    global _NOTICES
    if _NOTICES is None:
        a = pd.read_parquet("data/announcements.parquet", columns=["ts", "kind"])
        a = a[a["kind"].isin(["binance_delist", "binance_futures_delist"])]
        t = pd.to_datetime(a["ts"], unit="ms", utc=True).dt.floor("min").drop_duplicates().sort_values()
        _NOTICES = pd.DatetimeIndex(t)
    return _NOTICES


def events(bars: pd.DataFrame) -> pd.DataFrame:
    idx = bars.index
    notices = _notice_minutes()
    if idx.tz is None:
        notices = notices.tz_localize(None)
    at = idx.isin(notices)
    vol30 = bars["quote_volume"].rolling(30 * DAY, min_periods=25 * DAY).sum() / 30.0
    old = bars["listed_days"] >= 365
    named = bars["ann_kind"].fillna("").astype(str).str.contains("delist")
    hit = at & (vol30 < 10e6).to_numpy() & old.to_numpy() & ~named.to_numpy()
    return pd.DataFrame({"direction": -1}, index=idx[hit])
