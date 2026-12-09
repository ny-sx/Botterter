# Screen `xs_frog_in_pan` — explore

- version `80b88965d71d6e10`, family `other`
- window 2023-12-01 .. 2025-12-08, 709 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 93
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 709 | 18 | +9.2 / +2.4 | 51% | 3.4 | 0.35 | +5.5 / +7.5 | -0.5 | +33% | +1.20 | -18% | +1.68 | 0.628 | 2/3 | +12.1 (+2.21) |
| 1440m | fade | 709 | 18 | -16.0 / -10.6 | 46% | 3.4 | 0.35 | -5.5 / -7.5 | +0.5 | -59% | -2.11 | -120% | -2.93 | 0.0177 | 1/3 | -13.1 (-2.40) |
| 4320m | follow | 236 | 18 | +37.5 / +32.5 | 55% | 5.2 | 0.52 | +14.2 / +29.7 | -1.3 | +46% | +1.84 | -14% | +2.56 | 5.2 | 2/3 | +41.9 (+2.86) |
| 4320m | fade | 236 | 18 | -47.8 / -44.3 | 43% | 5.2 | 0.52 | -14.2 / -29.7 | +1.3 | -58% | -2.35 | -118% | -3.27 | 0.0298 | 1/3 | -43.4 (-2.97) |
| 10080m | follow | 100 | 18 | +96.8 / +115.0 | 63% | 7.7 | 0.77 | +42.1 / +64.7 | -2.3 | +50% | +2.02 | -17% | +2.80 | 5.95 | 2/2 | +103.3 (+2.98) |
| 10080m | fade | 100 | 18 | -112.2 / -132.2 | 35% | 7.7 | 0.77 | -42.1 / -64.7 | +2.3 | -58% | -2.33 | -120% | -3.23 | 0.0524 | 0/2 | -105.6 (-3.05) |

Next confirmation (#1) would need e >= 36.1.
