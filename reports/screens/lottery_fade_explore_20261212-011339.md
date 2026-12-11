# Screen `lottery_fade` — explore

- version `0ca7c7169885a112`, family `other`
- window 2023-12-01 .. 2025-12-10, 1595 events on 64 coins
- explorations of this hypothesis so far: 3; of all hypotheses: 197
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

**Warning**: no MECHANISM memo (dict with keys counterparty, why_they_lose, why_not_arbitraged, cost_budget_bps, kill_rule). A confirmation will be refused until the memo is complete.

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 1738 | 513 | 64 | -44.0 / -80.1 | 41% | 19.8 | -1.22 | -3.22 | 0.0195 | 1/3 | 34% | -66.3 (-4.68) | -27.1 (-2.24) |
| 240m | fade | 1738 | 513 | 64 | +4.3 / +43.6 | 55% | 19.8 | +1.22 | +0.89 | 0.14 | 2/3 | 54% | +66.3 (+4.68) | +21.1 (+1.88) |
| 720m | follow | 1738 | 513 | 64 | -51.3 / -119.4 | 42% | 19.8 | -1.59 | -3.59 | 0.0229 | 1/3 | 39% | -62.0 (-3.54) | -34.5 (-2.95) |
| 720m | fade | 1738 | 513 | 64 | +11.6 / +77.8 | 55% | 19.8 | +1.59 | +2.07 | 0.251 | 1/3 | 53% | +62.0 (+3.54) | +28.5 (+2.72) |
| 1440m | follow | 1738 | 513 | 64 | -9.3 / -137.1 | 42% | 19.8 | +0.53 | -2.11 | 0.037 | 2/3 | 49% | -42.6 (-2.14) | +7.5 (-1.62) |
| 1440m | fade | 1738 | 513 | 64 | -30.4 / +96.5 | 56% | 19.8 | -0.53 | +0.96 | 0.114 | 0/3 | 44% | +42.6 (+2.14) | -13.5 (+1.44) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
