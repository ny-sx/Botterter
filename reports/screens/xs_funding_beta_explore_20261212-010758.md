# Screen `xs_funding_beta` — explore

- version `9076b57f51b29a06`, family `funding_oi`
- window 2023-12-01 .. 2025-12-10, 723 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 193
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 723 | 16 | -7.0 / -3.6 | 49% | 3.0 | 0.30 | -3.4 / -0.4 | -0.2 | -26% | -1.19 | -61% | -1.67 | 0.0291 | 1/3 | -4.5 (-1.07) |
| 1440m | fade | 723 | 16 | +1.1 / -2.4 | 49% | 3.0 | 0.30 | +3.4 / +0.4 | +0.2 | +4% | +0.18 | -27% | +0.26 | 0.0954 | 2/3 | +3.6 (+0.86) |
| 4320m | follow | 240 | 16 | -23.3 / +5.3 | 51% | 5.6 | 0.57 | -16.4 / -0.8 | -0.4 | -28% | -1.20 | -69% | -1.69 | 0.0449 | 1/3 | -18.5 (-1.34) |
| 4320m | fade | 240 | 16 | +12.0 / -16.8 | 48% | 5.6 | 0.57 | +16.4 / +0.8 | +0.4 | +15% | +0.62 | -13% | +0.87 | 0.347 | 2/3 | +16.8 (+1.22) |
| 10080m | follow | 102 | 16 | -44.6 / -40.2 | 43% | 8.4 | 0.85 | -41.9 / +6.3 | -0.5 | -23% | -1.15 | -54% | -1.60 | 0.0869 | 1/3 | -37.4 (-1.35) |
| 10080m | fade | 102 | 16 | +27.7 / +27.9 | 55% | 8.4 | 0.85 | +41.9 / -6.3 | +0.5 | +14% | +0.71 | -15% | +1.00 | 0.44 | 2/3 | +34.9 (+1.25) |

Next confirmation (#2) would need e >= 112.
