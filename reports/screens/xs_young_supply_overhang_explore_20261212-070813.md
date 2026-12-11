# Screen `xs_young_supply_overhang` — explore

- version `d1fa462b0aba80b8`, family `listing_event`
- window 2023-12-01 .. 2025-12-10, 739 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 208
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 739 | 16 | +8.1 / +10.0 | 55% | 0.8 | 0.08 | +5.7 / +3.1 | +0.2 | +30% | +1.01 | -30% | +1.44 | 0.507 | 2/3 | +8.8 (+1.57) |
| 1440m | fade | 739 | 16 | -9.7 / -10.6 | 45% | 0.8 | 0.08 | -5.7 / -3.1 | -0.2 | -36% | -1.22 | -101% | -1.73 | 0.0252 | 1/3 | -9.1 (-1.61) |
| 4320m | follow | 245 | 16 | +27.6 / +22.7 | 55% | 1.5 | 0.15 | +16.7 / +12.0 | +0.5 | +34% | +1.21 | -26% | +1.71 | 1.72 | 2/3 | +28.9 (+1.79) |
| 4320m | fade | 245 | 16 | -30.6 / -25.4 | 44% | 1.5 | 0.15 | -16.7 / -12.0 | -0.5 | -37% | -1.34 | -100% | -1.90 | 0.0403 | 1/3 | -29.3 (-1.82) |
| 10080m | follow | 104 | 16 | +78.4 / +45.2 | 60% | 2.0 | 0.20 | +37.3 / +41.7 | +1.4 | +41% | +1.52 | -22% | +2.15 | 9.38 | 2/3 | +80.1 (+2.19) |
| 10080m | fade | 104 | 16 | -82.3 / -51.7 | 40% | 2.0 | 0.20 | -37.3 / -41.7 | -1.4 | -43% | -1.60 | -105% | -2.26 | 0.0529 | 1/3 | -80.7 (-2.21) |

Next confirmation (#2) would need e >= 112.
