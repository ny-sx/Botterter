# Screen `old_coin_breakout` — explore

- version `bede98e7069729ec`, family `other`
- window 2023-12-01 .. 2025-12-10, 247 events on 186 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 162
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: breakeven sellers and resistance shorts who sell or short at an old multi-month high
- **why_they_lose**: above the half-year high there is no trapped holder left to sell, so the anchor is re-priced upwards after the break
- **why_not_arbitraged**: overhead supply is invisible in the book; alt breakouts fail often, so trend followers keep them small
- **cost_budget_bps**: worst-tier HL round trip ~30-40 bps plus 7 d funding (longs usually pay after a breakout, ~20-50 bps); needs > 100 bps gross at 7 d
- **kill_rule**: confirm-year mean net <= 0 at 7 d, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 249 | 116 | 186 | -112.1 / -63.3 | 48% | 23.3 | +0.0 | -3.81 | -2.36 | 0.13 | 1/2 | nan% | -91.8 (-2.22) |
| 1440m | fade | 249 | 116 | 186 | +65.5 / +13.3 | 51% | 23.3 | -0.0 | +3.81 | +2.03 | 0.169 | 1/2 | nan% | +85.8 (+2.17) |
| 4320m | follow | 249 | 74 | 186 | -295.2 / -149.5 | 44% | 23.3 | +10.4 | -11.66 | -4.62 | 0.0659 | 1/2 | nan% | -274.9 (-4.50) |
| 4320m | fade | 249 | 74 | 186 | +248.6 / +114.2 | 53% | 23.3 | -10.4 | +11.66 | +4.35 | 5 | 1/2 | nan% | +268.9 (+4.47) |
| 10080m | follow | 248 | 49 | 186 | -664.0 / -371.2 | 42% | 23.3 | +22.2 | -27.49 | -3.36 | 0.0843 | 0/2 | nan% | -643.7 (-3.30) |
| 10080m | fade | 248 | 49 | 186 | +617.4 / +329.2 | 58% | 23.3 | -22.2 | +27.49 | +3.21 | 4.99 | 2/2 | nan% | +637.7 (+3.28) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
