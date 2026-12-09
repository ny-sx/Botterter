# Screen `lottery_fade` — explore

- version `0ca7c7169885a112`, family `other`
- window 2023-12-01 .. 2025-12-08, 1595 events on 64 coins
- explorations of this hypothesis so far: 2; of all hypotheses: 65
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

**Warning**: no MECHANISM memo (dict with keys counterparty, why_they_lose, why_not_arbitraged, cost_budget_bps, kill_rule). A confirmation will be refused until the memo is complete.

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 1738 | 513 | 64 | -44.4 / -80.5 | 41% | 20.3 | -1.19 | -3.25 | 0.0193 | 1/3 | 34% | -27.1 (-2.24) |
| 240m | fade | 1738 | 513 | 64 | +3.8 / +44.0 | 55% | 20.3 | +1.19 | +0.86 | 0.135 | 2/3 | 54% | +21.1 (+1.88) |
| 720m | follow | 1736 | 512 | 64 | -52.2 / -119.1 | 42% | 20.3 | -1.57 | -3.64 | 0.0226 | 1/3 | 39% | -34.9 (-2.98) |
| 720m | fade | 1736 | 512 | 64 | +11.6 / +80.2 | 55% | 20.3 | +1.57 | +2.08 | 0.253 | 1/3 | 53% | +28.9 (+2.74) |
| 1440m | follow | 1736 | 512 | 64 | -10.3 / -137.8 | 42% | 20.3 | +0.49 | -2.15 | 0.0364 | 2/3 | 49% | +7.0 (-1.65) |
| 1440m | fade | 1736 | 512 | 64 | -30.3 / +97.0 | 56% | 20.3 | -0.49 | +0.97 | 0.115 | 0/3 | 44% | -13.0 (+1.47) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
