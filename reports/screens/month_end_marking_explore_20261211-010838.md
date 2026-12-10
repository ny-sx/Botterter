# Screen `month_end_marking` — explore

- version `93b02fef0743adef`, family `other`
- window 2023-12-01 .. 2025-12-09, 45 events on 27 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 132
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: buyers after the month-end mark of illiquid tokens that funds and treasuries leaned on (bought into, or held back selling) to raise their reported NAV
- **why_they_lose**: the month-end price carries a temporary marking premium that reverses in the first days of the new month
- **why_not_arbitraged**: small coins, 12 events per year per coin, day-clustered risk; nobody builds a desk for it
- **cost_budget_bps**: HL taker ~20-30 bps round trip on small coins per leg + funding; needs > 50 bps per leg at 3 d
- **kill_rule**: confirm-year mean <= 0 at 3 d; or 12 forward month-ends with a negative spread

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 375 | 45 | 27 | -33.2 / +8.3 | 52% | 20.6 | +0.0 | -0.62 | -0.56 | 0.246 | 1/3 | 39% | -15.7 (-0.20) |
| 1440m | fade | 375 | 45 | 27 | -7.9 / -52.8 | 42% | 20.6 | -0.0 | +0.62 | -0.30 | 0.166 | 0/3 | 56% | +9.7 (+0.07) |
| 4320m | follow | 375 | 45 | 27 | +14.6 / -9.8 | 49% | 20.6 | -1.6 | +1.71 | -0.49 | 0.329 | 2/3 | 33% | +32.2 (-0.31) |
| 4320m | fade | 375 | 45 | 27 | -55.7 / -28.8 | 47% | 20.6 | +1.6 | -1.71 | +0.08 | 0.209 | 1/3 | 44% | -38.2 (+0.25) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
