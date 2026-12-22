# GOLD gate: gold_lowvol_fade v19b9f95222bf — PASS

- job 9, family gold_reversion, M5, grid 2 points
- window 2025-01-01 .. 2026-12-22; holdout from 2026-09-23; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits 97ca87a5013b, framework 19b9f95222bf/c6e743fb51a2
- data: GOLD# 2025-01-01 .. 2026-12-22 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | NO | walk-forward out of sample -23,873 JPY > 0 (574 trades) |
| costs_stressed | shown only | NO | one more spread round trip per trade: -45,038 JPY > 0 |
| window_consistency | shown only | NO | 1 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 574 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.010 >= 0.5 (N=6 = grid 2 + earlier GOLD trials in the family 4 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-23 at the params chosen before it: +5,410 JPY > 0, 99 trades >= 50 |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-27): +12,210 JPY > 0 (178 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +4,008 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-01 .. 2025-06-27 | {"tp": 1.0} | 95 | -5.31% |
| 2025-06-30 .. 2025-09-25 | {"tp": 1.5} | 7 | -0.89% |
| 2025-09-26 .. 2025-12-24 | {"tp": 1.5} | 133 | -3.90% |
| 2025-12-26 .. 2026-03-26 | {"tp": 1.5} | 161 | -24.13% |
| 2026-03-27 .. 2026-06-24 | {"tp": 1.0} | 102 | +13.03% |
| 2026-06-25 .. 2026-09-22 | {"tp": 1.0} | 76 | -0.82% |

- chosen params (before the holdout; the forward host trades these): {"tp": 1.0}
- out of sample: -12.7 R, max drawdown -25.2 R / -37,042 JPY, annualised Sharpe -0.84, 1.49 trades per day
- entry vs the signal's mid in the tester: 0.11498302207129787 (price units)

## Chosen point over the whole window
- trades: 688  win rate 59%  average hold 12 min
- net: -1,250 JPY (-1.25% of 100,000), -1.8 R, profit factor 1.00
- max drawdown: -19,993 JPY (-19.99%), -22.9 R
- exits: tp 406, sl 267, time 10, news 4, account_daily_loss 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 248 | -8,648 | -11.1 |
| 2026 | 440 | +7,398 | +9.3 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 35 | -2,700 | -3.3 |
| 3 | 57 | +5,471 | +1.2 |
| 4 | 16 | -8,510 | -8.2 |
| 5 | 10 | +1,362 | +0.6 |
| 6 | 19 | +4,835 | +2.6 |
| 7 | 89 | -11,281 | -6.8 |
| 8 | 70 | -5,884 | -4.4 |
| 9 | 36 | +11,131 | +11.1 |
| 10 | 35 | +1,891 | +1.2 |
| 11 | 31 | -5,719 | -2.9 |
| 12 | 40 | +4,429 | +5.6 |
| 13 | 53 | +4,569 | +2.0 |
| 14 | 73 | +2,337 | +0.8 |
| 15 | 36 | -7,032 | -8.4 |
| 16 | 7 | -1,017 | -0.3 |
| 17 | 2 | -991 | -1.2 |
| 18 | 1 | -3,319 | -1.0 |
| 19 | 12 | +493 | +0.7 |
| 20 | 27 | +5,719 | +5.1 |
| 21 | 36 | +2,658 | +3.7 |
| 22 | 3 | +308 | +0.2 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-02 | 2 | +164 | +0.3 |
| 2025-04 | 35 | -6,079 | -6.9 |
| 2025-05 | 45 | -419 | -1.5 |
| 2025-06 | 18 | +579 | +1.6 |
| 2025-09 | 6 | -804 | -1.6 |
| 2025-10 | 47 | -3,665 | -3.7 |
| 2025-11 | 44 | +4,290 | +4.7 |
| 2025-12 | 51 | -2,714 | -4.0 |
| 2026-01 | 61 | +1,945 | -7.7 |
| 2026-02 | 61 | +820 | +8.1 |
| 2026-03 | 53 | -8,753 | -4.8 |
| 2026-04 | 34 | +7,831 | +8.3 |
| 2026-05 | 31 | +1,691 | +2.5 |
| 2026-06 | 33 | -4,244 | -2.8 |
| 2026-07 | 16 | -521 | -0.7 |
| 2026-08 | 28 | +157 | -0.4 |
| 2026-09 | 32 | -1,362 | -2.3 |
| 2026-10 | 19 | +446 | +1.0 |
| 2026-11 | 43 | +3,252 | +2.5 |
| 2026-12 | 29 | +6,136 | +5.7 |

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"tp": 1.5} | 658 | -10,433 | 100% | C:\claude\botterter\state\fx\gold\runs\g202612220747121ee2\gold_g202612220747121ee2.htm |
| 1 | {"tp": 1.0} | 688 | -1,250 | 100% | C:\claude\botterter\state\fx\gold\runs\g20261222074712e9e7\gold_g20261222074712e9e7.htm |
