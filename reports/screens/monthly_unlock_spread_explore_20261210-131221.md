# Screen `monthly_unlock_spread` — explore

- version `ce86e969e7d813c0`, family `listing_event`
- window 2023-12-01 .. 2025-12-09, 738 events on 401 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 123
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders ignoring the monthly vesting calendar of young tokens (retail), buying from recipients and market-making-loan desks that pre-hedge or sell their known, dated tranche
- **why_they_lose**: a dated supply shock every month on the TGE day; recipients sell or short ahead of it
- **why_not_arbitraged**: needs a per-coin vesting calendar; young thin coins with squeeze risk; small capacity
- **cost_budget_bps**: ~30-40 bps round trip (worst HL tier) per leg + 3 d funding; needs > 80 bps gross spread
- **kill_rule**: spread mean <= 0 on the confirm year, or the short leg alone not beating same-age placebo forward

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 8117 | 738 | 401 | -25.8 / -19.3 | 48% | 24.5 | +0.0 | -0.05 | -3.81 | 0.012 | 0/3 | 38% | -4.3 (-1.29) |
| 1440m | fade | 8117 | 738 | 401 | -23.2 / -30.0 | 47% | 24.5 | -0.0 | +0.05 | -1.92 | 0.0178 | 1/3 | 44% | -1.7 (+0.59) |
| 4320m | follow | 8063 | 246 | 398 | -27.0 / -21.7 | 49% | 24.5 | -0.2 | -0.10 | -1.74 | 0.051 | 0/3 | 44% | -5.5 (-0.16) |
| 4320m | fade | 8063 | 246 | 398 | -22.0 / -26.2 | 48% | 24.5 | +0.2 | +0.10 | -1.85 | 0.0455 | 1/3 | 43% | -0.5 (-0.27) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
