# Screen `xs_vol_target_pressure` — explore

- version `b56ec2576e2d68a7`, family `other`
- window 2023-12-01 .. 2025-12-09, 718 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 131
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 718 | 16 | -18.3 / -13.0 | 45% | 6.4 | 0.70 | -9.9 / -1.7 | -0.3 | -67% | -2.76 | -133% | -3.88 | 0.0142 | 0/3 | -12.9 (-2.74) |
| 1440m | fade | 718 | 16 | +5.5 / +0.5 | 50% | 6.4 | 0.70 | +9.9 / +1.7 | +0.3 | +20% | +0.83 | -19% | +1.16 | 0.236 | 3/3 | +10.8 (+2.30) |
| 4320m | follow | 239 | 16 | -34.6 / -31.8 | 44% | 11.7 | 1.27 | -22.9 / +0.7 | -0.7 | -42% | -1.83 | -85% | -2.56 | 0.0376 | 0/3 | -24.8 (-1.84) |
| 4320m | fade | 239 | 16 | +11.3 / +8.5 | 54% | 11.7 | 1.27 | +22.9 / -0.7 | +0.7 | +14% | +0.60 | -22% | +0.84 | 0.283 | 2/3 | +21.0 (+1.56) |
| 10080m | follow | 101 | 16 | -98.8 / -48.7 | 42% | 13.5 | 1.47 | -66.5 / -17.4 | -1.3 | -52% | -1.98 | -96% | -2.76 | 0.0543 | 0/3 | -87.5 (-2.45) |
| 10080m | fade | 101 | 16 | +71.7 / +24.9 | 55% | 13.5 | 1.47 | +66.5 / +17.4 | +1.3 | +37% | +1.44 | -12% | +2.01 | 2.34 | 3/3 | +83.1 (+2.32) |

Next confirmation (#2) would need e >= 112.
