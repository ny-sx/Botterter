# Screen `xs_retail_ticket_shift` — explore

- version `dceec030b3e373f6`, family `other`
- window 2023-12-01 .. 2025-12-15, 698 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 386
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 698 | 15 | +1.1 / -0.1 | 50% | 3.1 | 0.32 | -2.8 / +6.8 | +0.2 | +4% | +0.18 | -29% | +0.25 | 0.102 | 1/2 | +3.7 (+0.87) |
| 1440m | fade | 698 | 15 | -7.3 / -6.1 | 47% | 3.1 | 0.32 | +2.8 / -6.8 | -0.2 | -27% | -1.25 | -64% | -1.72 | 0.0267 | 0/2 | -4.6 (-1.10) |
| 4320m | follow | 232 | 15 | +10.8 / +6.3 | 52% | 6.5 | 0.66 | -1.6 / +18.7 | +0.2 | +13% | +0.66 | -19% | +0.91 | 0.278 | 1/2 | +16.3 (+1.38) |
| 4320m | fade | 232 | 15 | -23.8 / -19.7 | 45% | 6.5 | 0.66 | +1.6 / -18.7 | -0.2 | -29% | -1.46 | -70% | -2.02 | 0.0467 | 0/2 | -18.3 (-1.55) |
| 10080m | follow | 99 | 15 | +28.7 / +19.1 | 54% | 10.8 | 1.10 | +2.9 / +36.5 | +0.1 | +15% | +0.66 | -22% | +0.92 | 0.725 | 2/2 | +37.9 (+1.21) |
| 10080m | fade | 99 | 15 | -50.3 / -41.4 | 45% | 10.8 | 1.10 | -2.9 / -36.5 | -0.1 | -26% | -1.16 | -63% | -1.60 | 0.071 | 0/2 | -41.2 (-1.31) |

Next confirmation (#3) would need e >= 20.
