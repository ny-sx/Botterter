# GOLD gate: gold_night_long v7fc88e669012 — FAIL

- job 28, family gold_session, M15, grid 1 points
- window 2025-01-01 .. 2026-12-29; holdout from 2026-09-30; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 0b743d403463, framework 7fc88e669012/60fb25733509
- data: GOLD# 2025-01-01 .. 2026-12-29 (XM's real ticks)
- use of the hidden days: 26 versions, this one included, have been judged so far on a holdout that overlaps this one by at least half (looks outside the gate: wiki/fx_gold/hidden_use.md)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +154,547 JPY > 0 (137 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +149,770 JPY > 0 |
| window_consistency | shown only | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | shown only | NO | 137 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.289 >= 0.5 (N=730 = grid 1 + the other gate trials of the GOLD lane 61 + its research ideas 668) |
| holdout | yes | NO | holdout from 2026-09-30: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-04-01): +80,998 JPY and +7.5 R > 0 (46 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +75,515 JPY and +7.3 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-07-01 | {"hour": 20.0} | 17 | +7.42% |
| 2025-07-02 .. 2025-09-29 | {"hour": 20.0} | 26 | -1.38% |
| 2025-09-30 .. 2025-12-30 | {"hour": 20.0} | 27 | +15.66% |
| 2025-12-31 .. 2026-03-31 | {"hour": 20.0} | 21 | +4.47% |
| 2026-04-01 .. 2026-06-30 | {"hour": 20.0} | 25 | +19.12% |
| 2026-07-01 .. 2026-09-29 | {"hour": 20.0} | 21 | +7.88% |

- chosen params (before the holdout; the forward host trades these): {"hour": 20.0}
- out of sample: +17.7 R, max drawdown -1.9 R / -19,969 JPY, annualised Sharpe 2.21, 0.35 trades per day
- entry vs the signal's mid in the tester: 0.1086686390532666 (price units)

## Chosen point before the holdout
- trades: 169  win rate 58%  average hold 422 min
- net: +165,079 JPY (+55.03% of 300,000), +20.9 R, profit factor 2.26
- max drawdown: -19,969 JPY (-6.66%), -1.9 R
- exits: time 148, news 10, eod 6, sl 3, tp 2

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 103 | +71,538 | +12.7 |
| 2026 | 66 | +93,541 | +8.2 |

| by side | trades | net JPY | R |
|---|---:|---:|---:|
| buy | 169 | +165,079 | +20.9 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 20 | 169 | +165,079 | +20.9 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 11 | +2,728 | +1.0 |
| 2025-02 | 9 | +5,120 | +1.4 |
| 2025-03 | 11 | +1,546 | +0.5 |
| 2025-04 | 6 | +15,121 | +3.4 |
| 2025-05 | 7 | +7,204 | +1.2 |
| 2025-06 | 4 | -2,366 | -0.7 |
| 2025-07 | 7 | +1,757 | +0.6 |
| 2025-08 | 10 | -1,437 | -0.7 |
| 2025-09 | 11 | -186 | +0.0 |
| 2025-10 | 11 | +25,976 | +3.0 |
| 2025-11 | 9 | +6,558 | +1.4 |
| 2025-12 | 7 | +9,517 | +1.6 |
| 2026-01 | 9 | +8,876 | +1.1 |
| 2026-02 | 7 | -494 | -0.9 |
| 2026-03 | 4 | +7,624 | +0.5 |
| 2026-04 | 8 | +50,483 | +4.1 |
| 2026-05 | 9 | +12,558 | +1.5 |
| 2026-06 | 8 | -8,769 | -0.9 |
| 2026-07 | 9 | -31 | +0.2 |
| 2026-08 | 7 | +16,645 | +1.8 |
| 2026-09 | 5 | +6,649 | +0.8 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"hour": 20.0} | 169 | +165,079 | 100% | (not shown) |
