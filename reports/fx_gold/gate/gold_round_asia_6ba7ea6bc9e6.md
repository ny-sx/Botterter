# GOLD gate: gold_round_asia v6ba7ea6bc9e6 — PASS

- job 20, family gold_session, M5, grid 2 points
- window 2025-01-01 .. 2026-12-23; holdout from 2026-09-24; real ticks, delay 250 ms, fixed 0.01 lots, deposit 300,000 JPY
- risk limits 8bc8afcb1875, framework 6ba7ea6bc9e6/828a58aeae80
- data: GOLD# 2025-01-01 .. 2026-12-23 (XM's real ticks)

| check | needed for a pass | ok | detail |
|---|---|---|---|
| history | yes | yes | real ticks on 99.6% of trading days >= 95% |
| log_matches_tester | yes | yes | the trade logs match the tester's own figures |
| oos_net | shown only | yes | walk-forward out of sample +146,819 JPY > 0 (604 trades) |
| costs_stressed | shown only | yes | one more spread round trip per trade: +121,400 JPY > 0 |
| window_consistency | shown only | yes | 6 of 6 windows positive >= 4 |
| min_trades_oos | shown only | yes | 604 trades >= 200 |
| deflated_sharpe | shown only | yes | DSR 0.832 >= 0.5 (N=8 = grid 2 + earlier GOLD trials in the family 6 + earlier versions 0) |
| holdout | yes | yes | holdout from 2026-09-24: its figures are not shown to research runs |
| recent_windows | yes | yes | the newest 2 windows (from 2026-03-30): +71,183 JPY and +66.4 R > 0 (250 trades) |
| recent_costs_stressed | yes | yes | the newest 2 windows with one more spread round trip per trade: +56,589 JPY and +56.4 R > 0 |

| window | params | trades | return (of deposit) |
|---|---|---:|---:|
| 2025-04-02 .. 2025-06-30 | {"mg": 0.3} | 68 | +8.20% |
| 2025-07-01 .. 2025-09-26 | {"mg": 0.0} | 44 | +1.36% |
| 2025-09-29 .. 2025-12-26 | {"mg": 0.0} | 88 | +9.41% |
| 2025-12-29 .. 2026-03-27 | {"mg": 0.3} | 154 | +6.03% |
| 2026-03-30 .. 2026-06-25 | {"mg": 0.0} | 141 | +13.35% |
| 2026-06-26 .. 2026-09-23 | {"mg": 0.0} | 109 | +10.38% |

- chosen params (before the holdout; the forward host trades these): {"mg": 0.0}
- out of sample: +127.3 R, max drawdown -14.4 R / -36,237 JPY, annualised Sharpe 1.75, 1.57 trades per day
- entry vs the signal's mid in the tester: 0.13785607196400476 (price units)

## Chosen point before the holdout
- trades: 667  win rate 53%  average hold 34 min
- net: +148,369 JPY (+49.46% of 300,000), +142.7 R, profit factor 1.30
- max drawdown: -42,290 JPY (-14.10%), -23.1 R
- exits: tp 321, sl 298, time 48

| by year | trades | net JPY | R |
|---|---:|---:|---:|
| 2025 | 250 | +73,163 | +60.9 |
| 2026 | 417 | +75,206 | +81.8 |

| by entry hour (server) | trades | net JPY | R |
|---|---:|---:|---:|
| 2 | 100 | +16,154 | +18.9 |
| 3 | 139 | -4,275 | +23.1 |
| 4 | 142 | +14,899 | +10.0 |
| 5 | 70 | +33,785 | +18.0 |
| 6 | 49 | +16,063 | +14.2 |
| 7 | 74 | +21,659 | +22.3 |
| 8 | 88 | +52,436 | +38.7 |
| 9 | 5 | -2,352 | -2.5 |

| month | trades | net JPY | R |
|---|---:|---:|---:|
| 2025-01 | 11 | -906 | -2.4 |
| 2025-02 | 10 | +1,291 | +2.7 |
| 2025-03 | 10 | -2,755 | -4.9 |
| 2025-04 | 28 | +26,274 | +18.8 |
| 2025-05 | 33 | +9,171 | +12.7 |
| 2025-06 | 18 | -812 | -0.9 |
| 2025-07 | 12 | +2,155 | +6.7 |
| 2025-08 | 14 | -566 | +1.2 |
| 2025-09 | 20 | +4,162 | +8.2 |
| 2025-10 | 41 | +31,676 | +18.9 |
| 2025-11 | 32 | +756 | +1.1 |
| 2025-12 | 21 | +2,717 | -1.1 |
| 2026-01 | 48 | -15,573 | -7.4 |
| 2026-02 | 55 | -6,235 | +0.5 |
| 2026-03 | 76 | +40,661 | +26.7 |
| 2026-04 | 51 | +9,345 | +11.0 |
| 2026-05 | 47 | -4,849 | -0.8 |
| 2026-06 | 37 | +29,936 | +22.7 |
| 2026-07 | 30 | -429 | +5.1 |
| 2026-08 | 43 | +12,331 | +12.6 |
| 2026-09 | 30 | +10,019 | +11.5 |

Figures of the grid points below: before the holdout only.

| point | params | trades | net JPY | real-tick days | MT5 report |
|---:|---|---:|---:|---:|---|
| 0 | {"mg": 0.3} | 558 | +125,884 | 100% | (not shown) |
| 1 | {"mg": 0.0} | 667 | +148,369 | 100% | (not shown) |
