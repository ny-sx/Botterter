# GOLD gate: gold_slow_break v17f85084231d — FAIL

- job 25, family gold_breakout, M15, grid 2 points
- window 2025-01-01 .. 2026-12-24; holdout from 2026-09-25; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 16ad8d03bc6f, framework 17f85084231d/4a5e63087434
- data: GOLD# 2025-01-01 .. 2026-12-24 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +63,585 JPY > 0 (157 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +57,837 JPY > 0 |
| window_consistency | shown only | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | shown only | NO | 157 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.067 >= 0.5 (N=59 = grid 2 + the other gate trials of the GOLD lane 57) |
| holdout | yes | NO | holdout from 2026-09-25: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-30): +1,287 JPY and +5.9 R > 0 (37 trades) |
| recent_costs_stressed | yes | NO | the newest 2 windows with one more spread round trip per trade: -110 JPY and +5.2 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"days": 10.0} | 21 | +3.88% |
| 2025-07-01 .. 2025-09-26 | {"days": 5.0} | 39 | +1.95% |
| 2025-09-29 .. 2025-12-26 | {"days": 5.0} | 36 | +10.72% |
| 2025-12-29 .. 2026-03-27 | {"days": 5.0} | 24 | +2.92% |
| 2026-03-30 .. 2026-06-25 | {"days": 10.0} | 18 | +6.52% |
| 2026-06-26 .. 2026-09-24 | {"days": 10.0} | 19 | -6.10% |

- chosen params (before the holdout; the forward host trades these): {"days": 5.0}
- out of sample: +58.5 R, max drawdown -24.5 R / -51,297 JPY, annualised Sharpe 0.78, 0.41 trades per day
- entry vs the signal's mid in the tester: 0.1367234042553022 (price units)

## Chosen point before the holdout
- trades: 235  win rate 31%  average hold 360 min
- net: +124,401 JPY (+41.47% of 300,000), +90.7 R, profit factor 1.42
- max drawdown: -51,297 JPY (-17.10%), -19.1 R
- exits: sl 158, news 57, friday 10, tp 7, eod 3

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 151 | +69,224 | +46.2 |
| 2026 | 84 | +55,177 | +44.5 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 17 | -19,426 | -10.1 |
| 3 | 25 | +69,568 | +57.5 |
| 4 | 17 | -12,135 | -0.7 |
| 5 | 10 | +25,098 | +19.4 |
| 6 | 7 | -9,541 | -6.0 |
| 7 | 6 | +11,701 | +8.9 |
| 8 | 8 | +46,042 | +23.0 |
| 9 | 11 | +1,561 | -1.6 |
| 10 | 7 | +2,752 | +4.6 |
| 11 | 9 | +4,667 | -0.5 |
| 12 | 5 | -7,571 | -5.1 |
| 13 | 8 | -6,611 | -3.6 |
| 14 | 4 | +2,415 | +1.1 |
| 15 | 10 | -2,273 | -1.4 |
| 16 | 21 | -8,098 | +2.2 |
| 17 | 23 | -2,451 | -1.5 |
| 18 | 19 | -9,416 | -2.5 |
| 19 | 19 | +47,806 | +13.4 |
| 20 | 5 | -2,204 | -2.3 |
| 21 | 3 | -5,856 | -3.0 |
| 22 | 1 | -1,627 | -1.0 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 16 | -3,643 | -5.5 |
| 2025-02 | 12 | -2,593 | -3.6 |
| 2025-03 | 13 | +6,841 | +9.0 |
| 2025-04 | 12 | +23,186 | +17.6 |
| 2025-05 | 14 | +4,815 | +2.2 |
| 2025-06 | 8 | +4,846 | +2.8 |
| 2025-07 | 10 | -3,871 | -3.8 |
| 2025-08 | 16 | -10,893 | -13.0 |
| 2025-09 | 14 | +24,135 | +20.9 |
| 2025-10 | 13 | +20,040 | +11.7 |
| 2025-11 | 12 | +4,204 | +2.3 |
| 2025-12 | 11 | +2,157 | +5.6 |
| 2026-01 | 9 | +42,179 | +22.7 |
| 2026-02 | 7 | -29,857 | -7.2 |
| 2026-03 | 8 | -1,988 | +1.9 |
| 2026-04 | 9 | +16,175 | +11.1 |
| 2026-05 | 12 | -5,470 | -1.1 |
| 2026-06 | 12 | +22,195 | +8.3 |
| 2026-07 | 6 | +9,847 | +6.5 |
| 2026-08 | 16 | +3,150 | +2.2 |
| 2026-09 | 5 | -1,054 | -0.0 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"days": 5.0} | 235 | +124,401 | 100% | (not shown) |
| 1 | {"days": 10.0} | 172 | +93,407 | 100% | (not shown) |
