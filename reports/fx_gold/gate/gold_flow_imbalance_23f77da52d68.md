# GOLD gate: gold_flow_imbalance v23f77da52d68 — FAIL

- job 13, family gold_other, M15, grid 2 points
- window 2025-01-01 .. 2026-12-22; holdout from 2026-09-23; real ticks, delay 250 ms, fixed 0.01 lots, deposit 100,000 JPY
- risk limits fe020991059d, framework 23f77da52d68/f58531bd1b95
- data: GOLD# 2025-01-01 .. 2026-12-22 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +48,277 JPY > 0 (880 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +15,527 JPY > 0 |
| window_consistency | shown only | NO | 3 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 880 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.583 >= 0.5 (N=2 = grid 2 + earlier GOLD trials in the family 0 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-23: its figures are not shown to research runs |
| recent_windows | yes | NO | the newest 2 windows (from 2026-03-27): -12,107 JPY > 0 (296 trades) |
| recent_costs_stressed | yes | NO | the newest 2 windows with one more spread round trip per trade: -17,790 JPY > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-01 .. 2025-06-27 | {"imb": 0.4} | 104 | -16.12% |
| 2025-06-30 .. 2025-09-25 | {"imb": 0.3} | 188 | +22.99% |
| 2025-09-26 .. 2025-12-24 | {"imb": 0.3} | 170 | +9.97% |
| 2025-12-26 .. 2026-03-26 | {"imb": 0.3} | 122 | +30.75% |
| 2026-03-27 .. 2026-06-24 | {"imb": 0.3} | 142 | -3.36% |
| 2026-06-25 .. 2026-09-22 | {"imb": 0.3} | 154 | -8.75% |

- chosen params (before the holdout; the forward host trades these): {"imb": 0.4}
- out of sample: +47.9 R, max drawdown -23.6 R / -36,745 JPY, annualised Sharpe 0.59, 2.29 trades per day
- entry vs the signal's mid in the tester: 0.14285937499998552 (price units)

## Chosen point before the holdout
- trades: 640  win rate 48%  average hold 95 min
- net: +54,821 JPY (+54.82% of 100,000), +32.3 R, profit factor 1.11
- max drawdown: -50,744 JPY (-50.74%), -22.5 R
- exits: sl 239, tp 192, time 152, news 36, eod 9, friday 7, account_daily_loss 5

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 409 | -22,680 | -5.6 |
| 2026 | 231 | +77,501 | +37.9 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 6 | -860 | +0.0 |
| 3 | 49 | +6,485 | +0.4 |
| 4 | 75 | +32,218 | +21.2 |
| 5 | 33 | -19,302 | -7.7 |
| 6 | 14 | +2,180 | +3.0 |
| 7 | 10 | +7,291 | +6.2 |
| 8 | 29 | -8,352 | -4.0 |
| 9 | 31 | -1,274 | -1.4 |
| 10 | 34 | -4,116 | -0.1 |
| 11 | 24 | +9,220 | +3.8 |
| 12 | 18 | -853 | -0.8 |
| 13 | 12 | -15,393 | -8.3 |
| 14 | 16 | +20,370 | +8.5 |
| 15 | 39 | -9,388 | -5.2 |
| 16 | 73 | +34,215 | +10.8 |
| 17 | 59 | +20,259 | +10.3 |
| 18 | 64 | -29,841 | -5.8 |
| 19 | 30 | +14,812 | +3.5 |
| 20 | 14 | -2,900 | -0.4 |
| 21 | 8 | +931 | -0.7 |
| 22 | 2 | -881 | -1.0 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 33 | -3,543 | -3.4 |
| 2025-02 | 38 | +9,893 | +11.4 |
| 2025-03 | 39 | -5,093 | -3.6 |
| 2025-04 | 34 | -443 | +0.7 |
| 2025-05 | 39 | -6,892 | -3.5 |
| 2025-06 | 34 | -10,004 | -2.8 |
| 2025-07 | 36 | -3,866 | -5.2 |
| 2025-08 | 34 | +604 | -1.5 |
| 2025-09 | 40 | +8,153 | +4.8 |
| 2025-10 | 24 | -4,537 | +2.5 |
| 2025-11 | 28 | -611 | +1.1 |
| 2025-12 | 30 | -6,341 | -5.9 |
| 2026-01 | 26 | -13,392 | -1.4 |
| 2026-02 | 17 | +25,825 | +7.2 |
| 2026-03 | 22 | +14,910 | +3.7 |
| 2026-04 | 30 | +16,209 | +5.2 |
| 2026-05 | 28 | +9,613 | +5.4 |
| 2026-06 | 28 | +7,654 | +4.4 |
| 2026-07 | 28 | +4,163 | +3.1 |
| 2026-08 | 31 | +17,836 | +11.3 |
| 2026-09 | 21 | -5,317 | -1.0 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"imb": 0.4} | 640 | +54,821 | 100% | (not shown) |
| 1 | {"imb": 0.3} | 1117 | +54,934 | 100% | (not shown) |
