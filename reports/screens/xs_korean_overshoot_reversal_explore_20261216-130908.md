# Screen `xs_korean_overshoot_reversal` — explore

- version `c177b3580f968517`, family `other`
- window 2023-12-01 .. 2025-12-15, 741 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 381
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 741 | 10 | -12.1 / -5.1 | 48% | 9.3 | 1.00 | -5.7 / +2.7 | +0.2 | -44% | -1.56 | -100% | -2.23 | 0.0246 | 1/3 | -4.4 (-0.80) |
| 1440m | fade | 741 | 10 | -6.4 / -12.8 | 45% | 9.3 | 1.00 | +5.7 / -2.7 | -0.2 | -23% | -0.83 | -83% | -1.18 | 0.0303 | 2/3 | +1.4 (+0.25) |
| 4320m | follow | 246 | 10 | -22.1 / -11.3 | 49% | 15.0 | 1.62 | -10.3 / +2.6 | +0.6 | -27% | -1.02 | -65% | -1.45 | 0.0662 | 0/3 | -9.6 (-0.63) |
| 4320m | fade | 246 | 10 | -7.8 / -20.6 | 45% | 15.0 | 1.62 | +10.3 / -2.6 | -0.6 | -10% | -0.36 | -47% | -0.51 | 0.0732 | 1/3 | +4.7 (+0.31) |
| 10080m | follow | 105 | 10 | -93.3 / -130.2 | 31% | 14.7 | 1.57 | -47.5 / -33.6 | +2.4 | -49% | -2.00 | -101% | -2.84 | 0.057 | 0/3 | -81.0 (-2.46) |
| 10080m | fade | 105 | 10 | +64.0 / +101.4 | 64% | 14.7 | 1.57 | +47.5 / +33.6 | -2.4 | +33% | +1.37 | -11% | +1.95 | 1.41 | 3/3 | +76.3 (+2.32) |

Next confirmation (#3) would need e >= 20.
