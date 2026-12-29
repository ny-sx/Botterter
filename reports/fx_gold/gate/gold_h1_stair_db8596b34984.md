# GOLD gate: gold_h1_stair vdb8596b34984 — FAIL

- job 29, family gold_trend, M15, grid 1 points
- window 2025-01-01 .. 2026-12-29; holdout from 2026-09-30; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 0b743d403463, framework db8596b34984/60fb25733509
- data: GOLD# 2025-01-01 .. 2026-12-29 (XM's real ticks)
- use of the hidden days: 27 versions, this one included, have been judged so far on a holdout that overlaps this one by at least half (looks outside the gate: wiki/fx_gold/hidden_use.md)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +87,226 JPY > 0 (124 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +82,614 JPY > 0 |
| window_consistency | shown only | yes | 5 of 6 windows positive >= 4 |
| min_trades_oos | shown only | NO | 124 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.044 >= 0.5 (N=750 = grid 1 + the other gate trials of the GOLD lane 62 + its research ideas 687) |
| holdout | yes | NO | holdout from 2026-09-30: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-04-01): +53,994 JPY and +15.2 R > 0 (41 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +51,646 JPY and +14.7 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-07-01 | {"steps": 4.0} | 22 | +0.98% |
| 2025-07-02 .. 2025-09-29 | {"steps": 4.0} | 19 | +2.24% |
| 2025-09-30 .. 2025-12-30 | {"steps": 4.0} | 21 | +13.54% |
| 2025-12-31 .. 2026-03-31 | {"steps": 4.0} | 21 | -5.52% |
| 2026-04-01 .. 2026-06-30 | {"steps": 4.0} | 20 | +13.17% |
| 2026-07-01 .. 2026-09-29 | {"steps": 4.0} | 21 | +4.83% |

- chosen params (before the holdout; the forward host trades these): {"steps": 4.0}
- out of sample: +31.8 R, max drawdown -6.0 R / -46,259 JPY, annualised Sharpe 1.24, 0.32 trades per day
- entry vs the signal's mid in the tester: 0.09630718954247261 (price units)
- the chosen point on the old years (M1 bars, costs as today): 2018-07 .. 2020: +0.051 R a trade over 188 trades, 2 of 3 years above 0; 2021-2023: not above 0 (its figures are not shown to research runs)

## Chosen point before the holdout
- trades: 153  win rate 50%  average hold 523 min
- net: +100,268 JPY (+33.42% of 300,000), +40.8 R, profit factor 1.45
- max drawdown: -46,259 JPY (-15.42%), -6.0 R
- exits: sl 59, news 57, tp 23, eod 5, friday 5, time 4

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 91 | +62,398 | +24.7 |
| 2026 | 62 | +37,870 | +16.1 |

| by side | trades | net JPY | R |
|---|---:|---:|---:|
| buy | 109 | +89,010 | +32.1 |
| sell | 44 | +11,258 | +8.7 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 3 | 16 | -19,525 | +1.4 |
| 4 | 9 | +774 | +1.6 |
| 5 | 12 | +7,267 | +2.7 |
| 6 | 9 | -9,052 | -1.3 |
| 7 | 10 | +16,929 | +4.4 |
| 8 | 13 | +41,591 | +12.7 |
| 9 | 8 | +10,053 | +2.8 |
| 10 | 5 | +11,722 | +5.3 |
| 11 | 10 | -3,564 | -1.1 |
| 12 | 10 | +12,957 | +6.7 |
| 13 | 9 | +8,034 | +1.1 |
| 14 | 7 | +7,414 | -0.2 |
| 15 | 1 | -2,037 | -1.0 |
| 16 | 3 | -1,974 | -1.3 |
| 17 | 3 | -2,387 | -0.4 |
| 18 | 5 | +6,603 | +1.7 |
| 19 | 6 | +583 | +0.7 |
| 20 | 8 | +29,012 | +8.6 |
| 21 | 4 | -1,981 | +0.3 |
| 22 | 5 | -12,151 | -4.1 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 12 | +415 | -0.3 |
| 2025-02 | 9 | +10,227 | +6.4 |
| 2025-03 | 7 | +4,440 | +3.9 |
| 2025-04 | 7 | +3,024 | +1.7 |
| 2025-05 | 8 | +2,241 | +0.9 |
| 2025-06 | 8 | -3,895 | -1.1 |
| 2025-07 | 5 | +727 | +0.3 |
| 2025-08 | 6 | -2,878 | -1.8 |
| 2025-09 | 10 | +14,773 | +5.3 |
| 2025-10 | 8 | +36,331 | +9.4 |
| 2025-11 | 4 | -8,806 | -2.7 |
| 2025-12 | 7 | +5,799 | +2.4 |
| 2026-01 | 8 | +27,977 | +6.8 |
| 2026-02 | 6 | -16,059 | -1.7 |
| 2026-03 | 7 | -27,578 | -4.1 |
| 2026-04 | 3 | +9,305 | +2.8 |
| 2026-05 | 9 | +8,290 | +2.1 |
| 2026-06 | 8 | +20,809 | +4.5 |
| 2026-07 | 7 | -10,353 | -1.3 |
| 2026-08 | 8 | +15,766 | +4.2 |
| 2026-09 | 6 | +9,713 | +2.9 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"steps": 4.0} | 153 | +100,268 | 100% | (not shown) |
