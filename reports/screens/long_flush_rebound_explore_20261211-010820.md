# Screen `long_flush_rebound` — explore

- version `68523300fa49ce26`, family `funding_oi`
- window 2023-12-01 .. 2025-12-09, 69 events on 51 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 130
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: levered longs liquidated or margin-called in a coin-specific drop, and the liquidation engine selling their positions at market
- **why_they_lose**: forced, price-insensitive closing concentrated in hours; the concession reverts once the leveraged supply is exhausted
- **why_not_arbitraged**: buying a coin that just dropped 10 % on its own looks like catching bad news; small coins, small size, rare events
- **cost_budget_bps**: HL taker ~15-30 bps round trip + 3 d funding (often received after a flush); needs > 60 bps
- **kill_rule**: confirm-year mean <= 0 at 3 d, or 50 forward HL events with mean <= 0

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 110 | 45 | 51 | +274.7 / +235.0 | 67% | 19.4 | +0.0 | +15.17 | +0.44 | 0.367 | 2/2 | 100% | +291.1 (+0.53) |
| 1440m | fade | 110 | 45 | 51 | -313.5 / -269.0 | 33% | 19.4 | -0.0 | -15.17 | -0.66 | 0.197 | 0/2 | 0% | -297.1 (-0.57) |
| 4320m | follow | 110 | 41 | 51 | +362.6 / +335.1 | 64% | 19.4 | +9.1 | +19.71 | +1.38 | 0.754 | 2/2 | 67% | +378.9 (+1.45) |
| 4320m | fade | 110 | 41 | 51 | -401.3 / -364.5 | 35% | 19.4 | -9.1 | -19.71 | -1.54 | 0.164 | 0/2 | 33% | -384.9 (-1.47) |
| 10080m | follow | 110 | 28 | 51 | -30.1 / -134.5 | 47% | 19.4 | +13.7 | -0.55 | -0.32 | 0.357 | 0/2 | 67% | -13.7 (-0.28) |
| 10080m | fade | 110 | 28 | 51 | -8.6 / +93.9 | 51% | 19.4 | -13.7 | +0.55 | +0.22 | 0.388 | 1/2 | 33% | +7.7 (+0.26) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
