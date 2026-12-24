# GOLD gate: gold_level_break_vol_be75 v173bfe86f3af — PASS

- job 22, family gold_breakout, M5, grid 1 points
- window 2025-01-01 .. 2026-12-24; holdout from 2026-09-25; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 8bc8afcb1875, framework 173bfe86f3af/e9b9ad46bd9a
- data: GOLD# 2025-01-01 .. 2026-12-24 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +120,926 JPY > 0 (568 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +99,318 JPY > 0 |
| window_consistency | shown only | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 568 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.817 >= 0.5 (N=17 = grid 1 + earlier GOLD trials in the family 16 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-25: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-30): +24,330 JPY and +13.2 R > 0 (199 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +15,168 JPY and +7.4 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"be": 75.0} | 98 | +12.08% |
| 2025-07-01 .. 2025-09-26 | {"be": 75.0} | 85 | +0.50% |
| 2025-09-29 .. 2025-12-26 | {"be": 75.0} | 91 | +3.81% |
| 2025-12-29 .. 2026-03-27 | {"be": 75.0} | 95 | +17.25% |
| 2026-03-30 .. 2026-06-25 | {"be": 75.0} | 102 | +9.80% |
| 2026-06-26 .. 2026-09-24 | {"be": 75.0} | 97 | -1.69% |

- chosen params (before the holdout; the forward host trades these): {"be": 75.0}
- out of sample: +83.3 R, max drawdown -11.0 R / -17,835 JPY, annualised Sharpe 2.20, 1.48 trades per day
- entry vs the signal's mid in the tester: 0.12996147919877613 (price units)

## Chosen point before the holdout
- trades: 649  win rate 56%  average hold 32 min
- net: +128,191 JPY (+42.73% of 300,000), +100.4 R, profit factor 1.32
- max drawdown: -17,835 JPY (-5.95%), -11.0 R
- exits: sl 261, tp 254, manage 67, time 38, news 28, eod 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 359 | +57,085 | +63.7 |
| 2026 | 290 | +71,106 | +36.7 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 9 | +2,485 | +3.1 |
| 3 | 66 | -8,981 | -7.7 |
| 4 | 74 | +17,032 | +14.7 |
| 5 | 21 | +15,187 | +8.9 |
| 6 | 7 | -827 | -1.6 |
| 7 | 9 | -3,617 | +0.4 |
| 8 | 21 | +10,108 | +9.3 |
| 9 | 16 | +6,113 | +2.1 |
| 10 | 15 | -5,535 | -2.4 |
| 11 | 25 | -5,732 | -5.5 |
| 12 | 10 | +5,186 | +3.9 |
| 13 | 11 | -240 | +1.6 |
| 14 | 16 | +3,344 | -0.3 |
| 15 | 50 | +23,454 | +26.7 |
| 16 | 108 | +25,879 | +18.5 |
| 17 | 97 | +50,958 | +23.8 |
| 18 | 47 | +10,060 | +10.8 |
| 19 | 19 | -20,579 | -7.6 |
| 20 | 12 | -2,585 | -1.3 |
| 21 | 14 | +3,651 | +2.7 |
| 22 | 2 | +2,830 | +0.3 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 27 | +2,573 | +4.9 |
| 2025-02 | 32 | -1,650 | +1.7 |
| 2025-03 | 21 | +5,668 | +9.2 |
| 2025-04 | 32 | +23,013 | +17.1 |
| 2025-05 | 36 | +9,155 | +13.0 |
| 2025-06 | 31 | +2,962 | +3.3 |
| 2025-07 | 21 | -1,313 | +0.3 |
| 2025-08 | 35 | -48 | +0.1 |
| 2025-09 | 33 | +4,280 | +6.4 |
| 2025-10 | 35 | +13,598 | +9.2 |
| 2025-11 | 25 | -7,845 | -3.1 |
| 2025-12 | 31 | +6,692 | +1.6 |
| 2026-01 | 30 | -1,305 | +0.3 |
| 2026-02 | 30 | +23,553 | +10.1 |
| 2026-03 | 35 | +31,747 | +15.9 |
| 2026-04 | 26 | -691 | +1.7 |
| 2026-05 | 42 | +10,462 | +5.9 |
| 2026-06 | 34 | +12,769 | +4.3 |
| 2026-07 | 32 | +328 | +3.2 |
| 2026-08 | 36 | -6,923 | -5.2 |
| 2026-09 | 25 | +1,166 | +0.6 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"be": 75.0} | 649 | +128,191 | 100% | (not shown) |
