# Screen `liq_overshoot_hourly` — explore

- version `086a4a2daf0dac67`, family `funding_oi`
- window 2023-12-01 .. 2025-12-10, 877 events on 66 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 202
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: liquidated longs / squeezed shorts and stop orders in a 15-minute cascade
- **why_they_lose**: forced, price-insensitive closing pushes the coin past its peers; the pressure is temporary
- **why_not_arbitraged**: catching a cascade is risky (it may be news) and margin is scarce at that moment; the reversal is masked by the alt basket's own move vs BTC
- **cost_budget_bps**: HL taker round trip ~20 bps (+ ~20 bps for an alt-basket hedge); needs > 50 bps gross @4h
- **kill_rule**: hourly-entry excess vs market <= 0 at 4h, or forward mean net < 0 after 100 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | density | t_day | e | years + | coins + | excess vs market (t) | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 60m | follow | 1116 | 259 | 66 | -32.7 / -30.8 | 44% | 20.2 | -0.62 | -2.75 | 0.0435 | 0/2 | 26% | -5.9 (-0.08) | -15.5 (-1.09) |
| 60m | fade | 1116 | 259 | 66 | -7.8 / -10.2 | 48% | 20.2 | +0.62 | -1.14 | 0.0711 | 1/2 | 46% | +5.9 (+0.08) | +9.5 (+0.52) |
| 240m | follow | 1114 | 259 | 66 | -41.3 / -9.0 | 48% | 20.2 | -1.04 | -4.57 | 0.0408 | 0/2 | 41% | -21.4 (-3.51) | -24.1 (-3.56) |
| 240m | fade | 1114 | 259 | 66 | +0.8 / -28.2 | 46% | 20.2 | +1.04 | +2.20 | 0.24 | 1/2 | 46% | +21.4 (+3.51) | +18.1 (+3.22) |
| 720m | follow | 1114 | 259 | 66 | -30.4 / -17.4 | 49% | 20.2 | -0.50 | -3.08 | 0.0488 | 1/2 | 52% | -27.9 (-2.89) | -13.1 (-2.53) |
| 720m | fade | 1114 | 259 | 66 | -10.1 / -21.9 | 48% | 20.2 | +0.50 | +1.78 | 0.277 | 0/2 | 34% | +27.9 (+2.89) | +7.1 (+2.34) |
| 1440m | follow | 1113 | 258 | 66 | -72.0 / -44.7 | 49% | 20.2 | -2.56 | -2.95 | 0.0436 | 1/2 | 39% | -47.5 (-2.86) | -54.7 (-2.64) |
| 1440m | fade | 1113 | 258 | 66 | +31.5 / +5.1 | 50% | 20.2 | +2.56 | +2.21 | 0.56 | 1/2 | 48% | +47.5 (+2.86) | +48.7 (+2.53) |

excess vs market = gross follow/fade move minus what the average coin of the same universe AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big net with a small excess t is the market or the age group moving (alt bleed of young coins, alt season), not the event.

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
