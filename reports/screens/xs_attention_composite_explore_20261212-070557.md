# Screen `xs_attention_composite` — explore

- version `0a870187f4da1f3b`, family `other`
- window 2023-12-01 .. 2025-12-10, 730 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 205
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 730 | 16 | +11.5 / +9.3 | 54% | 5.1 | 0.53 | +4.0 / +12.3 | +0.2 | +42% | +1.63 | -21% | +2.31 | 2.02 | 2/3 | +15.8 (+3.16) |
| 1440m | fade | 730 | 16 | -21.7 / -18.7 | 44% | 5.1 | 0.53 | -4.0 / -12.3 | -0.2 | -79% | -3.06 | -160% | -4.33 | 0.0129 | 0/3 | -17.4 (-3.48) |
| 4320m | follow | 242 | 16 | +44.8 / +33.9 | 60% | 7.3 | 0.76 | +12.6 / +39.0 | +0.6 | +55% | +2.11 | -20% | +2.98 | 19.3 | 3/3 | +51.0 (+3.39) |
| 4320m | fade | 242 | 16 | -59.5 / -51.1 | 38% | 7.3 | 0.76 | -12.6 / -39.0 | -0.6 | -72% | -2.80 | -143% | -3.95 | 0.0244 | 0/3 | -53.3 (-3.54) |
| 10080m | follow | 103 | 16 | +100.8 / +130.3 | 64% | 9.3 | 0.95 | +33.6 / +75.4 | +1.1 | +53% | +2.13 | -17% | +2.99 | 2.88 | 3/3 | +108.7 (+3.22) |
| 10080m | fade | 103 | 16 | -119.4 / -152.4 | 34% | 9.3 | 0.95 | -33.6 / -75.4 | -1.1 | -62% | -2.52 | -121% | -3.54 | 0.0569 | 0/3 | -111.5 (-3.31) |

Next confirmation (#2) would need e >= 112.
