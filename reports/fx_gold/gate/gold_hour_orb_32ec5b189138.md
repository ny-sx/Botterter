# GOLD gate: gold_hour_orb v32ec5b189138 — FAIL

- job 14, family gold_session, M15, grid 2 points
- window 2025-01-01 .. 2026-12-22; holdout from 2026-09-23; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits fe020991059d, framework 32ec5b189138/f58531bd1b95
- data: GOLD# 2025-01-01 .. 2026-12-22 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +11,110 JPY > 0 (780 trades) |
| costs_stressed | shown only | NO | one more spread round trip per trade: -17,051 JPY > 0 |
| window_consistency | shown only | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 780 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.375 >= 0.5 (N=2 = grid 2 + earlier GOLD trials in the family 0 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-23: its figures are not shown to research runs |
| recent_windows | yes | NO | the newest 2 windows (from 2026-03-27): -720 JPY > 0 (223 trades) |
| recent_costs_stressed | yes | NO | the newest 2 windows with one more spread round trip per trade: -7,529 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-01 .. 2025-06-27 | {"vol": 1.0} | 171 | -15.93% |
| 2025-06-30 .. 2025-09-25 | {"vol": 1.0} | 161 | +3.66% |
| 2025-09-26 .. 2025-12-24 | {"vol": 1.2} | 101 | +4.32% |
| 2025-12-26 .. 2026-03-26 | {"vol": 1.0} | 124 | +9.05% |
| 2026-03-27 .. 2026-06-24 | {"vol": 1.0} | 122 | -14.07% |
| 2026-06-25 .. 2026-09-22 | {"vol": 1.2} | 101 | +13.35% |

- chosen params (before the holdout; the forward host trades these): {"vol": 1.2}
- out of sample: +15.2 R, max drawdown -29.0 R / -62,293 JPY, annualised Sharpe 0.16, 2.03 trades per day
- entry vs the signal's mid in the tester: 0.14763433813892946 (price units)

## Chosen point before the holdout
- trades: 763  win rate 48%  average hold 76 min
- net: +46,735 JPY (+46.73% of 100,000), +30.0 R, profit factor 1.08
- max drawdown: -34,020 JPY (-34.02%), -22.2 R
- exits: sl 260, time 239, tp 200, news 54, friday 6, eod 2, account_daily_loss 2

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 481 | +18,165 | +17.1 |
| 2026 | 282 | +28,570 | +13.0 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 11 | -10,965 | -3.3 |
| 3 | 54 | +24,308 | +14.8 |
| 4 | 75 | +19,517 | +18.1 |
| 5 | 36 | -984 | +4.5 |
| 6 | 12 | +3,769 | +2.9 |
| 7 | 20 | +10,901 | +5.8 |
| 8 | 31 | -18,261 | -12.4 |
| 9 | 36 | +1,992 | -2.9 |
| 10 | 39 | +3,178 | +4.9 |
| 11 | 22 | -5,185 | -4.5 |
| 12 | 17 | -1,229 | -0.7 |
| 13 | 12 | -5,968 | -4.0 |
| 14 | 28 | -3,383 | -2.7 |
| 15 | 60 | -8,198 | -5.0 |
| 16 | 101 | +1,109 | +3.3 |
| 17 | 80 | +10,860 | +9.2 |
| 18 | 56 | +26,841 | +10.3 |
| 19 | 32 | +5,632 | -4.1 |
| 20 | 29 | -6,836 | -3.7 |
| 21 | 11 | -3,113 | -1.5 |
| 22 | 1 | +2,750 | +1.4 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 39 | -4,333 | -5.8 |
| 2025-02 | 46 | +9,171 | +11.6 |
| 2025-03 | 34 | -374 | +1.8 |
| 2025-04 | 43 | -232 | +1.3 |
| 2025-05 | 45 | -1,437 | -1.0 |
| 2025-06 | 47 | -14,530 | -10.5 |
| 2025-07 | 38 | -534 | -0.1 |
| 2025-08 | 46 | -995 | -1.6 |
| 2025-09 | 42 | +9,607 | +10.0 |
| 2025-10 | 35 | +8,070 | +5.7 |
| 2025-11 | 33 | -3,557 | -1.0 |
| 2025-12 | 33 | +17,309 | +6.6 |
| 2026-01 | 32 | +18,670 | +3.6 |
| 2026-02 | 20 | -23,830 | -6.2 |
| 2026-03 | 29 | -6,407 | +3.7 |
| 2026-04 | 32 | +4,989 | -0.1 |
| 2026-05 | 33 | +14,053 | +3.6 |
| 2026-06 | 39 | +7,324 | +0.3 |
| 2026-07 | 34 | -15,430 | -7.2 |
| 2026-08 | 38 | +16,655 | +10.1 |
| 2026-09 | 25 | +12,546 | +5.2 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"vol": 1.0} | 1046 | +27,250 | 100% | (not shown) |
| 1 | {"vol": 1.2} | 763 | +46,735 | 100% | (not shown) |
