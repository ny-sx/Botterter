# Gate report: bf_attention_herding_fade — **FAIL → rejected**

- strategy file: `strategies\bf_attention_herding_fade.py`
- family: wallet / timeframe: 1h / symbols: 111
- period: 2026-06-02 07:00:00+00:00 → 2026-11-04 07:00:00+00:00
- trials (grid size): 1
- costs: `{"fee_bps": 4.5, "default_slippage_bps": 5.0, "per_symbol_slippage": 111, "median_slippage_bps": 8.0, "point_in_time_p90_bps": 16.0, "delay_bars": 1, "funding": true, "max_gross": 3.0}`
- deployment params (best on full period): `{"hold_days": 5}`

## Checks
| check | ok | detail |
|---|---|---|
| causality | ✅ | ok for 1 param set(s); ok (11 cut points, incl. decision rows) |
| min_trades_oos | ✅ | 822 >= 30 |
| oos_return | ❌ | -0.0954 > 0.0 |
| oos_sharpe | ❌ | -1.939 > 0.0 |
| deflated_sharpe | ❌ | DSR 0.128 > 0.5 (SR/bar -0.0207 vs SR0 0.0000, trial SR var max(grid 0.00e+00, null 3.36e-04), N=1 = grid 1 + earlier in family 0 + earlier versions of this file 0; not in N: 0 explore screens in family 'wallet' (Binance history > 1 year old, disjoint from this OOS)) |
| oos_drawdown | ✅ | |-0.1529| <= 0.25 |
| costs_stressed | ❌ | OOS return with fees+slippage x2: -0.1326 > 0 (SR -2.77) |
| sign_flip | ❌ | p=0.709 < 0.05 (share of random-direction runs at least as good, 1000 runs, daily blocks) |
| window_consistency | ❌ | 25% of 4 test windows positive >= 70% |
| holdout | ✅ | last 45 days (not visible to the research agent): return +0.0131 > 0 |
| market_alpha | ❌ | alpha vs BTC -0.0829 (sum per bar) > 0, SR -1.68 > 0, beta -0.05; holdout alpha +0.0131 |
| long_history | ✅ | reference only (FAIL): binanceusdm 2023-12-03~, 2.51y OOS: return -7.17%, SR -0.28, 0% of 6 windows positive (need 60%) |

## Out-of-sample (walk-forward, stitched)
bars=2977, total_return=-9.54%, ann_return=-25.56%, ann_vol=14.67%, sharpe=-1.939, max_drawdown=-15.29%, trades=822, win_rate=48.78%, avg_trade_bps=-37.255, avg_trade_bps_capital=-0.790, avg_bars_held=178.635, data_confidence=0.000, minbtl_years=None, evidence_years=2.506, evidence_source=long (binanceusdm), holdout_return=0.013, alpha_benchmark=BTC, beta=-0.054, alpha_total=-0.083, alpha_sharpe=-1.677, holdout_alpha=0.013, rules=bda520fe8e67, code_hash=2480cec050f3ac79

Deflated Sharpe: `{"sr_per_bar": -0.02072, "sr0_per_bar": 0.0, "dsr": 0.12805, "skew": -0.47513, "kurt": 6.98539}`

| test window | params (chosen on past) | train SR/bar | test return | test trades |
|---|---|---|---|---|
| 2026-07-03 07:00 → 2026-08-03 06:00 | `{"hold_days": 5}` | 0.0239 | -4.28% | 193 |
| 2026-08-03 07:00 → 2026-09-03 06:00 | `{"hold_days": 5}` | -0.0063 | -5.02% | 195 |
| 2026-09-03 07:00 → 2026-10-04 06:00 | `{"hold_days": 5}` | -0.0187 | -3.14% | 207 |
| 2026-10-04 07:00 → 2026-11-04 07:00 | `{"hold_days": 5}` | -0.0205 | 2.71% | 227 |

## Robustness

- costs x2: bars=2977, total_return=-13.26%, ann_return=-34.21%, ann_vol=14.70%, sharpe=-2.775, max_drawdown=-17.19%, trades=822, win_rate=45.86%, avg_trade_bps=-59.442, avg_trade_bps_capital=-1.010, avg_bars_held=178.635
- long history (binanceusdm, from 2023-12-03, 2.51y OOS): bars=21953, total_return=-7.17%, ann_return=-2.92%, ann_vol=9.18%, sharpe=-0.277, max_drawdown=-17.63%, trades=1531, win_rate=51.73%, avg_trade_bps=5.204, avg_trade_bps_capital=-0.072, avg_bars_held=222.392

| long-history window | params | test return | trades |
|---|---|---|---|
| 2024-05-03 .. 2024-10-03 | `{"hold_days": 5}` | 0.00% | 0 |
| 2024-10-03 .. 2025-03-04 | `{"hold_days": 5}` | 0.00% | 0 |
| 2025-03-04 .. 2025-08-03 | `{"hold_days": 5}` | 0.00% | 0 |
| 2025-08-03 .. 2026-01-03 | `{"hold_days": 5}` | 0.00% | 0 |
| 2026-01-03 .. 2026-06-04 | `{"hold_days": 5}` | -4.70% | 449 |
| 2026-06-04 .. 2026-11-04 | `{"hold_days": 5}` | -2.59% | 1082 |

- evidence: 2.51 years (long (binanceusdm)); MinBTL for N=1 trials: inf years -> data confidence 0% (scales live size)

## Best params on full period (in-sample, optimistic — not evidence)
`{"hold_days": 5}`: bars=3721, total_return=-7.03%, ann_return=-15.78%, ann_vol=14.72%, sharpe=-1.093, max_drawdown=-15.29%, cost_total=5.23%, funding_total=0.28%, exposure=99.36%, avg_gross=0.835, trades=1027, win_rate=49.37%, avg_trade_bps=-9.296, avg_trade_bps_capital=-0.382, avg_bars_held=180.822
