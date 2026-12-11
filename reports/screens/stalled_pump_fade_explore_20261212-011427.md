# Screen `stalled_pump_fade` — explore

- version `835968969e4b8330`, family `other`
- window 2023-12-01 .. 2025-12-10, 1419 events on 64 coins
- explorations of this hypothesis so far: 2; of all hypotheses: 198
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

**Warning**: no MECHANISM memo (dict with keys counterparty, why_they_lose, why_not_arbitraged, cost_budget_bps, kill_rule). A confirmation will be refused until the memo is complete.

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 1596 | 504 | 64 | -38.0 / -75.1 | 43% | 20.0 | -0.90 | +0.10 | 0.0485 | 1/3 | 31% | -13.1 (-0.05) | -21.1 (+1.08) |
| 240m | fade | 1596 | 504 | 64 | -1.9 / +31.7 | 53% | 20.0 | +0.90 | -2.40 | 0.0293 | 1/3 | 49% | +13.1 (+0.05) | +15.1 (-1.43) |
| 720m | follow | 1596 | 504 | 64 | -47.3 / -101.6 | 42% | 20.0 | -1.37 | -0.16 | 0.0592 | 0/3 | 31% | -15.9 (+0.16) | -30.3 (+0.45) |
| 720m | fade | 1596 | 504 | 64 | +7.4 / +61.5 | 54% | 20.0 | +1.37 | -1.27 | 0.0395 | 1/3 | 58% | +15.9 (-0.16) | +24.3 (-0.66) |
| 1440m | follow | 1596 | 504 | 64 | -4.5 / -86.1 | 45% | 20.0 | +0.77 | -0.48 | 0.0636 | 1/3 | 46% | -17.6 (-0.23) | +12.5 (-0.01) |
| 1440m | fade | 1596 | 504 | 64 | -35.4 / +47.7 | 53% | 20.0 | -0.77 | -0.63 | 0.0528 | 0/3 | 44% | +17.6 (+0.23) | -18.5 (-0.16) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
