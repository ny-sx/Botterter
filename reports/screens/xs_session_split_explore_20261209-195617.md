# Screen `xs_session_split` — explore

- version `95b9fa18f8a16555`, family `other`
- window 2023-12-01 .. 2025-12-08, 732 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 81
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 732 | 13 | -6.6 / -5.2 | 47% | 6.8 | 0.72 | -1.7 / +1.9 | -0.1 | -24% | -0.82 | -88% | -1.16 | 0.0277 | 1/3 | -0.9 (-0.16) |
| 1440m | fade | 732 | 13 | -7.0 / -6.2 | 48% | 6.8 | 0.72 | +1.7 / -1.9 | +0.1 | -25% | -0.86 | -92% | -1.22 | 0.0438 | 2/3 | -1.3 (-0.22) |
| 4320m | follow | 244 | 13 | -13.2 / -33.5 | 46% | 11.0 | 1.17 | -3.2 / +0.8 | +0.2 | -16% | -0.57 | -77% | -0.80 | 0.0564 | 1/3 | -3.9 (-0.24) |
| 4320m | fade | 244 | 13 | -8.8 / +13.3 | 52% | 11.0 | 1.17 | +3.2 / -0.8 | -0.2 | -11% | -0.38 | -71% | -0.54 | 0.135 | 2/3 | +0.4 (+0.03) |

Next confirmation (#1) would need e >= 36.1.
