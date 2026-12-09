# Screen `xs_high_anchor` — explore

- version `86c4a03deb82e9cd`, family `other`
- window 2023-12-01 .. 2025-12-08, 290 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 78
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 4320m | follow | 226 | 18 | +27.0 / +38.6 | 55% | 3.6 | 0.37 | +12.4 / +18.4 | -0.3 | +33% | +0.97 | -24% | +1.33 | 0.53 | 2/2 | +30.0 (+1.47) |
| 4320m | fade | 226 | 18 | -34.1 / -45.1 | 42% | 3.6 | 0.37 | -12.4 / -18.4 | +0.3 | -41% | -1.23 | -91% | -1.68 | 0.0488 | 0/2 | -31.1 (-1.53) |
| 10080m | follow | 96 | 18 | +40.6 / +32.0 | 55% | 5.1 | 0.53 | +29.3 / +17.6 | -1.2 | +21% | +0.68 | -23% | +0.92 | 0.769 | 2/2 | +44.9 (+1.02) |
| 10080m | fade | 96 | 18 | -50.9 / -44.2 | 44% | 5.1 | 0.53 | -29.3 / -17.6 | +1.2 | -27% | -0.85 | -68% | -1.16 | 0.0831 | 0/2 | -46.5 (-1.06) |

Next confirmation (#1) would need e >= 36.1.
