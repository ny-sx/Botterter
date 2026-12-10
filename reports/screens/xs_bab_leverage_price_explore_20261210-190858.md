# Screen `xs_bab_leverage_price` — explore

- version `561c9ea8fedf9da0`, family `funding_oi`
- window 2023-12-01 .. 2025-12-09, 304 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 128
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 304 | 16 | +16.3 / +19.8 | 55% | 1.7 | 0.17 | +6.3 / +11.0 | +0.7 | +59% | +1.44 | -24% | +1.31 | 0.484 | 2/2 | +17.7 (+1.43) |
| 1440m | fade | 304 | 16 | -19.7 / -22.1 | 43% | 1.7 | 0.17 | -6.3 / -11.0 | -0.7 | -72% | -1.74 | -82% | -1.59 | 0.0416 | 0/2 | -18.2 (-1.47) |
| 4320m | follow | 100 | 16 | +48.9 / +54.0 | 57% | 3.3 | 0.34 | +26.9 / +23.2 | +2.0 | +59% | +1.47 | -22% | +1.33 | 1.69 | 2/2 | +51.7 (+1.41) |
| 4320m | fade | 100 | 16 | -55.4 / -59.3 | 43% | 3.3 | 0.34 | -26.9 / -23.2 | -2.0 | -67% | -1.67 | -81% | -1.52 | 0.0634 | 0/2 | -52.7 (-1.44) |
| 10080m | follow | 44 | 16 | +86.0 / +66.0 | 55% | 5.1 | 0.52 | +61.3 / +25.7 | +4.2 | +45% | +1.12 | -17% | +1.03 | 1.46 | 2/2 | +90.3 (+1.08) |
| 10080m | fade | 44 | 16 | -96.2 / -73.2 | 43% | 5.1 | 0.52 | -61.3 / -25.7 | -4.2 | -50% | -1.25 | -63% | -1.15 | 0.127 | 0/2 | -91.9 (-1.10) |

Next confirmation (#2) would need e >= 112.
