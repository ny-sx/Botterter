# Screen `xs_twin_spread_reversion` — explore

- version `31f640b2e5a67a5e`, family `other`
- window 2023-12-01 .. 2025-12-21, 691 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 692
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 691 | 8 | -12.2 / -9.0 | 46% | 5.8 | 0.57 | -3.8 / -2.4 | -0.2 | -45% | -1.78 | -85% | -2.45 | 0.0231 | 0/2 | -7.2 (-1.45) |
| 1440m | fade | 691 | 8 | +0.6 / -2.6 | 49% | 5.8 | 0.57 | +3.8 / +2.4 | +0.2 | +2% | +0.08 | -39% | +0.11 | 0.069 | 1/2 | +5.5 (+1.11) |
| 4320m | follow | 230 | 8 | -20.3 / -9.9 | 47% | 8.8 | 0.86 | -12.4 / +1.8 | -0.9 | -25% | -1.11 | -44% | -1.52 | 0.0719 | 0/2 | -12.8 (-0.96) |
| 4320m | fade | 230 | 8 | +2.7 / -1.7 | 49% | 8.8 | 0.86 | +12.4 / -1.8 | +0.9 | +3% | +0.15 | -29% | +0.20 | 0.12 | 2/2 | +10.2 (+0.77) |
| 10080m | follow | 98 | 8 | -63.3 / -32.5 | 40% | 11.5 | 1.12 | -34.5 / -14.7 | -2.5 | -33% | -1.27 | -63% | -1.74 | 0.0986 | 0/2 | -53.5 (-1.47) |
| 10080m | fade | 98 | 8 | +40.3 / +1.8 | 50% | 11.5 | 1.12 | +34.5 / +14.7 | +2.5 | +21% | +0.80 | -19% | +1.10 | 0.301 | 2/2 | +50.1 (+1.37) |

Next confirmation (#4) would need e >= 20.
