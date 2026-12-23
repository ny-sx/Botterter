# GOLD gate: gold_asia_impulse vb667e36d4998 — PASS

- job 19, family gold_session, M15, grid 2 points
- window 2025-01-01 .. 2026-12-23; holdout from 2026-09-24; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 3fc7466aaa61, framework b667e36d4998/5d53ea03e35d
- data: GOLD# 2025-01-01 .. 2026-12-23 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +78,254 JPY > 0 (501 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +58,580 JPY > 0 |
| window_consistency | shown only | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 501 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.634 >= 0.5 (N=4 = grid 2 + earlier GOLD trials in the family 2 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-24: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-30): +50,939 JPY and +12.9 R > 0 (204 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +33,843 JPY and +8.2 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"k": 1.0} | 95 | +5.29% |
| 2025-07-01 .. 2025-09-26 | {"k": 1.25} | 68 | +1.43% |
| 2025-09-29 .. 2025-12-26 | {"k": 1.25} | 73 | +7.10% |
| 2025-12-29 .. 2026-03-27 | {"k": 1.0} | 61 | -2.89% |
| 2026-03-30 .. 2026-06-25 | {"k": 1.0} | 90 | +25.35% |
| 2026-06-26 .. 2026-09-23 | {"k": 1.0} | 114 | -8.37% |

- chosen params (before the holdout; the forward host trades these): {"k": 1.0}
- out of sample: +45.3 R, max drawdown -15.7 R / -40,697 JPY, annualised Sharpe 1.14, 1.30 trades per day
- entry vs the signal's mid in the tester: 0.13795786061586693 (price units)

## Chosen point before the holdout
- trades: 617  win rate 50%  average hold 95 min
- net: +102,132 JPY (+34.04% of 300,000), +61.1 R, profit factor 1.21
- max drawdown: -40,697 JPY (-13.57%), -15.7 R
- exits: sl 239, tp 208, time 170

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 356 | +70,308 | +42.5 |
| 2026 | 261 | +31,824 | +18.6 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 3 | 174 | -33,433 | -4.2 |
| 4 | 206 | +73,473 | +31.8 |
| 5 | 142 | +42,630 | +23.1 |
| 6 | 86 | +19,763 | +11.6 |
| 7 | 9 | -301 | -1.3 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 19 | -696 | -1.6 |
| 2025-02 | 29 | +4,150 | +2.7 |
| 2025-03 | 26 | +1,021 | +1.4 |
| 2025-04 | 30 | +19,532 | +9.7 |
| 2025-05 | 39 | +4,344 | +4.1 |
| 2025-06 | 27 | -7,178 | -5.0 |
| 2025-07 | 28 | +679 | +0.5 |
| 2025-08 | 30 | +4,881 | +7.8 |
| 2025-09 | 42 | +7,092 | +9.2 |
| 2025-10 | 32 | -1,074 | -3.1 |
| 2025-11 | 23 | +19,802 | +10.3 |
| 2025-12 | 31 | +17,755 | +6.4 |
| 2026-01 | 22 | +13,652 | +7.2 |
| 2026-02 | 18 | -12,326 | -0.3 |
| 2026-03 | 21 | -3,806 | +0.8 |
| 2026-04 | 32 | +9,291 | +1.8 |
| 2026-05 | 27 | +23,145 | +8.1 |
| 2026-06 | 31 | +27,256 | +9.8 |
| 2026-07 | 44 | -15,163 | -3.5 |
| 2026-08 | 42 | -9,084 | -5.4 |
| 2026-09 | 24 | -1,141 | +0.2 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"k": 1.25} | 491 | +55,860 | 100% | (not shown) |
| 1 | {"k": 1.0} | 617 | +102,132 | 100% | (not shown) |
