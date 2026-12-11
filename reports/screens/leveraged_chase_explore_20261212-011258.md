# Screen `leveraged_chase` — explore

- version `ee78f74a7082b487`, family `funding_oi`
- window 2023-12-01 .. 2025-12-10, 285 events on 56 coins
- explorations of this hypothesis so far: 2; of all hypotheses: 196
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

**Warning**: no MECHANISM memo (dict with keys counterparty, why_they_lose, why_not_arbitraged, cost_budget_bps, kill_rule). A confirmation will be refused until the memo is complete.

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 287 | 185 | 56 | -120.4 / -83.9 | 41% | 20.2 | -4.96 | -1.55 | 0.0454 | 1/2 | 31% | -140.2 (-1.83) | -103.2 (-1.14) |
| 240m | fade | 287 | 185 | 56 | +80.0 / +43.6 | 54% | 20.2 | +4.96 | +0.58 | 0.42 | 1/2 | 62% | +140.2 (+1.83) | +97.2 (+0.99) |
| 720m | follow | 287 | 185 | 56 | -135.6 / -146.4 | 43% | 20.2 | -5.71 | -0.82 | 0.0642 | 0/2 | 15% | -134.7 (-0.72) | -118.4 (-0.57) |
| 720m | fade | 287 | 185 | 56 | +95.2 / +99.0 | 55% | 20.2 | +5.71 | +0.23 | 0.28 | 1/2 | 77% | +134.7 (+0.72) | +112.4 (+0.48) |
| 1440m | follow | 287 | 185 | 56 | -79.5 / -194.6 | 41% | 20.2 | -2.93 | -0.33 | 0.0843 | 1/2 | 23% | -90.7 (+0.02) | -62.3 (-0.14) |
| 1440m | fade | 287 | 185 | 56 | +39.1 / +149.2 | 58% | 20.2 | +2.93 | -0.11 | 0.168 | 1/2 | 77% | +90.7 (-0.02) | +56.3 (+0.08) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
