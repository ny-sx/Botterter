# Screen `thin_pump_fade_hl` — explore

- version `00e72943e13fdc33`, family `other`
- window 2023-12-01 .. 2025-12-10, 10 events on 9 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 161
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: late buyers chasing a coordinated volume burst in an old, thin coin; the pump organisers distribute into them
- **why_they_lose**: the burst carries no news; once organisers have sold, demand falls back to its old level
- **why_not_arbitraged**: second-wave squeeze risk, thin books, funds do not short 25 % pumps
- **cost_budget_bps**: HL taker round trip ~20-30 bps on thin coins, funding usually in favour of shorts after a pump; needs > 80 bps gross
- **kill_rule**: confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 20 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 10 | 10 | 9 | -1125.5 / -828.1 | 40% | 22.2 | +0.0 | -49.70 | -1.89 | 0.278 | 0/1 | nan% | -1106.3 (-1.86) |
| 1440m | fade | 10 | 10 | 9 | +1081.1 / +778.1 | 60% | 22.2 | -0.0 | +49.70 | +1.82 | 3.5 | 1/1 | nan% | +1100.3 (+1.85) |
| 4320m | follow | 10 | 10 | 9 | -972.2 / -640.9 | 40% | 22.2 | -224.3 | -42.79 | -1.50 | 0.263 | 0/1 | nan% | -953.0 (-1.47) |
| 4320m | fade | 10 | 10 | 9 | +927.8 / +590.9 | 60% | 22.2 | +224.3 | +42.79 | +1.43 | 2.95 | 1/1 | nan% | +947.0 (+1.46) |
| 10080m | follow | 10 | 9 | 9 | -912.9 / -265.5 | 50% | 22.2 | -230.5 | -40.12 | -0.94 | 0.661 | 0/1 | nan% | -893.7 (-0.92) |
| 10080m | fade | 10 | 9 | 9 | +868.5 / +215.5 | 50% | 22.2 | +230.5 | +40.12 | +0.90 | 0.752 | 1/1 | nan% | +887.7 (+0.91) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
