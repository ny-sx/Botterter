# Screen `xs_max_lottery` — explore

- version `6f39aeceac498554`, family `other`
- window 2023-12-01 .. 2025-12-08, 730 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 76
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 730 | 19 | -3.6 / -14.1 | 46% | 3.9 | 0.40 | +1.1 / -1.0 | +0.2 | -13% | -0.44 | -73% | -0.63 | 0.04 | 2/3 | -0.3 (-0.05) |
| 1440m | fade | 730 | 19 | -4.2 / +4.7 | 52% | 3.9 | 0.40 | -1.1 / +1.0 | -0.2 | -15% | -0.52 | -66% | -0.74 | 0.0433 | 1/3 | -0.9 (-0.16) |
| 4320m | follow | 243 | 19 | -22.3 / -25.6 | 46% | 8.0 | 0.83 | -5.2 / -9.7 | +0.6 | -27% | -0.89 | -90% | -1.26 | 0.0517 | 1/3 | -15.6 (-0.88) |
| 4320m | fade | 243 | 19 | +6.4 / +9.8 | 51% | 8.0 | 0.83 | +5.2 / +9.7 | -0.6 | +8% | +0.25 | -42% | +0.36 | 0.177 | 1/3 | +13.1 (+0.74) |
| 10080m | follow | 103 | 19 | -15.8 / -11.1 | 50% | 12.1 | 1.26 | -9.3 / +5.1 | +0.5 | -8% | -0.29 | -61% | -0.41 | 0.123 | 2/3 | -5.6 (-0.15) |
| 10080m | fade | 103 | 19 | -8.4 / -10.4 | 49% | 12.1 | 1.26 | +9.3 / -5.1 | -0.5 | -4% | -0.16 | -47% | -0.22 | 0.194 | 1/3 | +1.8 (+0.05) |

Next confirmation (#1) would need e >= 36.1.
