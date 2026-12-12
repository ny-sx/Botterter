# Screen `spot_pair_removal_short` — explore

- version `c7567bcd08a21e0c`, family `listing_event`
- window 2023-12-01 .. 2025-12-11, 80 events on 172 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 263
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders of coins whose Binance liquidity is being pruned (exchange-custodied retail, late dip buyers) who ignore pair-level notices
- **why_they_lose**: pair removal is a dated public verdict of Binance's listing review (fading activity), a leading step towards monitoring tags and delisting; market makers and pair arbitrageurs withdraw and the coin's liquidity premium shrinks
- **why_not_arbitraged**: small, fading coins, terse batch notices, small capacity and squeeze risk for shorts
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip + 7 d funding (~10-30 bps); needs > 100 bps gross @7d
- **kill_rule**: same-age excess t < 1 in the confirm year, or forward mean net < 0 after 50 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 234 | 80 | 172 | +20.6 / +12.2 | 55% | 24.5 | +0.0 | +1.84 | -0.39 | 0.262 | 2/3 | nan% | +30.0 (+0.95) | +42.1 (+0.65) |
| 240m | fade | 234 | 80 | 172 | -69.6 / -60.2 | 33% | 24.5 | -0.0 | -1.84 | -1.96 | 0.0833 | 1/3 | nan% | -30.0 (-0.95) | -48.1 (-0.94) |
| 1440m | follow | 234 | 80 | 172 | +63.1 / +64.5 | 60% | 24.5 | +0.0 | +3.58 | +1.33 | 1.21 | 2/3 | nan% | +83.8 (+2.91) | +84.5 (+1.93) |
| 1440m | fade | 234 | 80 | 172 | -112.0 / -114.5 | 34% | 24.5 | -0.0 | -3.58 | -2.69 | 0.0642 | 1/3 | nan% | -83.8 (-2.91) | -90.5 (-2.09) |
| 4320m | follow | 228 | 79 | 170 | +116.9 / +132.4 | 63% | 24.5 | -5.9 | +5.78 | +0.73 | 0.459 | 2/3 | nan% | +66.8 (+0.62) | +138.3 (+1.01) |
| 4320m | fade | 228 | 79 | 170 | -165.8 / -182.4 | 34% | 24.5 | +5.9 | -5.78 | -1.38 | 0.108 | 1/3 | nan% | -66.8 (-0.62) | -144.3 (-1.09) |
| 10080m | follow | 228 | 78 | 170 | +308.7 / +368.4 | 69% | 24.5 | -14.0 | +13.62 | +1.04 | 1.11 | 3/3 | nan% | +32.7 (-0.62) | +330.2 (+1.17) |
| 10080m | fade | 228 | 78 | 170 | -357.6 / -418.4 | 29% | 24.5 | +14.0 | -13.62 | -1.35 | 0.0867 | 0/3 | nan% | -32.7 (+0.62) | -336.2 (-1.21) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
