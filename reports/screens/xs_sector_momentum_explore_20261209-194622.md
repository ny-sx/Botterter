# Screen `xs_sector_momentum` — explore

- version `9f45447cd4dbb80d`, family `other`
- window 2023-12-01 .. 2025-12-08, 312 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 75
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4320m | follow | 243 | 16 | -18.9 / -1.5 | 50% | 10.8 | 1.10 | -9.2 / +0.3 | +0.7 | -23% | -0.84 | -56% | -1.18 | 0.0645 | 0/3 | -9.8 (-0.61) |
| 4320m | fade | 243 | 16 | -2.6 / -27.7 | 47% | 10.8 | 1.10 | +9.2 / -0.3 | -0.7 | -3% | -0.12 | -48% | -0.16 | 0.118 | 1/3 | +6.5 (+0.40) |
| 10080m | follow | 103 | 16 | -3.7 / -25.7 | 46% | 14.9 | 1.53 | -14.1 / +23.5 | +1.9 | -2% | -0.07 | -48% | -0.10 | 0.14 | 2/3 | +9.0 (+0.24) |
| 10080m | fade | 103 | 16 | -26.2 / -10.6 | 49% | 14.9 | 1.53 | +14.1 / -23.5 | -1.9 | -14% | -0.50 | -64% | -0.71 | 0.173 | 1/3 | -13.6 (-0.37) |

Next confirmation (#1) would need e >= 36.1.
