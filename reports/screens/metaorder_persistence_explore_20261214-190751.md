# Screen `metaorder_persistence` — explore

- version `7bb4b18ab11cc7eb`, family `other`
- window 2023-12-01 .. 2025-12-13, 1595 events on 65 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 318
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: the institution executing a multi-hour parent order (pays impact), and liquidity providers / mean-reversion traders who fade a 6 h move that is still being pushed
- **why_they_lose**: the parent order is not finished after 6 h; its remaining slices keep moving the price in the same direction (impact accumulates with executed size)
- **why_not_arbitraged**: a parent order's size and end are unknown; persistent flow is hard to tell from noise at short windows, and the effect is small relative to HFT horizons
- **cost_budget_bps**: HL taker round trip 10-25 bps; needs > 40 bps gross @1d
- **kill_rule**: confirm-year mean <= 0; forward mean net < 0 after 100 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 1617 | 509 | 65 | -13.0 / -21.0 | 44% | 16.4 | +0.0 | +0.21 | -1.96 | 0.0273 | 0/3 | 38% | -4.3 (+0.23) | +0.4 (-0.42) |
| 240m | fade | 1617 | 509 | 65 | -19.7 / -9.9 | 47% | 16.4 | -0.0 | -0.21 | -1.80 | 0.0293 | 0/3 | 33% | +4.3 (-0.23) | -6.4 (-0.26) |
| 720m | follow | 1617 | 509 | 65 | -3.6 / -25.7 | 47% | 16.4 | +0.0 | +0.78 | -0.22 | 0.0546 | 1/3 | 43% | +7.0 (+1.33) | +9.7 (+0.72) |
| 720m | fade | 1617 | 509 | 65 | -29.1 / -10.0 | 48% | 16.4 | -0.0 | -0.78 | -2.06 | 0.0322 | 0/3 | 38% | -7.0 (-1.33) | -15.7 (-1.13) |
| 1440m | follow | 1616 | 508 | 65 | +21.3 / -4.6 | 49% | 16.4 | +0.0 | +2.30 | +1.24 | 0.178 | 2/3 | 62% | +17.4 (+2.38) | +34.7 (+1.93) |
| 1440m | fade | 1616 | 508 | 65 | -54.1 / -29.0 | 48% | 16.4 | -0.0 | -2.30 | -2.92 | 0.0232 | 0/3 | 35% | -17.4 (-2.38) | -40.7 (-2.23) |
| 4320m | follow | 1598 | 228 | 65 | -10.3 / -67.3 | 46% | 16.4 | -0.6 | +0.37 | +0.30 | 0.103 | 2/3 | 52% | +22.9 (+1.22) | +3.1 (+0.69) |
| 4320m | fade | 1598 | 228 | 65 | -22.5 / +36.5 | 53% | 16.4 | +0.6 | -0.37 | -1.24 | 0.061 | 1/3 | 40% | -22.9 (-1.22) | -9.1 (-0.86) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
