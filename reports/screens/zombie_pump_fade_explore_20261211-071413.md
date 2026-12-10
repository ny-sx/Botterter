# Screen `zombie_pump_fade` — explore

- version `9f40f3e36a6d9b59`, family `other`
- window 2023-12-01 .. 2025-12-09, 95 events on 69 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 138
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: late buyers chasing a coordinated volume burst in an old, illiquid coin; the pump organisers distribute into them
- **why_they_lose**: the burst carries no information (no news flow in delisting-zone coins); once organisers have sold, demand falls back to its old, tiny level
- **why_not_arbitraged**: second-wave squeeze risk, perp-only shorting, books too thin for funds
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip, funding usually in favour of shorts; needs > 80 bps gross
- **kill_rule**: confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 20 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 95 | 73 | 69 | +526.9 / +781.9 | 76% | 25.0 | +0.0 | +22.08 | +1.84 | 0.488 | 2/2 | nan% | +548.9 (+1.93) |
| 1440m | fade | 95 | 73 | 69 | -576.9 / -831.9 | 23% | 25.0 | -0.0 | -22.08 | -2.03 | 0.12 | 0/2 | nan% | -554.9 (-1.95) |
| 4320m | follow | 94 | 57 | 69 | +1088.7 / +1368.3 | 80% | 25.0 | -4.7 | +44.55 | +4.79 | 2.95e+04 | 2/2 | nan% | +1110.7 (+4.89) |
| 4320m | fade | 94 | 57 | 69 | -1138.7 / -1418.3 | 19% | 25.0 | +4.7 | -44.55 | -5.02 | 0.041 | 0/2 | nan% | -1116.7 (-4.92) |
| 10080m | follow | 90 | 38 | 67 | +1457.2 / +1468.4 | 84% | 25.0 | -10.0 | +59.29 | +3.29 | 2.54e+04 | 2/2 | nan% | +1479.2 (+3.35) |
| 10080m | fade | 90 | 38 | 67 | -1507.2 / -1518.4 | 14% | 25.0 | +10.0 | -59.29 | -3.42 | 0.0498 | 0/2 | nan% | -1485.2 (-3.36) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
