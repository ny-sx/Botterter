# Screen `xs_sector_catchup` — explore

- version `86de0a1ba187faf0`, family `lead_lag`
- window 2023-12-01 .. 2025-12-08, 735 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 74
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 735 | 10 | -15.9 / -14.6 | 45% | 15.1 | 1.62 | -3.6 / +2.6 | +0.2 | -58% | -2.08 | -132% | -2.95 | 0.0198 | 1/3 | -3.2 (-0.59) |
| 1440m | fade | 735 | 10 | -14.4 / -17.7 | 45% | 15.1 | 1.62 | +3.6 / -2.6 | -0.2 | -52% | -1.88 | -109% | -2.67 | 0.0242 | 0/3 | -1.7 (-0.31) |
| 4320m | follow | 245 | 10 | -11.1 / +0.6 | 51% | 15.3 | 1.64 | -4.7 / +8.8 | +0.1 | -14% | -0.48 | -47% | -0.68 | 0.0846 | 0/3 | +1.7 (+0.11) |
| 4320m | fade | 245 | 10 | -19.5 / -29.6 | 45% | 15.3 | 1.64 | +4.7 / -8.8 | -0.1 | -24% | -0.84 | -71% | -1.19 | 0.0671 | 1/3 | -6.6 (-0.41) |

Next confirmation (#1) would need e >= 36.1.
