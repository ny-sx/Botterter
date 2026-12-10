# Screen `xs_beta_overshoot_reversal` — explore

- version `0c950c14608f6b49`, family `other`
- window 2023-12-01 .. 2025-12-09, 148 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 134
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 148 | 15 | +3.2 / +7.7 | 51% | 5.8 | 0.60 | +25.4 / -17.4 | +1.0 | +12% | +0.28 | -18% | +0.18 | 0.137 | 2/3 | +8.1 (+0.45) |
| 1440m | fade | 148 | 15 | -14.8 / -11.4 | 47% | 5.8 | 0.60 | -25.4 / +17.4 | -1.0 | -54% | -1.30 | -41% | -0.83 | 0.121 | 1/3 | -9.9 (-0.55) |
| 4320m | follow | 47 | 16 | +74.2 / +19.4 | 53% | 10.3 | 1.07 | +144.8 / -62.6 | +2.4 | +90% | +2.63 | -9% | +1.64 | 2.73 | 2/2 | +83.0 (+1.83) |
| 4320m | fade | 47 | 16 | -94.9 / -39.7 | 47% | 10.3 | 1.07 | -144.8 / +62.6 | -2.4 | -115% | -3.38 | -51% | -2.10 | 0.0931 | 0/2 | -86.2 (-1.90) |
| 10080m | follow | 26 | 15 | -87.1 / -52.3 | 46% | 9.0 | 0.92 | +33.6 / -117.2 | +5.5 | -45% | -1.09 | -32% | -0.77 | 0.229 | 1/3 | -79.4 (-0.70) |
| 10080m | fade | 26 | 15 | +69.0 / +32.1 | 50% | 9.0 | 0.92 | -33.6 / +117.2 | -5.5 | +36% | +0.87 | -22% | +0.61 | 0.804 | 2/3 | +76.7 (+0.68) |

Next confirmation (#2) would need e >= 112.
