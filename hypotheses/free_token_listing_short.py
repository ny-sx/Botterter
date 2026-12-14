r"""Free-token supply at listing (new L23): coins handed out free by Binance (HODLer Airdrops, Launchpool, Megadrop)
-> short their new USD-M perp from day 1 for 7 days, measured against other new perps of the same age.

Event: a coin's Binance USD-M perp reaches listed_days = 1 (as in `new_perp_fade`) AND a Binance notice of kind
`binance_launchpool` named the coin 0-60 days before that bar (point in time: notice ts <= decision bar). Titles
checked before writing (no outcomes): 2024-25 notices are "Introducing X on Binance HODLer Airdrops! Earn X With
Retroactive BNB Simple Earn Subscriptions" and "Introducing X on Binance Launchpool! Farm X by Staking BNB ...".
Count check (no outcomes): 67 events in the explore window (2023-12 .. 2025-12), notice a median 4 days before
the perp's day 1 (10-90 %: 1-14 d); 25 more coins got the notice only after their perp existed: those are L7
(`airdrop_supply_fade`, notice-time event, 24 events, dropped for count) and are excluded here by construction.
28 of the 67 coins are on HL today.

Difference from earlier files: `new_perp_fade` (blocked) pooled every new perp, and the young-coin bleed explained
it fully (same-age placebo coins fell as much). This file asks the narrower question that the bleed cannot answer:
do free-distribution tokens bleed MORE than other new perps of the same age? The screen's "excess vs market"
column (same universe, same listing-age bucket < 90 d, BTC-hedged) is the read; the pooled net is NOT evidence.
Pre-registered reading rule: I will not confirm (and will flag it as confounded) unless the same-age excess at
7 d has t >= 2 with the same sign as the net, even if the queue lists the file as eligible.

Who is on the other side: buyers of the new perp and spot in its first week (exchange-listing momentum chasers,
market makers' inventory) absorb supply from (a) BNB holders who received the token for free with zero cost basis
and did not choose it (they sell over days as they notice the balance), and (b) the larger project unlock that a
Binance "featured" low-float listing carries. Their supply is known in size (the notice states the airdrop amount)
and dated, but it is spread over many small accounts, so it arrives over days, not in the first hour.

Why it is not arbitraged: new perps are thin and squeeze-prone in week one (funding spikes, max-leverage changes),
borrow is unavailable on spot, and the window is one week per coin; capacity is small.
No thresholds beyond the 60-day notice window (chosen so the airdrop is the coin's listing package, not an old
Launchpool from years before). UNIVERSE all (incl. delisted), worst-tier HL costs, hourly entry.
"""
import pandas as pd

NAME = "free_token_listing_short"
FAMILY = "listing_event"
UNIVERSE = "all"
ENTRY = "hourly"
HORIZONS = [1440, 4320, 10080]
REFRACTORY_MINUTES = 30 * 1440
WARMUP_DAYS = 0
CONFIRM = {"horizon": 10080, "side": "follow"}   # follow = short, 7 d
MECHANISM = {
    "counterparty": "first-week buyers of a newly listed perp/spot whose token Binance just distributed for free "
                    "to BNB holders (HODLer Airdrops / Launchpool / Megadrop)",
    "why_they_lose": "zero-cost-basis recipients who did not choose the token sell over the first days, on top of "
                     "the low-float listing's unlock supply; buyers chase the listing and absorb it",
    "why_not_arbitraged": "new perps are thin, squeeze-prone and funding-volatile in week one, spot borrow is "
                          "unavailable, one week per coin; capacity a few $10k per event",
    "cost_budget_bps": "worst HL tier ~30-40 bps round trip + 7 d funding on a new perp (0-100 bps either way); "
                       "needs > 150 bps EXCESS over same-age new perps @7d",
    "kill_rule": "same-age excess t < 2 in explore (then not confirmed), or forward HL mean net < 0 after 20 events",
}
_CACHE = None
DAY_MS = 86_400_000


def _tables():
    """(symbol -> notice ms list of kind binance_launchpool, onboard minute -> coins listed at that minute)."""
    global _CACHE
    if _CACHE is None:
        a = pd.read_parquet("data/announcements.parquet", columns=["ts", "kind", "symbol"])
        a = a[(a["kind"] == "binance_launchpool") & a["symbol"].notna()]
        notices = {s: sorted(g["ts"].astype("int64").tolist()) for s, g in a.groupby("symbol")}
        lst = pd.read_parquet("data/listings.parquet", columns=["coin", "bn_onboard_ms"]).dropna()
        lst["m"] = (lst["bn_onboard_ms"] / 60_000).round().astype("int64")
        onboard = {m: g["coin"].tolist() for m, g in lst.groupby("m")}
        _CACHE = (notices, onboard)
    return _CACHE


def events(bars: pd.DataFrame) -> pd.DataFrame:
    """The bars carry no coin name: the coin is identified by its onboard minute (bar time - listed_days), matched
    to data/listings.parquet. When several coins share that minute, the event is kept only if ALL of them had a
    notice (3 such mixed groups in the whole history are dropped rather than guessed)."""
    ld = bars["listed_days"]
    hit = (ld >= 1.0) & (ld.shift(1) < 1.0)
    idx = bars.index[hit.to_numpy()]
    notices, onboard = _tables()
    keep = []
    for t, d in zip(idx, ld[hit].to_numpy()):
        t_ms = int(pd.Timestamp(t).value // 1_000_000)
        coins = onboard.get(int(round((t_ms - d * DAY_MS) / 60_000)), [])
        keep.append(bool(coins) and all(
            any(0 <= t_ms - n <= 60 * DAY_MS for n in notices.get(c, [])) for c in coins))
    return pd.DataFrame({"direction": -1}, index=idx[keep])
