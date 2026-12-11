# Screen `xs_forced_flow_reversal` — explore

- version `667934cc1f60a66a`, family `funding_oi`
- window 2023-12-01 .. 2025-12-10, 2247 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 203
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 240m | follow | 2247 | 8 | -17.0 / -15.3 | 39% | 17.8 | 1.79 | -1.2 / +2.0 | +0.1 | -372% | -10.31 | -386% | -10.23 | 0.00341 | 0/2 | -1.8 (-1.09) |
| 240m | fade | 2247 | 8 | -18.7 / -19.9 | 37% | 17.8 | 1.79 | +1.2 / -2.0 | -0.1 | -409% | -11.30 | -421% | -10.94 | 0.00299 | 0/2 | -3.5 (-2.09) |
| 720m | follow | 748 | 8 | -17.1 / -17.4 | 43% | 17.9 | 1.79 | -5.3 / +5.9 | +0.1 | -125% | -3.64 | -153% | -3.62 | 0.0152 | 1/2 | -1.9 (-0.40) |
| 720m | fade | 748 | 8 | -18.7 / -18.8 | 43% | 17.9 | 1.79 | +5.3 / -5.9 | -0.1 | -136% | -3.97 | -140% | -3.93 | 0.0158 | 0/2 | -3.5 (-0.73) |
| 1440m | follow | 373 | 8 | -25.5 / -21.1 | 43% | 17.9 | 1.80 | -13.9 / +6.1 | +0.2 | -93% | -2.59 | -95% | -2.62 | 0.0324 | 0/2 | -10.4 (-1.06) |
| 1440m | fade | 373 | 8 | -10.2 / -13.6 | 45% | 17.9 | 1.80 | +13.9 / -6.1 | -0.2 | -37% | -1.03 | -55% | -1.05 | 0.0451 | 1/2 | +5.0 (+0.51) |

Next confirmation (#2) would need e >= 112.
