# Screen `xs_volume_shock_follow` — explore

- version `3f06aadba28c3725`, family `other`
- window 2023-12-01 .. 2025-12-08, 728 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 91
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 728 | 16 | +6.6 / -1.0 | 50% | 7.6 | 0.78 | +0.8 / +13.0 | +0.4 | +24% | +0.99 | -30% | +1.40 | 0.254 | 3/3 | +13.0 (+2.76) |
| 1440m | fade | 728 | 16 | -21.8 / -15.2 | 45% | 7.6 | 0.78 | -0.8 / -13.0 | -0.4 | -80% | -3.27 | -156% | -4.61 | 0.0141 | 0/3 | -15.4 (-3.25) |
| 4320m | follow | 242 | 16 | +31.2 / +20.5 | 54% | 10.6 | 1.08 | +2.4 / +38.4 | +1.0 | +38% | +1.68 | -24% | +2.37 | 1.54 | 3/3 | +40.2 (+3.05) |
| 4320m | fade | 242 | 16 | -52.4 / -40.3 | 42% | 10.6 | 1.08 | -2.4 / -38.4 | -1.0 | -64% | -2.82 | -126% | -3.98 | 0.0296 | 0/3 | -43.4 (-3.30) |
| 10080m | follow | 103 | 16 | +102.8 / +31.8 | 59% | 13.0 | 1.31 | +19.1 / +94.6 | +2.2 | +54% | +2.24 | -11% | +3.15 | 6.27 | 3/3 | +113.8 (+3.49) |
| 10080m | fade | 103 | 16 | -128.8 / -52.9 | 33% | 13.0 | 1.31 | -19.1 / -94.6 | -2.2 | -67% | -2.80 | -127% | -3.94 | 0.0486 | 0/3 | -117.8 (-3.60) |

Next confirmation (#1) would need e >= 36.1.
