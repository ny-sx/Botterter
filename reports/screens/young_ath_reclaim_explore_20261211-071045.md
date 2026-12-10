# Screen `young_ath_reclaim` — explore

- version `61595e797b6f0561`, family `listing_event`
- window 2023-12-01 .. 2025-12-09, 67 events on 60 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 137
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: young-coin shorts betting on the post-listing bleed (airdrop hedgers, systematic new-listing shorts) and holders who sold during the >= 40 % drawdown
- **why_they_lose**: at a reclaimed all-time high no holder has a breakeven to sell at, while every short opened during the drawdown is underwater and must cover into thin books
- **why_not_arbitraged**: small, young, thin coins; buying after a +67 % rebound looks like chasing; capacity tiny
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + 3 d funding (longs pay in hot coins, maybe 30-60 bps); needs > 100 bps gross
- **kill_rule**: confirm-year mean net <= 0 at 3 d, or forward mean net < 0 after 20 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 67 | 58 | 60 | -1140.2 / -518.7 | 37% | 24.3 | +0.0 | -46.01 | -2.63 | 0.0942 | 0/2 | nan% | -1119.0 (-2.58) |
| 1440m | fade | 67 | 58 | 60 | +1091.7 / +468.7 | 60% | 24.3 | -0.0 | +46.01 | +2.53 | 1.43 | 2/2 | nan% | +1113.0 (+2.57) |
| 4320m | follow | 67 | 46 | 60 | -908.5 / -837.9 | 37% | 24.3 | +0.4 | -36.46 | -1.48 | 0.113 | 0/2 | nan% | -887.2 (-1.45) |
| 4320m | fade | 67 | 46 | 60 | +860.0 / +787.9 | 63% | 24.3 | -0.4 | +36.46 | +1.42 | 1.51 | 2/2 | nan% | +881.2 (+1.45) |
| 10080m | follow | 66 | 35 | 59 | -1557.9 / -1556.6 | 35% | 24.2 | -1.1 | -63.26 | -2.14 | 0.119 | 0/2 | nan% | -1536.6 (-2.12) |
| 10080m | fade | 66 | 35 | 59 | +1509.4 / +1506.6 | 64% | 24.2 | +1.1 | +63.26 | +2.09 | 3.71 | 2/2 | nan% | +1530.6 (+2.11) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
