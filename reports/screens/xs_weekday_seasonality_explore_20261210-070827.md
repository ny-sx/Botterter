# Screen `xs_weekday_seasonality` — explore

- version `64918ee1e21dd095`, family `other`
- window 2023-12-01 .. 2025-12-08, 681 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 96
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 681 | 18 | -17.9 / -15.4 | 44% | 15.9 | 1.61 | -3.3 / +1.5 | -0.2 | -65% | -2.70 | -124% | -3.69 | 0.0141 | 0/2 | -4.4 (-0.91) |
| 1440m | fade | 681 | 18 | -13.9 / -16.6 | 42% | 15.9 | 1.61 | +3.3 / -1.5 | +0.2 | -51% | -2.11 | -105% | -2.88 | 0.0195 | 0/2 | -0.4 (-0.09) |

Next confirmation (#1) would need e >= 36.1.
