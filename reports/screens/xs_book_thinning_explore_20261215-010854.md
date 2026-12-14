# Screen `xs_book_thinning` — explore

- version `6d28e80e1ab32621`, family `other`
- window 2023-12-01 .. 2025-12-13, 656 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 322
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 656 | 15 | -4.3 / -11.7 | 44% | 3.6 | 0.48 | -4.3 / +3.6 | -0.1 | -16% | -0.73 | -39% | -0.99 | 0.0444 | 0/2 | -1.4 (-0.32) |
| 1440m | fade | 656 | 15 | -2.9 / +6.1 | 52% | 3.6 | 0.48 | +4.3 / -3.6 | +0.1 | -11% | -0.50 | -29% | -0.67 | 0.0441 | 0/2 | -0.0 (-0.01) |
| 4320m | follow | 218 | 15 | -4.4 / -18.4 | 41% | 6.3 | 0.82 | -12.1 / +14.1 | -0.1 | -5% | -0.25 | -38% | -0.34 | 0.102 | 1/2 | +0.7 (+0.05) |
| 4320m | fade | 218 | 15 | -8.2 / +4.8 | 52% | 6.3 | 0.82 | +12.1 / -14.1 | +0.1 | -10% | -0.48 | -33% | -0.64 | 0.0803 | 0/2 | -3.2 (-0.24) |
| 10080m | follow | 93 | 15 | -16.6 / -43.2 | 42% | 9.4 | 1.23 | -34.7 / +27.7 | -0.2 | -9% | -0.39 | -24% | -0.52 | 0.17 | 0/2 | -9.0 (-0.29) |
| 10080m | fade | 93 | 15 | -2.2 / +26.0 | 57% | 9.4 | 1.23 | +34.7 / -27.7 | +0.2 | -1% | -0.05 | -23% | -0.07 | 0.158 | 1/2 | +5.3 (+0.17) |

Next confirmation (#2) would need e >= 112.
