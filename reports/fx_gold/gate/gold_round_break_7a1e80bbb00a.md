# GOLD gate: gold_round_break v7a1e80bbb00a — FAIL

- job 3, family gold_breakout, M5, grid 4 points
- window 2025-01-01 .. 2026-12-21; holdout from 2026-07-13; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits 6282b1145218, framework 7a1e80bbb00a/69b34c0a7f4d
- data: GOLD# 2025-01-01 .. 2026-12-21 (XM's real ticks)

| check | ok | detail |
|---|---|---|
| history | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | the trade logs match the tester's own figures |
| oos_net | yes | walk-forward out of sample +143,752 JPY > 0 (923 trades) |
| costs_stressed | yes | one more spread round trip per trade: +108,078 JPY > 0 |
| window_consistency | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | yes | 923 trades >= 200 |
| deflated_sharpe | yes | DSR 0.697 >= 0.5 (N=8 = grid 4 + earlier GOLD trials in the family 4 + earlier versions 0) |
| holdout | NO | holdout from 2026-07-13 at the params chosen before it: -9,779 JPY > 0, 271 trades >= 50 |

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

## Chosen point over the whole window
- trades: 1010  win rate 47%  average hold 40 min
- net: +146,891 JPY (+146.89% of 100,000), +75.5 R, profit factor 1.20
- max drawdown: -35,599 JPY (-35.60%), -25.5 R
- exits: sl 488, tp 405, time 67, news 43, friday 4, eod 2, account_daily_loss 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 373 | +42,400 | +49.4 |
| 2026 | 637 | +104,491 | +26.1 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 55 | +16,015 | +12.7 |
| 3 | 73 | -7,199 | +4.5 |
| 4 | 75 | +18,812 | +3.3 |
| 5 | 43 | +8,634 | +1.6 |
| 6 | 27 | +13,160 | +12.7 |
| 7 | 49 | +28,671 | +9.3 |
| 8 | 49 | +4,855 | +16.9 |
| 9 | 39 | -9,267 | -8.1 |
| 10 | 57 | -7,352 | -0.9 |
| 11 | 52 | -17,783 | -11.4 |
| 12 | 43 | +3,954 | +2.5 |
| 13 | 40 | -15,160 | -12.5 |
| 14 | 46 | +12,943 | -0.6 |
| 15 | 55 | +8,562 | +5.1 |
| 16 | 75 | +10,575 | +7.0 |
| 17 | 75 | +47,059 | +18.5 |
| 18 | 52 | +16,610 | +12.2 |
| 19 | 42 | -3,676 | -2.7 |
| 20 | 26 | +1,250 | -0.2 |
| 21 | 36 | +13,098 | +4.2 |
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
| 2026-07 | 45 | -10,535 | -4.3 |
| 2026-08 | 57 | -16,724 | -14.4 |
| 2026-09 | 53 | +2,054 | -1.8 |
| 2026-10 | 36 | +17,950 | +12.0 |
| 2026-11 | 53 | +3,972 | +1.0 |
| 2026-12 | 39 | -9,227 | -9.9 |

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"step": 50.0, "trend": 0.0} | 1595 | +99,183 | 100% | C:\claude\botterter\state\fx\gold\runs\g20261221083640a172\gold_g20261221083640a172.htm |
| 1 | {"step": 50.0, "trend": 1.0} | 1010 | +146,891 | 100% | C:\claude\botterter\state\fx\gold\runs\g2026122108364040d1\gold_g2026122108364040d1.htm |
| 2 | {"step": 100.0, "trend": 0.0} | 765 | +89,824 | 100% | C:\claude\botterter\state\fx\gold\runs\g20261221083640ac8a\gold_g20261221083640ac8a.htm |
| 3 | {"step": 100.0, "trend": 1.0} | 475 | +70,761 | 100% | C:\claude\botterter\state\fx\gold\runs\g2026122108364096d7\gold_g2026122108364096d7.htm |
