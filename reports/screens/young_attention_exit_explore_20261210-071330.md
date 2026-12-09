# Screen `young_attention_exit` — explore

- version `bcc0aaf90682efc3`, family `other`
- window 2023-12-01 .. 2025-12-08, 464 events on 301 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 98
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: listing-hype holders waiting for a recovery after the listing crowd left
- **why_they_lose**: supply (airdrops, unlocks, MM loan inventory) keeps arriving while new demand has gone
- **why_not_arbitraged**: young thin coins, squeeze risk and negative funding for shorts; small capacity
- **cost_budget_bps**: ~25-40 bps round trip + funding over 7 d; needs > 300 bps gross (alt bleed alone ~250-680)
- **kill_rule**: same-age excess <= 0, or forward ledger mean net < 0 after 30 events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 465 | 301 | 301 | +23.5 / +56.9 | 55% | 24.8 | +0.0 | +1.95 | +1.01 | 0.211 | 2/2 | nan% | +45.3 (+1.52) |
| 1440m | fade | 465 | 301 | 301 | -73.2 / -106.9 | 42% | 24.8 | -0.0 | -1.95 | -2.17 | 0.0326 | 0/2 | nan% | -51.3 (-1.66) |
| 4320m | follow | 464 | 167 | 301 | +134.3 / +191.6 | 58% | 24.8 | -5.6 | +6.41 | +2.07 | 1.28 | 2/2 | nan% | +156.1 (+2.32) |
| 4320m | fade | 464 | 167 | 301 | -183.9 / -241.6 | 40% | 24.8 | +5.6 | -6.41 | -2.64 | 0.0402 | 0/2 | nan% | -162.1 (-2.39) |
| 10080m | follow | 462 | 85 | 301 | +327.5 / +395.5 | 61% | 24.8 | -13.3 | +14.20 | +2.49 | 18 | 2/2 | nan% | +349.4 (+2.64) |
| 10080m | fade | 462 | 85 | 301 | -377.2 / -445.5 | 38% | 24.8 | +13.3 | -14.20 | -2.83 | 0.0512 | 0/2 | nan% | -355.4 (-2.68) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
