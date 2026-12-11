# Screen `xs_new_listing_beta` — explore

- version `8ac816140a83e670`, family `other`
- window 2023-12-01 .. 2025-12-10, 539 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 206
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 539 | 15 | +3.2 / +3.3 | 51% | 1.4 | 0.15 | -6.4 / +10.8 | +0.3 | +12% | +0.36 | -35% | +0.44 | 0.133 | 2/3 | +4.4 (+0.60) |
| 1440m | fade | 539 | 15 | -6.0 / -6.2 | 48% | 1.4 | 0.15 | +6.4 / -10.8 | -0.3 | -22% | -0.68 | -69% | -0.83 | 0.0445 | 1/3 | -4.8 (-0.66) |
| 4320m | follow | 179 | 14 | +17.1 / +13.8 | 51% | 2.9 | 0.31 | -17.4 / +36.9 | +0.5 | +21% | +0.65 | -30% | +0.79 | 0.287 | 2/3 | +19.6 (+0.91) |
| 4320m | fade | 179 | 14 | -23.0 / -19.0 | 49% | 2.9 | 0.31 | +17.4 / -36.9 | -0.5 | -28% | -0.88 | -73% | -1.07 | 0.0798 | 1/3 | -20.5 (-0.95) |
| 10080m | follow | 76 | 14 | +35.3 / +26.7 | 53% | 4.9 | 0.52 | -36.6 / +75.1 | +1.7 | +18% | +0.59 | -23% | +0.71 | 0.558 | 2/3 | +39.4 (+0.80) |
| 10080m | fade | 76 | 14 | -45.1 / -41.1 | 46% | 4.9 | 0.52 | +36.6 / -75.1 | -1.7 | -23% | -0.75 | -69% | -0.91 | 0.118 | 1/3 | -40.9 (-0.83) |

Next confirmation (#2) would need e >= 112.
