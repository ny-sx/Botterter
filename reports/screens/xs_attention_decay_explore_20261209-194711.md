# Screen `xs_attention_decay` — explore

- version `193c273232d4ca2c`, family `other`
- window 2023-12-01 .. 2025-12-08, 296 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 77
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4320m | follow | 231 | 19 | +37.3 / +24.6 | 55% | 5.5 | 0.57 | +8.2 / +34.2 | +0.4 | +45% | +2.04 | -10% | +2.81 | 2.84 | 2/2 | +41.9 (+3.16) |
| 4320m | fade | 231 | 19 | -48.3 / -34.0 | 41% | 5.5 | 0.57 | -8.2 / -34.2 | -0.4 | -59% | -2.63 | -113% | -3.63 | 0.0318 | 0/2 | -43.7 (-3.28) |
| 10080m | follow | 98 | 19 | +71.9 / +32.8 | 57% | 9.6 | 1.00 | +28.2 / +53.4 | -0.0 | +38% | +1.61 | -13% | +2.21 | 2.18 | 2/2 | +80.1 (+2.46) |
| 10080m | fade | 98 | 19 | -91.2 / -56.0 | 43% | 9.6 | 1.00 | -28.2 / -53.4 | +0.0 | -48% | -2.04 | -94% | -2.80 | 0.0572 | 0/2 | -83.1 (-2.55) |

Next confirmation (#1) would need e >= 36.1.
