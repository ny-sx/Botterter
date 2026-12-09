# Screen `round_number_cross` — explore

- version `35b5ed8b5fcd5a9d`, family `other`
- window 2023-12-01 .. 2025-12-08, 381 events on 65 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 92
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: retail stop orders clustered just beyond round prices (stop-losses of longs below, of shorts above)
- **why_they_lose**: their stops fire together as market orders once the level breaks, so they are filled at the worst prices of a cascade they cause
- **why_not_arbitraged**: small per-event size, needs fast execution; HFT may front-run the first minutes but the cascade can last hours
- **cost_budget_bps**: HL taker round trip 10-25 bps; needs > 30 bps gross at 4 h
- **kill_rule**: forward ledger mean net <= 0 after 300 events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 15m | follow | 459 | 243 | 65 | -282.2 / -39.1 | 36% | 20.1 | -13.03 | -2.38 | 0.0291 | 1/3 | 17% | -265.1 (-1.29) |
| 15m | fade | 459 | 243 | 65 | +242.0 / -1.4 | 49% | 20.1 | +13.03 | -0.19 | 0.0343 | 2/3 | 72% | +259.1 (+0.90) |
| 60m | follow | 459 | 243 | 65 | -415.5 / -66.1 | 37% | 20.1 | -19.66 | -1.84 | 0.0307 | 1/3 | 19% | -398.4 (-1.14) |
| 60m | fade | 459 | 243 | 65 | +375.3 / +28.6 | 55% | 20.1 | +19.66 | +0.18 | 0.0492 | 2/3 | 79% | +392.4 (+0.89) |
| 240m | follow | 459 | 243 | 65 | -519.4 / -103.7 | 34% | 20.1 | -24.83 | -1.80 | 0.0437 | 0/3 | 9% | -502.3 (-1.31) |
| 240m | fade | 459 | 243 | 65 | +479.2 / +68.0 | 60% | 20.1 | +24.83 | +0.65 | 0.0736 | 2/3 | 85% | +496.3 (+1.14) |
| 1440m | follow | 459 | 243 | 65 | -494.7 / -132.4 | 40% | 20.1 | -23.60 | -0.39 | 0.0745 | 2/3 | 9% | -477.6 (-0.06) |
| 1440m | fade | 459 | 243 | 65 | +454.5 / +94.1 | 58% | 20.1 | +23.60 | -0.38 | 0.109 | 1/3 | 87% | +471.6 (-0.05) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
