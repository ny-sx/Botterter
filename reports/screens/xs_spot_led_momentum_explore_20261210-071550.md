# Screen `xs_spot_led_momentum` — explore

- version `47cda37034ba6c05`, family `funding_oi`
- window 2023-12-01 .. 2025-12-08, 723 events on 67 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 100
- entry `next_bar`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

Cross-sectional: long top / short bottom QUANTILE, gross 1 (0.5 per leg). Per period (bps of capital): net mean / median after taker costs, taker cost, turnover (sum |dw|), long / short leg price gross, funding received (+) or paid (-) at Binance rates (included in net). maker net = the same with maker fees only (optimistic: assumes every order fills at its posted price). ann. net and max DD are simple sums of period returns (no compounding).

| horizon | side | periods | names | net bps mean / median | hit | cost | turnover | long / short bps | funding | ann. net | Sharpe | max DD | t_day | e | years + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 723 | 18 | +10.4 / +10.3 | 54% | 4.6 | 0.47 | +4.6 / +8.2 | +2.2 | +38% | +1.58 | -11% | +2.23 | 1.63 | 2/3 | +14.3 (+3.06) |
| 1440m | fade | 723 | 18 | -19.6 / -19.8 | 42% | 4.6 | 0.47 | -4.6 / -8.2 | -2.2 | -72% | -2.98 | -146% | -4.20 | 0.0133 | 1/3 | -15.7 (-3.36) |
| 4320m | follow | 241 | 18 | +43.1 / +34.0 | 57% | 7.5 | 0.76 | +17.8 / +26.7 | +6.1 | +52% | +2.23 | -12% | +3.14 | 16.7 | 2/3 | +49.5 (+3.61) |
| 4320m | fade | 241 | 18 | -58.1 / -47.7 | 37% | 7.5 | 0.76 | -17.8 / -26.7 | -6.1 | -71% | -3.01 | -148% | -4.24 | 0.0233 | 1/3 | -51.7 (-3.77) |
| 10080m | follow | 102 | 18 | +102.3 / +40.1 | 60% | 11.3 | 1.13 | +42.6 / +58.9 | +12.1 | +53% | +2.21 | -9% | +3.10 | 21.7 | 3/3 | +112.0 (+3.39) |
| 10080m | fade | 102 | 18 | -125.0 / -60.4 | 37% | 11.3 | 1.13 | -42.6 / -58.9 | -12.1 | -65% | -2.70 | -135% | -3.78 | 0.0384 | 0/3 | -115.4 (-3.49) |

Next confirmation (#1) would need e >= 36.1.
