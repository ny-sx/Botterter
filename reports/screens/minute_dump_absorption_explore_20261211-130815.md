# Screen `minute_dump_absorption` — explore

- version `74f5b9bcb7f2eb68`, family `other`
- window 2023-12-01 .. 2025-12-10, 294 events on 65 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 160
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: a one-off impatient seller (fund unwind, unlock recipient, liquidated account) who dumps size with a market order
- **why_they_lose**: they pay a temporary price impact that makers recover by reselling the inventory over hours
- **why_not_arbitraged**: fast makers take the first minutes; the hours-long part carries the risk that the seller was informed, so inventory holders cut size
- **cost_budget_bps**: HL taker round trip ~15-25 bps (maker-first entry halves it); needs > 40 bps gross at 1 d
- **kill_rule**: confirm-year mean net <= 0 at 1 d, or forward mean net < 0 after 50 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 561 | 207 | 65 | +39.0 / +4.8 | 51% | 20.2 | +0.0 | +2.93 | +0.00 | 0.126 | 2/3 | 57% | +56.2 (+0.72) |
| 240m | fade | 561 | 207 | 65 | -79.4 / -45.0 | 40% | 20.2 | -0.0 | -2.93 | -1.69 | 0.0647 | 0/3 | 30% | -62.2 (-0.97) |
| 1440m | follow | 561 | 207 | 65 | +18.3 / -44.4 | 46% | 20.2 | +0.0 | +1.91 | +0.15 | 0.144 | 2/3 | 57% | +35.5 (+0.56) |
| 1440m | fade | 561 | 207 | 65 | -58.7 / +1.4 | 50% | 20.2 | -0.0 | -1.91 | -1.11 | 0.092 | 1/3 | 32% | -41.5 (-0.70) |
| 4320m | follow | 561 | 155 | 65 | +48.3 / -91.9 | 46% | 20.2 | +3.7 | +3.39 | +0.36 | 0.21 | 1/3 | 49% | +65.5 (+0.61) |
| 4320m | fade | 561 | 155 | 65 | -88.7 / +42.3 | 52% | 20.2 | -3.7 | -3.39 | -0.94 | 0.061 | 1/3 | 36% | -71.5 (-0.70) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
