# Screen `liq_overshoot` — explore

- version `827d7659ebf904f1`, family `listing_event`
- window 2023-12-01 .. 2025-12-10, 877 events on 66 coins
- explorations of this hypothesis so far: 2; of all hypotheses: 199
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

**Warning**: no MECHANISM memo (dict with keys counterparty, why_they_lose, why_not_arbitraged, cost_budget_bps, kill_rule). A confirmation will be refused until the memo is complete.

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 15m | follow | 1116 | 259 | 66 | +5.5 / -29.8 | 42% | 20.2 | +1.27 | -3.02 | 0.0344 | 1/2 | 46% | – | +22.7 (-0.85) |
| 15m | fade | 1116 | 259 | 66 | -45.9 / -10.3 | 47% | 20.2 | -1.27 | -2.07 | 0.0324 | 0/2 | 44% | – | -28.7 (+0.11) |
| 60m | follow | 1116 | 259 | 66 | -33.4 / -32.5 | 44% | 20.2 | -0.65 | -1.94 | 0.047 | 0/2 | 39% | -37.9 (-5.45) | -16.2 (-0.63) |
| 60m | fade | 1116 | 259 | 66 | -7.0 / -6.6 | 49% | 20.2 | +0.65 | -1.13 | 0.0649 | 1/2 | 52% | +37.9 (+5.45) | +10.2 (+0.18) |
| 240m | follow | 1114 | 259 | 66 | -65.6 / -54.5 | 44% | 20.2 | -2.24 | -4.30 | 0.0375 | 0/2 | 36% | -74.6 (-7.29) | -48.3 (-3.43) |
| 240m | fade | 1114 | 259 | 66 | +25.1 / +16.7 | 52% | 20.2 | +2.24 | +2.25 | 0.318 | 2/2 | 54% | +74.6 (+7.29) | +42.3 (+3.13) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
