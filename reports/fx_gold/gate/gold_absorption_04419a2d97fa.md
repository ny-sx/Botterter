# GOLD gate: gold_absorption v04419a2d97fa — FAIL

- job 15, family gold_pattern, M15, grid 2 points
- window 2025-01-01 .. 2026-12-23; holdout from 2026-09-24; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits fe020991059d, framework 04419a2d97fa/f58531bd1b95
- data: GOLD# 2025-01-01 .. 2026-12-23 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +62,177 JPY > 0 (811 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +33,822 JPY > 0 |
| window_consistency | shown only | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 811 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.711 >= 0.5 (N=2 = grid 2 + earlier GOLD trials in the family 0 + earlier versions 0) |
| holdout | yes | NO | holdout from 2026-09-24: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-30): +24,748 JPY > 0 (185 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +19,954 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"vol": 1.2} | 171 | -26.25% |
| 2025-07-01 .. 2025-09-26 | {"vol": 1.2} | 204 | +42.38% |
| 2025-09-29 .. 2025-12-26 | {"vol": 1.2} | 177 | -0.91% |
| 2025-12-29 .. 2026-03-27 | {"vol": 1.5} | 74 | +20.80% |
| 2026-03-30 .. 2026-06-25 | {"vol": 1.5} | 87 | +21.65% |
| 2026-06-26 .. 2026-09-23 | {"vol": 1.5} | 98 | +3.10% |

- chosen params (before the holdout; the forward host trades these): {"vol": 1.5}
- out of sample: +45.8 R, max drawdown -29.2 R / -45,222 JPY, annualised Sharpe 0.87, 2.11 trades per day
- entry vs the signal's mid in the tester: 0.1265655172413865 (price units)

## Chosen point before the holdout
- trades: 725  win rate 49%  average hold 84 min
- net: +60,917 JPY (+60.92% of 100,000), +35.1 R, profit factor 1.11
- max drawdown: -41,284 JPY (-41.28%), -22.5 R
- exits: sl 262, tp 200, time 172, news 68, friday 10, eod 7, account_daily_loss 6

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 472 | +15,448 | +18.4 |
| 2026 | 253 | +45,469 | +16.7 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 3 | +8,511 | +3.2 |
| 3 | 55 | +13,293 | +6.6 |
| 4 | 80 | -19,620 | -7.7 |
| 5 | 25 | +11,932 | +9.5 |
| 6 | 7 | -1,316 | -0.8 |
| 7 | 6 | +6,138 | +2.3 |
| 8 | 15 | -1,669 | -0.6 |
| 9 | 17 | -6,561 | -1.6 |
| 10 | 17 | -501 | +1.2 |
| 11 | 14 | +2,006 | +2.5 |
| 12 | 8 | -906 | +1.0 |
| 13 | 10 | +17,062 | +1.9 |
| 14 | 18 | -2,350 | -4.2 |
| 15 | 34 | +17,819 | +9.2 |
| 16 | 137 | +18,224 | +9.1 |
| 17 | 136 | -11,183 | +2.7 |
| 18 | 91 | +7,532 | +1.1 |
| 19 | 29 | +3,983 | +1.1 |
| 20 | 14 | -3,434 | -1.7 |
| 21 | 9 | +1,957 | +0.3 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 45 | -2,714 | -2.2 |
| 2025-02 | 46 | +2,195 | +6.2 |
| 2025-03 | 43 | -5,178 | -4.8 |
| 2025-04 | 42 | -5,012 | -2.2 |
| 2025-05 | 41 | -4,574 | -2.9 |
| 2025-06 | 37 | -12,982 | -7.3 |
| 2025-07 | 42 | +1,823 | +0.4 |
| 2025-08 | 36 | +6,479 | +9.9 |
| 2025-09 | 44 | +15,441 | +11.4 |
| 2025-10 | 32 | +318 | +2.8 |
| 2025-11 | 18 | +5,551 | +2.0 |
| 2025-12 | 46 | +14,101 | +5.1 |
| 2026-01 | 26 | -25,249 | -8.6 |
| 2026-02 | 24 | +11,851 | +5.3 |
| 2026-03 | 20 | +28,999 | +5.9 |
| 2026-04 | 31 | +8,456 | +2.4 |
| 2026-05 | 25 | -9,302 | -1.3 |
| 2026-06 | 32 | +25,276 | +9.1 |
| 2026-07 | 32 | -3,602 | -1.1 |
| 2026-08 | 36 | +14,493 | +6.7 |
| 2026-09 | 27 | -5,453 | -1.6 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"vol": 1.5} | 725 | +60,917 | 100% | (not shown) |
| 1 | {"vol": 1.2} | 1235 | +55,268 | 100% | (not shown) |
