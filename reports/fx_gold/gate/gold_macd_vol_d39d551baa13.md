# GOLD gate: gold_macd_vol vd39d551baa13 — FAIL

- job 11, family gold_trend, M15, grid 2 points
- window 2025-01-01 .. 2026-12-22; holdout from 2026-09-23; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits fe020991059d, framework d39d551baa13/f58531bd1b95
- data: GOLD# 2025-01-01 .. 2026-12-22 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +45,826 JPY > 0 (379 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +31,737 JPY > 0 |
| window_consistency | shown only | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 379 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.309 >= 0.5 (N=8 = grid 2 + earlier GOLD trials in the family 6 + earlier versions 0) |
| holdout | yes | NO | holdout from 2026-09-23 at the params chosen before it: -712 JPY > 0, 63 trades >= 50 |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-27): +11,895 JPY > 0 (135 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +8,882 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-01 .. 2025-06-27 | {"sl": 1.5, "vol": 1.2} | 69 | +11.43% |
| 2025-06-30 .. 2025-09-25 | {"sl": 1.0, "vol": 1.2} | 68 | -2.78% |
| 2025-09-26 .. 2025-12-24 | {"sl": 1.5, "vol": 1.2} | 52 | +5.17% |
| 2025-12-26 .. 2026-03-26 | {"sl": 1.0, "vol": 1.2} | 55 | +11.30% |
| 2026-03-27 .. 2026-06-24 | {"sl": 1.5, "vol": 1.2} | 60 | +1.88% |
| 2026-06-25 .. 2026-09-22 | {"sl": 1.0, "vol": 1.2} | 75 | +10.02% |

- chosen params (before the holdout; the forward host trades these): {"sl": 1.0, "vol": 1.2}
- out of sample: +24.8 R, max drawdown -22.2 R / -37,559 JPY, annualised Sharpe 0.79, 0.99 trades per day
- entry vs the signal's mid in the tester: 0.13792207792209324 (price units)

## Chosen point over the whole window
- trades: 525  win rate 42%  average hold 69 min
- net: +63,170 JPY (+63.17% of 100,000), +47.0 R, profit factor 1.18
- max drawdown: -37,559 JPY (-37.56%), -18.3 R
- exits: sl 270, tp 139, time 66, news 38, friday 6, account_daily_loss 4, eod 2

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 273 | +25,828 | +18.5 |
| 2026 | 252 | +37,342 | +28.5 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 7 | +10,998 | +3.9 |
| 3 | 40 | +1,591 | +4.0 |
| 4 | 49 | +2,280 | +6.0 |
| 5 | 24 | -965 | +1.4 |
| 6 | 5 | -5,838 | -5.0 |
| 7 | 6 | +6,049 | +6.9 |
| 8 | 19 | +16,654 | +11.0 |
| 9 | 21 | -10,772 | -11.3 |
| 10 | 25 | +8,633 | +11.6 |
| 11 | 19 | -5,376 | -5.2 |
| 12 | 8 | -733 | -2.8 |
| 13 | 8 | +5,022 | +1.9 |
| 14 | 16 | -1,411 | +3.1 |
| 15 | 43 | -187 | +1.2 |
| 16 | 67 | +24,856 | +11.6 |
| 17 | 57 | -12,489 | -5.7 |
| 18 | 63 | +14,794 | +3.7 |
| 19 | 29 | -7,535 | +1.1 |
| 20 | 10 | +17,627 | +9.7 |
| 21 | 8 | +1,063 | +1.1 |
| 22 | 1 | -1,091 | -1.1 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 27 | -854 | -4.8 |
| 2025-02 | 20 | +1,157 | +3.2 |
| 2025-03 | 29 | -7 | +3.9 |
| 2025-04 | 26 | +850 | +0.4 |
| 2025-05 | 24 | +11,606 | +11.7 |
| 2025-06 | 21 | +1,609 | +1.3 |
| 2025-07 | 17 | -970 | -3.3 |
| 2025-08 | 32 | -4,264 | -6.3 |
| 2025-09 | 22 | +4,099 | +3.6 |
| 2025-10 | 19 | +2,969 | +3.3 |
| 2025-11 | 19 | +5,390 | +4.7 |
| 2025-12 | 17 | +4,243 | +0.9 |
| 2026-01 | 23 | -24,692 | -11.8 |
| 2026-02 | 17 | +492 | +3.7 |
| 2026-03 | 14 | +35,216 | +12.8 |
| 2026-04 | 17 | +8,782 | +6.5 |
| 2026-05 | 24 | +11,771 | +6.1 |
| 2026-06 | 23 | -6,966 | -3.0 |
| 2026-07 | 22 | -4,342 | -3.6 |
| 2026-08 | 28 | +17,578 | +12.3 |
| 2026-09 | 28 | -7,350 | -3.8 |
| 2026-10 | 24 | +7,954 | +6.5 |
| 2026-11 | 19 | -9,607 | -4.1 |
| 2026-12 | 13 | +8,506 | +6.9 |

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"sl": 1.5, "vol": 1.2} | 507 | +61,666 | 100% | C:\claude\botterter\state\fx\gold\runs\g202612221100490bb6\gold_g202612221100490bb6.htm |
| 1 | {"sl": 1.0, "vol": 1.2} | 525 | +63,170 | 100% | C:\claude\botterter\state\fx\gold\runs\g20261222110049c3f2\gold_g20261222110049c3f2.htm |
