# GOLD gate: gold_level_break_vol ve4e0663e629b — PASS

- job 6, family gold_breakout, M5, grid 2 points
- window 2025-01-01 .. 2026-12-21; holdout from 2026-09-22; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits 6282b1145218, framework e4e0663e629b/69b34c0a7f4d
- data: GOLD# 2025-01-01 .. 2026-12-21 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +119,663 JPY > 0 (562 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +98,334 JPY > 0 |
| window_consistency | shown only | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 562 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.857 >= 0.5 (N=9 = grid 2 + earlier GOLD trials in the family 6 + earlier versions 1) |
| holdout | yes | yes | holdout from 2026-09-22 at the params chosen before it: +24,578 JPY > 0, 96 trades >= 50 |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-26): +44,467 JPY > 0 (201 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +31,606 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-01 .. 2025-06-27 | {"vol": 1.5} | 101 | +34.24% |
| 2025-06-30 .. 2025-09-25 | {"vol": 1.5} | 84 | +4.44% |
| 2025-09-26 .. 2025-12-23 | {"vol": 1.5} | 89 | +6.74% |
| 2025-12-24 .. 2026-03-25 | {"vol": 1.5} | 87 | +38.90% |
| 2026-03-26 .. 2026-06-23 | {"vol": 1.5} | 105 | +48.45% |
| 2026-06-24 .. 2026-09-21 | {"vol": 1.5} | 96 | -3.99% |

- chosen params (before the holdout; the forward host trades these): {"vol": 1.5}
- out of sample: +80.6 R, max drawdown -12.8 R / -22,886 JPY, annualised Sharpe 2.06, 1.47 trades per day
- entry vs the signal's mid in the tester: 0.12185847589425 (price units)

## Chosen point over the whole window
- trades: 739  win rate 51%  average hold 34 min
- net: +153,491 JPY (+153.49% of 100,000), +114.3 R, profit factor 1.31
- max drawdown: -22,886 JPY (-22.89%), -12.8 R
- exits: sl 331, tp 312, time 57, news 39

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 360 | +55,975 | +63.6 |
| 2026 | 379 | +97,516 | +50.7 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 11 | +2,411 | +3.4 |
| 3 | 83 | -13,859 | -15.0 |
| 4 | 77 | +4,142 | +9.6 |
| 5 | 25 | +17,144 | +9.8 |
| 6 | 8 | -175 | -1.1 |
| 7 | 14 | -3,294 | -1.9 |
| 8 | 24 | +9,697 | +7.7 |
| 9 | 18 | +5,997 | +2.8 |
| 10 | 15 | -6,038 | -3.0 |
| 11 | 25 | -2,302 | -1.6 |
| 12 | 12 | +9,855 | +6.6 |
| 13 | 11 | -935 | +0.5 |
| 14 | 19 | +5,080 | +0.2 |
| 15 | 63 | +24,836 | +29.1 |
| 16 | 120 | +7,631 | +11.7 |
| 17 | 112 | +71,327 | +35.3 |
| 18 | 50 | +21,137 | +16.7 |
| 19 | 19 | -18,624 | -5.8 |
| 20 | 13 | -2,200 | -0.5 |
| 21 | 16 | +15,889 | +6.9 |
| 22 | 4 | +5,772 | +2.9 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 26 | +2,858 | +5.2 |
| 2025-02 | 33 | +436 | +3.4 |
| 2025-03 | 22 | +5,956 | +9.9 |
| 2025-04 | 33 | +21,512 | +17.2 |
| 2025-05 | 36 | +6,302 | +11.0 |
| 2025-06 | 32 | +2,468 | +3.6 |
| 2025-07 | 21 | +17 | +0.6 |
| 2025-08 | 35 | +560 | +0.7 |
| 2025-09 | 33 | +3,757 | +5.7 |
| 2025-10 | 32 | +12,796 | +8.8 |
| 2025-11 | 25 | -3,168 | +0.8 |
| 2025-12 | 32 | +2,481 | -3.4 |
| 2026-01 | 31 | -3,667 | -0.4 |
| 2026-02 | 24 | +16,987 | +8.7 |
| 2026-03 | 34 | +38,163 | +17.8 |
| 2026-04 | 26 | +5,559 | +5.0 |
| 2026-05 | 42 | +5,957 | +3.1 |
| 2026-06 | 35 | +14,690 | +4.0 |
| 2026-07 | 32 | -5,438 | +0.0 |
| 2026-08 | 36 | -8,762 | -6.2 |
| 2026-09 | 30 | +10,120 | +3.7 |
| 2026-10 | 35 | +16,374 | +11.2 |
| 2026-11 | 29 | +17,370 | +10.3 |
| 2026-12 | 25 | -9,837 | -6.5 |

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"vol": 1.5} | 739 | +153,491 | 100% | C:\claude\botterter\state\fx\gold\runs\g202612211630509b2f\gold_g202612211630509b2f.htm |
| 1 | {"vol": 2.0} | 268 | +72,214 | 100% | C:\claude\botterter\state\fx\gold\runs\g20261221163050e327\gold_g20261221163050e327.htm |
