# GOLD gate: gold_round_break v7a1e80bbb00a — FAIL

- job 3, family gold_breakout, M5, grid 4 points
- window 2025-01-01 .. 2026-12-21; holdout from 2026-07-13; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits 6282b1145218, framework 7a1e80bbb00a/69b34c0a7f4d
- data: GOLD# 2025-01-01 .. 2026-12-21 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +143,752 JPY > 0 (923 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +108,078 JPY > 0 |
| window_consistency | shown only | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 923 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.697 >= 0.5 (N=8 = grid 4 + earlier GOLD trials in the family 4 + earlier versions 0) |
| holdout | yes | NO | holdout from 2026-07-13: its figures are not shown to research runs |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-03-21 .. 2025-06-06 | {"step": 50.0, "trend": 1.0} | 81 | +34.08% |
| 2025-06-09 .. 2025-08-26 | {"step": 50.0, "trend": 1.0} | 54 | -3.16% |
| 2025-08-27 .. 2025-11-12 | {"step": 50.0, "trend": 0.0} | 192 | +60.07% |
| 2025-11-13 .. 2026-02-03 | {"step": 50.0, "trend": 0.0} | 201 | +39.58% |
| 2026-02-04 .. 2026-04-22 | {"step": 50.0, "trend": 0.0} | 248 | -13.01% |
| 2026-04-23 .. 2026-07-10 | {"step": 50.0, "trend": 1.0} | 147 | +28.02% |

- chosen params (before the holdout; the forward host trades these): {"step": 50.0, "trend": 1.0}
- out of sample: +88.1 R, max drawdown -26.1 R / -71,474 JPY, annualised Sharpe 1.62, 2.72 trades per day
- entry vs the signal's mid in the tester: 0.1397834912043298 (price units)

## Chosen point before the holdout
- trades: 739  win rate 49%  average hold 37 min
- net: +156,670 JPY (+156.67% of 100,000), +92.5 R, profit factor 1.29
- max drawdown: -33,338 JPY (-33.34%), -21.6 R
- exits: sl 341, tp 313, time 48, news 34, friday 1, account_daily_loss 1, eod 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 373 | +42,400 | +49.4 |
| 2026 | 366 | +114,270 | +43.0 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 40 | +9,651 | +6.7 |
| 3 | 56 | -4,531 | +7.6 |
| 4 | 54 | +17,926 | +2.8 |
| 5 | 31 | +10,113 | +1.9 |
| 6 | 20 | +8,035 | +9.6 |
| 7 | 37 | +35,887 | +16.8 |
| 8 | 38 | +2,774 | +13.8 |
| 9 | 27 | -1,140 | -1.6 |
| 10 | 38 | -3,617 | +4.6 |
| 11 | 36 | -10,987 | -4.6 |
| 12 | 33 | -328 | -0.3 |
| 13 | 30 | -11,230 | -9.4 |
| 14 | 40 | +14,279 | +0.9 |
| 15 | 36 | +9,171 | +4.3 |
| 16 | 62 | +17,476 | +12.6 |
| 17 | 55 | +35,948 | +11.5 |
| 18 | 30 | +17,541 | +12.2 |
| 19 | 34 | +2,668 | +1.2 |
| 20 | 17 | +318 | +0.0 |
| 21 | 24 | +3,586 | +0.5 |
| 22 | 1 | +3,130 | +1.3 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 23 | -912 | +0.3 |
| 2025-02 | 27 | +922 | +2.3 |
| 2025-03 | 15 | +2,269 | +3.3 |
| 2025-04 | 34 | +21,867 | +17.6 |
| 2025-05 | 36 | +7,028 | +9.2 |
| 2025-06 | 19 | -688 | +0.0 |
| 2025-07 | 23 | -876 | +0.7 |
| 2025-08 | 21 | -659 | -0.7 |
| 2025-09 | 39 | +7,569 | +11.1 |
| 2025-10 | 65 | +10,690 | +10.4 |
| 2025-11 | 36 | -4,469 | -0.3 |
| 2025-12 | 35 | -341 | -4.4 |
| 2026-01 | 43 | +17,275 | +10.5 |
| 2026-02 | 67 | +11,435 | -5.4 |
| 2026-03 | 70 | +51,142 | +21.9 |
| 2026-04 | 48 | +3,185 | +2.9 |
| 2026-05 | 67 | -7,219 | -10.4 |
| 2026-06 | 59 | +41,183 | +23.9 |
| 2026-07 | 12 | -2,731 | -0.4 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"step": 50.0, "trend": 0.0} | 1169 | +111,083 | 100% | (not shown) |
| 1 | {"step": 50.0, "trend": 1.0} | 739 | +156,670 | 100% | (not shown) |
| 2 | {"step": 100.0, "trend": 0.0} | 565 | +71,879 | 100% | (not shown) |
| 3 | {"step": 100.0, "trend": 1.0} | 355 | +61,675 | 100% | (not shown) |
