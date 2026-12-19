# Screen `xs_funding_disagreement` — explore

- version `9227a0ef3c40ce29`, family `funding_oi`
- window 2023-12-01 .. 2025-12-18, 738 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 572
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 738 | 18 | -6.3 / -3.2 | 49% | 1.6 | 0.17 | -8.2 / +5.1 | -1.6 | -23% | -1.04 | -55% | -1.48 | 0.0348 | 0/3 | -5.0 (-1.17) |
| 1440m | fade | 738 | 18 | +3.1 / +0.6 | 50% | 1.6 | 0.17 | +8.2 / -5.1 | +1.6 | +11% | +0.52 | -31% | +0.73 | 0.12 | 2/3 | +4.4 (+1.05) |
| 4320m | follow | 245 | 18 | -9.2 / -5.1 | 49% | 3.5 | 0.38 | -19.4 / +18.0 | -4.4 | -11% | -0.57 | -46% | -0.80 | 0.0923 | 1/3 | -6.2 (-0.55) |
| 4320m | fade | 245 | 18 | +2.2 / -1.6 | 48% | 3.5 | 0.38 | +19.4 / -18.0 | +4.4 | +3% | +0.13 | -32% | +0.19 | 0.129 | 2/3 | +5.1 (+0.45) |
| 10080m | follow | 105 | 18 | -31.9 / -33.0 | 46% | 5.9 | 0.63 | -49.6 / +33.0 | -9.4 | -17% | -0.78 | -43% | -1.11 | 0.119 | 0/3 | -26.9 (-0.94) |
| 10080m | fade | 105 | 18 | +20.1 / +22.9 | 54% | 5.9 | 0.63 | +49.6 / -33.0 | +9.4 | +10% | +0.49 | -32% | +0.70 | 0.279 | 3/3 | +25.0 (+0.87) |

Next confirmation (#4) would need e >= 20.
