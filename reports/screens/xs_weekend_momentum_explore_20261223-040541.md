# Screen `xs_weekend_momentum` — explore

- version `0da67849a50bd2ee`, family `other`
- window 2023-12-01 .. 2025-12-21, 213 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 693
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 319 | 10 | -0.7 / -10.4 | 36% | 9.4 | 0.88 | +7.3 / +1.4 | -0.1 | -2% | -0.12 | -16% | -0.11 | 0.229 | 2/3 | +7.4 (+1.23) |
| 1440m | fade | 319 | 10 | -18.1 / -10.9 | 26% | 9.4 | 0.88 | -7.3 / -1.4 | +0.1 | -66% | -3.23 | -56% | -3.02 | 0.0383 | 0/3 | -10.0 (-1.68) |

Next confirmation (#4) would need e >= 20.
