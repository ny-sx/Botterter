# Screen `ann_delist_follow` — explore

- version `cb5aab8332df433f`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 30 events on 47 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 68
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders forced to exit before a Binance delisting deadline, and dip buyers of the first drop
- **why_they_lose**: their selling is price-insensitive and spread over the days before the effective date
- **why_not_arbitraged**: the coins are illiquid and leaving the largest venue; shorting them is capacity-limited and the perp itself may be delisted, so large capital stays away
- **cost_budget_bps**: 25 bps round trip (worst tier) + funding; short-side funding may be strongly negative
- **kill_rule**: forward ledger: mean net < 0 after 20 HL events; or HL delists such coins at the same time (nothing left to trade)

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 54 | 30 | 47 | +643.5 / +570.8 | 69% | 24.8 | +0.0 | +26.93 | +2.97 | 2.48 | 2/2 | nan% | +665.3 (+3.06) |
| 240m | fade | 54 | 30 | 47 | -693.1 / -610.8 | 30% | 24.8 | -0.0 | -26.93 | -3.17 | 0.14 | 0/2 | nan% | -671.3 (-3.08) |
| 1440m | follow | 54 | 30 | 47 | +768.8 / +587.6 | 70% | 24.8 | +0.0 | +31.98 | +1.79 | 0.64 | 2/2 | nan% | +790.7 (+1.83) |
| 1440m | fade | 54 | 30 | 47 | -818.5 / -637.6 | 30% | 24.8 | -0.0 | -31.98 | -1.88 | 0.237 | 0/2 | nan% | -796.7 (-1.84) |
| 4320m | follow | 54 | 30 | 47 | +913.7 / +1020.7 | 65% | 24.8 | -10.5 | +37.82 | +1.43 | 0.552 | 2/2 | nan% | +935.5 (+1.46) |
| 4320m | fade | 54 | 30 | 47 | -963.3 / -1070.7 | 35% | 24.8 | +10.5 | -37.82 | -1.50 | 0.263 | 0/2 | nan% | -941.5 (-1.47) |
| 10080m | follow | 49 | 25 | 42 | +3052.6 / +2040.1 | 80% | 24.8 | -24.3 | +124.11 | +3.98 | 1.11 | 2/2 | nan% | +3074.4 (+4.00) |
| 10080m | fade | 49 | 25 | 42 | -3102.2 / -2090.1 | 20% | 24.8 | +24.3 | -124.11 | -4.04 | 0.213 | 0/2 | nan% | -3080.4 (-4.01) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
