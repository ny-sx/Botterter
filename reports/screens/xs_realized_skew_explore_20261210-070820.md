# Screen `xs_realized_skew` — explore

- version `8259d2264031942c`, family `other`
- window 2023-12-01 .. 2025-12-08, 732 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 95
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 732 | 18 | -4.8 / -6.6 | 47% | 5.8 | 0.58 | -1.9 / +3.2 | -0.3 | -17% | -0.82 | -58% | -1.16 | 0.0307 | 0/3 | +0.1 (+0.03) |
| 1440m | fade | 732 | 18 | -6.7 / -2.6 | 48% | 5.8 | 0.58 | +1.9 / -3.2 | +0.3 | -25% | -1.16 | -63% | -1.65 | 0.0323 | 1/3 | -1.9 (-0.45) |
| 4320m | follow | 244 | 18 | -0.2 / -7.4 | 49% | 10.6 | 1.07 | -0.3 / +11.6 | -0.9 | -0% | -0.01 | -37% | -0.02 | 0.113 | 2/3 | +8.8 (+0.70) |
| 4320m | fade | 244 | 18 | -21.0 / -14.9 | 45% | 10.6 | 1.07 | +0.3 / -11.6 | +0.9 | -26% | -1.17 | -65% | -1.66 | 0.0532 | 1/3 | -12.0 (-0.95) |
| 10080m | follow | 104 | 18 | +11.4 / -6.5 | 50% | 16.2 | 1.63 | +13.9 / +14.3 | -0.7 | +6% | +0.29 | -26% | +0.41 | 0.254 | 1/3 | +25.1 (+0.90) |
| 10080m | fade | 104 | 18 | -43.7 / -26.1 | 48% | 16.2 | 1.63 | -13.9 / -14.3 | +0.7 | -23% | -1.11 | -48% | -1.57 | 0.0949 | 0/3 | -30.0 (-1.08) |

Next confirmation (#1) would need e >= 36.1.
