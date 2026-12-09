# Screen `xs_pump_footprint` — explore

- version `37dd07b20d719352`, family `other`
- window 2023-12-01 .. 2025-12-08, 733 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 86
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 733 | 18 | -7.5 / -5.0 | 48% | 5.9 | 0.60 | -5.7 / +4.5 | -0.4 | -27% | -1.38 | -71% | -1.96 | 0.0248 | 1/3 | -2.5 (-0.65) |
| 1440m | fade | 733 | 18 | -4.3 / -7.0 | 47% | 5.9 | 0.60 | +5.7 / -4.5 | +0.4 | -16% | -0.80 | -42% | -1.14 | 0.0434 | 0/3 | +0.7 (+0.17) |
| 4320m | follow | 244 | 18 | -13.8 / -2.8 | 49% | 10.8 | 1.09 | -9.5 / +7.5 | -0.9 | -17% | -0.85 | -51% | -1.21 | 0.0584 | 1/3 | -4.7 (-0.41) |
| 4320m | fade | 244 | 18 | -7.7 / -19.6 | 43% | 10.8 | 1.09 | +9.5 / -7.5 | +0.9 | -9% | -0.48 | -31% | -0.68 | 0.101 | 1/3 | +1.4 (+0.12) |
| 10080m | follow | 104 | 18 | -27.8 / -23.2 | 47% | 15.0 | 1.51 | -37.5 / +26.9 | -2.3 | -15% | -0.72 | -61% | -1.01 | 0.0966 | 2/3 | -15.1 (-0.55) |
| 10080m | fade | 104 | 18 | -2.1 / -5.1 | 50% | 15.0 | 1.51 | +37.5 / -26.9 | +2.3 | -1% | -0.05 | -39% | -0.08 | 0.23 | 1/3 | +10.6 (+0.39) |

Next confirmation (#1) would need e >= 36.1.
