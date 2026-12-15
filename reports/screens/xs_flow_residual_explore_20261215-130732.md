# Screen `xs_flow_residual` — explore

- version `d6d261e7f84be227`, family `other`
- window 2023-12-01 .. 2025-12-14, 714 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 352
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 714 | 18 | -1.3 / -8.4 | 46% | 5.2 | 0.58 | -2.3 / +5.6 | +0.6 | -5% | -0.26 | -36% | -0.37 | 0.0474 | 0/3 | +3.0 (+0.81) |
| 1440m | fade | 714 | 18 | -9.0 / -0.5 | 50% | 5.2 | 0.58 | +2.3 / -5.6 | -0.6 | -33% | -1.75 | -67% | -2.45 | 0.0255 | 1/3 | -4.7 (-1.28) |
| 4320m | follow | 238 | 18 | -6.4 / -19.4 | 46% | 8.7 | 0.97 | -11.5 / +12.1 | +1.7 | -8% | -0.44 | -34% | -0.61 | 0.0842 | 2/3 | +0.9 (+0.08) |
| 4320m | fade | 238 | 18 | -11.1 / -1.4 | 50% | 8.7 | 0.97 | +11.5 / -12.1 | -1.7 | -13% | -0.75 | -41% | -1.05 | 0.0774 | 0/3 | -3.8 (-0.36) |
| 10080m | follow | 101 | 18 | -25.1 / -25.6 | 48% | 12.6 | 1.40 | -32.3 / +16.3 | +3.6 | -13% | -0.72 | -37% | -1.00 | 0.134 | 0/2 | -14.6 (-0.58) |
| 10080m | fade | 101 | 18 | -0.1 / -0.6 | 50% | 12.6 | 1.40 | +32.3 / -16.3 | -3.6 | -0% | -0.00 | -22% | -0.00 | 0.165 | 1/2 | +10.4 (+0.41) |

Next confirmation (#2) would need e >= 20.
