# Screen `funding_spike_follow` — explore

- version `931e17abab6b3c18`, family `funding_oi`
- window 2023-12-01 .. 2025-12-11, 41 events on 46 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 258
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: perp shorts who fade a fresh demand shock because funding looks overheated (100 %+ a year)
- **why_they_lose**: a persisting shock squeezes them (stops, margin calls); covering is price-insensitive buying
- **why_not_arbitraged**: the long pays >= 1.14 bp/h (~190 bps a week) and rides squeeze-or-crash skew; most carry traders take the other side for the funding
- **cost_budget_bps**: HL taker ~12-25 bps round trip plus ~150-250 bps of funding over 7 d (coin minus BTC): needs > 300 bps gross excess at 7 d
- **kill_rule**: confirm-year mean net <= 0 at 7 d, a same-age excess t < 1 in the explore, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 64 | 37 | 46 | +76.2 / -48.7 | 44% | 19.7 | +0.0 | +4.87 | +1.41 | 0.315 | 1/2 | 100% | +76.8 (+1.05) | +92.9 (+1.59) |
| 1440m | fade | 64 | 37 | 46 | -115.6 / +4.5 | 50% | 19.7 | -0.0 | -4.87 | -1.83 | 0.28 | 0/2 | 0% | -76.8 (-1.05) | -98.9 (-1.65) |
| 4320m | follow | 64 | 29 | 46 | -103.8 / -202.5 | 44% | 19.7 | -20.7 | -4.27 | -0.27 | 0.238 | 0/2 | 50% | -163.0 (-0.33) | -87.1 (-0.20) |
| 4320m | fade | 64 | 29 | 46 | +64.4 / +162.1 | 56% | 19.7 | +20.7 | +4.27 | +0.11 | 0.598 | 2/2 | 50% | +163.0 (+0.33) | +81.1 (+0.18) |
| 10080m | follow | 64 | 26 | 46 | +14.4 / -210.0 | 41% | 19.7 | -32.2 | +1.73 | +0.30 | 0.279 | 1/2 | 50% | +134.7 (+1.11) | +31.1 (+0.34) |
| 10080m | fade | 64 | 26 | 46 | -53.8 / +169.7 | 59% | 19.7 | +32.2 | -1.73 | -0.41 | 0.587 | 1/2 | 50% | -134.7 (-1.11) | -37.1 (-0.36) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
