# Screen `thin_dump_calm_short` — explore

- version `5384af324a498065`, family `other`
- window 2023-12-01 .. 2025-12-15, 121 events on 163 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 383
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: dip buyers and rebound bots buying a coin-specific minute crash in a thin old coin; the seller is a team / backer / departing MM / exploiter with inventory left
- **why_they_lose**: the seller is informed and sells in several bursts; the reason (unlock, exploit, MM exit, delisting risk) becomes public over days while buyers anchor on the pre-crash price
- **why_not_arbitraged**: thin books, shorts fear rebound squeezes after a crash, entry only from the next HH:11, capacity far too small for funds
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip plus funding paid by shorts after a crash; needs > 80 bps gross at 3 d
- **kill_rule**: same-age excess t < 2 at 3 d in the explore, fewer than 10 HL-tradable events a year, or forward mean net < 0 after 20 HL events; our fills being front-run (adverse 60 s markout) retires it

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 219 | 94 | 163 | +10.9 / -70.5 | 43% | 24.9 | +0.0 | +1.44 | +0.70 | 0.266 | 1/2 | 0% | +72.9 (+0.93) | +32.8 (+1.02) |
| 240m | fade | 219 | 94 | 163 | -60.8 / +20.5 | 54% | 24.9 | -0.0 | -1.44 | -1.42 | 0.139 | 1/2 | 0% | -72.9 (-0.93) | -38.8 (-1.11) |
| 1440m | follow | 218 | 93 | 163 | +267.9 / +261.4 | 69% | 24.9 | +0.0 | +11.74 | +0.29 | 0.27 | 2/2 | 0% | +191.4 (+0.22) | +289.8 (+0.43) |
| 1440m | fade | 218 | 93 | 163 | -317.8 / -311.4 | 29% | 24.9 | -0.0 | -11.74 | -0.62 | 0.154 | 0/2 | 100% | -191.4 (-0.22) | -295.8 (-0.47) |
| 4320m | follow | 217 | 74 | 163 | +308.9 / +341.8 | 73% | 24.9 | -5.9 | +13.39 | +1.11 | 0.78 | 2/2 | 0% | +201.9 (+1.09) | +330.8 (+1.21) |
| 4320m | fade | 217 | 74 | 163 | -358.8 / -391.8 | 26% | 24.9 | +5.9 | -13.39 | -1.34 | 0.104 | 0/2 | 100% | -201.9 (-1.09) | -336.8 (-1.24) |
| 10080m | follow | 216 | 46 | 163 | +899.1 / +771.9 | 79% | 24.9 | -13.7 | +37.06 | +2.97 | 3.33 | 2/2 | 0% | +516.0 (+2.79) | +921.0 (+3.04) |
| 10080m | fade | 216 | 46 | 163 | -949.0 / -821.9 | 19% | 24.9 | +13.7 | -37.06 | -3.13 | 0.101 | 0/2 | 100% | -516.0 (-2.79) | -927.0 (-3.06) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#3) would need e >= 20.
