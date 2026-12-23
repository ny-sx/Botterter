# GOLD gate: gold_kama_vol vdd747e4f005e — PASS

- job 18, family gold_trend, M15, grid 2 points
- window 2025-01-01 .. 2026-12-23; holdout from 2026-09-24; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 3fc7466aaa61, framework dd747e4f005e/5d53ea03e35d
- data: GOLD# 2025-01-01 .. 2026-12-23 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +52,631 JPY > 0 (704 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +27,401 JPY > 0 |
| window_consistency | shown only | NO | 3 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 704 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.201 >= 0.5 (N=12 = grid 2 + earlier GOLD trials in the family 10 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-24: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-30): +41,256 JPY and +10.9 R > 0 (189 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +30,559 JPY and +7.2 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"vol": 1.2} | 216 | -8.92% |
| 2025-07-01 .. 2025-09-26 | {"vol": 1.5} | 117 | -1.00% |
| 2025-09-29 .. 2025-12-26 | {"vol": 1.5} | 101 | +5.56% |
| 2025-12-29 .. 2026-03-27 | {"vol": 1.5} | 81 | +8.74% |
| 2026-03-30 .. 2026-06-25 | {"vol": 1.5} | 87 | +17.31% |
| 2026-06-26 .. 2026-09-23 | {"vol": 1.5} | 102 | -3.56% |

- chosen params (before the holdout; the forward host trades these): {"vol": 1.5}
- out of sample: +5.1 R, max drawdown -21.2 R / -45,451 JPY, annualised Sharpe 0.76, 1.83 trades per day
- entry vs the signal's mid in the tester: 0.16227210884353122 (price units)

## Chosen point before the holdout
- trades: 735  win rate 48%  average hold 80 min
- net: +67,800 JPY (+22.60% of 300,000), +15.6 R, profit factor 1.11
- max drawdown: -35,044 JPY (-11.68%), -16.8 R
- exits: sl 287, tp 208, time 159, news 69, friday 8, eod 4

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 467 | +5,018 | +1.6 |
| 2026 | 268 | +62,782 | +14.0 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 1 | -3,209 | -1.0 |
| 3 | 62 | +18,911 | +3.2 |
| 4 | 82 | +14,795 | +6.1 |
| 5 | 19 | +16,275 | +7.1 |
| 6 | 5 | -1,751 | -1.1 |
| 7 | 6 | +165 | +1.0 |
| 8 | 23 | -11,510 | -11.4 |
| 9 | 12 | +6,434 | +5.5 |
| 10 | 24 | +5,278 | +8.8 |
| 11 | 17 | -4,750 | -6.9 |
| 12 | 10 | -8,572 | -3.8 |
| 13 | 3 | -1,599 | -0.7 |
| 14 | 15 | +772 | +0.9 |
| 15 | 69 | -8,659 | -14.5 |
| 16 | 123 | +36,058 | +18.6 |
| 17 | 130 | +23,451 | +10.1 |
| 18 | 76 | +9,121 | -0.8 |
| 19 | 29 | -30,003 | -8.4 |
| 20 | 19 | +5,008 | +1.4 |
| 21 | 7 | +5,527 | +4.2 |
| 22 | 3 | -3,942 | -2.7 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 41 | -7,192 | -8.2 |
| 2025-02 | 39 | +8,543 | +8.3 |
| 2025-03 | 44 | -2,391 | +0.5 |
| 2025-04 | 46 | -14,216 | -10.8 |
| 2025-05 | 49 | -2,050 | +2.7 |
| 2025-06 | 28 | +5,047 | +4.0 |
| 2025-07 | 30 | +4,321 | +3.8 |
| 2025-08 | 48 | -9,094 | -7.3 |
| 2025-09 | 42 | +7,059 | +4.3 |
| 2025-10 | 41 | -3,797 | -2.9 |
| 2025-11 | 26 | +11,366 | +6.7 |
| 2025-12 | 33 | +7,422 | +0.5 |
| 2026-01 | 30 | +11,865 | +3.1 |
| 2026-02 | 25 | -283 | -0.8 |
| 2026-03 | 26 | +16,156 | +1.7 |
| 2026-04 | 34 | +20,639 | +5.6 |
| 2026-05 | 22 | -159 | +0.4 |
| 2026-06 | 31 | +24,822 | +8.1 |
| 2026-07 | 30 | -2,917 | -1.1 |
| 2026-08 | 46 | -6,243 | -3.2 |
| 2026-09 | 24 | -1,098 | +0.3 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"vol": 1.5} | 735 | +67,800 | 100% | (not shown) |
| 1 | {"vol": 1.2} | 1387 | -30,030 | 100% | (not shown) |
