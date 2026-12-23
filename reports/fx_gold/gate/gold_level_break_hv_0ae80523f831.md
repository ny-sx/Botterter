# GOLD gate: gold_level_break_hv v0ae80523f831 — PASS

- job 7, family gold_breakout, M5, grid 2 points
- window 2025-01-01 .. 2026-12-22; holdout from 2026-09-23; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits 97ca87a5013b, framework 0ae80523f831/b8bf717e6f66
- data: GOLD# 2025-01-01 .. 2026-12-22 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +93,703 JPY > 0 (696 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +66,445 JPY > 0 |
| window_consistency | shown only | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 696 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.409 >= 0.5 (N=13 = grid 2 + earlier GOLD trials in the family 10 + earlier versions 1) |
| holdout | yes | yes | holdout from 2026-09-23: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-27): +34,707 JPY > 0 (246 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +10,848 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-01 .. 2025-06-27 | {"trend": 1.0} | 90 | +56.00% |
| 2025-06-30 .. 2025-09-25 | {"trend": 1.0} | 88 | -7.00% |
| 2025-09-26 .. 2025-12-24 | {"trend": 1.0} | 105 | +7.67% |
| 2025-12-26 .. 2026-03-26 | {"trend": 0.0} | 167 | +16.14% |
| 2026-03-27 .. 2026-06-24 | {"trend": 1.0} | 130 | +63.88% |
| 2026-06-25 .. 2026-09-22 | {"trend": 1.0} | 116 | -29.18% |

- chosen params (before the holdout; the forward host trades these): {"trend": 1.0}
- out of sample: +53.1 R, max drawdown -20.2 R / -46,103 JPY, annualised Sharpe 1.21, 1.81 trades per day
- entry vs the signal's mid in the tester: 0.1198055555555546 (price units)

## Chosen point before the holdout
- trades: 720  win rate 49%  average hold 44 min
- net: +112,734 JPY (+112.73% of 100,000), +63.1 R, profit factor 1.20
- max drawdown: -37,017 JPY (-37.02%), -20.2 R
- exits: sl 320, tp 266, time 79, news 51, account_daily_loss 2, eod 1, friday 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 374 | +46,443 | +42.4 |
| 2026 | 346 | +66,291 | +20.7 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 22 | +14,767 | +11.3 |
| 3 | 45 | -8,358 | +0.1 |
| 4 | 70 | +20,465 | +3.5 |
| 5 | 31 | +24,169 | +10.9 |
| 6 | 7 | +2,139 | +2.5 |
| 7 | 9 | +3,116 | +2.9 |
| 8 | 16 | -12,146 | -0.8 |
| 9 | 23 | +18,065 | +4.8 |
| 10 | 17 | -3,802 | -1.5 |
| 11 | 24 | +613 | +0.2 |
| 12 | 17 | +7,110 | +4.1 |
| 13 | 12 | -9,432 | -7.6 |
| 14 | 12 | +10,545 | +0.0 |
| 15 | 46 | +21,653 | +16.4 |
| 16 | 138 | -16,049 | -5.6 |
| 17 | 124 | +28,920 | +15.3 |
| 18 | 65 | +8,218 | +6.6 |
| 19 | 20 | -7,831 | -3.4 |
| 20 | 13 | -70 | -1.4 |
| 21 | 8 | +7,512 | +3.5 |
| 22 | 1 | +3,130 | +1.3 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 32 | -545 | -0.7 |
| 2025-02 | 25 | -4,164 | -3.1 |
| 2025-03 | 25 | -905 | -2.4 |
| 2025-04 | 29 | +22,329 | +16.2 |
| 2025-05 | 37 | +16,443 | +15.2 |
| 2025-06 | 24 | +6,741 | +10.4 |
| 2025-07 | 24 | -5,083 | -5.1 |
| 2025-08 | 33 | -2,228 | -2.3 |
| 2025-09 | 37 | +4,647 | +7.3 |
| 2025-10 | 39 | +12,469 | +8.0 |
| 2025-11 | 32 | -12,730 | -5.8 |
| 2025-12 | 37 | +9,469 | +4.7 |
| 2026-01 | 35 | +1,699 | -2.0 |
| 2026-02 | 26 | +3,799 | +1.4 |
| 2026-03 | 44 | +59,828 | +22.1 |
| 2026-04 | 38 | +12,168 | +8.0 |
| 2026-05 | 46 | -3,115 | -1.6 |
| 2026-06 | 44 | +25,901 | +11.2 |
| 2026-07 | 42 | -14,525 | -5.2 |
| 2026-08 | 42 | -9,080 | -6.8 |
| 2026-09 | 29 | -10,384 | -6.4 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"trend": 0.0} | 1131 | +70,629 | 100% | (not shown) |
| 1 | {"trend": 1.0} | 720 | +112,734 | 100% | (not shown) |
