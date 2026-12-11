# Screen `xs_young_cohort_strength` — explore

- version `9d7fa4ea9a0d3f3c`, family `listing_event`
- window 2023-12-01 .. 2025-12-10, 648 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 165
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 648 | 6 | -4.5 / -4.0 | 49% | 5.2 | 0.50 | -13.3 / +14.1 | -0.1 | -16% | -0.39 | -77% | -0.53 | 0.0504 | 1/2 | -0.0 (-0.00) |
| 1440m | fade | 648 | 6 | -6.0 / -7.9 | 48% | 5.2 | 0.50 | +13.3 / -14.1 | +0.1 | -22% | -0.52 | -59% | -0.69 | 0.0595 | 1/2 | -1.5 (-0.17) |
| 4320m | follow | 215 | 6 | +21.7 / +0.5 | 50% | 8.3 | 0.79 | -22.7 / +53.1 | -0.4 | +26% | +0.64 | -41% | +0.85 | 0.131 | 2/2 | +28.8 (+1.14) |
| 4320m | fade | 215 | 6 | -38.4 / -16.4 | 47% | 8.3 | 0.79 | +22.7 / -53.1 | +0.4 | -47% | -1.14 | -69% | -1.51 | 0.0962 | 0/2 | -31.2 (-1.23) |
| 10080m | follow | 91 | 6 | -11.9 / -22.4 | 47% | 11.9 | 1.14 | -96.7 / +100.5 | -3.8 | -6% | -0.18 | -54% | -0.23 | 0.138 | 1/2 | -1.8 (-0.03) |
| 10080m | fade | 91 | 6 | -11.8 / +6.9 | 51% | 11.9 | 1.14 | +96.7 / -100.5 | +3.8 | -6% | -0.18 | -36% | -0.23 | 0.268 | 1/2 | -1.7 (-0.03) |

Next confirmation (#2) would need e >= 112.
