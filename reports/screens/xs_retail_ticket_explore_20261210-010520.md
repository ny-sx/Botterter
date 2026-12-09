# Screen `xs_retail_ticket` — explore

- version `12a8b408f6da786d`, family `other`
- window 2023-12-01 .. 2025-12-08, 733 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 87
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 733 | 19 | +1.2 / +3.2 | 51% | 1.4 | 0.14 | -0.2 / +2.6 | +0.1 | +4% | +0.15 | -47% | +0.21 | 0.0898 | 1/3 | +2.3 (+0.42) |
| 1440m | fade | 733 | 19 | -3.9 / -6.0 | 49% | 1.4 | 0.14 | +0.2 / -2.6 | -0.1 | -14% | -0.49 | -69% | -0.70 | 0.0413 | 2/3 | -2.7 (-0.49) |
| 4320m | follow | 244 | 19 | +5.6 / +4.6 | 51% | 2.9 | 0.29 | -0.3 / +8.6 | +0.3 | +7% | +0.24 | -49% | +0.33 | 0.213 | 1/3 | +8.1 (+0.48) |
| 4320m | fade | 244 | 19 | -11.5 / -11.9 | 48% | 2.9 | 0.29 | +0.3 / -8.6 | -0.3 | -14% | -0.48 | -70% | -0.68 | 0.0696 | 2/3 | -9.0 (-0.53) |
| 10080m | follow | 104 | 18 | +32.4 / +13.3 | 52% | 4.9 | 0.49 | -1.2 / +37.5 | +1.0 | +17% | +0.61 | -33% | +0.86 | 0.621 | 1/3 | +36.6 (+0.97) |
| 10080m | fade | 104 | 18 | -42.2 / -24.5 | 45% | 4.9 | 0.49 | +1.2 / -37.5 | -1.0 | -22% | -0.79 | -77% | -1.12 | 0.0893 | 2/3 | -38.0 (-1.01) |

Next confirmation (#1) would need e >= 36.1.
