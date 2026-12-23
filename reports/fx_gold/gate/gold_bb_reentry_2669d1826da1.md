# GOLD gate: gold_bb_reentry v2669d1826da1 — PASS

- job 17, family gold_reversion, M15, grid 2 points
- window 2025-01-01 .. 2026-12-23; holdout from 2026-09-24; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits fe020991059d, framework 2669d1826da1/f58531bd1b95
- data: GOLD# 2025-01-01 .. 2026-12-23 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | NO | walk-forward out of sample -9,682 JPY > 0 (754 trades) |
| costs_stressed | shown only | NO | one more spread round trip per trade: -36,563 JPY > 0 |
| window_consistency | shown only | NO | 3 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 754 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.050 >= 0.5 (N=8 = grid 2 + earlier GOLD trials in the family 6 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-24 at the params chosen before it: +11,960 JPY > 0, 111 trades >= 50 |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-30): +43,975 JPY > 0 (209 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +35,069 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"k": 1.5} | 155 | -17.82% |
| 2025-07-01 .. 2025-09-26 | {"k": 1.5} | 171 | -8.06% |
| 2025-09-29 .. 2025-12-26 | {"k": 1.5} | 131 | +37.19% |
| 2025-12-29 .. 2026-03-27 | {"k": 1.5} | 88 | -48.56% |
| 2026-03-30 .. 2026-06-25 | {"k": 2.0} | 92 | +16.63% |
| 2026-06-26 .. 2026-09-23 | {"k": 2.0} | 117 | +27.34% |

- chosen params (before the holdout; the forward host trades these): {"k": 2.0}
- out of sample: -0.0 R, max drawdown -34.8 R / -70,037 JPY, annualised Sharpe -0.15, 1.96 trades per day
- entry vs the signal's mid in the tester: 0.10609154929574685 (price units)

## Chosen point over the whole window
- trades: 821  win rate 47%  average hold 101 min
- net: +45,698 JPY (+45.70% of 100,000), +29.8 R, profit factor 1.07
- max drawdown: -27,974 JPY (-27.97%), -25.7 R
- exits: sl 333, tp 244, time 188, news 40, account_daily_loss 9, eod 6, friday 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 433 | +1,283 | -5.7 |
| 2026 | 388 | +44,415 | +35.6 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 38 | -6,640 | +5.7 |
| 3 | 76 | +21,252 | +15.0 |
| 4 | 86 | -12,571 | -8.1 |
| 5 | 70 | +20,922 | +4.6 |
| 6 | 39 | -4,040 | -3.7 |
| 7 | 26 | -9,916 | -4.3 |
| 8 | 22 | +245 | +2.3 |
| 9 | 60 | -6,363 | -5.2 |
| 10 | 63 | -10,154 | -6.4 |
| 11 | 49 | +2,092 | +0.6 |
| 12 | 26 | +6,154 | +2.3 |
| 13 | 26 | +22,300 | +14.6 |
| 14 | 35 | +7,303 | +4.2 |
| 15 | 35 | -2,996 | +1.8 |
| 16 | 48 | +20,418 | +9.1 |
| 17 | 47 | +528 | -1.9 |
| 18 | 38 | +7,456 | +4.0 |
| 19 | 18 | +960 | -2.0 |
| 20 | 10 | -367 | +1.8 |
| 21 | 7 | -11,511 | -5.0 |
| 22 | 2 | +626 | +0.3 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 38 | -190 | +2.3 |
| 2025-02 | 34 | +6,645 | +9.0 |
| 2025-03 | 37 | -5,598 | -5.2 |
| 2025-04 | 37 | +1,198 | -0.2 |
| 2025-05 | 35 | -12,689 | -10.4 |
| 2025-06 | 36 | -317 | +3.0 |
| 2025-07 | 48 | -3,803 | -0.9 |
| 2025-08 | 34 | -874 | -4.7 |
| 2025-09 | 34 | +4,073 | +2.5 |
| 2025-10 | 34 | +15,671 | +6.4 |
| 2025-11 | 28 | -14,252 | -9.0 |
| 2025-12 | 38 | +11,419 | +1.4 |
| 2026-01 | 22 | -6,881 | +1.5 |
| 2026-02 | 22 | +7,991 | +2.5 |
| 2026-03 | 28 | -9,237 | +0.8 |
| 2026-04 | 28 | +7,555 | +5.7 |
| 2026-05 | 28 | -11,578 | -3.7 |
| 2026-06 | 35 | +16,554 | +6.9 |
| 2026-07 | 39 | -3,032 | -2.6 |
| 2026-08 | 42 | +14,526 | +7.9 |
| 2026-09 | 45 | +28,381 | +12.0 |
| 2026-10 | 39 | +2,900 | +0.9 |
| 2026-11 | 37 | +2,809 | +5.9 |
| 2026-12 | 23 | -5,573 | -2.2 |

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"k": 2.0} | 821 | +45,698 | 100% | C:\claude\botterter\state\fx\gold\runs\g202612230605072ae3\gold_g202612230605072ae3.htm |
| 1 | {"k": 1.5} | 1107 | -2,516 | 100% | C:\claude\botterter\state\fx\gold\runs\g20261223060452366a\gold_g20261223060452366a.htm |
