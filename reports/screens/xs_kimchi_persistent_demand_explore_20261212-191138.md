# Screen `xs_kimchi_persistent_demand` — explore

- version `8809b20be0f3df40`, family `other`
- window 2023-12-01 .. 2025-12-11, 736 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 261
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 736 | 9 | +0.0 / +2.2 | 51% | 3.3 | 0.37 | -3.9 / +5.2 | +2.0 | +0% | +0.00 | -32% | +0.00 | 0.0977 | 1/3 | +2.7 (+0.57) |
| 1440m | fade | 736 | 9 | -6.6 / -7.8 | 46% | 3.3 | 0.37 | +3.9 / -5.2 | -2.0 | -24% | -0.97 | -71% | -1.38 | 0.0325 | 1/3 | -3.8 (-0.80) |
| 4320m | follow | 245 | 9 | +3.5 / +3.7 | 51% | 6.6 | 0.74 | -10.4 / +15.1 | +5.5 | +4% | +0.19 | -25% | +0.28 | 0.237 | 1/3 | +9.0 (+0.71) |
| 4320m | fade | 245 | 9 | -16.8 / -17.2 | 45% | 6.6 | 0.74 | +10.4 / -15.1 | -5.5 | -20% | -0.93 | -64% | -1.31 | 0.057 | 1/3 | -11.3 (-0.88) |
| 10080m | follow | 105 | 9 | +2.5 / +0.3 | 50% | 10.3 | 1.15 | -28.6 / +29.5 | +11.9 | +1% | +0.06 | -19% | +0.09 | 0.357 | 2/3 | +11.0 (+0.39) |
| 10080m | fade | 105 | 9 | -23.0 / -23.1 | 48% | 10.3 | 1.15 | +28.6 / -29.5 | -11.9 | -12% | -0.57 | -53% | -0.81 | 0.0992 | 1/3 | -14.5 (-0.51) |

Next confirmation (#2) would need e >= 112.
