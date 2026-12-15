# Screen `minute_dump_signature_short` — explore

- version `a3e667fdc7d79c17`, family `other`
- window 2023-12-01 .. 2025-12-14, 181 events on 315 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 355
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: dip buyers and rebound bots that buy a minute crash in a thin coin as an overshoot; the seller is a team / backer / MM / exploiter leaving with inventory left
- **why_they_lose**: the seller is informed and not finished after one burst; the reason (unlock, exploit, MM exit, delisting risk) becomes public over the following days
- **why_not_arbitraged**: thin books and borrow-free perp-only shorting after a crash (shorts fear the rebound squeeze), an hourly entry, capacity too small for funds
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip plus funding paid by shorts after a crash (negative funding); needs > 80 bps gross at 3 d
- **kill_rule**: same-age excess t < 2 at 3 d in the explore, or fewer than 10 HL-tradable events a year, or forward mean net < 0 after 20 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 621 | 119 | 315 | -269.4 / -145.4 | 34% | 24.9 | +0.0 | -9.80 | +0.07 | 0.145 | 0/2 | 42% | +41.9 (+0.66) | -247.4 (+0.42) |
| 240m | fade | 621 | 119 | 315 | +219.5 / +95.4 | 62% | 24.9 | -0.0 | +9.80 | -0.86 | 0.172 | 2/2 | 42% | -41.9 (-0.66) | +241.4 (-0.51) |
| 1440m | follow | 620 | 118 | 315 | -306.5 / -202.3 | 40% | 24.9 | +0.0 | -11.29 | -0.21 | 0.181 | 1/2 | 50% | +42.0 (+0.03) | -284.5 (-0.04) |
| 1440m | fade | 620 | 118 | 315 | +256.6 / +152.3 | 57% | 24.9 | -0.0 | +11.29 | -0.17 | 0.166 | 1/2 | 50% | -42.0 (-0.03) | +278.5 (-0.00) |
| 4320m | follow | 619 | 91 | 315 | -725.9 / -475.6 | 39% | 24.9 | -5.7 | -28.10 | +0.84 | 0.156 | 1/2 | 42% | +51.7 (+1.19) | -703.9 (+0.96) |
| 4320m | fade | 619 | 91 | 315 | +676.0 / +425.6 | 60% | 24.9 | +5.7 | +28.10 | -1.11 | 0.113 | 1/2 | 58% | -51.7 (-1.19) | +697.9 (-0.99) |
| 10080m | follow | 617 | 59 | 314 | -336.4 / -259.9 | 43% | 24.9 | -11.7 | -12.49 | +2.90 | 0.869 | 1/2 | 67% | +137.9 (+3.16) | -314.5 (+2.99) |
| 10080m | fade | 617 | 59 | 314 | +286.5 / +209.9 | 55% | 24.9 | +11.7 | +12.49 | -3.09 | 0.0994 | 1/2 | 33% | -137.9 (-3.16) | +308.5 (-3.01) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#3) would need e >= 20.
