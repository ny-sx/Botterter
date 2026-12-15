# Screen `xs_impact_asymmetry` — explore

- version `d44db55730855540`, family `other`
- window 2023-12-01 .. 2025-12-14, 734 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 353
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 734 | 18 | -3.1 / -1.8 | 49% | 5.5 | 0.63 | -0.4 / +2.8 | +0.1 | -11% | -0.67 | -57% | -0.95 | 0.037 | 2/3 | +1.5 (+0.45) |
| 1440m | fade | 734 | 18 | -7.9 / -8.8 | 45% | 5.5 | 0.63 | +0.4 / -2.8 | -0.1 | -29% | -1.70 | -56% | -2.42 | 0.0238 | 1/3 | -3.4 (-1.03) |
| 4320m | follow | 244 | 18 | -1.9 / +3.7 | 51% | 9.1 | 1.04 | -2.3 / +9.4 | +0.1 | -2% | -0.13 | -36% | -0.19 | 0.0854 | 2/3 | +5.6 (+0.55) |
| 4320m | fade | 244 | 18 | -16.3 / -22.9 | 41% | 9.1 | 1.04 | +2.3 / -9.4 | -0.1 | -20% | -1.12 | -37% | -1.59 | 0.0644 | 0/3 | -8.8 (-0.85) |
| 10080m | follow | 104 | 18 | -13.8 / -15.9 | 47% | 13.1 | 1.51 | -10.4 / +9.0 | +0.7 | -7% | -0.45 | -37% | -0.64 | 0.101 | 1/3 | -3.0 (-0.14) |
| 10080m | fade | 104 | 18 | -12.4 / -8.6 | 46% | 13.1 | 1.51 | +10.4 / -9.0 | -0.7 | -6% | -0.40 | -25% | -0.57 | 0.207 | 0/3 | -1.6 (-0.07) |

Next confirmation (#2) would need e >= 20.
