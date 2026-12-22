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
| holdout | yes | yes | holdout from 2026-09-23 at the params chosen before it: +14,777 JPY > 0, 72 trades >= 50 |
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

## Chosen point over the whole window
- trades: 603  win rate 51%  average hold 99 min
- net: +100,568 JPY (+100.57% of 100,000), +60.6 R, profit factor 1.22
- max drawdown: -23,082 JPY (-23.08%), -12.3 R
- exits: sl 219, tp 196, time 113, news 59, friday 7, eod 5, account_daily_loss 4

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 339 | +38,525 | +26.7 |
| 2026 | 264 | +62,043 | +33.9 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 5 | +4,430 | +2.8 |
| 3 | 47 | +19,280 | +11.5 |
| 4 | 66 | +3,068 | -0.6 |
| 5 | 30 | -1,514 | +4.8 |
| 6 | 8 | +2,135 | +1.4 |
| 7 | 7 | +3,121 | +2.1 |
| 8 | 24 | +1,133 | +0.7 |
| 9 | 23 | -6,341 | -4.4 |
| 10 | 26 | -4,478 | +3.2 |
| 11 | 23 | +3,541 | -1.5 |
| 12 | 7 | +11,690 | +4.7 |
| 13 | 10 | -1,398 | +0.1 |
| 14 | 17 | -7,460 | +0.6 |
| 15 | 66 | +13,759 | +0.5 |
| 16 | 81 | +34,477 | +16.6 |
| 17 | 59 | +13,755 | +8.0 |
| 18 | 52 | +13,990 | +8.0 |
| 19 | 24 | -23,380 | -2.3 |
| 20 | 20 | +17,583 | +2.6 |
| 21 | 6 | +1,668 | +1.4 |
| 22 | 2 | +1,509 | +0.3 |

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
| 2026-09 | 23 | -14,232 | -5.6 |
| 2026-10 | 28 | +13,254 | +6.7 |
| 2026-11 | 22 | +4,586 | +3.3 |
| 2026-12 | 18 | +1,556 | +0.9 |

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"sl": 1.5, "vol": 1.2} | 603 | +100,568 | 100% | C:\claude\botterter\state\fx\gold\runs\g20261222103452a8f8\gold_g20261222103452a8f8.htm |
| 1 | {"sl": 1.0, "vol": 1.2} | 615 | +84,936 | 100% | C:\claude\botterter\state\fx\gold\runs\g202612221034521af6\gold_g202612221034521af6.htm |
