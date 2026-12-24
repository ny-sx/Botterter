# GOLD gate: gold_h1_bb_follow_h v8d6a5a35fd89 — PASS

- job 23, family gold_breakout, M15, grid 4 points
- window 2025-01-01 .. 2026-12-24; holdout from 2026-09-25; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 8bc8afcb1875, framework 8d6a5a35fd89/e9b9ad46bd9a
- data: GOLD# 2025-01-01 .. 2026-12-24 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +25,209 JPY > 0 (388 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +10,732 JPY > 0 |
| window_consistency | shown only | NO | 3 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 388 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.065 >= 0.5 (N=21 = grid 4 + earlier GOLD trials in the family 17 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-25: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-30): +34,481 JPY and +12.8 R > 0 (125 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +29,217 JPY and +10.8 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"be": 75.0, "hold": 360.0, "k": 2.0, "tp": 1.0} | 61 | -1.09% |
| 2025-07-01 .. 2025-09-26 | {"be": 0.0, "hold": 360.0, "k": 2.0, "tp": 1.0} | 73 | +2.61% |
| 2025-09-29 .. 2025-12-26 | {"be": 0.0, "hold": 360.0, "k": 2.0, "tp": 1.0} | 75 | -2.27% |
| 2025-12-29 .. 2026-03-27 | {"be": 0.0, "hold": 360.0, "k": 2.0, "tp": 1.0} | 54 | -3.81% |
| 2026-03-30 .. 2026-06-25 | {"be": 75.0, "hold": 360.0, "k": 2.0, "tp": 1.0} | 64 | +3.55% |
| 2026-06-26 .. 2026-09-24 | {"be": 75.0, "hold": 360.0, "k": 2.0, "tp": 1.0} | 61 | +7.95% |

- chosen params (before the holdout; the forward host trades these): {"be": 75.0, "hold": 360.0, "k": 2.0, "tp": 1.0}
- out of sample: +16.8 R, max drawdown -13.8 R / -47,936 JPY, annualised Sharpe 0.34, 1.01 trades per day
- entry vs the signal's mid in the tester: 0.16649364406778802 (price units)

## Chosen point before the holdout
- trades: 472  win rate 58%  average hold 91 min
- net: +48,943 JPY (+16.31% of 300,000), +24.3 R, profit factor 1.12
- max drawdown: -39,119 JPY (-13.04%), -14.2 R
- exits: tp 188, sl 164, manage 60, news 28, eod 15, friday 9, time 8

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 297 | +11,934 | +8.6 |
| 2026 | 175 | +37,009 | +15.7 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 3 | 19 | +3,652 | +3.1 |
| 4 | 27 | +26,662 | +13.2 |
| 5 | 30 | -21,596 | -0.1 |
| 6 | 19 | +6,235 | +2.9 |
| 7 | 13 | +2,657 | -1.2 |
| 8 | 16 | +8,862 | -4.5 |
| 9 | 31 | +15,003 | +3.7 |
| 10 | 25 | +11,688 | +2.7 |
| 11 | 21 | -3,594 | -7.6 |
| 12 | 27 | -2,511 | +5.5 |
| 13 | 22 | +5,379 | +0.8 |
| 14 | 18 | -4,789 | -2.0 |
| 15 | 19 | -11,343 | -2.5 |
| 16 | 49 | +19,918 | +5.0 |
| 17 | 37 | -5,627 | +1.5 |
| 18 | 53 | +10,444 | +5.8 |
| 19 | 25 | -23,650 | -5.0 |
| 20 | 12 | +8,364 | +2.0 |
| 21 | 9 | +3,189 | +0.9 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 30 | +7,517 | +6.8 |
| 2025-02 | 22 | +371 | +0.2 |
| 2025-03 | 29 | -4,905 | -6.9 |
| 2025-04 | 18 | +2,980 | +2.8 |
| 2025-05 | 24 | +2,734 | +0.8 |
| 2025-06 | 21 | -5,769 | -3.3 |
| 2025-07 | 22 | +2,680 | +3.9 |
| 2025-08 | 27 | -4,846 | -4.6 |
| 2025-09 | 28 | +10,148 | +8.3 |
| 2025-10 | 25 | +13,064 | +5.2 |
| 2025-11 | 22 | +5,648 | +4.0 |
| 2025-12 | 29 | -17,688 | -8.7 |
| 2026-01 | 15 | -17,144 | +0.5 |
| 2026-02 | 21 | +9,451 | -0.2 |
| 2026-03 | 16 | +8,121 | +2.5 |
| 2026-04 | 21 | +26,078 | +6.3 |
| 2026-05 | 25 | -4,847 | -0.6 |
| 2026-06 | 20 | -11,515 | -3.0 |
| 2026-07 | 20 | +13,587 | +5.5 |
| 2026-08 | 20 | +9,940 | +3.1 |
| 2026-09 | 17 | +3,338 | +1.5 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"be": 0.0, "hold": 240.0, "k": 2.0, "tp": 1.0} | 468 | +7,388 | 100% | (not shown) |
| 1 | {"be": 0.0, "hold": 360.0, "k": 2.0, "tp": 1.0} | 467 | +25,636 | 100% | (not shown) |
| 2 | {"be": 75.0, "hold": 240.0, "k": 2.0, "tp": 1.0} | 472 | +25,576 | 100% | (not shown) |
| 3 | {"be": 75.0, "hold": 360.0, "k": 2.0, "tp": 1.0} | 472 | +48,943 | 100% | (not shown) |
