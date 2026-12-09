# Screen `ann_krw_listing_fade` — explore

- version `e5dd8ddf6566f0f9`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 62 events on 62 coins
- explorations of this hypothesis so far: 4; of all hypotheses: 89
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: Korean retail buying a coin on its new Upbit KRW market (late chasers of the listing pump)
- **why_they_lose**: a one-off attention shock: demand is front-loaded into the first hours, then fades while arbitrageurs and early holders sell into the KRW premium
- **why_not_arbitraged**: shorting right after a pump is squeeze-prone, borrow / perp OI is thin on small caps, and the drift is slow (days), so fast arbitrage capital is not interested
- **cost_budget_bps**: 25 bps round trip (worst HL taker tier) + funding over 1-7 days; the effect must clear ~50 bps at 3 days to be worth it
- **kill_rule**: forward ledger on HL: mean net < 0 after 30 events, or Upbit changes the listing procedure (e.g. pre-announced listings with a delay that lets the pump happen before the notice)

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 63 | 61 | 62 | +383.4 / +515.8 | 75% | 23.7 | +0.0 | +17.18 | +2.52 | 0.565 | 3/3 | nan% | +404.1 (+2.65) |
| 240m | fade | 63 | 61 | 62 | -430.8 / -565.8 | 25% | 23.7 | -0.0 | -17.18 | -2.83 | 0.14 | 0/3 | nan% | -410.1 (-2.69) |
| 1440m | follow | 63 | 61 | 62 | +800.0 / +979.1 | 75% | 23.7 | +0.0 | +34.76 | +2.82 | 0.373 | 3/3 | nan% | +820.7 (+2.88) |
| 1440m | fade | 63 | 61 | 62 | -847.4 / -1029.1 | 24% | 23.7 | -0.0 | -34.76 | -2.97 | 0.182 | 0/3 | nan% | -826.7 (-2.90) |
| 4320m | follow | 63 | 54 | 62 | +1057.2 / +1100.2 | 76% | 23.7 | -11.4 | +45.61 | +2.88 | 1.12 | 3/3 | nan% | +1077.9 (+2.94) |
| 4320m | fade | 63 | 54 | 62 | -1104.6 / -1150.2 | 24% | 23.7 | +11.4 | -45.61 | -3.01 | 0.12 | 0/3 | nan% | -1083.9 (-2.95) |
| 10080m | follow | 63 | 42 | 62 | +1686.4 / +1894.3 | 81% | 23.7 | -16.7 | +72.16 | +4.07 | 5.71 | 3/3 | nan% | +1707.1 (+4.12) |
| 10080m | fade | 63 | 42 | 62 | -1733.8 / -1944.3 | 19% | 23.7 | +16.7 | -72.16 | -4.19 | 0.098 | 0/3 | nan% | -1713.1 (-4.14) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
