# Screen `xs_oi_confirmed_trend` — explore

- version `16b4424837cc5026`, family `funding_oi`
- window 2023-12-01 .. 2025-12-09, 369 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 126
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 369 | 18 | -16.6 / -16.0 | 43% | 12.1 | 1.25 | -17.2 / +12.6 | +0.1 | -61% | -3.02 | -68% | -3.04 | 0.0346 | 0/2 | -6.4 (-1.17) |
| 1440m | fade | 369 | 18 | -7.6 / -8.9 | 47% | 12.1 | 1.25 | +17.2 / -12.6 | -0.1 | -28% | -1.38 | -45% | -1.39 | 0.0497 | 1/2 | +2.6 (+0.48) |
| 4320m | follow | 122 | 18 | +3.0 / -15.0 | 47% | 14.9 | 1.54 | -40.4 / +58.3 | +0.0 | +4% | +0.17 | -16% | +0.17 | 0.21 | 1/2 | +15.6 (+0.90) |
| 4320m | fade | 122 | 18 | -32.8 / -13.5 | 47% | 14.9 | 1.54 | +40.4 / -58.3 | -0.0 | -40% | -1.89 | -47% | -1.89 | 0.0748 | 0/2 | -20.2 (-1.17) |
| 10080m | follow | 52 | 18 | -68.8 / -117.4 | 42% | 15.4 | 1.59 | -140.8 / +88.1 | -0.7 | -36% | -1.83 | -46% | -1.83 | 0.157 | 0/2 | -55.8 (-1.48) |
| 10080m | fade | 52 | 18 | +38.0 / +82.8 | 58% | 15.4 | 1.59 | +140.8 / -88.1 | +0.7 | +20% | +1.01 | -17% | +1.01 | 0.368 | 2/2 | +51.0 (+1.36) |

Next confirmation (#2) would need e >= 112.
