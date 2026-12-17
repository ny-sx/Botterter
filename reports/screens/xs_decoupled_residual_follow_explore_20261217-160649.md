# Screen `xs_decoupled_residual_follow` — explore

- version `c42b0df99db096ef`, family `other`
- window 2023-12-01 .. 2025-12-16, 686 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 414
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 686 | 15 | +3.9 / -5.3 | 49% | 6.8 | 0.68 | +3.7 / +7.0 | +0.0 | +14% | +0.57 | -34% | +0.78 | 0.127 | 2/2 | +9.7 (+1.94) |
| 1440m | fade | 686 | 15 | -17.6 / -11.0 | 46% | 6.8 | 0.68 | -3.7 / -7.0 | -0.0 | -64% | -2.56 | -122% | -3.50 | 0.0149 | 0/2 | -11.8 (-2.35) |
| 4320m | follow | 228 | 15 | +15.2 / +19.8 | 55% | 11.0 | 1.09 | +10.0 / +16.1 | +0.1 | +19% | +0.71 | -30% | +0.97 | 0.421 | 2/2 | +24.6 (+1.56) |
| 4320m | fade | 228 | 15 | -37.2 / -50.8 | 42% | 11.0 | 1.09 | -10.0 / -16.1 | -0.1 | -45% | -1.73 | -89% | -2.37 | 0.0353 | 0/2 | -27.9 (-1.77) |
| 10080m | follow | 97 | 15 | +32.3 / -6.4 | 47% | 15.8 | 1.58 | +8.9 / +39.2 | -0.1 | +17% | +0.73 | -20% | +0.99 | 0.301 | 2/2 | +45.7 (+1.41) |
| 10080m | fade | 97 | 15 | -63.8 / -21.4 | 44% | 15.8 | 1.58 | -8.9 / -39.2 | +0.1 | -33% | -1.44 | -61% | -1.96 | 0.0831 | 0/2 | -50.4 (-1.55) |

Next confirmation (#4) would need e >= 20.
