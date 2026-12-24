# GOLD gate: gold_asia_follow v925b676e105a — PASS

- job 21, family gold_session, M15, grid 2 points
- window 2025-01-01 .. 2026-12-23; holdout from 2026-09-24; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 8bc8afcb1875, framework 925b676e105a/828a58aeae80
- data: GOLD# 2025-01-01 .. 2026-12-23 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +116,635 JPY > 0 (317 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +105,064 JPY > 0 |
| window_consistency | shown only | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 317 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.502 >= 0.5 (N=8 = grid 2 + earlier GOLD trials in the family 6 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-24: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-30): +48,630 JPY and +14.1 R > 0 (109 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +45,078 JPY and +12.9 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"k": 0.5} | 58 | +2.78% |
| 2025-07-01 .. 2025-09-26 | {"k": 0.5} | 51 | +5.63% |
| 2025-09-29 .. 2025-12-26 | {"k": 0.5} | 49 | -0.97% |
| 2025-12-29 .. 2026-03-27 | {"k": 0.5} | 50 | +13.35% |
| 2026-03-30 .. 2026-06-25 | {"k": 0.5} | 55 | +8.41% |
| 2026-06-26 .. 2026-09-23 | {"k": 0.5} | 54 | +7.80% |

- chosen params (before the holdout; the forward host trades these): {"k": 0.5}
- out of sample: +37.4 R, max drawdown -8.0 R / -36,136 JPY, annualised Sharpe 1.19, 0.83 trades per day
- entry vs the signal's mid in the tester: 0.16738419618525222 (price units)

## Chosen point before the holdout
- trades: 367  win rate 49%  average hold 309 min
- net: +132,730 JPY (+44.24% of 300,000), +51.1 R, profit factor 1.27
- max drawdown: -36,136 JPY (-12.05%), -8.0 R
- exits: news 152, sl 115, tp 50, time 49, account_daily_loss 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 210 | +53,069 | +29.6 |
| 2026 | 157 | +79,661 | +21.5 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 10 | 367 | +132,730 | +51.1 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 18 | +7,490 | +7.1 |
| 2025-02 | 14 | -42 | +0.5 |
| 2025-03 | 17 | +9,257 | +6.5 |
| 2025-04 | 21 | +10,293 | +3.6 |
| 2025-05 | 20 | +954 | +0.7 |
| 2025-06 | 18 | -2,894 | -2.8 |
| 2025-07 | 17 | +8,657 | +5.8 |
| 2025-08 | 15 | +330 | -0.5 |
| 2025-09 | 21 | +7,234 | +4.2 |
| 2025-10 | 13 | +7,754 | +3.0 |
| 2025-11 | 17 | -25,081 | -7.2 |
| 2025-12 | 19 | +29,117 | +8.7 |
| 2026-01 | 17 | -2,368 | -1.0 |
| 2026-02 | 17 | +22,974 | +4.8 |
| 2026-03 | 16 | +11,771 | +3.9 |
| 2026-04 | 18 | -11,644 | -2.9 |
| 2026-05 | 18 | +33,749 | +9.1 |
| 2026-06 | 18 | +183 | +0.5 |
| 2026-07 | 21 | +1,108 | +1.5 |
| 2026-08 | 18 | +11,432 | +3.0 |
| 2026-09 | 14 | +12,456 | +2.6 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"k": 0.5} | 367 | +132,730 | 100% | (not shown) |
| 1 | {"k": 0.0} | 441 | +134,772 | 100% | (not shown) |
