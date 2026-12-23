# GOLD gate: gold_trend_overshoot v67d98a819dd5 — FAIL

- job 1, family gold_reversion, M15, grid 4 points
- window 2025-01-01 .. 2026-12-20; holdout from 2026-07-13; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits 6282b1145218, framework 67d98a819dd5/69b34c0a7f4d
- data: GOLD# 2025-01-01 .. 2026-12-20 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +75,672 JPY > 0 (258 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +66,299 JPY > 0 |
| window_consistency | shown only | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 258 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.937 >= 0.5 (N=4 = grid 4 + earlier GOLD trials in the family 0 + earlier versions 0) |
| holdout | yes | NO | holdout from 2026-07-13: its figures are not shown to research runs |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-03-21 .. 2025-06-06 | {"k": 2.0, "rr": 1.5, "trend": 1.0} | 40 | +14.05% |
| 2025-06-09 .. 2025-08-26 | {"k": 2.0, "rr": 1.5, "trend": 0.0} | 46 | -6.59% |
| 2025-08-27 .. 2025-11-12 | {"k": 2.0, "rr": 1.5, "trend": 0.0} | 55 | +27.67% |
| 2025-11-13 .. 2026-02-03 | {"k": 2.0, "rr": 1.0, "trend": 0.0} | 42 | +20.52% |
| 2026-02-04 .. 2026-04-22 | {"k": 2.0, "rr": 1.5, "trend": 0.0} | 35 | +9.70% |
| 2026-04-23 .. 2026-07-10 | {"k": 2.0, "rr": 1.5, "trend": 0.0} | 40 | +12.51% |

- chosen params (before the holdout; the forward host trades these): {"k": 2.0, "rr": 1.0, "trend": 0.0}
- out of sample: +17.7 R, max drawdown -21.1 R / -19,072 JPY, annualised Sharpe 1.99, 0.76 trades per day
- entry vs the signal's mid in the tester: 0.0927316293929788 (price units)

## Chosen point before the holdout
- trades: 313  win rate 53%  average hold 28 min
- net: +79,983 JPY (+79.98% of 100,000), +17.2 R, profit factor 1.52
- max drawdown: -12,519 JPY (-12.52%), -21.7 R
- exits: tp 157, sl 138, time 15, news 3

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 219 | +30,316 | +1.5 |
| 2026 | 94 | +49,667 | +15.6 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 15 | -3,747 | -3.6 |
| 3 | 37 | -4,843 | -5.6 |
| 4 | 19 | +2,561 | +0.1 |
| 5 | 14 | +969 | -0.9 |
| 6 | 13 | -483 | -2.7 |
| 7 | 12 | -4,137 | -2.1 |
| 8 | 28 | +3,609 | +2.9 |
| 9 | 28 | +5,665 | +4.2 |
| 10 | 19 | +6,560 | +2.4 |
| 11 | 14 | -945 | -2.0 |
| 12 | 10 | +9,977 | +7.9 |
| 13 | 10 | +15,444 | +0.5 |
| 14 | 9 | -1,595 | -1.5 |
| 15 | 17 | +11,864 | +0.9 |
| 16 | 22 | +13,526 | +7.2 |
| 17 | 18 | +9,563 | +4.5 |
| 18 | 13 | -8 | -0.7 |
| 19 | 3 | +761 | -1.1 |
| 20 | 5 | +5,265 | +1.6 |
| 21 | 6 | +8,928 | +4.0 |
| 22 | 1 | +1,049 | +1.0 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 14 | -1,284 | -2.0 |
| 2025-02 | 10 | -1,750 | -2.3 |
| 2025-03 | 15 | +1,948 | +4.2 |
| 2025-04 | 24 | +6,125 | +2.6 |
| 2025-05 | 26 | +2,786 | +1.3 |
| 2025-06 | 18 | -1,141 | -2.0 |
| 2025-07 | 15 | -3,506 | -6.2 |
| 2025-08 | 18 | -3,004 | -6.1 |
| 2025-09 | 15 | -781 | -1.4 |
| 2025-10 | 30 | +26,535 | +11.7 |
| 2025-11 | 15 | +3,402 | +1.8 |
| 2025-12 | 19 | +986 | -0.1 |
| 2026-01 | 14 | +3,779 | +2.2 |
| 2026-02 | 10 | +7,112 | +1.9 |
| 2026-03 | 22 | +24,465 | +5.2 |
| 2026-04 | 15 | +4,467 | +0.8 |
| 2026-05 | 13 | +5,255 | +2.8 |
| 2026-06 | 14 | +6,177 | +4.1 |
| 2026-07 | 6 | -1,588 | -1.4 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"k": 2.0, "rr": 1.0, "trend": 0.0} | 313 | +79,983 | 100% | (not shown) |
| 1 | {"k": 2.0, "rr": 1.0, "trend": 1.0} | 232 | +60,265 | 100% | (not shown) |
| 2 | {"k": 2.0, "rr": 1.5, "trend": 0.0} | 307 | +92,850 | 100% | (not shown) |
| 3 | {"k": 2.0, "rr": 1.5, "trend": 1.0} | 229 | +70,161 | 100% | (not shown) |
