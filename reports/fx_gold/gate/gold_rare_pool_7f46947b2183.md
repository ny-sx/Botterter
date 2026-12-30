# GOLD gate: gold_rare_pool v7f46947b2183 — FAIL

- job 30, family gold_trend, M5, grid 2 points
- window 2025-01-01 .. 2026-12-30; holdout from 2026-10-01; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 0b743d403463, framework 7f46947b2183/60fb25733509
- data: GOLD# 2025-01-01 .. 2026-12-30 (XM's real ticks)
- use of the hidden days: 28 versions, this one included, have been judged so far on a holdout that overlaps this one by at least half (looks outside the gate: wiki/fx_gold/hidden_use.md)
- SEEN: yes (the idea came from looking at the demo's trades or the newest 90 days): the checks are the same, but for a live candidacy only its own trades on the demo count, not the holdout

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +174,155 JPY > 0 (126 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +169,356 JPY > 0 |
| window_consistency | shown only | yes | 4 of 6 windows positive >= 4 |
| min_trades_oos | shown only | NO | 126 trades >= 200 |
| deflated_sharpe | shown only | NO | DSR 0.158 >= 0.5 (N=825 = grid 2 + the other gate trials of the GOLD lane 63 + its research ideas 760) |
| holdout | yes | NO | holdout from 2026-10-01: its figures are not shown to research runs |
| recent_windows | yes | NO | the newest 2 windows (from 2026-04-02): -5,473 JPY and +3.9 R > 0 (29 trades) |
| recent_costs_stressed | yes | NO | the newest 2 windows with one more spread round trip per trade: -6,239 JPY and +3.4 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-07-01 | {"be": 0.0} | 28 | +2.24% |
| 2025-07-02 .. 2025-09-30 | {"be": 75.0} | 25 | +18.19% |
| 2025-10-01 .. 2025-12-30 | {"be": 75.0} | 22 | -0.87% |
| 2025-12-31 .. 2026-04-01 | {"be": 0.0} | 22 | +47.88% |
| 2026-04-02 .. 2026-07-01 | {"be": 0.0} | 15 | -4.96% |
| 2026-07-02 .. 2026-09-30 | {"be": 0.0} | 14 | +3.13% |

- chosen params (before the holdout; the forward host trades these): {"be": 0.0}
- out of sample: +56.4 R, max drawdown -8.1 R / -26,149 JPY, annualised Sharpe 1.93, 0.32 trades per day
- entry vs the signal's mid in the tester: 0.13006993006994216 (price units)

## Chosen point before the holdout
- trades: 143  win rate 45%  average hold 486 min
- net: +179,278 JPY (+59.76% of 300,000), +55.7 R, profit factor 1.88
- max drawdown: -26,149 JPY (-8.72%), -8.1 R
- exits: sl 61, news 48, tp 27, time 4, friday 1, account_daily_loss 1, eod 1

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 92 | +61,443 | +32.7 |
| 2026 | 51 | +117,835 | +23.1 |

| by side | trades | net JPY | R |
|---|---:|---:|---:|
| buy | 88 | +132,831 | +56.1 |
| sell | 55 | +46,447 | -0.4 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 86 | +105,149 | +38.5 |
| 3 | 3 | +984 | -0.0 |
| 4 | 5 | +6,656 | +1.0 |
| 5 | 3 | +3,543 | +3.9 |
| 6 | 3 | +8,024 | +3.0 |
| 7 | 6 | +23,633 | +9.2 |
| 8 | 1 | -3,437 | -1.0 |
| 9 | 8 | +22,439 | +3.9 |
| 10 | 3 | -224 | -0.2 |
| 11 | 3 | -2,563 | -1.0 |
| 12 | 6 | -4,841 | -3.2 |
| 13 | 4 | +42 | -0.5 |
| 14 | 4 | +14,951 | +0.9 |
| 16 | 3 | +9,944 | +3.1 |
| 17 | 2 | -504 | -0.3 |
| 18 | 2 | -1,155 | -0.5 |
| 20 | 1 | -3,363 | -1.0 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 6 | -726 | -1.7 |
| 2025-02 | 4 | +558 | +2.9 |
| 2025-03 | 6 | -2,781 | -3.1 |
| 2025-04 | 15 | +18,968 | +9.7 |
| 2025-05 | 9 | -11,955 | -4.0 |
| 2025-06 | 5 | +1,173 | +0.0 |
| 2025-07 | 6 | -4,585 | -3.1 |
| 2025-08 | 9 | +5,996 | +3.8 |
| 2025-09 | 10 | +49,397 | +29.8 |
| 2025-10 | 9 | +1,734 | -1.0 |
| 2025-11 | 3 | -1,693 | -2.0 |
| 2025-12 | 10 | +5,357 | +1.4 |
| 2026-01 | 9 | +36,046 | +11.0 |
| 2026-02 | 4 | +24,844 | +3.3 |
| 2026-03 | 9 | +61,797 | +4.9 |
| 2026-04 | 3 | -3,770 | -0.4 |
| 2026-05 | 5 | +12,436 | +2.6 |
| 2026-06 | 7 | -23,077 | -2.9 |
| 2026-07 | 3 | +7,666 | +1.9 |
| 2026-08 | 8 | +10,254 | +4.7 |
| 2026-09 | 3 | -8,361 | -2.1 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"be": 0.0} | 143 | +179,278 | 100% | (not shown) |
| 1 | {"be": 75.0} | 143 | +175,114 | 100% | (not shown) |
