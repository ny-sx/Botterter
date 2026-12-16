# Screen `liquid_dump_continuation` — explore

- version `ff3559e720110a9d`, family `other`
- window 2023-12-01 .. 2025-12-15, 92 events on 48 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 387
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: dip buyers who treat a coin-specific dump in a liquid coin as an overreaction, against an informed or forced seller (unlock recipient, team, liquidating fund, exploiter) still distributing
- **why_they_lose**: the seller's inventory is not exhausted after day 1; they keep supplying for days
- **why_not_arbitraged**: shorting after a -12 % day is squeeze-prone and feels late; events are rare per coin
- **cost_budget_bps**: one HL round trip ~15-20 bps + 7 d funding on the hedged leg; needs > 100 bps per event
- **kill_rule**: confirm-year mean <= 0 or same-age excess t < 1; forward: 30 HL events with mean <= 0

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 111 | 68 | 48 | -237.8 / -133.2 | 45% | 20.7 | +0.0 | -10.51 | -0.41 | 0.167 | 0/2 | 33% | -89.2 (+0.02) | -220.1 (-0.27) |
| 1440m | fade | 111 | 68 | 48 | +196.5 / +89.5 | 52% | 20.7 | -0.0 | +10.51 | +0.07 | 0.265 | 2/2 | 67% | +89.2 (-0.02) | +214.1 (+0.22) |
| 4320m | follow | 111 | 56 | 48 | -478.5 / -101.8 | 46% | 20.7 | -6.6 | -22.17 | -1.93 | 0.131 | 0/2 | 33% | -317.6 (-1.69) | -460.9 (-1.85) |
| 4320m | fade | 111 | 56 | 48 | +437.2 / +51.8 | 51% | 20.7 | +6.6 | +22.17 | +1.73 | 0.756 | 2/2 | 67% | +317.6 (+1.69) | +454.9 (+1.82) |
| 10080m | follow | 111 | 50 | 48 | -307.2 / +13.9 | 51% | 20.7 | -12.1 | -13.87 | -0.38 | 0.21 | 0/2 | 100% | -233.7 (-0.57) | -289.5 (-0.31) |
| 10080m | fade | 111 | 50 | 48 | +265.9 / -54.6 | 49% | 20.7 | +12.1 | +13.87 | +0.22 | 0.375 | 2/2 | 0% | +233.7 (+0.57) | +283.5 (+0.29) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#3) would need e >= 20.
