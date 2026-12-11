# Screen `retail_frenzy_fade` — explore

- version `3d36ccd68e00a907`, family `other`
- window 2023-12-01 .. 2025-12-10, 275 events on 61 coins
- explorations of this hypothesis so far: 3; of all hypotheses: 201
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

**Warning**: no MECHANISM memo (dict with keys counterparty, why_they_lose, why_not_arbitraged, cost_budget_bps, kill_rule). A confirmation will be refused until the memo is complete.

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 336 | 102 | 61 | +76.2 / +78.8 | 54% | 19.8 | +4.85 | +0.63 | 0.402 | 3/3 | 71% | -84.4 (-2.24) | +93.0 (+1.13) |
| 240m | fade | 336 | 102 | 61 | -115.8 / -118.1 | 40% | 19.8 | -4.85 | -1.82 | 0.0729 | 0/3 | 21% | +84.4 (+2.24) | -99.0 (-1.32) |
| 720m | follow | 336 | 102 | 61 | +117.3 / +121.8 | 59% | 19.8 | +6.93 | +1.18 | 0.464 | 3/3 | 82% | -105.2 (-1.04) | +134.1 (+1.59) |
| 720m | fade | 336 | 102 | 61 | -156.9 / -158.5 | 39% | 19.8 | -6.93 | -2.15 | 0.0862 | 0/3 | 18% | +105.2 (+1.04) | -140.1 (-1.74) |
| 1440m | follow | 336 | 102 | 61 | +54.1 / +38.6 | 51% | 19.8 | +3.73 | +0.52 | 0.221 | 3/3 | 65% | -120.3 (-0.65) | +70.9 (+0.79) |
| 1440m | fade | 336 | 102 | 61 | -93.6 / -72.6 | 46% | 19.8 | -3.73 | -1.16 | 0.134 | 0/3 | 32% | +120.3 (+0.65) | -76.9 (-0.89) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
