# Screen `neg_funding_supply_short` — explore

- version `da05e07f56b3916d`, family `funding_oi`
- window 2023-12-01 .. 2025-12-09, 385 events on 52 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 125
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: perp longs and dip buyers fading 'crowded shorts', and carry collectors long for the funding
- **why_they_lose**: the shorts paying deep funding are hedgers of locked / farmed spot that cannot be borrowed; their hedge front-runs supply that hits spot as it unlocks, so the price drifts down by more than the funding the longs collect
- **why_not_arbitraged**: no spot borrow (the reason funding is negative at all); shorting into negative funding costs ~2 % a day and squeezes are violent, so funds avoid it
- **cost_budget_bps**: HL taker ~20 bps round trip + paying ~1-2 bp/h funding for 3 d (~70-150 bps); needs > 150 bps
- **kill_rule**: confirm-year mean net <= 0, or forward HL events (shorts paying >= 1 bp/h) lose over 20 events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 459 | 286 | 52 | -25.1 / +44.6 | 54% | 20.2 | +0.0 | -0.25 | -0.43 | 0.0892 | 1/3 | 43% | -8.0 (-0.07) |
| 1440m | fade | 459 | 286 | 52 | -15.2 / -88.2 | 44% | 20.2 | -0.0 | +0.25 | -0.42 | 0.0513 | 1/3 | 43% | +2.0 (-0.06) |
| 4320m | follow | 457 | 175 | 52 | -85.0 / -31.5 | 48% | 20.1 | -47.0 | -3.22 | -0.67 | 0.0737 | 1/3 | 39% | -67.9 (-0.42) |
| 4320m | fade | 457 | 175 | 52 | +44.8 / -8.5 | 50% | 20.1 | +47.0 | +3.22 | +0.08 | 0.184 | 2/3 | 57% | +61.9 (+0.33) |
| 10080m | follow | 449 | 99 | 52 | +49.4 / +120.3 | 53% | 20.1 | -79.1 | +3.46 | +0.79 | 0.4 | 2/3 | 61% | +66.5 (+0.93) |
| 10080m | fade | 449 | 99 | 52 | -89.6 / -155.7 | 44% | 20.1 | +79.1 | -3.46 | -1.13 | 0.0945 | 1/3 | 39% | -72.5 (-0.99) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
