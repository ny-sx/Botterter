# GOLD gate: gold_trend_extension vbf77890c29a1 — FAIL

- job 2, family gold_trend, M15, grid 4 points
- window 2025-01-01 .. 2026-12-21; holdout from 2026-07-13; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits 6282b1145218, framework bf77890c29a1/69b34c0a7f4d
- data: GOLD# 2025-01-01 .. 2026-12-21 (XM's real ticks)

| check | ok | detail |
|---|---|---|
| history | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | the trade logs match the tester's own figures |
| oos_net | yes | walk-forward out of sample +44,024 JPY > 0 (506 trades) |
| costs_stressed | yes | one more spread round trip per trade: +26,346 JPY > 0 |
| window_consistency | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | yes | 506 trades >= 200 |
| deflated_sharpe | NO | DSR 0.446 >= 0.5 (N=4 = grid 4 + earlier GOLD trials in the family 0 + earlier versions 0) |
| holdout | NO | holdout from 2026-07-13 at the params chosen before it: -39,839 JPY > 0, 232 trades >= 50 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-03-21 .. 2025-06-06 | {"k": 1.75, "trend": 1.0} | 79 | +9.36% |
| 2025-06-09 .. 2025-08-26 | {"k": 2.0, "trend": 0.0} | 100 | +1.27% |
| 2025-08-27 .. 2025-11-12 | {"k": 1.75, "trend": 0.0} | 138 | +39.84% |
| 2025-11-13 .. 2026-02-03 | {"k": 2.0, "trend": 1.0} | 59 | -8.04% |
| 2026-02-04 .. 2026-04-22 | {"k": 1.75, "trend": 1.0} | 61 | +6.07% |
| 2026-04-23 .. 2026-07-10 | {"k": 2.0, "trend": 1.0} | 69 | -8.07% |

- chosen params (before the holdout; the forward host trades these): {"k": 2.0, "trend": 0.0}
- out of sample: +51.4 R, max drawdown -12.9 R / -31,815 JPY, annualised Sharpe 0.79, 1.49 trades per day
- entry vs the signal's mid in the tester: 0.13580689655168593 (price units)

## Chosen point over the whole window
- trades: 957  win rate 47%  average hold 82 min
- net: +78,419 JPY (+78.42% of 100,000), +44.3 R, profit factor 1.10
- max drawdown: -62,409 JPY (-62.41%), -27.7 R
- exits: sl 445, tp 356, time 70, news 46, eod 28, friday 10, account_daily_loss 2

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 509 | +30,352 | +37.5 |
| 2026 | 448 | +48,067 | +6.8 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 60 | -1,358 | +0.9 |
| 3 | 75 | +9,562 | +7.0 |
| 4 | 70 | +20,492 | +3.0 |
| 5 | 53 | -856 | +7.4 |
| 6 | 30 | +14,503 | +14.5 |
| 7 | 35 | +20,143 | +7.8 |
| 8 | 57 | +14,045 | +10.2 |
| 9 | 61 | +17,141 | +8.2 |
| 10 | 50 | -3,714 | -3.7 |
| 11 | 54 | -11,181 | -2.7 |
| 12 | 34 | -2,465 | +0.3 |
| 13 | 28 | -2,754 | -4.3 |
| 14 | 46 | -3,375 | -5.7 |
| 15 | 45 | +7,304 | +3.7 |
| 16 | 84 | -12,095 | -2.0 |
| 17 | 61 | -4,562 | -2.2 |
| 18 | 34 | +2,919 | +2.7 |
| 19 | 24 | +12,387 | +2.1 |
| 20 | 18 | -10,447 | -6.3 |
| 21 | 29 | +1,983 | +1.4 |
| 22 | 9 | +10,747 | +1.9 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 44 | +178 | +1.3 |
| 2025-02 | 54 | -1,560 | -3.8 |
| 2025-03 | 41 | +4,074 | +3.3 |
| 2025-04 | 40 | +11,145 | +6.6 |
| 2025-05 | 38 | +20,491 | +13.3 |
| 2025-06 | 40 | -7,310 | -4.5 |
| 2025-07 | 43 | +9,777 | +10.8 |
| 2025-08 | 32 | +3,131 | +3.8 |
| 2025-09 | 55 | +7,262 | +7.6 |
| 2025-10 | 43 | +2,749 | +3.1 |
| 2025-11 | 36 | -8,244 | -1.7 |
| 2025-12 | 43 | -11,341 | -2.3 |
| 2026-01 | 29 | +47,777 | +3.1 |
| 2026-02 | 23 | +11,540 | +5.6 |
| 2026-03 | 31 | +30,613 | +9.8 |
| 2026-04 | 38 | -4,456 | +0.3 |
| 2026-05 | 32 | -200 | +0.2 |
| 2026-06 | 48 | +4,792 | +3.7 |
| 2026-07 | 45 | -145 | +4.0 |
| 2026-08 | 42 | -19,395 | -6.9 |
| 2026-09 | 43 | -8,784 | -4.0 |
| 2026-10 | 49 | -13,845 | -9.8 |
| 2026-11 | 43 | +4,559 | +5.4 |
| 2026-12 | 25 | -4,389 | -4.6 |

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"k": 1.75, "trend": 0.0} | 1147 | +53,746 | 100% | C:\claude\botterter\state\fx\gold\runs\g202612210500486c34\gold_g202612210500486c34.htm |
| 1 | {"k": 1.75, "trend": 1.0} | 720 | +57,816 | 100% | C:\claude\botterter\state\fx\gold\runs\g20261221050048c716\gold_g20261221050048c716.htm |
| 2 | {"k": 2.0, "trend": 0.0} | 957 | +78,419 | 100% | C:\claude\botterter\state\fx\gold\runs\g20261221050048ab52\gold_g20261221050048ab52.htm |
| 3 | {"k": 2.0, "trend": 1.0} | 618 | +52,910 | 100% | C:\claude\botterter\state\fx\gold\runs\g202612210500483b7c\gold_g202612210500483b7c.htm |
