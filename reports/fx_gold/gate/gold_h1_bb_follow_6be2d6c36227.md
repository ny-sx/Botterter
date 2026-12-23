# GOLD gate: gold_h1_bb_follow v6be2d6c36227 — PASS

- job 16, family gold_breakout, M15, grid 2 points
- window 2025-01-01 .. 2026-12-23; holdout from 2026-09-24; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits fe020991059d, framework 6be2d6c36227/f58531bd1b95
- data: GOLD# 2025-01-01 .. 2026-12-23 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | NO | walk-forward out of sample -19,513 JPY > 0 (349 trades) |
| costs_stressed | shown only | NO | one more spread round trip per trade: -32,401 JPY > 0 |
| window_consistency | shown only | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 349 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.014 >= 0.5 (N=16 = grid 2 + earlier GOLD trials in the family 14 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-24 at the params chosen before it: +11,563 JPY > 0, 57 trades >= 50 |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-30): +8,882 JPY > 0 (108 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +7,482 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"k": 2.0, "tp": 1.0} | 60 | +0.17% |
| 2025-07-01 .. 2025-09-26 | {"k": 2.0, "tp": 1.0} | 71 | +5.32% |
| 2025-09-29 .. 2025-12-26 | {"k": 2.0, "tp": 1.0} | 68 | -15.19% |
| 2025-12-29 .. 2026-03-27 | {"k": 2.0, "tp": 1.5} | 42 | -24.24% |
| 2026-03-30 .. 2026-06-25 | {"k": 2.0, "tp": 1.0} | 54 | +3.96% |
| 2026-06-26 .. 2026-09-23 | {"k": 2.0, "tp": 1.0} | 54 | +4.92% |

- chosen params (before the holdout; the forward host trades these): {"k": 2.0, "tp": 1.0}
- out of sample: +6.5 R, max drawdown -16.2 R / -68,701 JPY, annualised Sharpe -0.34, 0.91 trades per day
- entry vs the signal's mid in the tester: 0.15972286374132444 (price units)

## Chosen point over the whole window
- trades: 490  win rate 52%  average hold 100 min
- net: +37,438 JPY (+37.44% of 100,000), +14.4 R, profit factor 1.08
- max drawdown: -29,149 JPY (-29.15%), -14.9 R
- exits: tp 204, sl 183, time 54, news 28, friday 8, account_daily_loss 8, eod 5

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 286 | +850 | -0.0 |
| 2026 | 204 | +36,588 | +14.5 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 3 | 23 | -4,120 | +0.5 |
| 4 | 34 | +19,737 | +10.2 |
| 5 | 34 | -24,774 | -2.5 |
| 6 | 20 | +8,546 | +3.9 |
| 7 | 15 | +7,932 | +2.3 |
| 8 | 20 | +15,089 | -2.8 |
| 9 | 32 | +7,026 | +1.9 |
| 10 | 25 | +8,236 | +2.6 |
| 11 | 23 | -1,844 | -7.3 |
| 12 | 29 | +12,044 | +7.0 |
| 13 | 23 | +7,705 | +0.6 |
| 14 | 21 | -4,364 | -1.8 |
| 15 | 21 | -15,922 | -5.7 |
| 16 | 50 | +3,208 | +0.6 |
| 17 | 32 | -524 | +3.6 |
| 18 | 53 | +9,536 | +3.6 |
| 19 | 20 | -17,874 | -4.2 |
| 20 | 9 | -2,525 | -1.0 |
| 21 | 6 | +10,326 | +2.7 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 30 | +7,123 | +5.9 |
| 2025-02 | 22 | -541 | -0.4 |
| 2025-03 | 28 | -5,639 | -8.1 |
| 2025-04 | 17 | +7,827 | +4.7 |
| 2025-05 | 24 | +827 | +0.2 |
| 2025-06 | 21 | -4,588 | -2.6 |
| 2025-07 | 22 | -564 | +1.0 |
| 2025-08 | 26 | -3,161 | -3.6 |
| 2025-09 | 27 | +9,307 | +7.6 |
| 2025-10 | 23 | +11,496 | +4.7 |
| 2025-11 | 17 | -1,778 | +0.3 |
| 2025-12 | 29 | -19,459 | -9.7 |
| 2026-01 | 14 | -3,994 | +1.4 |
| 2026-02 | 15 | +13,726 | -0.2 |
| 2026-03 | 11 | -2,807 | +1.2 |
| 2026-04 | 18 | +17,266 | +5.1 |
| 2026-05 | 22 | -9,017 | -2.2 |
| 2026-06 | 16 | -71 | +0.2 |
| 2026-07 | 18 | +4,158 | +2.6 |
| 2026-08 | 19 | +11,549 | +3.8 |
| 2026-09 | 21 | -2,096 | -0.8 |
| 2026-10 | 20 | +1,175 | +0.7 |
| 2026-11 | 16 | +13,981 | +5.5 |
| 2026-12 | 14 | -7,282 | -2.7 |

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"k": 2.0, "tp": 1.0} | 490 | +37,438 | 100% | C:\claude\botterter\state\fx\gold\runs\g2026122305172567d8\gold_g2026122305172567d8.htm |
| 1 | {"k": 2.0, "tp": 1.5} | 462 | -8,864 | 100% | C:\claude\botterter\state\fx\gold\runs\g202612230517253a4d\gold_g202612230517253a4d.htm |
