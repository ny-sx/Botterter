# Screen `xs_volume_split_return` — explore

- version `e160b62f415f4413`, family `other`
- window 2023-12-01 .. 2025-12-10, 734 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 207
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 734 | 16 | -5.5 / -13.5 | 45% | 5.5 | 0.57 | -1.5 / +1.1 | +0.3 | -20% | -0.79 | -77% | -1.12 | 0.0356 | 2/3 | -0.9 (-0.18) |
| 1440m | fade | 734 | 16 | -5.4 / +0.8 | 50% | 5.5 | 0.57 | +1.5 / -1.1 | -0.3 | -20% | -0.78 | -61% | -1.10 | 0.0437 | 1/3 | -0.8 (-0.16) |
| 4320m | follow | 244 | 16 | -13.9 / -15.0 | 47% | 9.3 | 0.97 | -10.6 / +5.0 | +1.0 | -17% | -0.68 | -55% | -0.96 | 0.0758 | 1/3 | -6.0 (-0.42) |
| 4320m | fade | 244 | 16 | -4.7 / -4.3 | 49% | 9.3 | 0.97 | +10.6 / -5.0 | -1.0 | -6% | -0.23 | -33% | -0.32 | 0.106 | 1/3 | +3.1 (+0.22) |
| 10080m | follow | 104 | 16 | +5.6 / -9.2 | 48% | 13.7 | 1.43 | -2.1 / +20.0 | +1.3 | +3% | +0.11 | -39% | +0.15 | 0.187 | 2/3 | +17.1 (+0.45) |
| 10080m | fade | 104 | 16 | -32.9 / -22.1 | 46% | 13.7 | 1.43 | +2.1 / -20.0 | -1.3 | -17% | -0.62 | -49% | -0.87 | 0.141 | 1/3 | -21.4 (-0.57) |

Next confirmation (#2) would need e >= 112.
