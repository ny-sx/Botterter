# Screen `binance_access_follow` — explore

- version `aafc560a57c43178`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 43 events on 48 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 83
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: early holders / farmers who sell before Binance retail channels (Buy Crypto, Convert, Earn) deliver new buyers
- **why_they_lose**: they underestimate the slow, price-insensitive demand of retail channels and Earn lock-ups
- **why_not_arbitraged**: notice is low-salience boilerplate; the effect is small per event and slow
- **cost_budget_bps**: 25 bps round trip + funding (longs usually pay); needs > 75 bps gross @3d
- **kill_rule**: forward ledger: mean net < 0 after 30 events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 49 | 43 | 48 | -954.5 / -1062.5 | 27% | 23.6 | +0.0 | -39.42 | -2.66 | 0.0959 | 1/2 | nan% | -933.9 (-2.60) |
| 1440m | fade | 49 | 43 | 48 | +907.3 / +1012.5 | 71% | 23.6 | -0.0 | +39.42 | +2.53 | 5.36 | 1/2 | nan% | +927.9 (+2.58) |
| 4320m | follow | 49 | 37 | 48 | -1401.4 / -1312.1 | 24% | 23.6 | +0.4 | -58.35 | -3.00 | 0.112 | 1/2 | nan% | -1380.8 (-2.96) |
| 4320m | fade | 49 | 37 | 48 | +1354.2 / +1262.1 | 76% | 23.6 | -0.4 | +58.35 | +2.90 | 2.29 | 1/2 | nan% | +1374.8 (+2.95) |
| 10080m | follow | 49 | 31 | 48 | -2571.7 / -2587.1 | 24% | 23.6 | +4.9 | -107.91 | -4.22 | 0.0941 | 1/2 | nan% | -2551.0 (-4.19) |
| 10080m | fade | 49 | 31 | 48 | +2524.4 / +2537.1 | 76% | 23.6 | -4.9 | +107.91 | +4.15 | 32.3 | 1/2 | nan% | +2545.0 (+4.18) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
