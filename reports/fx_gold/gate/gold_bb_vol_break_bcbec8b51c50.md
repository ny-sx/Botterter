# GOLD gate: gold_bb_vol_break vbcbec8b51c50 — FAIL

- job 8, family gold_breakout, M5, grid 2 points
- window 2025-01-01 .. 2026-12-22; holdout from 2026-09-23; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits 97ca87a5013b, framework bcbec8b51c50/b8bf717e6f66
- data: GOLD# 2025-01-01 .. 2026-12-22 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +51,204 JPY > 0 (335 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +40,084 JPY > 0 |
| window_consistency | shown only | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 335 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.605 >= 0.5 (N=14 = grid 2 + earlier GOLD trials in the family 12 + earlier versions 0) |
| holdout | yes | NO | holdout from 2026-09-23: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-27): +11,305 JPY > 0 (53 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +8,517 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-01 .. 2025-06-27 | {"vol": 1.5} | 121 | +12.27% |
| 2025-06-30 .. 2025-09-25 | {"vol": 1.5} | 119 | +8.68% |
| 2025-09-26 .. 2025-12-24 | {"vol": 2.0} | 24 | +12.99% |
| 2025-12-26 .. 2026-03-26 | {"vol": 2.0} | 18 | +6.15% |
| 2026-03-27 .. 2026-06-24 | {"vol": 2.0} | 34 | +17.03% |
| 2026-06-25 .. 2026-09-22 | {"vol": 2.0} | 19 | -5.72% |

- chosen params (before the holdout; the forward host trades these): {"vol": 2.0}
- out of sample: +48.5 R, max drawdown -16.1 R / -14,405 JPY, annualised Sharpe 1.61, 0.87 trades per day
- entry vs the signal's mid in the tester: 0.11698412698415232 (price units)

## Chosen point before the holdout
- trades: 252  win rate 51%  average hold 29 min
- net: +45,051 JPY (+45.05% of 100,000), +43.5 R, profit factor 1.34
- max drawdown: -14,405 JPY (-14.41%), -11.1 R
- exits: sl 113, tp 113, news 18, time 7, friday 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 181 | +27,352 | +30.1 |
| 2026 | 71 | +17,699 | +13.4 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 3 | +257 | -0.3 |
| 3 | 22 | +6,830 | +3.2 |
| 4 | 28 | +2,606 | +7.4 |
| 5 | 1 | +1,722 | +1.3 |
| 8 | 6 | -4,153 | -1.2 |
| 9 | 1 | -369 | -1.0 |
| 10 | 7 | +6,832 | +7.1 |
| 11 | 6 | +2,375 | +0.9 |
| 12 | 1 | +1,295 | +1.3 |
| 13 | 6 | +7,380 | +6.1 |
| 14 | 6 | +4,231 | +1.6 |
| 15 | 29 | +13,985 | +10.7 |
| 16 | 65 | +5,726 | +5.9 |
| 17 | 43 | +7,686 | +6.2 |
| 18 | 15 | -9,703 | -5.8 |
| 19 | 7 | -4,076 | -2.4 |
| 20 | 5 | +1,823 | +1.9 |
| 21 | 1 | +604 | +0.3 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 22 | -4,300 | -4.7 |
| 2025-02 | 14 | -873 | -1.7 |
| 2025-03 | 19 | -2,010 | -2.7 |
| 2025-04 | 14 | +3,433 | +5.2 |
| 2025-05 | 18 | +10,976 | +10.2 |
| 2025-06 | 12 | -2,601 | -2.0 |
| 2025-07 | 19 | +8,208 | +10.5 |
| 2025-08 | 25 | +3,344 | +4.9 |
| 2025-09 | 16 | +1,327 | +2.8 |
| 2025-10 | 6 | +4,457 | +3.0 |
| 2025-11 | 9 | +5,684 | +3.9 |
| 2025-12 | 7 | -293 | +0.7 |
| 2026-01 | 2 | +3,710 | +2.4 |
| 2026-02 | 11 | -6,229 | -0.5 |
| 2026-03 | 5 | +9,272 | +4.5 |
| 2026-04 | 14 | +15,339 | +8.7 |
| 2026-05 | 12 | +3,442 | +4.2 |
| 2026-06 | 9 | -136 | -1.9 |
| 2026-07 | 3 | -712 | -0.7 |
| 2026-08 | 11 | -5,936 | -2.3 |
| 2026-09 | 4 | -1,051 | -1.0 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"vol": 1.5} | 744 | +69,685 | 100% | (not shown) |
| 1 | {"vol": 2.0} | 252 | +45,051 | 100% | (not shown) |
