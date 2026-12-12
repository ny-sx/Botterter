# Screen `kimchi_mkt_alt_euphoria` — explore

- version `db72026d9d096e5a`, family `other`
- window 2023-12-01 .. 2025-12-11, 5 events on 37 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 259
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: Korean retail buying alts at a euphoric peak (market premium >= 5 %), and offshore chasers
- **why_they_lose**: the Korean bid is a burst of new KRW that cannot persist; alts it lifted give back vs BTC
- **why_not_arbitraged**: capital controls keep the premium open; timing a burst's end is risky and rare
- **cost_budget_bps**: HL round trip ~20 bps + 7 d funding; needs > 80 bps gross per 7 d
- **kill_rule**: pooled net <= 0 over the next 5 episodes

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 159 | 5 | 37 | -336.6 / -208.4 | 29% | 18.1 | +0.0 | -17.56 | -2.74 | 1 | 0/2 | 11% | +63.2 (+0.91) | -321.5 (-2.61) |
| 1440m | fade | 159 | 5 | 37 | +300.3 / +166.2 | 65% | 18.1 | -0.0 | +17.56 | +2.43 | 1 | 2/2 | 89% | -63.2 (-0.91) | +315.5 (+2.56) |
| 4320m | follow | 159 | 5 | 37 | -552.6 / -270.5 | 33% | 18.1 | -12.4 | -29.47 | -1.55 | 1 | 0/2 | 7% | +65.3 (+1.17) | -537.4 (-1.50) |
| 4320m | fade | 159 | 5 | 37 | +516.3 / +236.5 | 65% | 18.1 | +12.4 | +29.47 | +1.44 | 1 | 2/2 | 93% | -65.3 (-1.17) | +531.4 (+1.48) |
| 10080m | follow | 159 | 5 | 37 | -384.0 / -229.3 | 35% | 18.1 | -15.9 | -20.18 | -1.72 | 1 | 0/2 | 11% | +56.4 (+1.00) | -368.8 (-1.65) |
| 10080m | fade | 159 | 5 | 37 | +347.7 / +195.1 | 62% | 18.1 | +15.9 | +20.18 | +1.55 | 1 | 2/2 | 89% | -56.4 (-1.00) | +362.8 (+1.62) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
