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
| holdout | yes | yes | holdout from 2026-09-23: its figures are not shown to research runs |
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

## Chosen point before the holdout
- trades: 589  win rate 59%  average hold 11 min
- net: -6,660 JPY (-6.66% of 100,000), -6.2 R, profit factor 0.97
- max drawdown: -19,993 JPY (-19.99%), -22.9 R
- exits: tp 344, sl 231, time 9, news 4, account_daily_loss 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 248 | -8,648 | -11.1 |
| 2026 | 341 | +1,988 | +4.9 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 27 | -1,588 | -1.9 |
| 3 | 52 | +3,898 | -0.4 |
| 4 | 13 | -5,529 | -5.0 |
| 5 | 9 | +2,362 | +1.6 |
| 6 | 16 | +2,597 | +0.6 |
| 7 | 75 | -13,613 | -9.4 |
| 8 | 66 | -1,636 | -0.1 |
| 9 | 31 | +9,206 | +9.3 |
| 10 | 24 | +2,877 | +2.3 |
| 11 | 29 | -7,226 | -4.3 |
| 12 | 32 | +4,066 | +5.3 |
| 13 | 45 | +3,029 | +0.0 |
| 14 | 61 | +2,897 | +1.1 |
| 15 | 33 | -7,773 | -8.8 |
| 16 | 6 | -1,807 | -1.0 |
| 17 | 2 | -991 | -1.2 |
| 18 | 1 | -3,319 | -1.0 |
| 19 | 10 | -742 | -0.7 |
| 20 | 23 | +6,010 | +5.8 |
| 21 | 31 | +314 | +1.5 |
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
| 2026-09 | 24 | +3,062 | +2.5 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"tp": 1.5} | 563 | -18,679 | 100% | (not shown) |
| 1 | {"tp": 1.0} | 589 | -6,660 | 100% | (not shown) |
