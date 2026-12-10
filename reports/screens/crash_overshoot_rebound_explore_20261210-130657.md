# Screen `crash_overshoot_rebound` — explore

- version `c059557371c50783`, family `other`
- window 2023-12-01 .. 2025-12-09, 370 events on 64 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 120
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: liquidated longs, cross-margin accounts and stop orders selling alts price-insensitively in a market-wide deleveraging
- **why_they_lose**: forced, simultaneous selling into books whose market makers have withdrawn; the price concession is a liquidity premium that reverts as books refill
- **why_not_arbitraged**: providers are themselves capital- and risk-constrained exactly in a crash; rare days, catching knives is career risk for funds
- **cost_budget_bps**: HL taker ~15-30 bps round trip (wider spreads on crash days) + 1 d funding; needs > 60 bps
- **kill_rule**: confirm-year mean <= 0, or the 1 d rebound not beating costs on the next 5 crash days forward

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 855 | 67 | 64 | +67.0 / +39.5 | 57% | 20.0 | +0.0 | +4.35 | +2.19 | 1.98 | 2/3 | 80% | +83.9 (+2.71) |
| 240m | fade | 855 | 67 | 64 | -106.9 / -77.4 | 37% | 20.0 | -0.0 | -4.35 | -3.41 | 0.0542 | 0/3 | 13% | -89.9 (-2.89) |
| 1440m | follow | 855 | 67 | 64 | +148.4 / +96.2 | 56% | 20.0 | +0.0 | +8.42 | +2.54 | 3 | 3/3 | 80% | +165.3 (+2.86) |
| 1440m | fade | 855 | 67 | 64 | -188.3 / -142.1 | 42% | 20.0 | -0.0 | -8.42 | -3.30 | 0.0655 | 0/3 | 15% | -171.3 (-2.97) |
| 4320m | follow | 855 | 48 | 64 | +249.4 / +112.0 | 55% | 20.0 | +9.2 | +13.48 | +1.90 | 1.35 | 2/3 | 87% | +266.4 (+2.07) |
| 4320m | fade | 855 | 48 | 64 | -289.4 / -155.3 | 43% | 20.0 | -9.2 | -13.48 | -2.30 | 0.0999 | 1/3 | 13% | -272.4 (-2.13) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
