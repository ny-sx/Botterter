# Screen `xs_unit_bias` — explore

- version `031439c03be9fcba`, family `other`
- window 2023-12-01 .. 2025-12-08, 733 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 88
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 733 | 19 | +4.5 / +6.9 | 53% | 0.5 | 0.05 | +3.9 / +0.8 | +0.2 | +16% | +0.78 | -37% | +1.11 | 0.15 | 2/3 | +4.9 (+1.21) |
| 1440m | fade | 733 | 19 | -5.4 / -7.2 | 46% | 0.5 | 0.05 | -3.9 / -0.8 | -0.2 | -20% | -0.95 | -55% | -1.34 | 0.0266 | 1/3 | -5.0 (-1.24) |
| 4320m | follow | 244 | 19 | +15.4 / +25.8 | 60% | 1.0 | 0.09 | +13.1 / +2.7 | +0.6 | +19% | +0.84 | -35% | +1.18 | 0.269 | 2/3 | +16.2 (+1.25) |
| 4320m | fade | 244 | 19 | -17.3 / -30.7 | 39% | 1.0 | 0.09 | -13.1 / -2.7 | -0.6 | -21% | -0.94 | -54% | -1.33 | 0.0522 | 1/3 | -16.5 (-1.27) |
| 10080m | follow | 104 | 18 | +34.6 / +78.7 | 60% | 1.6 | 0.16 | +32.3 / +2.5 | +1.5 | +18% | +0.79 | -32% | +1.12 | 0.373 | 2/3 | +36.0 (+1.16) |
| 10080m | fade | 104 | 18 | -37.8 / -84.9 | 39% | 1.6 | 0.16 | -32.3 / -2.5 | -1.5 | -20% | -0.87 | -48% | -1.22 | 0.0936 | 1/3 | -36.5 (-1.18) |

Next confirmation (#1) would need e >= 36.1.
