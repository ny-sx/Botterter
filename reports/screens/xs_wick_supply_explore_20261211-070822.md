# Screen `xs_wick_supply` — explore

- version `96a3830df119175a`, family `other`
- window 2023-12-01 .. 2025-12-09, 734 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 136
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 734 | 16 | -5.1 / -5.6 | 48% | 4.5 | 0.48 | +0.5 / -0.8 | -0.3 | -19% | -0.71 | -49% | -1.01 | 0.0324 | 0/3 | -1.3 (-0.26) |
| 1440m | fade | 734 | 16 | -3.9 / -3.3 | 49% | 4.5 | 0.48 | -0.5 / +0.8 | +0.3 | -14% | -0.55 | -50% | -0.78 | 0.0409 | 1/3 | -0.1 (-0.02) |
| 4320m | follow | 244 | 16 | -9.7 / -15.1 | 47% | 7.9 | 0.83 | +1.1 / -2.0 | -0.8 | -12% | -0.44 | -45% | -0.63 | 0.0945 | 1/3 | -3.0 (-0.20) |
| 4320m | fade | 244 | 16 | -6.1 / -2.3 | 50% | 7.9 | 0.83 | -1.1 / +2.0 | +0.8 | -7% | -0.28 | -50% | -0.40 | 0.0779 | 2/3 | +0.5 (+0.03) |
| 10080m | follow | 104 | 16 | +30.2 / +33.3 | 55% | 12.1 | 1.28 | +16.3 / +27.6 | -1.6 | +16% | +0.69 | -15% | +0.98 | 0.594 | 2/3 | +40.5 (+1.31) |
| 10080m | fade | 104 | 16 | -54.5 / -57.2 | 42% | 12.1 | 1.28 | -16.3 / -27.6 | +1.6 | -28% | -1.25 | -63% | -1.77 | 0.0741 | 0/3 | -44.3 (-1.44) |

Next confirmation (#2) would need e >= 112.
