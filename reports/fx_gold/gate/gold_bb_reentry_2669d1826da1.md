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
| holdout | yes | yes | holdout from 2026-09-24: its figures are not shown to research runs |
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

## Chosen point before the holdout
- trades: 710  win rate 47%  average hold 102 min
- net: +33,738 JPY (+33.74% of 100,000), +19.1 R, profit factor 1.06
- max drawdown: -27,974 JPY (-27.97%), -25.7 R
- exits: sl 289, tp 209, time 162, news 34, account_daily_loss 9, eod 6, friday 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 433 | +1,283 | -5.7 |
| 2026 | 277 | +32,455 | +24.8 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 28 | -8,222 | +1.6 |
| 3 | 66 | +19,821 | +14.4 |
| 4 | 72 | -21,229 | -11.8 |
| 5 | 59 | +21,443 | +4.2 |
| 6 | 34 | -3,423 | -3.4 |
| 7 | 21 | -2,163 | -0.6 |
| 8 | 17 | -726 | +2.0 |
| 9 | 59 | -6,824 | -5.5 |
| 10 | 56 | -12,201 | -7.6 |
| 11 | 45 | +2,757 | +0.8 |
| 12 | 23 | +11,425 | +5.3 |
| 13 | 22 | +19,648 | +13.3 |
| 14 | 27 | +13,537 | +8.2 |
| 15 | 27 | -11,433 | -3.1 |
| 16 | 43 | +17,137 | +7.5 |
| 17 | 41 | -2,582 | -3.5 |
| 18 | 35 | +4,574 | +2.4 |
| 19 | 18 | +960 | -2.0 |
| 20 | 8 | +2,124 | +1.5 |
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
| 2026-09 | 33 | +16,557 | +5.9 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"k": 2.0} | 710 | +33,738 | 100% | (not shown) |
| 1 | {"k": 1.5} | 974 | +2,590 | 100% | (not shown) |
