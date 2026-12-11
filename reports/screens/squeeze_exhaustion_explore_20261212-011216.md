# Screen `squeeze_exhaustion` — explore

- version `37d361acfaa112d1`, family `funding_oi`
- window 2023-12-01 .. 2025-12-10, 1456 events on 65 coins
- explorations of this hypothesis so far: 2; of all hypotheses: 195
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

**Warning**: no MECHANISM memo (dict with keys counterparty, why_they_lose, why_not_arbitraged, cost_budget_bps, kill_rule). A confirmation will be refused until the memo is complete.

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 1668 | 327 | 65 | -71.5 / -37.0 | 46% | 20.4 | -2.51 | -2.52 | 0.034 | 0/2 | 29% | -138.7 (-4.53) | -54.1 (-1.39) |
| 240m | fade | 1668 | 327 | 65 | +30.8 / -7.0 | 49% | 20.4 | +2.51 | -0.13 | 0.0863 | 1/2 | 56% | +138.7 (+4.53) | +48.1 (+1.00) |
| 720m | follow | 1667 | 326 | 65 | -85.7 / -58.9 | 46% | 20.4 | -3.21 | -1.70 | 0.0578 | 0/2 | 23% | -133.6 (-3.77) | -68.4 (-0.93) |
| 720m | fade | 1667 | 326 | 65 | +45.0 / +15.0 | 51% | 20.4 | +3.21 | -0.10 | 0.0776 | 2/2 | 74% | +133.6 (+3.77) | +62.4 (+0.67) |
| 1440m | follow | 1667 | 326 | 65 | -87.7 / -30.8 | 48% | 20.4 | -3.31 | -0.94 | 0.0767 | 0/2 | 23% | -145.8 (-2.95) | -70.4 (-0.43) |
| 1440m | fade | 1667 | 326 | 65 | +47.0 / -6.7 | 50% | 20.4 | +3.31 | -0.26 | 0.0746 | 2/2 | 74% | +145.8 (+2.95) | +64.4 (+0.26) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
