# Screen `xs_quiet_reversal` — explore

- version `c6a2191ac12bfd1c`, family `other`
- window 2023-12-01 .. 2025-12-08, 593 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 94
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 593 | 13 | -11.7 / -14.1 | 45% | 12.0 | 1.21 | -11.1 / +11.1 | +0.4 | -43% | -1.64 | -79% | -2.10 | 0.0272 | 1/3 | -1.5 (-0.27) |
| 1440m | fade | 593 | 13 | -12.3 / -9.1 | 47% | 12.0 | 1.21 | +11.1 / -11.1 | -0.4 | -45% | -1.73 | -78% | -2.20 | 0.0286 | 0/3 | -2.1 (-0.38) |
| 4320m | follow | 197 | 13 | -10.9 / -13.3 | 48% | 16.4 | 1.65 | -38.4 / +42.8 | +1.0 | -13% | -0.46 | -37% | -0.58 | 0.0962 | 0/3 | +3.0 (+0.16) |
| 4320m | fade | 197 | 13 | -21.8 / -22.2 | 46% | 16.4 | 1.65 | +38.4 / -42.8 | -1.0 | -27% | -0.91 | -61% | -1.16 | 0.069 | 1/3 | -7.9 (-0.42) |
| 10080m | follow | 77 | 12 | -80.2 / -66.5 | 43% | 15.9 | 1.58 | -101.8 / +34.1 | +3.3 | -42% | -1.76 | -68% | -2.14 | 0.0791 | 1/3 | -66.7 (-1.78) |
| 10080m | fade | 77 | 12 | +48.5 / +47.5 | 53% | 15.9 | 1.58 | +101.8 / -34.1 | -3.3 | +25% | +1.07 | -23% | +1.30 | 0.919 | 2/3 | +62.0 (+1.66) |

Next confirmation (#1) would need e >= 36.1.
