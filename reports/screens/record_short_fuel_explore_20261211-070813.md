# Screen `record_short_fuel` — explore

- version `ddd5666d0b00abc7`, family `funding_oi`
- window 2023-12-01 .. 2025-12-09, 97 events on 37 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 135
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: crowded shorts who open into a record open interest while paying negative funding
- **why_they_lose**: a record short stock is squeeze fuel: up-moves force price-insensitive covering (stops, margin, funding bleed)
- **why_not_arbitraged**: standing against a record short book risks that the shorts are informed (unlock hedges); skewed path-dependent payoff
- **cost_budget_bps**: HL taker ~12-25 bps round trip; longs receive negative funding (helps); needs > 40 bps gross
- **kill_rule**: confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 97 | 79 | 37 | -49.5 / -89.8 | 44% | 20.1 | +0.0 | -1.46 | -0.69 | 0.103 | 0/1 | 20% | -32.4 (-0.50) |
| 1440m | fade | 97 | 79 | 37 | +9.3 / +39.8 | 52% | 20.1 | -0.0 | +1.46 | +0.26 | 0.304 | 1/1 | 80% | +26.4 (+0.44) |
| 4320m | follow | 97 | 60 | 37 | +174.4 / +38.6 | 56% | 20.1 | +50.7 | +9.67 | +0.76 | 1.19 | 1/1 | 60% | +191.6 (+0.88) |
| 4320m | fade | 97 | 60 | 37 | -214.7 / -78.4 | 43% | 20.1 | -50.7 | -9.67 | -1.05 | 0.095 | 0/1 | 40% | -197.6 (-0.93) |
| 10080m | follow | 95 | 39 | 37 | +275.5 / -182.9 | 47% | 20.2 | +87.3 | +14.67 | +0.73 | 1.56 | 1/1 | 60% | +292.6 (+0.79) |
| 10080m | fade | 95 | 39 | 37 | -315.8 / +132.9 | 53% | 20.2 | -87.3 | -14.67 | -0.89 | 0.13 | 0/1 | 40% | -298.6 (-0.82) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
