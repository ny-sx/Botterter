# Screen `xs_participation_shock` — explore

- version `ed4dbec6ad57bba4`, family `other`
- window 2023-12-01 .. 2025-12-08, 728 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 99
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 728 | 16 | +3.9 / +2.3 | 51% | 7.2 | 0.74 | -0.5 / +11.2 | +0.5 | +14% | +0.58 | -27% | +0.81 | 0.137 | 2/3 | +10.0 (+2.07) |
| 1440m | fade | 728 | 16 | -18.4 / -15.5 | 45% | 7.2 | 0.74 | +0.5 / -11.2 | -0.5 | -67% | -2.68 | -138% | -3.78 | 0.0162 | 0/3 | -12.3 (-2.53) |
| 4320m | follow | 242 | 16 | +34.7 / +37.5 | 56% | 10.3 | 1.06 | +9.9 / +33.9 | +1.3 | +42% | +1.85 | -22% | +2.60 | 1.84 | 3/3 | +43.5 (+3.26) |
| 4320m | fade | 242 | 16 | -55.4 / -57.7 | 40% | 10.3 | 1.06 | -9.9 / -33.9 | -1.3 | -67% | -2.94 | -139% | -4.15 | 0.0288 | 0/3 | -46.6 (-3.49) |
| 10080m | follow | 103 | 16 | +105.3 / +38.3 | 60% | 12.6 | 1.28 | +19.1 / +96.7 | +2.1 | +55% | +2.35 | -11% | +3.31 | 5.47 | 3/3 | +116.0 (+3.64) |
| 10080m | fade | 103 | 16 | -130.5 / -62.1 | 36% | 12.6 | 1.28 | -19.1 / -96.7 | -2.1 | -68% | -2.92 | -127% | -4.10 | 0.0498 | 0/3 | -119.8 (-3.76) |

Next confirmation (#1) would need e >= 36.1.
