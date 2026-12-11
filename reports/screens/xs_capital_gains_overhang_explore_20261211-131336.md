# Screen `xs_capital_gains_overhang` — explore

- version `79ffd00c92859237`, family `other`
- window 2023-12-01 .. 2025-12-10, 695 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 164
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 695 | 19 | +5.1 / +10.4 | 53% | 2.6 | 0.27 | +2.3 / +5.5 | -0.1 | +19% | +0.64 | -29% | +0.88 | 0.145 | 2/2 | +7.3 (+1.26) |
| 1440m | fade | 695 | 19 | -10.2 / -16.3 | 46% | 2.6 | 0.27 | -2.3 / -5.5 | +0.1 | -37% | -1.28 | -84% | -1.77 | 0.0256 | 0/2 | -8.1 (-1.39) |
| 4320m | follow | 231 | 19 | +10.8 / +24.9 | 55% | 4.3 | 0.44 | -1.3 / +17.0 | -0.6 | +13% | +0.44 | -21% | +0.61 | 0.185 | 2/2 | +14.4 (+0.81) |
| 4320m | fade | 231 | 19 | -19.4 / -34.0 | 42% | 4.3 | 0.44 | +1.3 / -17.0 | +0.6 | -24% | -0.79 | -61% | -1.09 | 0.0656 | 0/2 | -15.7 (-0.89) |
| 10080m | follow | 98 | 19 | +43.4 / +58.8 | 62% | 6.0 | 0.62 | +11.7 / +39.8 | -2.1 | +23% | +0.84 | -30% | +1.15 | 0.536 | 2/2 | +48.5 (+1.28) |
| 10080m | fade | 98 | 19 | -55.4 / -66.5 | 38% | 6.0 | 0.62 | -11.7 / -39.8 | +2.1 | -29% | -1.07 | -73% | -1.46 | 0.0852 | 0/2 | -50.3 (-1.33) |

Next confirmation (#2) would need e >= 112.
