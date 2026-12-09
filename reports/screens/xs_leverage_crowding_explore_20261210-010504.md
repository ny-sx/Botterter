# Screen `xs_leverage_crowding` — explore

- version `d7534145f72e9010`, family `funding_oi`
- window 2023-12-01 .. 2025-12-08, 371 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 85
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 371 | 21 | -8.0 / -10.3 | 47% | 2.4 | 0.25 | -12.9 / +7.5 | -0.3 | -29% | -0.95 | -32% | -0.96 | 0.0595 | 0/2 | -6.0 (-0.71) |
| 1440m | fade | 371 | 21 | +3.2 / +4.8 | 52% | 2.4 | 0.25 | +12.9 / -7.5 | +0.3 | +12% | +0.38 | -28% | +0.38 | 0.113 | 1/2 | +5.3 (+0.63) |
| 4320m | follow | 123 | 21 | -22.7 / -36.2 | 45% | 4.6 | 0.47 | -46.4 / +29.5 | -1.2 | -28% | -0.92 | -36% | -0.92 | 0.101 | 1/2 | -18.8 (-0.76) |
| 4320m | fade | 123 | 21 | +13.5 / +25.1 | 54% | 4.6 | 0.47 | +46.4 / -29.5 | +1.2 | +16% | +0.55 | -23% | +0.55 | 0.262 | 1/2 | +17.4 (+0.71) |
| 10080m | follow | 52 | 21 | -76.8 / -65.0 | 42% | 6.9 | 0.71 | -128.8 / +61.7 | -2.8 | -40% | -1.49 | -42% | -1.49 | 0.121 | 1/2 | -70.9 (-1.37) |
| 10080m | fade | 52 | 21 | +62.9 / +49.1 | 56% | 6.9 | 0.71 | +128.8 / -61.7 | +2.8 | +33% | +1.22 | -13% | +1.22 | 0.946 | 1/2 | +68.8 (+1.33) |

Next confirmation (#1) would need e >= 36.1.
