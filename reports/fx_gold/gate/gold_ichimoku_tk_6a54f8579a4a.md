# GOLD gate: gold_ichimoku_tk v6a54f8579a4a — FAIL

- job 12, family gold_trend, M15, grid 2 points
- window 2025-01-01 .. 2026-12-22; holdout from 2026-09-23; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits fe020991059d, framework 6a54f8579a4a/f58531bd1b95
- data: GOLD# 2025-01-01 .. 2026-12-22 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +62,023 JPY > 0 (318 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +50,135 JPY > 0 |
| window_consistency | shown only | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 318 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.417 >= 0.5 (N=10 = grid 2 + earlier GOLD trials in the family 8 + earlier versions 0) |
| holdout | yes | NO | holdout from 2026-09-23: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-27): +45,714 JPY > 0 (110 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +36,574 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-01 .. 2025-06-27 | {"tp": 3.0} | 44 | -5.41% |
| 2025-06-30 .. 2025-09-25 | {"tp": 3.0} | 52 | -12.15% |
| 2025-09-26 .. 2025-12-24 | {"tp": 2.0} | 56 | +6.50% |
| 2025-12-26 .. 2026-03-26 | {"tp": 2.0} | 56 | +30.22% |
| 2026-03-27 .. 2026-06-24 | {"tp": 3.0} | 54 | +44.91% |
| 2026-06-25 .. 2026-09-22 | {"tp": 3.0} | 56 | +0.81% |

- chosen params (before the holdout; the forward host trades these): {"tp": 3.0}
- out of sample: +19.4 R, max drawdown -19.9 R / -27,105 JPY, annualised Sharpe 1.11, 0.83 trades per day
- entry vs the signal's mid in the tester: 0.1260705289672709 (price units)

## Chosen point before the holdout
- trades: 397  win rate 43%  average hold 126 min
- net: +84,402 JPY (+84.40% of 100,000), +30.3 R, profit factor 1.26
- max drawdown: -27,225 JPY (-27.22%), -22.1 R
- exits: sl 172, tp 83, time 71, news 41, eod 19, friday 11

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 234 | +6,147 | +5.8 |
| 2026 | 163 | +78,255 | +24.4 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 11 | -9,383 | -2.0 |
| 3 | 26 | -3,039 | -3.6 |
| 4 | 22 | +32,798 | +15.8 |
| 5 | 23 | +6,366 | +2.6 |
| 6 | 26 | +27,334 | +14.4 |
| 7 | 16 | -4,920 | -3.0 |
| 8 | 19 | +6,165 | +3.6 |
| 9 | 12 | +3,327 | +2.9 |
| 10 | 13 | -8,574 | -0.5 |
| 11 | 26 | +134 | -2.0 |
| 12 | 20 | +4,553 | +0.7 |
| 13 | 23 | -3,356 | -0.7 |
| 14 | 15 | -9,529 | -9.0 |
| 15 | 23 | +8,194 | +9.6 |
| 16 | 17 | +4,012 | -1.0 |
| 17 | 16 | +19,875 | +7.2 |
| 18 | 37 | +15,238 | -1.9 |
| 19 | 28 | -2,103 | +0.9 |
| 20 | 14 | -8,048 | -3.8 |
| 21 | 10 | +5,358 | +0.3 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 26 | +3,899 | +10.0 |
| 2025-02 | 25 | -214 | +2.6 |
| 2025-03 | 29 | +998 | -1.7 |
| 2025-04 | 13 | -10,032 | -7.1 |
| 2025-05 | 18 | +8,296 | +3.9 |
| 2025-06 | 13 | -3,189 | -1.6 |
| 2025-07 | 12 | -1,865 | -2.0 |
| 2025-08 | 14 | -8,370 | -8.5 |
| 2025-09 | 28 | -4,321 | -4.1 |
| 2025-10 | 21 | +6,219 | +4.8 |
| 2025-11 | 16 | +4,244 | +1.7 |
| 2025-12 | 19 | +10,482 | +7.7 |
| 2026-01 | 22 | +26,908 | +1.9 |
| 2026-02 | 18 | +11,653 | +2.1 |
| 2026-03 | 16 | -8,271 | +1.2 |
| 2026-04 | 14 | +11,292 | +5.9 |
| 2026-05 | 16 | +15,936 | +7.9 |
| 2026-06 | 25 | +14,443 | +2.8 |
| 2026-07 | 17 | +958 | -1.6 |
| 2026-08 | 22 | +7,246 | +4.9 |
| 2026-09 | 13 | -1,910 | -0.7 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"tp": 2.0} | 400 | +48,048 | 100% | (not shown) |
| 1 | {"tp": 3.0} | 397 | +84,402 | 100% | (not shown) |
