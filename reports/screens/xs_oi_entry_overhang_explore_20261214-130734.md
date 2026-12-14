# Screen `xs_oi_entry_overhang` — explore

- version `a5f501c250b3f905`, family `funding_oi`
- window 2023-12-01 .. 2025-12-13, 363 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 315
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 363 | 18 | -0.2 / -1.3 | 50% | 5.5 | 0.70 | -12.2 / +17.6 | -0.1 | -1% | -0.02 | -26% | -0.02 | 0.0828 | 1/2 | +4.3 (+0.56) |
| 1440m | fade | 363 | 18 | -10.8 / -11.1 | 46% | 5.5 | 0.70 | +12.2 / -17.6 | +0.1 | -40% | -1.41 | -43% | -1.41 | 0.0401 | 0/2 | -6.4 (-0.83) |
| 4320m | follow | 120 | 18 | +11.8 / +26.6 | 55% | 8.3 | 1.05 | -33.9 / +54.2 | -0.2 | +14% | +0.52 | -17% | +0.52 | 0.295 | 1/2 | +18.5 (+0.81) |
| 4320m | fade | 120 | 18 | -28.4 / -45.3 | 45% | 8.3 | 1.05 | +33.9 / -54.2 | +0.2 | -35% | -1.25 | -50% | -1.25 | 0.069 | 1/2 | -21.7 (-0.95) |
| 10080m | follow | 51 | 18 | +27.3 / +74.1 | 57% | 10.6 | 1.33 | -83.3 / +122.9 | -1.7 | +14% | +0.51 | -23% | +0.50 | 0.377 | 1/2 | +35.9 (+0.66) |
| 10080m | fade | 51 | 18 | -48.5 / -93.1 | 41% | 10.6 | 1.33 | +83.3 / -122.9 | +1.7 | -25% | -0.90 | -33% | -0.89 | 0.149 | 0/2 | -39.9 (-0.73) |

Next confirmation (#2) would need e >= 112.
