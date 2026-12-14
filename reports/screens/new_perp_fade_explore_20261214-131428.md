# Screen `new_perp_fade` — explore

- version `11526f1d1e2cffc0`, family `listing_event`
- window 2023-12-01 .. 2025-12-08, 346 events on 351 coins
- explorations of this hypothesis so far: 2; of all hypotheses: 317
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: launch-week longs of a newly listed perp (listing-story buyers, funding payers)
- **why_they_lose**: the perp releases pent-up hedging / short supply from airdrop, unlock and spot holders over the first days, while their demand is front-loaded into the launch
- **why_not_arbitraged**: new perps have low OI caps, violent squeezes and often negative funding for shorts; large funds cannot size into them, so the drift survives at small size
- **cost_budget_bps**: 25 bps round trip (worst tier) + funding; extra-universe coins have no funding data here (counted as 0, optimistic for shorts when funding is negative) -- check the HL subset
- **kill_rule**: forward ledger: mean net < 0 after 20 HL launches, or launches move to pre-market contracts where the supply arrives before the perp

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 351 | 238 | 351 | +283.7 / +461.6 | 66% | 24.3 | +0.0 | +12.69 | +3.40 | 0.937 | 2/3 | nan% | +255.4 (+3.19) | +305.0 (+3.60) |
| 1440m | fade | 351 | 238 | 351 | -332.3 / -511.6 | 34% | 24.3 | -0.0 | -12.69 | -3.87 | 0.0437 | 1/3 | nan% | -255.4 (-3.19) | -311.0 (-3.66) |
| 4320m | follow | 350 | 160 | 350 | +535.4 / +624.2 | 65% | 24.3 | -4.8 | +23.06 | +3.73 | 2.27 | 2/3 | nan% | +361.3 (+2.89) | +556.7 (+3.87) |
| 4320m | fade | 350 | 160 | 350 | -584.0 / -674.2 | 34% | 24.3 | +4.8 | -23.06 | -4.05 | 0.0497 | 1/3 | nan% | -361.3 (-2.89) | -562.7 (-3.91) |
| 10080m | follow | 349 | 89 | 349 | +1053.3 / +1289.2 | 70% | 24.3 | -12.0 | +44.40 | +4.48 | 15.4 | 3/3 | nan% | +580.2 (+2.84) | +1074.5 (+4.57) |
| 10080m | fade | 349 | 89 | 349 | -1101.8 / -1337.2 | 29% | 24.3 | +12.0 | -44.40 | -4.69 | 0.0549 | 0/3 | nan% | -580.2 (-2.84) | -1080.5 (-4.60) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
