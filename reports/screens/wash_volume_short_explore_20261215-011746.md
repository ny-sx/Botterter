# Screen `wash_volume_short` — explore

- version `c8754b3664b7eaa5`, family `other`
- window 2023-12-01 .. 2025-12-13, 481 events on 191 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 324
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders and buyers of an old small coin who read a sudden volume burst without a price move as renewed interest
- **why_they_lose**: the volume is paid or two-sided (market-maker / volume programme ahead of a listing review, or an OTC cross), it brings no new holders, and the review risk that motivated it remains
- **why_not_arbitraged**: small books, the signal is ambiguous (OTC crosses look the same), and funds do not trade delisting-zone coins
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + 7 d funding; needs > 100 bps gross same-age excess
- **kill_rule**: confirm-year mean net <= 0 at 7 d or same-age excess t < 1; forward mean net < 0 after 20 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 482 | 287 | 191 | +132.0 / +247.7 | 65% | 24.9 | +0.0 | +6.31 | +0.79 | 0.296 | 1/2 | 68% | +89.8 (+0.33) | +153.9 (+1.18) |
| 1440m | fade | 482 | 287 | 191 | -181.8 / -297.7 | 33% | 24.9 | -0.0 | -6.31 | -1.67 | 0.045 | 0/2 | 28% | -89.8 (-0.33) | -159.9 (-1.28) |
| 4320m | follow | 480 | 161 | 190 | +236.1 / +402.9 | 65% | 24.9 | -8.2 | +10.50 | +1.02 | 6.24 | 2/2 | 60% | +121.2 (-0.13) | +258.0 (+1.24) |
| 4320m | fade | 480 | 161 | 190 | -285.8 / -452.9 | 32% | 24.9 | +8.2 | -10.50 | -1.51 | 0.0362 | 0/2 | 40% | -121.2 (+0.13) | -264.0 (-1.30) |
| 10080m | follow | 468 | 95 | 186 | +496.1 / +631.6 | 66% | 24.9 | -16.4 | +20.96 | +2.00 | 79.8 | 2/2 | 88% | +304.9 (+0.55) | +517.9 (+2.13) |
| 10080m | fade | 468 | 95 | 186 | -545.8 / -681.6 | 33% | 24.9 | +16.4 | -20.96 | -2.31 | 0.042 | 0/2 | 12% | -304.9 (-0.55) | -523.9 (-2.17) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
