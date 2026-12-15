# Screen `minute_pump_signature_short` — explore

- version `d6fe50adc4597c66`, family `other`
- window 2023-12-01 .. 2025-12-14, 772 events on 319 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 354
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: late chasers (followers, momentum bots, retail) who buy a coordinated minute burst in a thin coin; the organisers distribute into them
- **why_they_lose**: the burst carries no information; once the organisers have sold, demand falls back to its old level and the price round-trips
- **why_not_arbitraged**: thin books (funds cannot size), squeeze risk of a second wave, perp-only shorting, an hourly entry most bots do not wait for
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip, short funding usually received after a pump; needs > 80 bps gross at 3 d
- **kill_rule**: same-age excess t < 2 at 3 d in the explore, or forward mean net < 0 after 20 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 783 | 331 | 319 | +78.5 / +107.0 | 58% | 24.9 | +0.0 | +4.15 | +1.96 | 0.39 | 2/2 | 66% | +119.4 (+2.80) | +100.4 (+2.49) |
| 240m | fade | 783 | 331 | 319 | -128.4 / -157.0 | 38% | 24.9 | -0.0 | -4.15 | -3.16 | 0.0369 | 0/2 | 26% | -119.4 (-2.80) | -106.4 (-2.63) |
| 1440m | follow | 782 | 330 | 319 | +245.2 / +299.0 | 65% | 24.9 | +0.0 | +10.83 | +3.48 | 0.55 | 2/2 | 74% | +265.8 (+4.02) | +267.2 (+3.81) |
| 1440m | fade | 782 | 330 | 319 | -295.1 / -349.0 | 33% | 24.9 | -0.0 | -10.83 | -4.24 | 0.041 | 0/2 | 23% | -265.8 (-4.02) | -273.2 (-3.90) |
| 4320m | follow | 779 | 163 | 319 | +321.7 / +483.0 | 65% | 24.9 | -7.3 | +13.90 | +3.72 | 215 | 2/2 | 66% | +328.0 (+3.40) | +343.6 (+3.93) |
| 4320m | fade | 779 | 163 | 319 | -371.5 / -533.0 | 33% | 24.9 | +7.3 | -13.90 | -4.19 | 0.0274 | 0/2 | 29% | -328.0 (-3.40) | -349.6 (-3.98) |
| 10080m | follow | 767 | 84 | 318 | +632.0 / +739.5 | 68% | 24.9 | -14.7 | +26.34 | +4.46 | 5.74e+03 | 2/2 | 82% | +527.0 (+2.72) | +654.0 (+4.62) |
| 10080m | fade | 767 | 84 | 318 | -681.9 / -789.5 | 31% | 24.9 | +14.7 | -26.34 | -4.83 | 0.0358 | 0/2 | 12% | -527.0 (-2.72) | -660.0 (-4.67) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 20.
