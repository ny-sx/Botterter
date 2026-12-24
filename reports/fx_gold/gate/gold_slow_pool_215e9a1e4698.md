# GOLD gate: gold_slow_pool v215e9a1e4698 — PASS

- job 26, family gold_trend, M15, grid 2 points
- window 2025-01-01 .. 2026-12-24; holdout from 2026-09-25; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 16ad8d03bc6f, framework 215e9a1e4698/4a5e63087434
- data: GOLD# 2025-01-01 .. 2026-12-24 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +320,640 JPY > 0 (589 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +298,761 JPY > 0 |
| window_consistency | shown only | yes | 6 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 589 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.735 >= 0.5 (N=59 = grid 2 + the other gate trials of the GOLD lane 57) |
| holdout | yes | yes | holdout from 2026-09-25: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-30): +104,745 JPY and +61.4 R > 0 (194 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +93,624 JPY and +57.2 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"be": 75.0} | 109 | +8.28% |
| 2025-07-01 .. 2025-09-26 | {"be": 75.0} | 98 | +2.71% |
| 2025-09-29 .. 2025-12-26 | {"be": 75.0} | 94 | +43.89% |
| 2025-12-29 .. 2026-03-27 | {"be": 75.0} | 94 | +23.51% |
| 2026-03-30 .. 2026-06-25 | {"be": 75.0} | 106 | +12.60% |
| 2026-06-26 .. 2026-09-24 | {"be": 75.0} | 88 | +22.32% |

- chosen params (before the holdout; the forward host trades these): {"be": 75.0}
- out of sample: +183.0 R, max drawdown -19.5 R / -70,447 JPY, annualised Sharpe 2.35, 1.53 trades per day
- entry vs the signal's mid in the tester: 0.12465517241379669 (price units)

## Chosen point before the holdout
- trades: 696  win rate 33%  average hold 287 min
- net: +330,669 JPY (+110.22% of 300,000), +200.0 R, profit factor 1.41
- max drawdown: -70,447 JPY (-23.48%), -19.5 R
- exits: sl 431, news 139, tp 72, friday 26, time 11, eod 10, manage 6, account_daily_loss 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 417 | +164,486 | +120.2 |
| 2026 | 279 | +166,183 | +79.8 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 57 | +44,023 | +17.1 |
| 3 | 37 | +1,148 | +13.2 |
| 4 | 25 | -8,893 | -5.8 |
| 5 | 29 | +43,909 | +19.8 |
| 6 | 18 | +8,424 | +5.0 |
| 7 | 14 | +11,337 | +8.1 |
| 8 | 37 | +30,017 | +30.8 |
| 9 | 27 | +26,199 | +28.2 |
| 10 | 62 | +30,780 | +13.7 |
| 11 | 28 | +5,061 | +5.6 |
| 12 | 41 | +50,471 | +22.0 |
| 13 | 17 | +16,677 | +6.2 |
| 14 | 13 | -14,029 | -6.4 |
| 15 | 23 | +18,644 | +8.2 |
| 16 | 71 | +29,937 | +10.1 |
| 17 | 39 | +1,241 | +7.8 |
| 18 | 45 | -4,364 | -1.0 |
| 19 | 25 | +37,212 | +13.8 |
| 20 | 68 | +5,257 | +8.2 |
| 21 | 15 | -18,055 | -9.6 |
| 22 | 5 | +15,673 | +5.2 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 41 | +1,661 | +3.4 |
| 2025-02 | 30 | +2,439 | +4.8 |
| 2025-03 | 34 | +5,500 | +8.7 |
| 2025-04 | 37 | +10,335 | +9.8 |
| 2025-05 | 36 | +16,451 | +13.9 |
| 2025-06 | 38 | -1,222 | -0.4 |
| 2025-07 | 34 | -443 | +2.3 |
| 2025-08 | 35 | -11,334 | -13.4 |
| 2025-09 | 34 | +30,432 | +27.1 |
| 2025-10 | 38 | +36,515 | +16.2 |
| 2025-11 | 25 | +31,397 | +20.6 |
| 2025-12 | 35 | +42,755 | +27.3 |
| 2026-01 | 33 | +42,659 | +16.8 |
| 2026-02 | 21 | +2,969 | +1.0 |
| 2026-03 | 34 | +8,816 | -1.6 |
| 2026-04 | 33 | -16,896 | -2.8 |
| 2026-05 | 44 | +10,310 | +5.8 |
| 2026-06 | 31 | +61,038 | +28.4 |
| 2026-07 | 27 | +5,015 | +4.5 |
| 2026-08 | 34 | +44,352 | +20.7 |
| 2026-09 | 22 | +7,920 | +7.0 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"be": 0.0} | 694 | +325,735 | 100% | (not shown) |
| 1 | {"be": 75.0} | 696 | +330,669 | 100% | (not shown) |
