# GOLD gate: gold_h4_pause vaa06374b844c — FAIL

- job 27, family gold_trend, M15, grid 2 points
- window 2025-01-01 .. 2026-12-28; holdout from 2026-09-29; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 0b743d403463, framework aa06374b844c/60fb25733509
- data: GOLD# 2025-01-01 .. 2026-12-28 (XM's real ticks)
- use of the hidden days: 25 versions, this one included, have been judged so far on a holdout that overlaps this one by at least half (looks outside the gate: wiki/fx_gold/hidden_use.md)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +52,336 JPY > 0 (123 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +47,761 JPY > 0 |
| window_consistency | shown only | NO | 3 of 6 windows positive >= 4 |
| min_trades_oos | shown only | NO | 123 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.010 >= 0.5 (N=729 = grid 2 + the other gate trials of the GOLD lane 59 + its research ideas 668) |
| holdout | yes | NO | holdout from 2026-09-29: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-04-01): +29,200 JPY and +7.9 R > 0 (36 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +28,086 JPY and +7.4 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"be": 0.0} | 15 | +3.65% |
| 2025-07-01 .. 2025-09-29 | {"be": 75.0} | 20 | -2.19% |
| 2025-09-30 .. 2025-12-29 | {"be": 75.0} | 26 | +14.09% |
| 2025-12-30 .. 2026-03-31 | {"be": 75.0} | 26 | -8.05% |
| 2026-04-01 .. 2026-06-29 | {"be": 75.0} | 16 | -0.40% |
| 2026-06-30 .. 2026-09-28 | {"be": 75.0} | 20 | +10.13% |

- chosen params (before the holdout; the forward host trades these): {"be": 75.0}
- out of sample: +16.3 R, max drawdown -10.7 R / -58,642 JPY, annualised Sharpe 0.69, 0.32 trades per day
- entry vs the signal's mid in the tester: 0.12538461538459833 (price units)

## Chosen point before the holdout
- trades: 143  win rate 48%  average hold 515 min
- net: +72,536 JPY (+24.18% of 300,000), +29.2 R, profit factor 1.31
- max drawdown: -58,642 JPY (-19.55%), -10.7 R
- exits: news 55, sl 52, tp 20, time 5, friday 4, eod 4, manage 2, account_daily_loss 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 82 | +71,986 | +22.3 |
| 2026 | 61 | +550 | +7.0 |

| by side | trades | net JPY | R |
|---|---:|---:|---:|
| buy | 103 | +59,053 | +23.0 |
| sell | 40 | +13,483 | +6.3 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 16 | -24,424 | -1.8 |
| 3 | 16 | +6,478 | +1.5 |
| 4 | 21 | +23,386 | +5.0 |
| 5 | 9 | +17,272 | +6.9 |
| 6 | 4 | -3,291 | +0.7 |
| 7 | 2 | -4,628 | -2.0 |
| 8 | 11 | +9,226 | +3.9 |
| 9 | 9 | +12,586 | +5.9 |
| 10 | 1 | +4,037 | +0.8 |
| 11 | 2 | -2,712 | -0.8 |
| 12 | 7 | +4,794 | +2.8 |
| 13 | 3 | -8,482 | -2.2 |
| 14 | 7 | +17,968 | +3.6 |
| 15 | 4 | +7,177 | +1.4 |
| 16 | 13 | -1,274 | +1.0 |
| 17 | 6 | +340 | +1.8 |
| 18 | 1 | +642 | +0.2 |
| 19 | 3 | -1,309 | -1.3 |
| 20 | 3 | +3,140 | +0.5 |
| 21 | 5 | +11,610 | +1.5 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 7 | +10,578 | +6.9 |
| 2025-02 | 5 | +7,123 | +5.2 |
| 2025-03 | 7 | +649 | +0.3 |
| 2025-04 | 5 | +5,573 | +2.1 |
| 2025-05 | 7 | +6,033 | +2.2 |
| 2025-06 | 4 | +1,421 | +0.5 |
| 2025-07 | 4 | -2,920 | -1.8 |
| 2025-08 | 8 | -8,262 | -5.2 |
| 2025-09 | 8 | +4,641 | +2.3 |
| 2025-10 | 8 | +37,638 | +6.4 |
| 2025-11 | 7 | +605 | +1.3 |
| 2025-12 | 12 | +8,907 | +2.2 |
| 2026-01 | 9 | -8,884 | -0.3 |
| 2026-02 | 6 | -3,461 | -0.2 |
| 2026-03 | 10 | -16,875 | -0.5 |
| 2026-04 | 5 | -4,334 | -0.2 |
| 2026-05 | 7 | -14,633 | -3.2 |
| 2026-06 | 5 | +30,521 | +7.0 |
| 2026-07 | 11 | -10,250 | -2.2 |
| 2026-08 | 5 | +22,107 | +4.7 |
| 2026-09 | 3 | +6,359 | +1.7 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"be": 0.0} | 143 | +70,391 | 100% | (not shown) |
| 1 | {"be": 75.0} | 143 | +72,536 | 100% | (not shown) |
