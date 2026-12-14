# Screen `xs_funding_stubborn` — explore

- version `787b91d0ada9586b`, family `funding_oi`
- window 2023-12-01 .. 2025-12-13, 728 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 326
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 728 | 16 | +10.6 / +13.5 | 56% | 2.7 | 0.33 | -0.3 / +10.4 | +3.1 | +39% | +1.88 | -21% | +2.66 | 1.75 | 2/3 | +12.7 (+3.21) |
| 1440m | fade | 728 | 16 | -15.9 / -17.9 | 42% | 2.7 | 0.33 | +0.3 / -10.4 | -3.1 | -58% | -2.84 | -135% | -4.01 | 0.0161 | 1/3 | -13.7 (-3.46) |
| 4320m | follow | 242 | 16 | +27.5 / +8.8 | 52% | 4.6 | 0.58 | +0.8 / +22.7 | +8.7 | +33% | +1.59 | -23% | +2.24 | 2.1 | 2/3 | +31.3 (+2.55) |
| 4320m | fade | 242 | 16 | -36.8 / -18.3 | 45% | 4.6 | 0.58 | -0.8 / -22.7 | -8.7 | -45% | -2.13 | -113% | -3.00 | 0.0326 | 1/3 | -33.0 (-2.69) |
| 10080m | follow | 103 | 16 | +60.5 / +61.4 | 60% | 6.7 | 0.83 | -8.7 / +56.9 | +19.1 | +32% | +1.53 | -19% | +2.16 | 2.68 | 2/3 | +66.0 (+2.35) |
| 10080m | fade | 103 | 16 | -74.0 / -75.9 | 40% | 6.7 | 0.83 | +8.7 / -56.9 | -19.1 | -39% | -1.87 | -97% | -2.64 | 0.0565 | 1/3 | -68.5 (-2.44) |

Next confirmation (#2) would need e >= 20.
