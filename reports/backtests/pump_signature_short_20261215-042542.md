# Gate report: pump_signature_short — **FAIL → rejected**

- strategy file: `strategies\pump_signature_short.py`
- family: other / timeframe: 1h / symbols: 111
- period: 2026-05-29 04:00:00+00:00 → 2026-10-31 04:00:00+00:00
- trials (grid size): 1
- costs: `{"fee_bps": 4.5, "default_slippage_bps": 5.0, "per_symbol_slippage": 111, "median_slippage_bps": 8.0, "point_in_time_p90_bps": 10.666666666666666, "delay_bars": 1, "funding": true, "max_gross": 3.0}`
- deployment params (best on full period): `{"hold_h": 72}`

## Checks
| check | ok | detail |
|---|---|---|
| causality | ✅ | ok for 1 param set(s); ok (11 cut points, incl. decision rows) |
| min_trades_oos | ✅ | 71 >= 30 |
| oos_return | ✅ | 0.3506 > 0.0 |
| oos_sharpe | ✅ | 2.015 > 0.0 |
| deflated_sharpe | ❌ | DSR 0.234 > 0.5 (SR/bar 0.0215 vs SR0 0.0348, trial SR var max(grid 0.00e+00, null 3.36e-04), N=20 = grid 1 + earlier in family 19 + earlier versions of this file 0; not in N: 210 explore screens in family 'other' (Binance history > 1 year old, disjoint from this OOS)) |
| oos_drawdown | ✅ | |-0.1915| <= 0.25 |
| costs_stressed | ✅ | OOS return with fees+slippage x2: +0.2963 > 0 (SR 1.77) |
| sign_flip | ✅ | p=0.048 < 0.05 (share of random-direction runs at least as good, 1000 runs, daily blocks) |
| window_consistency | ✅ | 100% of 4 test windows positive >= 70% |
| holdout | ❌ | last 45 days (not visible to the research agent): return -0.0522 > 0 |
| long_history | ✅ | reference only (FAIL): binanceusdm 2023-12-03~, 2.50y OOS: return -9.04%, SR 0.04, 33% of 6 windows positive (need 60%) |

## Out-of-sample (walk-forward, stitched)
bars=2977, total_return=35.06%, ann_return=142.17%, ann_vol=50.12%, sharpe=2.015, max_drawdown=-19.15%, trades=71, win_rate=66.20%, avg_trade_bps=198.739, avg_trade_bps_capital=50.753, avg_bars_held=81.310, data_confidence=0.001, minbtl_years=2005.233, evidence_years=2.496, evidence_source=long (binanceusdm), holdout_return=-0.052, rules=f81c2302fadd, code_hash=98a9634ac0523845

Deflated Sharpe: `{"sr_per_bar": 0.02153, "sr0_per_bar": 0.03484, "dsr": 0.23426, "skew": 0.01713, "kurt": 32.84365}`

| test window | params (chosen on past) | train SR/bar | test return | test trades |
|---|---|---|---|---|
| 2026-06-29 04:00 → 2026-07-30 03:00 | `{"hold_h": 72}` | -0.0020 | 14.75% | 14 |
| 2026-07-30 04:00 → 2026-08-30 03:00 | `{"hold_h": 72}` | 0.0260 | 8.31% | 17 |
| 2026-08-30 04:00 → 2026-09-30 03:00 | `{"hold_h": 72}` | 0.0244 | 2.34% | 25 |
| 2026-09-30 04:00 → 2026-10-31 04:00 | `{"hold_h": 72}` | 0.0185 | 6.18% | 15 |

## Robustness

- costs x2: bars=2977, total_return=29.63%, ann_return=114.63%, ann_vol=50.14%, sharpe=1.774, max_drawdown=-20.29%, trades=71, win_rate=64.79%, avg_trade_bps=176.901, avg_trade_bps_capital=46.346, avg_bars_held=81.310
- long history (binanceusdm, from 2023-12-03, 2.50y OOS): bars=21868, total_return=-9.04%, ann_return=-3.73%, ann_vol=32.06%, sharpe=0.042, max_drawdown=-59.88%, trades=285, win_rate=58.60%, avg_trade_bps=-29.485, avg_trade_bps_capital=2.514, avg_bars_held=85.740

| long-history window | params | test return | trades |
|---|---|---|---|
| 2024-05-03 .. 2024-10-01 | `{"hold_h": 72}` | -7.18% | 2 |
| 2024-10-01 .. 2025-03-02 | `{"hold_h": 72}` | -5.22% | 4 |
| 2025-03-02 .. 2025-08-01 | `{"hold_h": 72}` | -24.20% | 31 |
| 2025-08-01 .. 2025-12-31 | `{"hold_h": 72}` | -24.26% | 39 |
| 2025-12-31 .. 2026-06-01 | `{"hold_h": 72}` | 8.69% | 69 |
| 2026-06-01 .. 2026-10-31 | `{"hold_h": 72}` | 65.70% | 140 |

- evidence: 2.50 years (long (binanceusdm)); MinBTL for N=20 trials: 2005.23 years -> data confidence 0% (scales live size)

## Best params on full period (in-sample, optimistic — not evidence)
`{"hold_h": 72}`: bars=3721, total_return=33.84%, ann_return=98.62%, ann_vol=46.94%, sharpe=1.697, max_drawdown=-19.15%, cost_total=4.48%, funding_total=-1.74%, exposure=59.90%, avg_gross=0.436, trades=79, win_rate=63.29%, avg_trade_bps=171.857, avg_trade_bps_capital=44.104, avg_bars_held=80.405
