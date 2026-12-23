# GOLD gate: gold_trend_extension vbf77890c29a1 — FAIL

- job 2, family gold_trend, M15, grid 4 points
- window 2025-01-01 .. 2026-12-21; holdout from 2026-07-13; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits 6282b1145218, framework bf77890c29a1/69b34c0a7f4d
- data: GOLD# 2025-01-01 .. 2026-12-21 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +44,024 JPY > 0 (506 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +26,346 JPY > 0 |
| window_consistency | shown only | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 506 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.446 >= 0.5 (N=4 = grid 4 + earlier GOLD trials in the family 0 + earlier versions 0) |
| holdout | yes | NO | holdout from 2026-07-13: its figures are not shown to research runs |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-03-21 .. 2025-06-06 | {"k": 1.75, "trend": 1.0} | 79 | +9.36% |
| 2025-06-09 .. 2025-08-26 | {"k": 2.0, "trend": 0.0} | 100 | +1.27% |
| 2025-08-27 .. 2025-11-12 | {"k": 1.75, "trend": 0.0} | 138 | +39.84% |
| 2025-11-13 .. 2026-02-03 | {"k": 2.0, "trend": 1.0} | 59 | -8.04% |
| 2026-02-04 .. 2026-04-22 | {"k": 1.75, "trend": 1.0} | 61 | +6.07% |
| 2026-04-23 .. 2026-07-10 | {"k": 2.0, "trend": 1.0} | 69 | -8.07% |

- chosen params (before the holdout; the forward host trades these): {"k": 2.0, "trend": 0.0}
- out of sample: +51.4 R, max drawdown -12.9 R / -31,815 JPY, annualised Sharpe 0.79, 1.49 trades per day
- entry vs the signal's mid in the tester: 0.13580689655168593 (price units)

## Chosen point before the holdout
- trades: 725  win rate 48%  average hold 83 min
- net: +118,258 JPY (+118.26% of 100,000), +60.5 R, profit factor 1.20
- max drawdown: -38,609 JPY (-38.61%), -13.3 R
- exits: sl 327, tp 283, time 53, news 33, eod 20, friday 7, account_daily_loss 2

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 509 | +30,352 | +37.5 |
| 2026 | 216 | +87,906 | +23.0 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 43 | -2,714 | +3.8 |
| 3 | 56 | +12,380 | +7.4 |
| 4 | 51 | +20,975 | +2.8 |
| 5 | 41 | +13,131 | +10.9 |
| 6 | 22 | +8,698 | +11.4 |
| 7 | 26 | +15,345 | +6.3 |
| 8 | 43 | +20,000 | +13.6 |
| 9 | 52 | +9,780 | +4.6 |
| 10 | 38 | +10,830 | +5.0 |
| 11 | 41 | -17,172 | -6.0 |
| 12 | 25 | -9,337 | -3.2 |
| 13 | 20 | -684 | -3.7 |
| 14 | 38 | -6,790 | -8.1 |
| 15 | 33 | +9,240 | +4.9 |
| 16 | 70 | +2,492 | +4.0 |
| 17 | 46 | +5,916 | +1.4 |
| 18 | 25 | +9,005 | +4.2 |
| 19 | 21 | +13,828 | +2.8 |
| 20 | 11 | -1,174 | -1.9 |
| 21 | 16 | -9,156 | -3.7 |
| 22 | 7 | +13,665 | +4.0 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 44 | +178 | +1.3 |
| 2025-02 | 54 | -1,560 | -3.8 |
| 2025-03 | 41 | +4,074 | +3.3 |
| 2025-04 | 40 | +11,145 | +6.6 |
| 2025-05 | 38 | +20,491 | +13.3 |
| 2025-06 | 40 | -7,310 | -4.5 |
| 2025-07 | 43 | +9,777 | +10.8 |
| 2025-08 | 32 | +3,131 | +3.8 |
| 2025-09 | 55 | +7,262 | +7.6 |
| 2025-10 | 43 | +2,749 | +3.1 |
| 2025-11 | 36 | -8,244 | -1.7 |
| 2025-12 | 43 | -11,341 | -2.3 |
| 2026-01 | 29 | +47,777 | +3.1 |
| 2026-02 | 23 | +11,540 | +5.6 |
| 2026-03 | 31 | +30,613 | +9.8 |
| 2026-04 | 38 | -4,456 | +0.3 |
| 2026-05 | 32 | -200 | +0.2 |
| 2026-06 | 48 | +4,792 | +3.7 |
| 2026-07 | 15 | -2,160 | +0.2 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"k": 1.75, "trend": 0.0} | 866 | +114,857 | 100% | (not shown) |
| 1 | {"k": 1.75, "trend": 1.0} | 551 | +73,381 | 100% | (not shown) |
| 2 | {"k": 2.0, "trend": 0.0} | 725 | +118,258 | 100% | (not shown) |
| 3 | {"k": 2.0, "trend": 1.0} | 478 | +73,989 | 100% | (not shown) |
