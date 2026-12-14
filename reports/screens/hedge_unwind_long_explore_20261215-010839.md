# Screen `hedge_unwind_long` — explore

- version `e217f7778be42db2`, family `funding_oi`
- window 2023-12-01 .. 2025-12-13, 35 events on 39 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 321
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: shorts who keep pressing a coin with negative funding after the locked-token hedgers have closed their hedge (and the spot behind it was sold off-book)
- **why_they_lose**: they read negative funding as bearish flow, but it was hedging demand that has just left; the supply overhang it represented is gone
- **why_not_arbitraged**: the hedge closure is only visible as an OI drop without a price move; few traders separate it from an ordinary long liquidation, and unlock calendars are noisy
- **cost_budget_bps**: HL taker ~10-25 bps round trip, funding received while it stays negative; needs > 40 bps gross at 3 d
- **kill_rule**: confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 20 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 67 | 20 | 39 | -41.9 / -77.4 | 34% | 17.1 | +0.0 | -1.45 | +0.13 | 0.455 | 0/1 | 0% | +28.9 (+0.75) | -27.8 (+0.39) |
| 240m | fade | 67 | 20 | 39 | +7.6 / +32.0 | 55% | 17.1 | -0.0 | +1.45 | -0.76 | 0.316 | 1/1 | 100% | -28.9 (-0.75) | +21.8 (-0.50) |
| 1440m | follow | 66 | 19 | 39 | +170.5 / +110.9 | 64% | 17.0 | +0.0 | +11.01 | +0.64 | 0.607 | 1/1 | 100% | +128.8 (+0.99) | +184.6 (+0.71) |
| 1440m | fade | 66 | 19 | 39 | -204.6 / -146.9 | 32% | 17.0 | -0.0 | -11.01 | -0.81 | 0.329 | 0/1 | 0% | -128.8 (-0.99) | -190.6 (-0.74) |
| 4320m | follow | 66 | 19 | 39 | -19.9 / -15.3 | 48% | 17.0 | +19.5 | -0.17 | +0.30 | 0.418 | 0/1 | 0% | +162.7 (+1.85) | -5.9 (+0.36) |
| 4320m | fade | 66 | 19 | 39 | -14.2 / -16.7 | 44% | 17.0 | -19.5 | +0.17 | -0.44 | 0.493 | 0/1 | 100% | -162.7 (-1.85) | -0.1 (-0.38) |
| 10080m | follow | 66 | 14 | 39 | -233.4 / -170.7 | 41% | 17.0 | +41.4 | -12.71 | -2.25 | 0.303 | 0/1 | 0% | +140.2 (-0.31) | -219.4 (-2.18) |
| 10080m | fade | 66 | 14 | 39 | +199.3 / +134.7 | 58% | 17.0 | -41.4 | +12.71 | +2.09 | 1.23 | 1/1 | 100% | -140.2 (+0.31) | +213.4 (+2.16) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
