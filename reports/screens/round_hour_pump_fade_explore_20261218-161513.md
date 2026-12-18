# Screen `round_hour_pump_fade` — explore

- version `fc7c9b746917fa7c`, family `other`
- window 2023-12-01 .. 2025-12-17, 154 events on 112 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 532
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: pump-group members and followers who buy at the announced round-hour minute; the organisers pre-bought and sell into them
- **why_they_lose**: they buy a scheduled burst with no information; when the organisers are out, demand returns to its old level and the price round-trips
- **why_not_arbitraged**: thin books, squeeze risk of a second wave, perp-only shorting, hourly entry; same as P6
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip; needs > 80 bps gross at 3 d (as P6)
- **kill_rule**: round-hour subset fades less than P6 overall (excess @3d < +328 bps) = no support for the organiser story; never traded on its own

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 155 | 122 | 112 | +78.9 / +149.9 | 62% | 24.9 | +0.0 | +4.16 | +1.78 | 0.413 | 2/2 | nan% | +107.8 (+2.28) | +100.8 (+2.11) |
| 240m | fade | 155 | 122 | 112 | -128.8 / -199.9 | 34% | 24.9 | -0.0 | -4.16 | -2.53 | 0.0848 | 0/2 | nan% | -107.8 (-2.28) | -106.8 (-2.20) |
| 1440m | follow | 154 | 121 | 111 | +267.2 / +468.2 | 71% | 24.9 | +0.0 | +11.71 | +3.62 | 0.457 | 2/2 | nan% | +251.5 (+3.56) | +289.2 (+3.82) |
| 1440m | fade | 154 | 121 | 111 | -317.1 / -518.2 | 27% | 24.9 | -0.0 | -11.71 | -4.08 | 0.0917 | 0/2 | nan% | -251.5 (-3.56) | -295.2 (-3.88) |
| 4320m | follow | 154 | 90 | 111 | +462.8 / +744.5 | 73% | 24.9 | -8.7 | +19.55 | +4.05 | 58 | 2/2 | nan% | +394.8 (+3.97) | +484.8 (+4.20) |
| 4320m | fade | 154 | 90 | 111 | -512.7 / -794.5 | 27% | 24.9 | +8.7 | -19.55 | -4.40 | 0.0421 | 0/2 | nan% | -394.8 (-3.97) | -490.8 (-4.25) |
| 10080m | follow | 154 | 56 | 111 | +757.0 / +933.7 | 72% | 24.9 | -16.7 | +31.34 | +2.66 | 34.3 | 2/2 | nan% | +601.6 (+1.85) | +779.0 (+2.75) |
| 10080m | fade | 154 | 56 | 111 | -806.9 / -983.7 | 27% | 24.9 | +16.7 | -31.34 | -2.86 | 0.0643 | 0/2 | nan% | -601.6 (-1.85) | -785.0 (-2.77) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#4) would need e >= 20.
