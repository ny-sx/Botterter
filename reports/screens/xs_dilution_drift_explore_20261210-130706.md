# Screen `xs_dilution_drift` — explore

- version `2797f9a3349fc54d`, family `other`
- window 2023-12-01 .. 2025-12-09, 272 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 121
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4320m | follow | 212 | 18 | +22.1 / +46.1 | 57% | 2.9 | 0.30 | -18.8 / +44.6 | -0.8 | +27% | +0.96 | -24% | +1.26 | 0.411 | 2/2 | +24.6 (+1.41) |
| 4320m | fade | 212 | 18 | -28.0 / -49.3 | 42% | 2.9 | 0.30 | +18.8 / -44.6 | +0.8 | -34% | -1.21 | -65% | -1.60 | 0.0553 | 0/2 | -25.5 (-1.46) |
| 10080m | follow | 90 | 18 | +28.4 / +80.4 | 59% | 4.5 | 0.46 | -51.2 / +86.1 | -2.0 | +15% | +0.50 | -28% | +0.66 | 0.35 | 2/2 | +32.3 (+0.75) |
| 10080m | fade | 90 | 18 | -37.5 / -90.4 | 39% | 4.5 | 0.46 | +51.2 / -86.1 | +2.0 | -20% | -0.66 | -46% | -0.87 | 0.119 | 0/2 | -33.6 (-0.78) |

Next confirmation (#2) would need e >= 112.
