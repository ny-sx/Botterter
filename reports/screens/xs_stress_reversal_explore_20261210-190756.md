# Screen `xs_stress_reversal` — explore

- version `d197744974de470f`, family `other`
- window 2023-12-01 .. 2025-12-09, 127 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 127
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 127 | 17 | -14.2 / -18.2 | 44% | 13.9 | 1.44 | +14.4 / -14.8 | +0.1 | -52% | -1.47 | -25% | -0.87 | 0.0742 | 0/2 | -2.5 (-0.15) |
| 1440m | fade | 127 | 17 | -13.6 / -14.2 | 46% | 13.9 | 1.44 | -14.4 / +14.8 | -0.1 | -50% | -1.40 | -20% | -0.83 | 0.115 | 0/2 | -1.9 (-0.11) |
| 4320m | follow | 42 | 17 | -39.6 / -92.1 | 36% | 11.6 | 1.20 | +52.8 / -81.0 | +0.2 | -48% | -1.51 | -32% | -0.89 | 0.169 | 1/2 | -29.8 (-0.67) |
| 4320m | fade | 42 | 17 | +16.4 / +69.5 | 62% | 11.6 | 1.20 | -52.8 / +81.0 | -0.2 | +20% | +0.63 | -16% | +0.37 | 0.441 | 1/2 | +26.2 (+0.59) |

Next confirmation (#2) would need e >= 112.
