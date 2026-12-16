# Screen `xs_downside_beta_premium` — explore

- version `661e007f45e098c4`, family `other`
- window 2023-12-01 .. 2025-12-15, 729 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 385
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 729 | 15 | -7.7 / -1.1 | 50% | 2.8 | 0.30 | -6.1 / +1.5 | -0.2 | -28% | -1.08 | -88% | -1.53 | 0.0305 | 1/3 | -5.3 (-1.05) |
| 1440m | fade | 729 | 15 | +2.0 / -5.0 | 49% | 2.8 | 0.30 | +6.1 / -1.5 | +0.2 | +7% | +0.28 | -30% | +0.40 | 0.0931 | 2/3 | +4.4 (+0.88) |
| 4320m | follow | 242 | 15 | -14.8 / -5.2 | 49% | 5.0 | 0.52 | -17.6 / +8.5 | -0.7 | -18% | -0.73 | -70% | -1.04 | 0.0699 | 1/3 | -10.6 (-0.74) |
| 4320m | fade | 242 | 15 | +4.9 / -2.5 | 49% | 5.0 | 0.52 | +17.6 / -8.5 | +0.7 | +6% | +0.24 | -28% | +0.34 | 0.175 | 2/3 | +9.1 (+0.64) |
| 10080m | follow | 103 | 15 | -31.1 / -4.3 | 49% | 7.5 | 0.79 | -40.3 / +18.0 | -1.2 | -16% | -0.58 | -63% | -0.82 | 0.127 | 1/3 | -24.7 (-0.65) |
| 10080m | fade | 103 | 15 | +16.0 / -12.1 | 50% | 7.5 | 0.79 | +40.3 / -18.0 | +1.2 | +8% | +0.30 | -26% | +0.42 | 0.261 | 2/3 | +22.4 (+0.59) |

Next confirmation (#3) would need e >= 20.
