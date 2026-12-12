# Screen `btc_rally_laggard_rotation` — explore

- version `b5dc1c0729cdad8e`, family `other`
- window 2023-12-01 .. 2025-12-11, 107 events on 36 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 231
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: holders who sell lagging old alts to chase BTC late in its rally
- **why_they_lose**: BTC gains are rotated into familiar alts with a lag of days to weeks (portfolio decisions, not reflexes), so lagging alts catch up after the BTC run
- **why_not_arbitraged**: the timing of rotation is uncertain and the trade fights the dominant BTC trend; few episodes a year, so systematic funds cannot size it
- **cost_budget_bps**: HL taker ~10-20 bps round trip + 7 d funding; needs > 80 bps gross at 7 d
- **kill_rule**: confirm-year mean <= 0 at 7 d, or BTC ETF flows replace on-chain rotation (alts decouple)

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 180 | 48 | 36 | -14.5 / -70.4 | 38% | 19.0 | +0.0 | +0.24 | +0.25 | 0.223 | 1/2 | 44% | -28.1 (-0.88) | +1.5 (+0.57) |
| 1440m | fade | 180 | 48 | 36 | -23.6 / +25.7 | 56% | 19.0 | -0.0 | -0.24 | -1.01 | 0.201 | 1/2 | 44% | +28.1 (+0.88) | -7.5 (-0.69) |
| 4320m | follow | 180 | 28 | 36 | +40.0 / -74.6 | 43% | 19.0 | -0.9 | +3.10 | +0.69 | 0.496 | 1/2 | 60% | -33.2 (-0.73) | +56.1 (+0.82) |
| 4320m | fade | 180 | 28 | 36 | -78.1 / +34.2 | 53% | 19.0 | +0.9 | -3.10 | -1.01 | 0.258 | 1/2 | 36% | +33.2 (+0.73) | -62.1 (-0.87) |
| 10080m | follow | 180 | 20 | 36 | -64.0 / -135.1 | 43% | 19.0 | -2.8 | -2.36 | -0.17 | 0.448 | 1/2 | 40% | -144.1 (-1.32) | -47.9 (-0.09) |
| 10080m | fade | 180 | 20 | 36 | +25.9 / +99.5 | 54% | 19.0 | +2.8 | +2.36 | -0.04 | 0.399 | 1/2 | 56% | +144.1 (+1.32) | +41.9 (+0.05) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
