# GOLD gate: gold_level_break_vol ve4e0663e629b — PASS

- job 6, family gold_breakout, M5, grid 2 points
- window 2025-01-01 .. 2026-12-21; holdout from 2026-09-22; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits 6282b1145218, framework e4e0663e629b/69b34c0a7f4d
- data: GOLD# 2025-01-01 .. 2026-12-21 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +119,663 JPY > 0 (562 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +98,334 JPY > 0 |
| window_consistency | shown only | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 562 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.857 >= 0.5 (N=9 = grid 2 + earlier GOLD trials in the family 6 + earlier versions 1) |
| holdout | yes | yes | holdout from 2026-09-22: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-26): +44,467 JPY > 0 (201 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +31,606 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-01 .. 2025-06-27 | {"vol": 1.5} | 101 | +34.24% |
| 2025-06-30 .. 2025-09-25 | {"vol": 1.5} | 84 | +4.44% |
| 2025-09-26 .. 2025-12-23 | {"vol": 1.5} | 89 | +6.74% |
| 2025-12-24 .. 2026-03-25 | {"vol": 1.5} | 87 | +38.90% |
| 2026-03-26 .. 2026-06-23 | {"vol": 1.5} | 105 | +48.45% |
| 2026-06-24 .. 2026-09-21 | {"vol": 1.5} | 96 | -3.99% |

- chosen params (before the holdout; the forward host trades these): {"vol": 1.5}
- out of sample: +80.6 R, max drawdown -12.8 R / -22,886 JPY, annualised Sharpe 2.06, 1.47 trades per day
- entry vs the signal's mid in the tester: 0.12185847589425 (price units)

## Chosen point before the holdout
- trades: 643  win rate 51%  average hold 34 min
- net: +128,913 JPY (+128.91% of 100,000), +99.0 R, profit factor 1.30
- max drawdown: -22,886 JPY (-22.89%), -12.8 R
- exits: sl 287, tp 271, time 49, news 36

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 360 | +55,975 | +63.6 |
| 2026 | 283 | +72,938 | +35.5 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 9 | +2,485 | +3.1 |
| 3 | 66 | -9,987 | -11.7 |
| 4 | 72 | +4,111 | +9.1 |
| 5 | 21 | +16,216 | +9.1 |
| 6 | 7 | -1,977 | -2.4 |
| 7 | 8 | +1,439 | +1.8 |
| 8 | 21 | +9,819 | +8.4 |
| 9 | 16 | +5,710 | +2.5 |
| 10 | 15 | -6,038 | -3.0 |
| 11 | 23 | -2,547 | -2.0 |
| 12 | 10 | +5,186 | +3.9 |
| 13 | 11 | -935 | +0.5 |
| 14 | 16 | +3,225 | -1.4 |
| 15 | 54 | +22,890 | +27.0 |
| 16 | 110 | +4,800 | +10.3 |
| 17 | 93 | +58,283 | +27.6 |
| 18 | 44 | +12,852 | +12.1 |
| 19 | 16 | -13,138 | -2.6 |
| 20 | 13 | -2,200 | -0.5 |
| 21 | 16 | +15,889 | +6.9 |
| 22 | 2 | +2,830 | +0.3 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 26 | +2,858 | +5.2 |
| 2025-02 | 33 | +436 | +3.4 |
| 2025-03 | 22 | +5,956 | +9.9 |
| 2025-04 | 33 | +21,512 | +17.2 |
| 2025-05 | 36 | +6,302 | +11.0 |
| 2025-06 | 32 | +2,468 | +3.6 |
| 2025-07 | 21 | +17 | +0.6 |
| 2025-08 | 35 | +560 | +0.7 |
| 2025-09 | 33 | +3,757 | +5.7 |
| 2025-10 | 32 | +12,796 | +8.8 |
| 2025-11 | 25 | -3,168 | +0.8 |
| 2025-12 | 32 | +2,481 | -3.4 |
| 2026-01 | 31 | -3,667 | -0.4 |
| 2026-02 | 24 | +16,987 | +8.7 |
| 2026-03 | 34 | +38,163 | +17.8 |
| 2026-04 | 26 | +5,559 | +5.0 |
| 2026-05 | 42 | +5,957 | +3.1 |
| 2026-06 | 35 | +14,690 | +4.0 |
| 2026-07 | 32 | -5,438 | +0.0 |
| 2026-08 | 36 | -8,762 | -6.2 |
| 2026-09 | 23 | +9,449 | +3.4 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"vol": 1.5} | 643 | +128,913 | 100% | (not shown) |
| 1 | {"vol": 2.0} | 245 | +67,763 | 100% | (not shown) |
