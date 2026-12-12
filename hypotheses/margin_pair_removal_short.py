r"""Binance margin pair removal: forced unwind of spot-margin positions plus a demotion signal -> short 7 days.

Event: Binance publishes "Notice of Removal of Margin Trading Pairs" (or "... Margin Token and Trading Pairs") naming
a coin (data/announcements.parquet, kind `binance_delist_other`; the coin is on the bar's `ann_kind` at the
publication minute, the notice type is identified by the publication minute of those titles - no other
`binance_delist_other` notice shares a minute with them). Short from the first HH:11 >= 15 min after publication
(ENTRY hourly), hold up to 7 days. In the explore window: 33 notices, ~110 coin events (median 3 coins per notice),
effective time a median ~163 h (~7 days) after publication.

Why the price should fall:
1. Forced flow: at the effective time Binance closes every open cross / isolated margin position in the removed
   pairs and stops lending. Spot-margin books on small alts are mostly leveraged retail LONGS (borrow USDT, buy the
   coin); they must sell or be closed out within ~7 days, while margin shorts (borrowed coin) are a thin minority on
   coins that are being removed for low usage. Net selling pressure lands on a thin spot book over the notice window.
2. Demotion: Binance removes margin pairs for low liquidity / usage; it is the first visible step of the listing
   review that ends in monitoring tags and delistings (L3: a delisting gaps the price 20-50 %). Holders who do not
   read pair-level notices (they are terse batch lists) update late.
Expected: a few hundred bps down vs other coins of the same listing age over 7 days.

Who loses: margin longs forced out at the deadline and holders who ignore the demotion. Distinct from earlier tests:
L3 (`ann_delist_follow`, full delisting notices, blocked), L11 (`delist_risk_short`, volume crossing, no notice),
L15 (`delist_peer_contagion`, coins NOT named). The earlier data check (research_log 2026-12-12) found ~30 margin
notices with symbols; the announcement file now parses symbols from notice bodies (60 notices, 301 rows with a
symbol), so the event is testable for the first time.

No thresholds (pure notice). UNIVERSE all (delisted coins included), worst-tier HL costs. Read the excess vs market
column first: removed coins are old and illiquid, and old illiquid coins bleed anyway (L15 found only that bleed).
"""
import pandas as pd

NAME = "margin_pair_removal_short"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 7 * 1440      # one event per coin per week
WARMUP_DAYS = 2
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = trade `direction` = short, 7 d (to ~the effective time)
MECHANISM = {
    "counterparty": "Binance spot-margin longs in the removed pairs (leveraged retail, forced to close by the "
                    "effective time ~7 days later) and holders who ignore pair-level demotion notices",
    "why_they_lose": "the unwind is price-insensitive and dated (positions are closed at the deadline), it lands on "
                     "thin spot books, and the removal is the first public step of Binance's listing review",
    "why_not_arbitraged": "small illiquid coins, terse batch notices few people read, squeeze risk for shorts and "
                          "tiny capacity per event; large funds cannot size it",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip + 7 d funding (~10-30 bps); needs > 100 bps gross @7d",
    "kill_rule": "confirm-year mean <= 0 or same-age excess t < 1, or forward mean net < 0 after 30 HL events",
}
_MINUTES = None


def _notice_minutes() -> pd.DatetimeIndex:
    global _MINUTES
    if _MINUTES is None:
        a = pd.read_parquet("data/announcements.parquet", columns=["ts", "kind", "title"])
        a = a[(a["kind"] == "binance_delist_other")
              & a["title"].str.contains("Removal of Margin Trading Pairs|Removal of Margin Token", regex=True)]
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
