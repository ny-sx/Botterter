# GOLD gate: gold_week_stretch v72dbded6764f — PASS

- job 24, family gold_trend, M15, grid 2 points
- window 2025-01-01 .. 2026-12-24; holdout from 2026-09-25; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 8bc8afcb1875, framework 72dbded6764f/e9b9ad46bd9a
- data: GOLD# 2025-01-01 .. 2026-12-24 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +126,957 JPY > 0 (356 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +113,825 JPY > 0 |
| window_consistency | shown only | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 356 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.285 >= 0.5 (N=14 = grid 2 + earlier GOLD trials in the family 12 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-25: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-30): +57,527 JPY and +16.7 R > 0 (107 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +56,657 JPY and +15.6 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"be": 0.0} | 64 | +0.69% |
| 2025-07-01 .. 2025-09-26 | {"be": 0.0} | 62 | +9.50% |
| 2025-09-29 .. 2025-12-26 | {"be": 75.0} | 65 | +18.87% |
| 2025-12-29 .. 2026-03-27 | {"be": 75.0} | 58 | -8.84% |
| 2026-03-30 .. 2026-06-25 | {"be": 0.0} | 55 | +12.31% |
| 2026-06-26 .. 2026-09-24 | {"be": 0.0} | 52 | +6.87% |

- chosen params (before the holdout; the forward host trades these): {"be": 0.0}
- out of sample: +60.6 R, max drawdown -10.3 R / -92,880 JPY, annualised Sharpe 0.96, 0.92 trades per day
- entry vs the signal's mid in the tester: 0.13048780487803768 (price units)

## Chosen point before the holdout
- trades: 410  win rate 47%  average hold 489 min
- net: +162,122 JPY (+54.04% of 300,000), +80.2 R, profit factor 1.21
- max drawdown: -91,201 JPY (-30.40%), -10.3 R
- exits: sl 168, news 123, tp 62, friday 27, time 23, eod 7

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 250 | +118,476 | +56.0 |
| 2026 | 160 | +43,646 | +24.2 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 27 | +37,976 | +17.7 |
| 3 | 32 | -3,969 | +3.2 |
| 4 | 27 | -2,179 | +4.6 |
| 5 | 23 | +23,823 | +10.4 |
| 6 | 11 | +6,449 | +3.6 |
| 7 | 6 | +21,960 | +2.4 |
| 8 | 13 | -11,081 | +0.2 |
| 9 | 16 | +14,056 | +3.3 |
| 10 | 11 | +28,712 | +2.8 |
| 11 | 15 | +11,367 | +3.7 |
| 12 | 5 | +272 | +0.2 |
| 13 | 11 | +3,209 | +1.7 |
| 14 | 5 | -9,821 | -2.8 |
| 15 | 13 | -19,070 | -0.0 |
| 16 | 42 | +9,008 | +11.1 |
| 17 | 57 | +48,518 | +13.0 |
| 18 | 37 | -58,733 | -5.7 |
| 19 | 24 | +25,845 | +6.1 |
| 20 | 14 | +5,522 | +0.7 |
| 21 | 19 | +9,984 | +1.2 |
| 22 | 2 | +20,274 | +2.7 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 21 | +7,127 | +4.6 |
| 2025-02 | 17 | +17,964 | +9.6 |
| 2025-03 | 17 | +6,818 | +4.8 |
| 2025-04 | 22 | +5,078 | +1.3 |
| 2025-05 | 19 | -788 | +0.2 |
| 2025-06 | 24 | +107 | +0.6 |
| 2025-07 | 20 | +5,235 | +5.2 |
| 2025-08 | 25 | -6,195 | -3.3 |
| 2025-09 | 20 | +31,204 | +14.3 |
| 2025-10 | 27 | +26,079 | +11.2 |
| 2025-11 | 16 | +2,212 | +0.4 |
| 2025-12 | 22 | +23,635 | +7.1 |
| 2026-01 | 22 | +16,021 | +6.9 |
| 2026-02 | 13 | -8,638 | +1.3 |
| 2026-03 | 21 | -44,123 | -3.1 |
| 2026-04 | 21 | -6,595 | +0.9 |
| 2026-05 | 17 | +14,713 | +3.4 |
| 2026-06 | 15 | +45,354 | +9.6 |
| 2026-07 | 18 | -12,139 | -2.4 |
| 2026-08 | 22 | +18,716 | +3.5 |
| 2026-09 | 11 | +20,337 | +4.0 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"be": 0.0} | 410 | +162,122 | 100% | (not shown) |
| 1 | {"be": 75.0} | 414 | +159,220 | 100% | (not shown) |
