# Screen `trapped_longs_short` — explore

- version `4c740cb7cfb4af45`, family `funding_oi`
- window 2023-12-01 .. 2025-12-13, 113 events on 45 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 319
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: leveraged dip-buyers who add longs into a coin-specific decline and keep paying funding
- **why_they_lose**: anchoring to the pre-decline price; their growing underwater long stock is forced supply when margin runs out or stops trigger
- **why_not_arbitraged**: shorting into a decline with crowded positioning carries squeeze risk; the signal needs OI and funding together, and capacity in mid caps is small
- **cost_budget_bps**: HL taker round trip 10-25 bps + 3 d funding (received while longs pay); needs > 50 bps gross
- **kill_rule**: confirm-year mean <= 0; forward mean net < 0 after 50 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 121 | 87 | 45 | -8.5 / +53.1 | 54% | 16.7 | +0.0 | +0.49 | -0.26 | 0.202 | 1/2 | 33% | -28.2 (-0.11) | +5.3 (-0.11) |
| 1440m | fade | 121 | 87 | 45 | -25.0 / -87.1 | 45% | 16.7 | -0.0 | -0.49 | -0.12 | 0.17 | 0/2 | 67% | +28.2 (+0.11) | -11.3 (+0.04) |
| 4320m | follow | 121 | 69 | 45 | +122.3 / +152.2 | 58% | 16.7 | +4.7 | +8.31 | +1.04 | 0.334 | 2/2 | 50% | -14.0 (+1.01) | +136.0 (+1.14) |
| 4320m | fade | 121 | 69 | 45 | -155.7 / -182.2 | 42% | 16.7 | -4.7 | -8.31 | -1.28 | 0.159 | 0/2 | 33% | +14.0 (-1.01) | -142.0 (-1.18) |
| 10080m | follow | 121 | 44 | 45 | +456.2 / +411.6 | 64% | 16.7 | +8.7 | +28.26 | +1.60 | 5.01 | 1/2 | 67% | +137.3 (+0.97) | +469.9 (+1.66) |
| 10080m | fade | 121 | 44 | 45 | -489.6 / -445.6 | 36% | 16.7 | -8.7 | -28.26 | -1.74 | 0.0955 | 1/2 | 33% | -137.3 (-0.97) | -475.9 (-1.68) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
