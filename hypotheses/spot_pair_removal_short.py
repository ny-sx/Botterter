r"""Binance spot pair removal as a dated liquidity-review stigma -> short 7 days.

Event: Binance publishes "Notice of Removal of Spot Trading Pairs" naming a coin (one of its minor quote pairs,
e.g. ABC/BTC, ABC/FDUSD, is removed "to protect users ... due to poor liquidity and trading volume"; the coin's
USDT pair stays). data/announcements.parquet kind `binance_delist_other`, identified by the publication minute of
those titles (no other `binance_delist_other` notice shares a minute). Short from the first HH:11 >= 15 min after
publication (ENTRY hourly), hold up to 7 days. Explore window: 91 notices, ~340 coin events, effective a median
~41 h after publication.

Why the price should fall: there is no forced position unwind (spot holdings stay tradeable in the USDT pair), so
this is the information channel only. Binance's periodic listing review prunes pairs of coins whose activity is
fading; the notice is a dated, public verdict that the coin's Binance liquidity is shrinking, a leading step to
monitoring tags and delistings. Market makers quoting the removed pairs pull inventory, arbitrage bots that kept
the minor pairs aligned leave, and holders who do not read terse batch notices reprice late. This is L11
(`delist_risk_short`: old coin crossing below $3M/day, +176 bps @7d, t 2.0, no date) with a dated public trigger.
Expected: a small negative drift (~100-200 bps @7d) vs coins of the same listing age.

Who loses: late holders and dip buyers of coins under the review. If the excess vs market is ~0, the notice adds
nothing over the old-illiquid-coin bleed (as in L15), and the idea is dead.

No thresholds (pure notice). UNIVERSE all (delisted coins included), worst-tier HL costs. Many notices name 3-10
coins at once, so the day-clustered t rests on ~90 notice days.
"""
import pandas as pd

NAME = "spot_pair_removal_short"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440
WARMUP_DAYS = 2
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = short, 7 d
MECHANISM = {
    "counterparty": "holders of coins whose Binance liquidity is being pruned (exchange-custodied retail, late dip "
                    "buyers) who ignore pair-level notices",
    "why_they_lose": "pair removal is a dated public verdict of Binance's listing review (fading activity), a "
                     "leading step towards monitoring tags and delisting; market makers and pair arbitrageurs "
                     "withdraw and the coin's liquidity premium shrinks",
    "why_not_arbitraged": "small, fading coins, terse batch notices, small capacity and squeeze risk for shorts",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip + 7 d funding (~10-30 bps); needs > 100 bps gross @7d",
    "kill_rule": "same-age excess t < 1 in the confirm year, or forward mean net < 0 after 50 HL events",
}
_MINUTES = None


def _notice_minutes() -> pd.DatetimeIndex:
    global _MINUTES
    if _MINUTES is None:
        a = pd.read_parquet("data/announcements.parquet", columns=["ts", "kind", "title"])
        a = a[(a["kind"] == "binance_delist_other")
              & a["title"].str.contains("Removal of Spot Trading Pairs", regex=False)]
        t = pd.to_datetime(a["ts"], unit="ms", utc=True).dt.floor("min").drop_duplicates().sort_values()
        _MINUTES = pd.DatetimeIndex(t)
    return _MINUTES


def events(bars: pd.DataFrame) -> pd.DataFrame:
    idx = bars.index
    minutes = _notice_minutes()
    if idx.tz is None:
        minutes = minutes.tz_localize(None)
    named = bars["ann_kind"].fillna("").astype(str).str.contains("binance_delist_other").to_numpy()
    hit = named & idx.isin(minutes)
    return pd.DataFrame({"direction": -1}, index=idx[hit])
