# Counterparty map — start from who pays, not from a pattern

_Created 2026-12-09 after an external review ("from pattern search to counterparty search") was checked against the repo. Summary of that check: `research_log.md` 2026-12-09 (review)._

## Why
Discovery has screened 23 hypotheses over 4 runs with 0 confirmation attempts, and the factor sweep found 0 candidates in 114 cells (`reports/factors.md`). Every hypothesis named a "who loses" in its docstring, but all of them were triggered by Binance 1m price, volume, OI, premium or taker-flow patterns. The counterparty was asserted, never observed. Their gross markouts were ≈ 0 or carried by a few tail days (`wiki/hypotheses.md`). Price/volume triggers on the ~100 liquid coins are the most crowded place to search.

So new hypotheses start from a **counterparty whose behaviour we can observe or date**: a forced, constrained or one-off flow. Each must answer five questions **before** exploration. Those answers are the file's `MECHANISM` memo, and a confirmation is refused without it.
1. **counterparty** — who is on the other side?
2. **why_they_lose** — the constraint, mistake or forced flow.
3. **why_not_arbitraged** — the friction, capacity, risk or attention that keeps it alive.
4. **cost_budget_bps** — round trip plus funding over the horizon, and the gross needed.
5. **kill_rule** — what forward evidence or market change retires it.

Durability ranking (most to least durable): structure / risk transfer → execution / microstructure → information / events → behavioural flow. The funding/basis structure has already failed twice (see `failed/`). Microstructure needs the event-driven runtime and longer HL data (HL L2/trades/positions start 2026-12-06/07). **Exchange events are the first map** because they are dated, forced or one-off, testable over years (`data/announcements.parquet` + the extended universe incl. delisted coins), and suit small capital: thin coins and few, timed trades.

## Map 1: listing and delisting events (2026-12-09)
Tools: `ann_kind` / `listed_days` on event bars, `UNIVERSE = "all"`, `ENTRY = "hourly"` (the hourly runtime cannot catch the first minutes after a notice), horizons up to 7 days with funding.

| # | event | counterparty | why they lose | why not arbitraged | side, horizon | hypothesis | status |
|---|---|---|---|---|---|---|---|
| L1 | Upbit KRW listing | Korean retail chasing the listing pump | one-off attention shock, demand front-loaded into the first hours | shorting a pump is squeeze-prone, small caps, slow drift | short, 1–7 d | `ann_krw_listing_fade` | **lead**: t 4.1 @7d, same-age excess +1315 bps (t 5.5); explore e 5.7 after the sigma fix; confirmation held by the human (see hypotheses.md) |
| L2 | Binance USD-M perp launch | launch-week longs | pent-up hedging / short supply (airdrops, unlocks, spot holders) arrives over days | low OI caps, squeezes, negative funding for shorts | short from day 1, 1–7 d | `new_perp_fade` | dropped: alt-bleed base rate, excess t 1.4 |
| L3 | Binance spot / perp delisting notice | holders forced to exit before the deadline; dip buyers | price-insensitive selling spread over the days before the effective date | illiquid, leaving the main venue, capacity-limited | short, 1–7 d | `ann_delist_follow` | parked: strong (excess t 2.7) but 1 HL coin |
| L4 | Upbit caution designation (거래 유의 종목) | Korean holders of a flagged coin | holders leave before a possible delisting | as L3 | short, 1–7 d | `upbit_warning_exit` (with delistings) | **not testable**: 6 events / 4 coins on Binance perps in the explore window (most flagged coins have no Binance perp); forward-only lead |
| L6 | Binance "Will Add X on Earn, Buy Crypto, Convert, Margin (& Futures)" (`binance_listing_other`) | holders of fresh Alpha / airdropped tokens who finally get Binance liquidity (we first guessed the opposite: new retail buyers) | zero-cost-basis supply meets the new venue; retail-channel demand is smaller than the supply | young, thin, squeeze-prone coins | short, 1–7 d | `binance_access_follow` (long; failed) | **regime lead** 2026-12-09: the long side lost −2572 bps @7d (t −4.2, 49 events); short-side same-age excess +1571 bps @7d (t 5.4, 119 events, `research/chk_event_excess_r2.py --access --years`) but **2024 −442, 2025 +2443**: a 2025 (Binance Alpha era) effect; HL subset 19 events, excess +337 @7d, ≈ 0 @1–3d; **2026-12-10** pooled L5+L6+L7 REGIME file `binance_listing_exit_fade`: short @7d t 4.22, e 20.2, but 49 events (< 50, not eligible); same-age excess 2024 −163 / 2025 +2181; HL n 16, excess +114 @7d |
| L7 | Binance HODLer airdrop / Launchpool / Megadrop notice on an existing perp | perp longs absorbing airdropped supply | recipients are price-insensitive sellers | as L6 | short, 1–7 d | `airdrop_supply_fade` | 24 events, short @7d +3294 bps, t 3.9, years 1/2 — same 2025 regime, too few |
| L8 | Perp age crosses 180 / 365 days (vesting-cliff proxy) | holders absorbing unlocked tokens | dated supply | public calendars | short, 1–7 d | `unlock_cliff_fade` | dead: same-age excess ≈ 0, identical to placebo ages |
| L9 | Binance spot / margin pair removal | inattentive holders of a demoted coin | — | — | short | `pair_removal_fade` | **not testable**: 116 of 121 notices have no coin symbol (coins are in the notice body). 2026-12-13: symbols are now parsed (margin 301 / spot 707 rows); re-tested as `margin_pair_removal_short` (L9a) and `spot_pair_removal_short` (L9b), see hypotheses.md |
| L10 | Listing-day VWAP regained after a −25 % drawdown (30–365 days old) | rally buyers meeting the listing cohort's breakeven supply | disposition effect at the largest cost basis | thin young coins | short, 3 d | `listing_anchor_breakeven` | dropped 2026-12-10: t 3.03 @3d, but same-age excess +18 bps (t 0.13): alt bleed |
| L5 | Binance spot listing of a coin with a perp | announcement chasers | early holders finally get liquidity ("sell the news") | slow, squeeze-prone drift in small caps | short, 1–7 d | `ann_spot_listing_fade` | dropped: 20 events, t 1.6 |
| L12 | Young coin regains its listing high after a >= 40 % drawdown | young-coin shorts, drawdown sellers | (expected) no breakeven supply left, shorts underwater | thin young coins | long, 3 d | `young_ath_reclaim` | dead 2026-12-11: sign reversed (failed retest, intraday); excess ≈ 0 from the day's close |
| L13 | Day-1 close location of a new perp (top / bottom third) | day-1 buyers vs airdrop / unlock supply | (expected) the close shows whether supply was absorbed | day-1 chaos | long top / short bottom, 7 d | `listing_day1_absorption` | dead 2026-12-11: pooled t 3.7 is the bleed (187 short vs 51 long events); the long side also underperforms |
| P3 | Pump burst in an old delisting-zone coin (age >= 365 d, < $5M/day, 8x volume, +25 %) | late buyers of a coordinated pump | organisers distribute; no news flow behind the burst | perp-only shorting, second-wave squeezes, thin books | short, 3–7 d | `zombie_pump_fade` | **real but untradeable** 2026-12-11: old-coin excess +1214 bps @3d (t 5.3), but 1 of 69 coins is on HL |

`binance_monitoring_tag` (backfilled 2026-12-13, 28 notices / 148 coins): see L20 in the hypothesis library (2026-12-14: +2014 bps @7d net on 38 events, below the 50-event floor). `binance_delist_other` is mostly margin-pair removals, not forced selling.

Known biases of this map:
- Extra-universe coins have no funding data, so funding counts as 0. That is optimistic for shorts in coins whose funding is negative.
- Perps that stop trading before the exit drop out of the markout. For delistings this is pessimistic for the short.
- `listed_days` for extra-universe coins comes from Binance `onboardDate` (data/bulk_extra.json; since 2026-12-09).

## External framing (Qiita botter Advent 2026, round1129)
- Edge ≈ number of predictable counterparties × prediction accuracy × flow size × lack of competition. "Predictable" = no discretion: stops, liquidations, cancels, TWAPs, (less so) deposits/withdrawals. Point edges (one counterparty's habit) are small and decay as soon as 2–3 others take the same flow; exploiting someone makes you predictable in turn.
- **Fixed-ratio conversion anchors** (PLT→APT swap, ENJ one-way chain migration, fractional NFTs): the price is anchored to a conversion value and the spread lives on the risk that the route changes or closes. Untestable here (23 swap/migration notices, 7 with a symbol, mostly 2018–20; HL perps never carry the convertible leg). A spread caused by a *closed* route is a trap. Not pursued. See [sources](../sources/qiita_advent_2026.md).

## Next maps (not started)
- **Leveraged / liquidation-prone traders on HL**: liquidation prices of the top-100 accounts (`positions`, since 2026-12-07), and HL trades with addresses. Forward-only until about 4 weeks of data exist.
- **Funding payers**: only with a new angle. Plain carry failed twice; following the payer of deep negative funding (hedger-supply angle, `neg_funding_supply_short`, 2026-12-10) is flat too (gross ~ -18 bps @3d).
- **Maker / microstructure**: needs the event-driven runtime (not built) and HL L2 history.

## Forced-flow checklist (added 2026-12-15, edge report: 磯野 / Qiita "forced trades")
Answer these before the five MECHANISM answers whenever the counterparty is a forced flow (liquidations, stops, TWAPs, index or deadline flows).
1. **One line: who is forced, and when.** For example: "top-100 accounts with ≥ $5M liquidation notional within 1 % of mark".
   - If you cannot write down who is forced and when, the signal is market colour. It may condition another signal; it is not a hypothesis.
   - Evidence: crowd L/S ratios work loosely at long horizons and not at trading horizons (Hoheto 2022, Qiita). Ours agree: `top_trader_divergence` t −2.7, `whale_concentration_follow`, `retail_*` are all dead.
2. **Schedule and footprint.** Name the data where the forced flow is dated in advance (deadline, liquidation price, TWAP cadence) and where it shows after the fact (OI drop, zero-hash trades).
3. **First price you can actually get.** Measure from the first fill our runtime could make (HH:11, or the 15-min event grid) with costs. Do not measure from the event minute.
4. **Crash-day P&L first.** Before choosing size, read the idea's P&L on the largest crash days (`research/chk_crash_days.py`). A forced-flow trade that is right on average can lose months in minutes (まっすん: −$480k in 10 min on 2025-10-11).
5. **You become predictable too.** Point edges decay when 2–3 others take the same flow, and the author's TWAP bot was hunted. Put "our fills get front-run / adverse markout" in the kill_rule.

HL mechanics behind such flows are in the [constants ledger](../markets/hyperliquid.md). For example, liquidations above $100k go to the book in 20 % steps with a 30 s cooldown, and TWAP slices fire every 30 s.

## How to add a row
Write the five answers first (one line each), then one hypothesis file per row with `MECHANISM`, explore it, and record the result in `hypotheses.md` and in the status column here. Do not add a row whose counterparty you cannot name or date.
