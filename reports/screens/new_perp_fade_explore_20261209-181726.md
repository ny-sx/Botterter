# Screen `new_perp_fade` — explore

- version `11526f1d1e2cffc0`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 346 events on 351 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 67
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: launch-week longs of a newly listed perp (listing-story buyers, funding payers)
- **why_they_lose**: the perp releases pent-up hedging / short supply from airdrop, unlock and spot holders over the first days, while their demand is front-loaded into the launch
- **why_not_arbitraged**: new perps have low OI caps, violent squeezes and often negative funding for shorts; large funds cannot size into them, so the drift survives at small size
- **cost_budget_bps**: 25 bps round trip (worst tier) + funding; extra-universe coins have no funding data here (counted as 0, optimistic for shorts when funding is negative) -- check the HL subset
- **kill_rule**: forward ledger: mean net < 0 after 20 HL launches, or launches move to pre-market contracts where the supply arrives before the perp

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 351 | 238 | 351 | +283.3 / +461.6 | 66% | 24.7 | +0.0 | +12.49 | +3.40 | 0.931 | 2/3 | nan% | +305.0 (+3.60) |
| 1440m | fade | 351 | 238 | 351 | -332.6 / -511.6 | 34% | 24.7 | -0.0 | -12.49 | -3.87 | 0.0437 | 1/3 | nan% | -311.0 (-3.66) |
| 4320m | follow | 350 | 160 | 350 | +535.0 / +624.2 | 65% | 24.7 | -4.8 | +22.70 | +3.73 | 2.33 | 2/3 | nan% | +556.7 (+3.87) |
| 4320m | fade | 350 | 160 | 350 | -584.4 / -674.2 | 34% | 24.7 | +4.8 | -22.70 | -4.05 | 0.0494 | 1/3 | nan% | -562.7 (-3.91) |
| 10080m | follow | 349 | 89 | 349 | +1052.9 / +1289.2 | 70% | 24.7 | -12.0 | +43.70 | +4.47 | 15.3 | 3/3 | nan% | +1074.5 (+4.57) |
| 10080m | fade | 349 | 89 | 349 | -1102.2 / -1339.2 | 29% | 24.7 | +12.0 | -43.70 | -4.70 | 0.0549 | 0/3 | nan% | -1080.5 (-4.60) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#1) would need e >= 36.1.
