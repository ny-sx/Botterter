# Screen `carry_exhaustion_short` — explore

- version `e3116665c9ba723f`, family `funding_oi`
- window 2023-12-01 .. 2025-12-13, 119 events on 41 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 325
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: leveraged longs who keep paying ~1 %/week in funding on a coin that is flat vs BTC
- **why_they_lose**: the carry drains their margin with no price reward; the ones who give up sell, and the carry deters new longs, so the marginal flow is net selling
- **why_not_arbitraged**: shorting a crowded-long coin risks a squeeze; carry funds harvest the funding with spot hedges (no directional view), so the price pressure is left alone
- **cost_budget_bps**: HL taker ~12-25 bps round trip, funding received ~40 bps over 3 d; needs > 30 bps gross excess vs same-age coins
- **kill_rule**: confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 119 | 53 | 41 | +64.6 / +157.8 | 61% | 17.7 | +0.0 | +4.65 | +0.06 | 0.396 | 2/3 | 50% | +11.3 (-0.44) | +79.3 (+0.28) |
| 1440m | fade | 119 | 53 | 41 | -100.0 / -194.7 | 35% | 17.7 | -0.0 | -4.65 | -0.58 | 0.149 | 1/3 | 50% | -11.3 (+0.44) | -85.3 (-0.36) |
| 4320m | follow | 119 | 33 | 41 | +97.4 / +213.7 | 61% | 17.7 | +18.1 | +6.51 | -0.52 | 0.348 | 1/3 | 50% | +32.7 (-0.17) | +112.1 (-0.43) |
| 4320m | fade | 119 | 33 | 41 | -132.8 / -235.7 | 38% | 17.7 | -18.1 | -6.51 | +0.30 | 0.325 | 2/3 | 50% | -32.7 (+0.17) | -118.1 (+0.39) |
| 10080m | follow | 119 | 20 | 41 | +247.8 / +382.5 | 60% | 17.7 | +35.3 | +15.01 | -0.15 | 0.621 | 1/3 | 67% | +134.3 (+0.57) | +262.5 (-0.10) |
| 10080m | fade | 119 | 20 | 41 | -283.2 / -404.5 | 40% | 17.7 | -35.3 | -15.01 | +0.02 | 0.34 | 2/3 | 33% | -134.3 (-0.57) | -268.5 (+0.08) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 20.
