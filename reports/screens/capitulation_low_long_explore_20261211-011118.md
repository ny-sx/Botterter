# Screen `capitulation_low_long` — explore

- version `3986c4e126177d18`, family `other`
- window 2023-12-01 .. 2025-12-09, 143 events on 214 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 133
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: stop-loss orders under the multi-month low, margin-called longs and capitulating holders who sell a coin breaking its 90-day low on climax volume
- **why_they_lose**: their selling is forced or emotional and concentrated in a few hours; the price concession is a liquidity premium that reverts once the one-off supply is absorbed
- **why_not_arbitraged**: catching a coin at a fresh multi-month low is career and drawdown risk; on small coins the size is too small for funds, and providers are scarce exactly at the climax
- **cost_budget_bps**: HL taker on thin coins ~25-40 bps round trip + 3 d funding (usually received after a dump); needs gross > 80 bps at 3 d
- **kill_rule**: confirm-year mean <= 0 at 3 d, or the forward ledger mean <= 0 after 50 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 290 | 93 | 214 | +179.0 / +241.2 | 64% | 24.4 | +0.0 | +8.33 | -0.46 | 0.22 | 2/2 | nan% | +200.4 (-0.33) |
| 1440m | fade | 290 | 93 | 214 | -227.8 / -291.2 | 33% | 24.4 | -0.0 | -8.33 | +0.15 | 0.13 | 0/2 | nan% | -206.4 (+0.29) |
| 4320m | follow | 289 | 69 | 213 | +586.9 / +807.6 | 71% | 24.4 | +5.8 | +25.04 | -0.96 | 0.12 | 2/2 | nan% | +608.3 (-0.86) |
| 4320m | fade | 289 | 69 | 213 | -635.7 / -845.0 | 28% | 24.4 | -5.8 | -25.04 | +0.73 | 0.249 | 0/2 | nan% | -614.3 (+0.83) |
| 10080m | follow | 284 | 47 | 210 | +128.9 / +391.5 | 60% | 24.4 | +9.5 | +6.28 | -2.30 | 0.134 | 2/2 | nan% | +150.3 (-2.23) |
| 10080m | fade | 284 | 47 | 210 | -177.7 / -441.5 | 39% | 24.4 | -9.5 | -6.28 | +2.13 | 0.81 | 0/2 | nan% | -156.3 (+2.21) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
