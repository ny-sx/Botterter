# GOLD gate: gold_psar_vol v43be4c596297 — PASS

- job 10, family gold_trend, M15, grid 2 points
- window 2025-01-01 .. 2026-12-22; holdout from 2026-09-23; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits fe020991059d, framework 43be4c596297/f58531bd1b95
- data: GOLD# 2025-01-01 .. 2026-12-22 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +85,542 JPY > 0 (436 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +69,491 JPY > 0 |
| window_consistency | shown only | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 436 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.576 >= 0.5 (N=8 = grid 2 + earlier GOLD trials in the family 6 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-23: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-27): +48,125 JPY > 0 (142 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +41,330 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-01 .. 2025-06-27 | {"sl": 1.5, "vol": 1.2} | 90 | -0.24% |
| 2025-06-30 .. 2025-09-25 | {"sl": 1.5, "vol": 1.2} | 79 | +7.23% |
| 2025-09-26 .. 2025-12-24 | {"sl": 1.5, "vol": 1.2} | 70 | +23.33% |
| 2025-12-26 .. 2026-03-26 | {"sl": 1.5, "vol": 1.2} | 55 | +2.03% |
| 2026-03-27 .. 2026-06-24 | {"sl": 1.5, "vol": 1.2} | 70 | +34.01% |
| 2026-06-25 .. 2026-09-22 | {"sl": 1.5, "vol": 1.2} | 72 | +14.11% |

- chosen params (before the holdout; the forward host trades these): {"sl": 1.5, "vol": 1.2}
- out of sample: +47.6 R, max drawdown -10.3 R / -23,082 JPY, annualised Sharpe 1.33, 1.14 trades per day
- entry vs the signal's mid in the tester: 0.148258003766503 (price units)

## Chosen point before the holdout
- trades: 531  win rate 51%  average hold 104 min
- net: +85,791 JPY (+85.79% of 100,000), +51.9 R, profit factor 1.22
- max drawdown: -23,082 JPY (-23.08%), -12.3 R
- exits: sl 190, tp 170, time 102, news 54, friday 6, eod 5, account_daily_loss 4

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 339 | +38,525 | +26.7 |
| 2026 | 192 | +47,266 | +25.2 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 2 | +5,649 | +3.4 |
| 3 | 40 | +14,027 | +8.2 |
| 4 | 62 | +7,802 | +1.8 |
| 5 | 26 | +7,002 | +8.5 |
| 6 | 6 | -2,288 | -1.3 |
| 7 | 5 | +3,001 | +1.8 |
| 8 | 19 | +2,694 | +1.1 |
| 9 | 21 | -3,286 | -2.4 |
| 10 | 25 | -2,963 | +4.2 |
| 11 | 22 | +1,540 | -2.9 |
| 12 | 6 | +7,886 | +3.4 |
| 13 | 10 | -1,398 | +0.1 |
| 14 | 17 | -7,460 | +0.6 |
| 15 | 56 | +11,688 | -0.9 |
| 16 | 69 | +21,589 | +9.6 |
| 17 | 53 | +7,522 | +5.7 |
| 18 | 46 | +13,458 | +8.8 |
| 19 | 23 | -19,365 | -1.3 |
| 20 | 18 | +19,502 | +3.5 |
| 21 | 5 | -809 | +0.0 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 29 | +2,484 | +5.2 |
| 2025-02 | 30 | +1,282 | +0.4 |
| 2025-03 | 36 | -3,517 | -1.2 |
| 2025-04 | 32 | -2,550 | -3.5 |
| 2025-05 | 32 | -1,266 | -2.0 |
| 2025-06 | 26 | +4,547 | +4.5 |
| 2025-07 | 26 | -2,046 | -1.6 |
| 2025-08 | 33 | -873 | -0.1 |
| 2025-09 | 24 | +11,127 | +8.1 |
| 2025-10 | 26 | +3,907 | +4.4 |
| 2025-11 | 21 | +2,913 | +2.2 |
| 2025-12 | 24 | +22,517 | +10.4 |
| 2026-01 | 23 | -18,006 | -2.6 |
| 2026-02 | 13 | +7,259 | +4.2 |
| 2026-03 | 17 | +457 | +2.0 |
| 2026-04 | 21 | +15,521 | +7.0 |
| 2026-05 | 22 | +29,202 | +9.6 |
| 2026-06 | 27 | -3,738 | -1.9 |
| 2026-07 | 22 | +5,523 | +0.0 |
| 2026-08 | 28 | +20,661 | +10.3 |
| 2026-09 | 19 | -9,613 | -3.4 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"sl": 1.5, "vol": 1.2} | 531 | +85,791 | 100% | (not shown) |
| 1 | {"sl": 1.0, "vol": 1.2} | 542 | +65,580 | 100% | (not shown) |
