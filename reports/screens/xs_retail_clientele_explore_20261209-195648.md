# Screen `xs_retail_clientele` — explore

- version `14f86c326fe58509`, family `other`
- window 2023-12-01 .. 2025-12-08, 306 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 82
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4320m | follow | 239 | 19 | +11.9 / -0.3 | 50% | 5.7 | 0.59 | +5.8 / +12.2 | -0.4 | +14% | +0.68 | -23% | +0.95 | 0.21 | 3/3 | +16.7 (+1.34) |
| 4320m | fade | 239 | 19 | -23.2 / -12.3 | 47% | 5.7 | 0.59 | -5.8 / -12.2 | +0.4 | -28% | -1.33 | -63% | -1.86 | 0.0485 | 0/3 | -18.4 (-1.48) |
| 10080m | follow | 101 | 19 | +32.3 / +27.9 | 53% | 6.8 | 0.70 | +15.3 / +24.9 | -1.1 | +17% | +0.72 | -18% | +1.00 | 0.372 | 3/3 | +38.0 (+1.17) |
| 10080m | fade | 101 | 19 | -45.9 / -39.2 | 43% | 6.8 | 0.70 | -15.3 / -24.9 | +1.1 | -24% | -1.02 | -48% | -1.42 | 0.0945 | 0/3 | -40.1 (-1.24) |

Next confirmation (#1) would need e >= 36.1.
