# Screen `xs_salience_avoidance` — explore

- version `8ac483f04b266eb0`, family `other`
- window 2023-12-01 .. 2025-12-21, 721 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 691
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 721 | 15 | -10.9 / -6.2 | 48% | 3.3 | 0.31 | -10.3 / +3.2 | -0.5 | -40% | -1.60 | -88% | -2.25 | 0.0269 | 0/3 | -8.1 (-1.67) |
| 1440m | fade | 721 | 15 | +4.4 / +0.7 | 50% | 3.3 | 0.31 | +10.3 / -3.2 | +0.5 | +16% | +0.64 | -20% | +0.90 | 0.121 | 2/3 | +7.2 (+1.48) |
| 4320m | follow | 240 | 15 | -18.7 / -14.5 | 46% | 6.1 | 0.58 | -27.0 / +15.5 | -1.1 | -23% | -1.01 | -55% | -1.42 | 0.0669 | 0/3 | -13.4 (-1.02) |
| 4320m | fade | 240 | 15 | +6.4 / +2.1 | 50% | 6.1 | 0.58 | +27.0 / -15.5 | +1.1 | +8% | +0.35 | -23% | +0.49 | 0.165 | 2/3 | +11.7 (+0.89) |
| 10080m | follow | 102 | 15 | -27.8 / -25.1 | 49% | 9.5 | 0.89 | -52.5 / +36.7 | -2.5 | -15% | -0.68 | -61% | -0.95 | 0.175 | 1/2 | -19.7 (-0.67) |
| 10080m | fade | 102 | 15 | +8.9 / +6.1 | 51% | 9.5 | 0.89 | +52.5 / -36.7 | +2.5 | +5% | +0.22 | -32% | +0.30 | 0.159 | 1/2 | +17.0 (+0.58) |

Next confirmation (#4) would need e >= 20.
