# Screen `xs_korea_abnormal_share_fade` — explore

- version `9efed6d081eef28f`, family `other`
- window 2023-12-01 .. 2025-12-16, 729 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 492
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 729 | 12 | -14.8 / -8.3 | 44% | 8.1 | 0.94 | -6.9 / -0.1 | +0.3 | -54% | -2.69 | -109% | -3.80 | 0.0191 | 0/3 | -8.1 (-2.09) |
| 1440m | fade | 729 | 12 | -1.4 / -8.2 | 46% | 8.1 | 0.94 | +6.9 / +0.1 | -0.3 | -5% | -0.25 | -32% | -0.35 | 0.0457 | 2/3 | +5.3 (+1.36) |
| 4320m | follow | 242 | 12 | -0.9 / -5.2 | 50% | 10.2 | 1.20 | -1.8 / +10.4 | +0.8 | -1% | -0.05 | -27% | -0.08 | 0.125 | 1/3 | +7.6 (+0.67) |
| 4320m | fade | 242 | 12 | -19.6 / -15.5 | 45% | 10.2 | 1.20 | +1.8 / -10.4 | -0.8 | -24% | -1.23 | -73% | -1.74 | 0.0555 | 1/3 | -11.2 (-0.99) |
| 10080m | follow | 103 | 12 | -13.5 / +4.0 | 51% | 11.6 | 1.36 | -14.2 / +11.8 | +0.5 | -7% | -0.38 | -29% | -0.53 | 0.136 | 1/3 | -3.9 (-0.15) |
| 10080m | fade | 103 | 12 | -9.8 / -29.3 | 46% | 11.6 | 1.36 | +14.2 / -11.8 | -0.5 | -5% | -0.28 | -15% | -0.39 | 0.177 | 0/3 | -0.2 (-0.01) |

Next confirmation (#4) would need e >= 20.
