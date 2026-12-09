# Screen `listing_anchor_breakeven` — explore

- version `c95393b60a37b306`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 366 events on 162 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 97
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: buyers of the rally back to the listing price (chasers, short covering) facing the listing cohort's breakeven supply
- **why_they_lose**: the largest holder cohort sells at its cost basis (disposition effect), capping the rally
- **why_not_arbitraged**: young thin coins, squeeze risk, a level nobody publishes; capacity is small
- **cost_budget_bps**: ~25-40 bps round trip (worst HL tier) + funding over 3 d; needs > 150 bps gross plus the alt-bleed base rate
- **kill_rule**: same-age excess <= 0 or forward ledger mean net < 0 after 30 events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 369 | 220 | 162 | +191.6 / +178.6 | 59% | 24.7 | +0.0 | +8.77 | +2.66 | 0.49 | 2/2 | 76% | +213.3 (+2.93) |
| 1440m | fade | 369 | 220 | 162 | -240.9 / -228.6 | 40% | 24.7 | -0.0 | -8.77 | -3.28 | 0.0477 | 0/2 | 24% | -219.3 (-3.01) |
| 4320m | follow | 367 | 133 | 161 | +368.3 / +363.0 | 59% | 24.7 | -6.4 | +15.94 | +3.03 | 4.61 | 2/2 | 75% | +389.9 (+3.16) |
| 4320m | fade | 367 | 133 | 161 | -417.6 / -413.0 | 39% | 24.7 | +6.4 | -15.94 | -3.32 | 0.0444 | 0/2 | 25% | -395.9 (-3.19) |
| 10080m | follow | 361 | 80 | 160 | +475.2 / +634.5 | 62% | 24.6 | -13.4 | +20.28 | +2.45 | 1.8 | 1/2 | 50% | +496.9 (+2.56) |
| 10080m | fade | 361 | 80 | 160 | -524.5 / -684.5 | 37% | 24.6 | +13.4 | -20.28 | -2.70 | 0.0775 | 1/2 | 50% | -502.9 (-2.59) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
