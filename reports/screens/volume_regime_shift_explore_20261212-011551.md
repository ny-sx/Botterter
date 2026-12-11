# Screen `volume_regime_shift` — explore

- version `bdb1db9f0f5a8328`, family `other`
- window 2023-12-01 .. 2025-12-10, 341 events on 57 coins
- explorations of this hypothesis so far: 2; of all hypotheses: 200
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

**Warning**: no MECHANISM memo (dict with keys counterparty, why_they_lose, why_not_arbitraged, cost_budget_bps, kill_rule). A confirmation will be refused until the memo is complete.

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 342 | 230 | 57 | +3.0 / -58.5 | 44% | 20.6 | +1.15 | +0.46 | 0.249 | 2/3 | 57% | -0.3 (+0.51) | +20.7 (+1.08) |
| 240m | fade | 342 | 230 | 57 | -44.3 / +10.1 | 51% | 20.6 | -1.15 | -1.92 | 0.0386 | 0/3 | 37% | +0.3 (-0.51) | -26.7 (-1.29) |
| 720m | follow | 342 | 230 | 57 | +20.8 / -15.8 | 49% | 20.6 | +2.01 | +0.49 | 0.258 | 2/3 | 63% | +24.3 (+0.60) | +38.4 (+0.87) |
| 720m | fade | 342 | 230 | 57 | -62.1 / -23.4 | 49% | 20.6 | -2.01 | -1.38 | 0.0505 | 1/3 | 30% | -24.3 (-0.60) | -44.4 (-1.00) |
| 1440m | follow | 342 | 230 | 57 | +54.7 / -36.1 | 47% | 20.6 | +3.65 | +1.00 | 0.207 | 3/3 | 67% | +58.8 (+1.08) | +72.3 (+1.30) |
| 1440m | fade | 342 | 230 | 57 | -96.0 / -6.8 | 49% | 20.6 | -3.65 | -1.69 | 0.0633 | 0/3 | 30% | -58.8 (-1.08) | -78.3 (-1.40) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
