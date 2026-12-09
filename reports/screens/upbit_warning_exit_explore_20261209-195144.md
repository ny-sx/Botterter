# Screen `upbit_warning_exit` — explore

- version `f374454ee566d283`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 6 events on 4 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 79
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: Korean retail holders of a coin flagged or delisted by Upbit, and dip buyers on other venues
- **why_they_lose**: forced / fear-driven selling through one venue before a dated deadline; price-insensitive
- **why_not_arbitraged**: small illiquid caps, short supply on perps is thin, drift lasts days, Korean notices are not read by most global desks
- **cost_budget_bps**: 25 bps round trip (worst HL tier) + funding over 1-7 days; needs > 100 bps gross @3d
- **kill_rule**: forward ledger on HL: mean net < 0 after 20 events, or Upbit stops pre-announcing delistings

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 6 | 6 | 4 | +227.0 / -42.6 | 50% | 25.0 | +0.0 | +10.08 | +0.58 | 1.81 | 1/1 | nan% | +249.0 (+0.63) |
| 1440m | fade | 6 | 6 | 4 | -277.0 / -7.4 | 50% | 25.0 | -0.0 | -10.08 | -0.70 | 0.533 | 0/1 | nan% | -255.0 (-0.65) |
| 4320m | follow | 6 | 6 | 4 | +1586.1 / +2057.1 | 83% | 25.0 | -4.1 | +64.44 | +3.38 | 1.06 | 1/1 | nan% | +1608.1 (+3.43) |
| 4320m | fade | 6 | 6 | 4 | -1636.1 / -2107.1 | 17% | 25.0 | +4.1 | -64.44 | -3.49 | 0.762 | 0/1 | nan% | -1614.1 (-3.44) |
| 10080m | follow | 6 | 6 | 4 | +2474.6 / +2750.2 | 100% | 25.0 | -8.2 | +99.98 | +3.25 | 1.03 | 1/1 | nan% | +2496.6 (+3.28) |
| 10080m | fade | 6 | 6 | 4 | -2524.6 / -2800.2 | 0% | 25.0 | +8.2 | -99.98 | -3.31 | 0.782 | 0/1 | nan% | -2502.6 (-3.28) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
