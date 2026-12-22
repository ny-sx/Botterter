# GOLD gate: gold_ichimoku_tk v6a54f8579a4a — FAIL

- job 12, family gold_trend, M15, grid 2 points
- window 2025-01-01 .. 2026-12-22; holdout from 2026-09-23; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits fe020991059d, framework 6a54f8579a4a/f58531bd1b95
- data: GOLD# 2025-01-01 .. 2026-12-22 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +62,023 JPY > 0 (318 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +50,135 JPY > 0 |
| window_consistency | shown only | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 318 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.417 >= 0.5 (N=10 = grid 2 + earlier GOLD trials in the family 8 + earlier versions 0) |
| holdout | yes | NO | holdout from 2026-09-23 at the params chosen before it: -1,442 JPY > 0, 51 trades >= 50 |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-27): +45,714 JPY > 0 (110 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +36,574 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-01 .. 2025-06-27 | {"tp": 3.0} | 44 | -5.41% |
| 2025-06-30 .. 2025-09-25 | {"tp": 3.0} | 52 | -12.15% |
| 2025-09-26 .. 2025-12-24 | {"tp": 2.0} | 56 | +6.50% |
| 2025-12-26 .. 2026-03-26 | {"tp": 2.0} | 56 | +30.22% |
| 2026-03-27 .. 2026-06-24 | {"tp": 3.0} | 54 | +44.91% |
| 2026-06-25 .. 2026-09-22 | {"tp": 3.0} | 56 | +0.81% |

- chosen params (before the holdout; the forward host trades these): {"tp": 3.0}
- out of sample: +19.4 R, max drawdown -19.9 R / -27,105 JPY, annualised Sharpe 1.11, 0.83 trades per day
- entry vs the signal's mid in the tester: 0.1260705289672709 (price units)

## Chosen point over the whole window
- trades: 448  win rate 43%  average hold 127 min
- net: +82,960 JPY (+82.96% of 100,000), +27.2 R, profit factor 1.22
- max drawdown: -36,432 JPY (-36.43%), -22.1 R
- exits: sl 197, tp 92, time 81, news 43, eod 22, friday 13

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 234 | +6,147 | +5.8 |
| 2026 | 214 | +76,813 | +21.3 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 14 | -8,506 | -2.0 |
| 3 | 30 | -1,017 | -1.6 |
| 4 | 27 | +30,715 | +14.2 |
| 5 | 27 | +2,615 | +1.2 |
| 6 | 29 | +24,885 | +13.0 |
| 7 | 19 | -4,278 | -3.0 |
| 8 | 23 | +4,352 | +2.8 |
| 9 | 13 | +1,378 | +1.8 |
| 10 | 15 | -9,194 | -0.9 |
| 11 | 27 | -1,830 | -3.1 |
| 12 | 21 | +4,196 | +0.4 |
| 13 | 24 | +279 | +1.3 |
| 14 | 18 | -8,635 | -7.9 |
| 15 | 23 | +8,194 | +9.6 |
| 16 | 17 | +4,012 | -1.0 |
| 17 | 19 | +27,666 | +8.9 |
| 18 | 44 | +15,248 | -2.7 |
| 19 | 31 | -3,015 | +0.4 |
| 20 | 15 | -8,355 | -3.9 |
| 21 | 11 | +5,834 | +0.5 |
| 22 | 1 | -1,584 | -1.1 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 26 | +3,899 | +10.0 |
| 2025-02 | 25 | -214 | +2.6 |
| 2025-03 | 29 | +998 | -1.7 |
| 2025-04 | 13 | -10,032 | -7.1 |
| 2025-05 | 18 | +8,296 | +3.9 |
| 2025-06 | 13 | -3,189 | -1.6 |
| 2025-07 | 12 | -1,865 | -2.0 |
| 2025-08 | 14 | -8,370 | -8.5 |
| 2025-09 | 28 | -4,321 | -4.1 |
| 2025-10 | 21 | +6,219 | +4.8 |
| 2025-11 | 16 | +4,244 | +1.7 |
| 2025-12 | 19 | +10,482 | +7.7 |
| 2026-01 | 22 | +26,908 | +1.9 |
| 2026-02 | 18 | +11,653 | +2.1 |
| 2026-03 | 16 | -8,271 | +1.2 |
| 2026-04 | 14 | +11,292 | +5.9 |
| 2026-05 | 16 | +15,936 | +7.9 |
| 2026-06 | 25 | +14,443 | +2.8 |
| 2026-07 | 17 | +958 | -1.6 |
| 2026-08 | 22 | +7,246 | +4.9 |
| 2026-09 | 17 | -7,083 | -3.0 |
| 2026-10 | 23 | -15,435 | -8.1 |
| 2026-11 | 16 | +17,209 | +7.5 |
| 2026-12 | 8 | +1,957 | -0.2 |

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"tp": 2.0} | 450 | +44,830 | 100% | C:\claude\botterter\state\fx\gold\runs\g20261222164951dcb2\gold_g20261222164951dcb2.htm |
| 1 | {"tp": 3.0} | 448 | +82,960 | 100% | C:\claude\botterter\state\fx\gold\runs\g202612221649510732\gold_g202612221649510732.htm |
