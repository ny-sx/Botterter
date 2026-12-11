# Screen `xs_price_delay` — explore

- version `c375aa6028b160fe`, family `lead_lag`
- window 2023-12-01 .. 2025-12-10, 719 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 192
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 719 | 18 | -6.7 / -0.8 | 49% | 3.7 | 0.37 | -2.6 / -0.2 | -0.2 | -24% | -1.08 | -48% | -1.52 | 0.0277 | 0/3 | -3.5 (-0.80) |
| 1440m | fade | 719 | 18 | -0.8 / -4.6 | 48% | 3.7 | 0.37 | +2.6 / +0.2 | +0.2 | -3% | -0.13 | -29% | -0.18 | 0.0583 | 1/3 | +2.4 (+0.54) |
| 4320m | follow | 239 | 18 | -6.6 / -7.8 | 48% | 6.1 | 0.61 | -6.9 / +7.0 | -0.6 | -8% | -0.39 | -24% | -0.54 | 0.0783 | 0/3 | -1.4 (-0.11) |
| 4320m | fade | 239 | 18 | -5.7 / -2.1 | 49% | 6.1 | 0.61 | +6.9 / -7.0 | +0.6 | -7% | -0.33 | -34% | -0.47 | 0.095 | 1/3 | -0.5 (-0.04) |
| 10080m | follow | 101 | 18 | -15.5 / +23.2 | 55% | 9.1 | 0.91 | -11.6 / +6.3 | -1.1 | -8% | -0.36 | -28% | -0.50 | 0.126 | 2/3 | -7.7 (-0.25) |
| 10080m | fade | 101 | 18 | -2.8 / -42.5 | 44% | 9.1 | 0.91 | +11.6 / -6.3 | +1.1 | -1% | -0.07 | -26% | -0.09 | 0.183 | 1/3 | +5.0 (+0.16) |

Next confirmation (#2) would need e >= 112.
