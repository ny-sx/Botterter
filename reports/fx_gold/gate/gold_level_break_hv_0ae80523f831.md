# GOLD gate: gold_level_break_hv v0ae80523f831 — PASS

- job 7, family gold_breakout, M5, grid 2 points
- window 2025-01-01 .. 2026-12-22; holdout from 2026-09-23; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits 97ca87a5013b, framework 0ae80523f831/b8bf717e6f66
- data: GOLD# 2025-01-01 .. 2026-12-22 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +93,703 JPY > 0 (696 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +66,445 JPY > 0 |
| window_consistency | shown only | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 696 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.409 >= 0.5 (N=13 = grid 2 + earlier GOLD trials in the family 10 + earlier versions 1) |
| holdout | yes | yes | holdout from 2026-09-23 at the params chosen before it: +8,332 JPY > 0, 128 trades >= 50 |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-27): +34,707 JPY > 0 (246 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +10,848 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-01 .. 2025-06-27 | {"trend": 1.0} | 90 | +56.00% |
| 2025-06-30 .. 2025-09-25 | {"trend": 1.0} | 88 | -7.00% |
| 2025-09-26 .. 2025-12-24 | {"trend": 1.0} | 105 | +7.67% |
| 2025-12-26 .. 2026-03-26 | {"trend": 0.0} | 167 | +16.14% |
| 2026-03-27 .. 2026-06-24 | {"trend": 1.0} | 130 | +63.88% |
| 2026-06-25 .. 2026-09-22 | {"trend": 1.0} | 116 | -29.18% |

- chosen params (before the holdout; the forward host trades these): {"trend": 1.0}
- out of sample: +53.1 R, max drawdown -20.2 R / -46,103 JPY, annualised Sharpe 1.21, 1.81 trades per day
- entry vs the signal's mid in the tester: 0.1198055555555546 (price units)

## Chosen point over the whole window
- trades: 848  win rate 49%  average hold 45 min
- net: +121,066 JPY (+121.07% of 100,000), +66.9 R, profit factor 1.18
- max drawdown: -39,322 JPY (-39.32%), -23.7 R
- exits: sl 378, tp 307, time 101, news 57, account_daily_loss 2, eod 2, friday 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 374 | +46,443 | +42.4 |
| 2026 | 474 | +74,623 | +24.4 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 27 | +20,366 | +13.3 |
| 3 | 64 | -11,368 | -0.7 |
| 4 | 80 | +14,104 | -1.2 |
| 5 | 39 | +19,464 | +7.5 |
| 6 | 9 | +6,004 | +4.9 |
| 7 | 11 | +68 | +1.0 |
| 8 | 24 | -18,349 | -4.1 |
| 9 | 25 | +18,533 | +5.1 |
| 10 | 19 | -3,268 | -1.2 |
| 11 | 28 | +1,859 | +0.8 |
| 12 | 21 | +10,171 | +5.3 |
| 13 | 12 | -9,432 | -7.6 |
| 14 | 15 | +14,752 | +2.3 |
| 15 | 56 | +20,507 | +16.0 |
| 16 | 145 | -14,951 | -4.7 |
| 17 | 147 | +44,781 | +25.9 |
| 18 | 76 | +7,472 | +4.8 |
| 19 | 25 | -13,206 | -6.2 |
| 20 | 13 | -70 | -1.4 |
| 21 | 10 | +8,645 | +4.3 |
| 22 | 2 | +4,984 | +2.7 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 32 | -545 | -0.7 |
| 2025-02 | 25 | -4,164 | -3.1 |
| 2025-03 | 25 | -905 | -2.4 |
| 2025-04 | 29 | +22,329 | +16.2 |
| 2025-05 | 37 | +16,443 | +15.2 |
| 2025-06 | 24 | +6,741 | +10.4 |
| 2025-07 | 24 | -5,083 | -5.1 |
| 2025-08 | 33 | -2,228 | -2.3 |
| 2025-09 | 37 | +4,647 | +7.3 |
| 2025-10 | 39 | +12,469 | +8.0 |
| 2025-11 | 32 | -12,730 | -5.8 |
| 2025-12 | 37 | +9,469 | +4.7 |
| 2026-01 | 35 | +1,699 | -2.0 |
| 2026-02 | 26 | +3,799 | +1.4 |
| 2026-03 | 44 | +59,828 | +22.1 |
| 2026-04 | 38 | +12,168 | +8.0 |
| 2026-05 | 46 | -3,115 | -1.6 |
| 2026-06 | 44 | +25,901 | +11.2 |
| 2026-07 | 42 | -14,525 | -5.2 |
| 2026-08 | 42 | -9,080 | -6.8 |
| 2026-09 | 43 | -5,257 | -3.6 |
| 2026-10 | 48 | +414 | -1.8 |
| 2026-11 | 38 | +8,183 | +5.3 |
| 2026-12 | 28 | -5,392 | -2.5 |

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"trend": 0.0} | 1307 | +42,865 | 100% | C:\claude\botterter\state\fx\gold\runs\g202612220500497ac2\gold_g202612220500497ac2.htm |
| 1 | {"trend": 1.0} | 848 | +121,066 | 100% | C:\claude\botterter\state\fx\gold\runs\g2026122205004900da\gold_g2026122205004900da.htm |
