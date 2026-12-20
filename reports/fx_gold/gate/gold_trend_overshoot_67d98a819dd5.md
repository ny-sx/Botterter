# GOLD gate: gold_trend_overshoot v67d98a819dd5 — FAIL

- job 1, family gold_reversion, M15, grid 4 points
- window 2025-01-01 .. 2026-12-20; holdout from 2026-07-13; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits 6282b1145218, framework 67d98a819dd5/69b34c0a7f4d
- data: GOLD# 2025-01-01 .. 2026-12-20 (XM's real ticks)

| check | ok | detail |
|---|---|---|
| history | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | the trade logs match the tester's own figures |
| oos_net | yes | walk-forward out of sample +75,672 JPY > 0 (258 trades) |
| costs_stressed | yes | one more spread round trip per trade: +66,299 JPY > 0 |
| window_consistency | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | yes | 258 trades >= 200 |
| deflated_sharpe | yes | DSR 0.937 >= 0.5 (N=4 = grid 4 + earlier GOLD trials in the family 0 + earlier versions 0) |
| holdout | NO | holdout from 2026-07-13 at the params chosen before it: -4,579 JPY > 0, 104 trades >= 50 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-03-21 .. 2025-06-06 | {"k": 2.0, "rr": 1.5, "trend": 1.0} | 40 | +14.05% |
| 2025-06-09 .. 2025-08-26 | {"k": 2.0, "rr": 1.5, "trend": 0.0} | 46 | -6.59% |
| 2025-08-27 .. 2025-11-12 | {"k": 2.0, "rr": 1.5, "trend": 0.0} | 55 | +27.67% |
| 2025-11-13 .. 2026-02-03 | {"k": 2.0, "rr": 1.0, "trend": 0.0} | 42 | +20.52% |
| 2026-02-04 .. 2026-04-22 | {"k": 2.0, "rr": 1.5, "trend": 0.0} | 35 | +9.70% |
| 2026-04-23 .. 2026-07-10 | {"k": 2.0, "rr": 1.5, "trend": 0.0} | 40 | +12.51% |

- chosen params (before the holdout; the forward host trades these): {"k": 2.0, "rr": 1.0, "trend": 0.0}
- out of sample: +17.7 R, max drawdown -21.1 R / -19,072 JPY, annualised Sharpe 1.99, 0.76 trades per day
- entry vs the signal's mid in the tester: 0.0927316293929788 (price units)

## Chosen point over the whole window
- trades: 417  win rate 51%  average hold 30 min
- net: +75,404 JPY (+75.40% of 100,000), +12.3 R, profit factor 1.35
- max drawdown: -13,927 JPY (-13.93%), -21.7 R
- exits: tp 204, sl 188, time 21, news 4

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 219 | +30,316 | +1.5 |
| 2026 | 198 | +45,088 | +10.7 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 21 | +557 | +0.4 |
| 3 | 52 | -6,836 | -9.0 |
| 4 | 31 | +1,323 | -1.8 |
| 5 | 19 | -3,563 | -3.9 |
| 6 | 13 | -483 | -2.7 |
| 7 | 16 | -6,347 | -4.3 |
| 8 | 35 | +103 | +0.1 |
| 9 | 38 | +8,018 | +6.3 |
| 10 | 24 | +3,454 | -0.1 |
| 11 | 18 | -5,180 | -6.0 |
| 12 | 14 | +9,645 | +8.5 |
| 13 | 10 | +15,444 | +0.5 |
| 14 | 17 | +55 | +0.5 |
| 15 | 27 | +9,149 | -1.1 |
| 16 | 27 | +17,391 | +10.2 |
| 17 | 23 | +18,186 | +9.6 |
| 18 | 13 | -8 | -0.7 |
| 19 | 3 | +761 | -1.1 |
| 20 | 8 | +2,495 | +0.9 |
| 21 | 7 | +10,191 | +5.0 |
| 22 | 1 | +1,049 | +1.0 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 14 | -1,284 | -2.0 |
| 2025-02 | 10 | -1,750 | -2.3 |
| 2025-03 | 15 | +1,948 | +4.2 |
| 2025-04 | 24 | +6,125 | +2.6 |
| 2025-05 | 26 | +2,786 | +1.3 |
| 2025-06 | 18 | -1,141 | -2.0 |
| 2025-07 | 15 | -3,506 | -6.2 |
| 2025-08 | 18 | -3,004 | -6.1 |
| 2025-09 | 15 | -781 | -1.4 |
| 2025-10 | 30 | +26,535 | +11.7 |
| 2025-11 | 15 | +3,402 | +1.8 |
| 2025-12 | 19 | +986 | -0.1 |
| 2026-01 | 14 | +3,779 | +2.2 |
| 2026-02 | 10 | +7,112 | +1.9 |
| 2026-03 | 22 | +24,465 | +5.2 |
| 2026-04 | 15 | +4,467 | +0.8 |
| 2026-05 | 13 | +5,255 | +2.8 |
| 2026-06 | 14 | +6,177 | +4.1 |
| 2026-07 | 20 | -4,175 | -2.7 |
| 2026-08 | 26 | +2,734 | +2.3 |
| 2026-09 | 18 | +5,961 | +3.8 |
| 2026-10 | 18 | -5,223 | -5.8 |
| 2026-11 | 21 | -5,252 | -3.3 |
| 2026-12 | 7 | -212 | -0.6 |

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"k": 2.0, "rr": 1.0, "trend": 0.0} | 417 | +75,404 | 100% | C:\claude\botterter\state\fx\gold\runs\g202612201615473d16\gold_g202612201615473d16.htm |
| 1 | {"k": 2.0, "rr": 1.0, "trend": 1.0} | 307 | +64,929 | 100% | C:\claude\botterter\state\fx\gold\runs\g20261220161547c499\gold_g20261220161547c499.htm |
| 2 | {"k": 2.0, "rr": 1.5, "trend": 0.0} | 411 | +97,362 | 100% | C:\claude\botterter\state\fx\gold\runs\g2026122016154767bd\gold_g2026122016154767bd.htm |
| 3 | {"k": 2.0, "rr": 1.5, "trend": 1.0} | 304 | +83,817 | 100% | C:\claude\botterter\state\fx\gold\runs\g20261220161547018a\gold_g20261220161547018a.htm |
