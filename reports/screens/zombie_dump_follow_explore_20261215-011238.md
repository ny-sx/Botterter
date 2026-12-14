# Screen `zombie_dump_follow` — explore

- version `e0a1952e3b4a8f3b`, family `other`
- window 2023-12-01 .. 2025-12-13, 26 events on 24 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 323
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: dip buyers and averaging-down leveraged longs in an old, illiquid coin that just crashed on a volume burst
- **why_they_lose**: the burst is an informed exit (insider / market maker / backer ahead of a listing review, exploit or unlock) that is not finished after one day; buyers anchor on the pre-crash price
- **why_not_arbitraged**: books too thin for funds, short squeeze risk after a crash, perp-only shorting, and the information is private
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + funding (often negative after crashes, i.e. shorts pay); needs > 100 bps gross excess at 3 d
- **kill_rule**: confirm-year mean net <= 0 at 3 d or same-age excess t < 1; forward mean net < 0 after 20 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 26 | 23 | 24 | +79.2 / +78.3 | 62% | 25.0 | +0.0 | +4.17 | +0.82 | 0.668 | 2/2 | nan% | +154.2 (+1.38) | +101.2 (+0.98) |
| 240m | fade | 26 | 23 | 24 | -129.2 / -128.3 | 38% | 25.0 | -0.0 | -4.17 | -1.18 | 0.271 | 0/2 | nan% | -154.2 (-1.38) | -107.2 (-1.03) |
| 1440m | follow | 26 | 23 | 24 | +253.7 / +84.8 | 54% | 25.0 | +0.0 | +11.15 | +1.20 | 0.637 | 2/2 | nan% | +361.1 (+1.70) | +275.7 (+1.28) |
| 1440m | fade | 26 | 23 | 24 | -303.7 / -134.8 | 46% | 25.0 | -0.0 | -11.15 | -1.38 | 0.295 | 0/2 | nan% | -361.1 (-1.70) | -281.7 (-1.30) |
| 4320m | follow | 26 | 21 | 24 | +387.1 / +375.0 | 65% | 25.0 | -2.9 | +16.48 | +1.14 | 0.893 | 2/2 | nan% | +609.3 (+2.02) | +409.1 (+1.19) |
| 4320m | fade | 26 | 21 | 24 | -437.1 / -425.0 | 31% | 25.0 | +2.9 | -16.48 | -1.27 | 0.258 | 0/2 | nan% | -609.3 (-2.02) | -415.1 (-1.21) |
| 10080m | follow | 25 | 16 | 23 | +1124.9 / +685.7 | 72% | 25.0 | -6.9 | +45.99 | +2.24 | 2.07 | 2/2 | nan% | +1251.4 (+2.95) | +1146.9 (+2.29) |
| 10080m | fade | 25 | 16 | 23 | -1174.9 / -735.7 | 24% | 25.0 | +6.9 | -45.99 | -2.35 | 0.23 | 0/2 | nan% | -1251.4 (-2.95) | -1152.9 (-2.30) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
