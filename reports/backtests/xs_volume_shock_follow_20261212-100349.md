# Gate report: xs_volume_shock_follow — **FAIL → rejected**

- strategy file: `strategies\xs_volume_shock_follow.py`
- family: other / timeframe: 1h / symbols: 111
- period: 2026-05-26 10:00:00+00:00 → 2026-10-28 10:00:00+00:00
- trials (grid size): 1
- costs: `{"fee_bps": 4.5, "default_slippage_bps": 5.0, "per_symbol_slippage": 111, "median_slippage_bps": 8.0, "point_in_time_p90_bps": 8.0, "delay_bars": 1, "funding": true, "max_gross": 3.0}`
- deployment params (best on full period): `{"hold_days": 7}`

## Checks
| check | ok | detail |
|---|---|---|
| causality | ✅ | ok for 1 param set(s); ok (11 cut points, incl. decision rows) |
| min_trades_oos | ✅ | 542 >= 30 |
| oos_return | ✅ | 0.0380 > 0.0 |
| oos_sharpe | ✅ | 0.800 > 0.0 |
| deflated_sharpe | ❌ | DSR 0.079 > 0.5 (SR/bar 0.0086 vs SR0 0.0344, trial SR var max(grid 0.00e+00, null 3.36e-04), N=19 = grid 1 + earlier in family 18 + earlier versions of this file 0; not in N: 154 explore screens in family 'other' (Binance history > 1 year old, disjoint from this OOS)) |
| oos_drawdown | ✅ | |-0.0715| <= 0.25 |
| costs_stressed | ✅ | OOS return with fees+slippage x2: +0.0109 > 0 (SR 0.29) |
| sign_flip | ❌ | p=0.238 < 0.05 (share of random-direction runs at least as good, 1000 runs, daily blocks) |
| window_consistency | ✅ | 75% of 4 test windows positive >= 70% |
| holdout | ✅ | last 45 days (not visible to the research agent): return +0.0167 > 0 |
| long_history | ✅ | reference only (pass): binanceusdm 2023-12-03~, 2.49y OOS: return +172.39%, SR 2.38, 100% of 6 windows positive (need 60%) |

## Out-of-sample (walk-forward, stitched)
bars=2977, total_return=3.80%, ann_return=11.59%, ann_vol=15.13%, sharpe=0.800, max_drawdown=-7.15%, trades=542, win_rate=41.70%, avg_trade_bps=-119.677, avg_trade_bps_capital=1.026, avg_bars_held=238.221, data_confidence=1.000, minbtl_years=0.621, evidence_years=2.490, evidence_source=long (binanceusdm), holdout_return=0.017, rules=f81c2302fadd, code_hash=47dc91ba4272b0ce

Deflated Sharpe: `{"sr_per_bar": 0.00855, "sr0_per_bar": 0.03443, "dsr": 0.07894, "skew": 0.12164, "kurt": 5.44825}`

| test window | params (chosen on past) | train SR/bar | test return | test trades |
|---|---|---|---|---|
| 2026-06-26 10:00 → 2026-07-27 09:00 | `{"hold_days": 7}` | -0.0120 | 3.59% | 107 |
| 2026-07-27 10:00 → 2026-08-27 09:00 | `{"hold_days": 7}` | 0.0188 | 0.22% | 125 |
| 2026-08-27 10:00 → 2026-09-27 09:00 | `{"hold_days": 7}` | 0.0117 | 3.05% | 166 |
| 2026-09-27 10:00 → 2026-10-28 10:00 | `{"hold_days": 7}` | 0.0153 | -2.98% | 144 |

## Robustness

- costs x2: bars=2977, total_return=1.09%, ann_return=3.25%, ann_vol=15.15%, sharpe=0.287, max_drawdown=-7.43%, trades=542, win_rate=41.51%, avg_trade_bps=-139.047, avg_trade_bps_capital=0.850, avg_bars_held=238.221
- long history (binanceusdm, from 2023-12-03, 2.49y OOS): bars=21811, total_return=172.39%, ann_return=49.55%, ann_vol=17.53%, sharpe=2.383, max_drawdown=-8.98%, trades=2920, win_rate=45.58%, avg_trade_bps=4.446, avg_trade_bps_capital=3.983, avg_bars_held=286.636

| long-history window | params | test return | trades |
|---|---|---|---|
| 2024-05-02 .. 2024-10-01 | `{"hold_days": 7}` | 10.55% | 377 |
| 2024-10-01 .. 2025-03-01 | `{"hold_days": 7}` | 18.61% | 429 |
| 2025-03-01 .. 2025-07-31 | `{"hold_days": 7}` | 35.43% | 447 |
| 2025-07-31 .. 2025-12-29 | `{"hold_days": 7}` | 31.23% | 497 |
| 2025-12-29 .. 2026-05-29 | `{"hold_days": 7}` | 9.85% | 490 |
| 2026-05-29 .. 2026-10-28 | `{"hold_days": 7}` | 6.40% | 680 |

- evidence: 2.49 years (long (binanceusdm)); MinBTL for N=19 trials: 0.62 years -> data confidence 100% (scales live size)

## Best params on full period (in-sample, optimistic — not evidence)
`{"hold_days": 7}`: bars=3721, total_return=3.20%, ann_return=7.69%, ann_vol=13.79%, sharpe=0.607, max_drawdown=-7.15%, cost_total=2.86%, funding_total=-1.16%, exposure=86.70%, avg_gross=0.705, trades=621, win_rate=42.03%, avg_trade_bps=-120.548, avg_trade_bps_capital=0.855, avg_bars_held=243.771
