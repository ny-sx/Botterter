r"""Binance monitoring tag added -> short 7 days (L20 alone; sister of `exchange_warning_short`, Binance part only).

Written together with `exchange_warning_short` to read the Binance tag on its own (the confirm year holds ~58 tag
events on perp coins, so this is the definition a later run would confirm once the rolling explore window holds
>= 50 events; now it has 38 and is not queue-eligible). Upbit events are ignored below; everything else (entry,
horizon, refractory, mechanism) is identical to the pooled file, whose docstring follows.

---
Exchange risk warning (Binance monitoring tag added, Upbit caution designation) -> short 7 days.

Event (L20 + L4, pooled because the mechanism is the same; pooling declared before any outcome was seen):
- Binance "Binance Will Extend the Monitoring Tag to Include X, Y ..." (news catalog, kind
  `binance_monitoring_tag`: one row per coin the tag is ADDED to; coins whose tag is removed in the same notice are
  `binance_monitoring_tag_removed` and are NOT events). Binance says the tagged tokens "exhibit notably higher
  volatility and risks" and "are at risk of no longer meeting our listing criteria"; users must pass a quiz every
  90 days to trade them. Since 2023-10 the reviews run quarterly, monthly since 2025-03.
- Upbit "... 유의 종목 지정 안내" (caution designation, kind `upbit_caution`): first designations only; notices
  "... 지정 기간 연장 안내" (designation period extended) are excluded, they repeat a known warning.
Short from the first HH:11 >= 15 min after publication (ENTRY hourly), hold up to 7 days, BTC-hedged.
Refractory 30 days per coin (a coin warned by both exchanges within a month counts once).
Data check before writing (no outcomes): in the explore window (to 2025-12-14) 38 Binance tag events and 17 Upbit
caution events fall on coins that already had a Binance USDT perp; the Binance tag alone (< 50) could never be
queue-eligible, the pool can. The confirm year holds ~58 Binance tag events on perp coins.

Who is on the other side: holders of the warned coin who do not exit. The warning is a dated, public step towards
delisting (Binance delisted a large share of earlier tagged coins within months; Upbit caution designations end in
delisting or are lifted after the review). After the notice (a) the coin's marginal buyer on the largest spot
venues faces friction (Binance quiz, Upbit warning banner), (b) funds, market makers and index products with
venue-quality rules cut exposure over days, not minutes, and (c) holders anchor on the pre-notice price and sell
into the following delisting notices. Expected: -150 to -400 bps excess over 7 days after the first hourly entry
(the first minutes of the reaction are not ours to take).

Why it is not arbitraged away: small, illiquid coins (capacity of a few $10k), borrow and squeeze risk for shorts
(tagged coins are favourite short-squeeze targets), and a dozen events per month. Our size is small enough.

No thresholds (pure notice). UNIVERSE all (incl. delisted coins), worst-tier HL costs.
"""
import pandas as pd

NAME = "monitoring_tag_short"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [240, 1440, 4320, 10080]
REFRACTORY_MINUTES = 30 * 1440
WARMUP_DAYS = 2
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = short, 7 d
MECHANISM = {
    "counterparty": "holders of coins a major spot venue has publicly flagged as at risk of delisting (Binance "
                    "monitoring tag, Upbit caution designation) who keep holding or buy the dip",
    "why_they_lose": "the warning is a dated step towards delisting: buyer friction on the main venues (Binance "
                     "quiz, Upbit banner), funds / market makers / index products with venue-quality rules cut "
                     "exposure over days, and many warned coins are delisted later, so supply exceeds demand for "
                     "days after the notice",
    "why_not_arbitraged": "tiny illiquid coins, short-squeeze and borrow risk on tagged coins, ~10 events a month; "
                          "capacity is a few $10k, too small for funds",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip + 7 d funding (shorts of tagged coins often pay, "
                       "~0-50 bps); needs > 150 bps gross @7d",
    "kill_rule": "same-age excess t < 1 in the confirm year, or forward mean net < 0 after 30 HL events",
}
_KEYS = None


def _event_minutes():
    """(binance tag minutes, upbit first-designation minutes), from the notice titles."""
    global _KEYS
    if _KEYS is None:
        a = pd.read_parquet("data/announcements.parquet", columns=["ts", "kind", "title"])
        bn = a[a["kind"] == "binance_monitoring_tag"]
        up = a[(a["kind"] == "upbit_caution") & a["title"].str.contains("지정", regex=False)
               & ~a["title"].str.contains("연장", regex=False)]

        def mins(df):
            t = pd.to_datetime(df["ts"], unit="ms", utc=True).dt.floor("min").drop_duplicates().sort_values()
            return pd.DatetimeIndex(t)
        _KEYS = (mins(bn), mins(up))
    return _KEYS


def events(bars: pd.DataFrame) -> pd.DataFrame:
    idx = bars.index
    bn, up = _event_minutes()
    if idx.tz is None:
        bn, up = bn.tz_localize(None), up.tz_localize(None)
    ann = bars["ann_kind"].dropna().astype(str)
    if ann.empty:
        return pd.DataFrame({"direction": []}, index=idx[:0])
    kinds = ann.str.split(",").map(lambda k: {x.strip() for x in k})
    has_bn = kinds.map(lambda k: "binance_monitoring_tag" in k).to_numpy(dtype=bool)
    has_up = kinds.map(lambda k: "upbit_caution" in k).to_numpy(dtype=bool)
    hit = has_bn & ann.index.isin(bn)
    return pd.DataFrame({"direction": -1}, index=ann.index[hit])
