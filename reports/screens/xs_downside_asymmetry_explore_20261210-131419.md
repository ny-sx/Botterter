# Screen `xs_downside_asymmetry` — explore

- version `e7dfc63fddd90e9b`, family `other`
- window 2023-12-01 .. 2025-12-09, 308 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 124
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4320m | follow | 240 | 18 | -1.7 / +2.5 | 50% | 4.2 | 0.44 | -13.7 / +16.2 | +0.0 | -2% | -0.09 | -41% | -0.12 | 0.114 | 1/3 | +1.9 (+0.13) |
| 4320m | fade | 240 | 18 | -6.7 / -11.5 | 46% | 4.2 | 0.44 | +13.7 / -16.2 | -0.0 | -8% | -0.34 | -32% | -0.48 | 0.102 | 0/3 | -3.2 (-0.23) |
| 10080m | follow | 102 | 18 | -2.1 / -8.3 | 48% | 6.5 | 0.67 | -25.1 / +29.5 | +0.0 | -1% | -0.04 | -33% | -0.06 | 0.183 | 2/3 | +3.4 (+0.09) |
| 10080m | fade | 102 | 18 | -11.0 / +1.4 | 51% | 6.5 | 0.67 | +25.1 / -29.5 | -0.0 | -6% | -0.22 | -26% | -0.30 | 0.172 | 1/3 | -5.4 (-0.15) |

Next confirmation (#2) would need e >= 112.
