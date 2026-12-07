# Gate report: xs_funding_carry_neutral — **FAIL → rejected**

- strategy file: `strategies\xs_funding_carry_neutral.py`
- family: funding_oi / timeframe: 1h / symbols: 94
- period: 2026-05-20 10:00:00+00:00 → 2026-12-06 10:00:00+00:00
- trials (grid size): 6
- costs: `{"fee_bps": 4.5, "default_slippage_bps": 5.0, "l2_estimates": 21, "delay_bars": 1, "funding": true, "max_gross": 3.0}`
- deployment params (best on full period): `{"smooth": 8, "hold": 24, "q": 0.2}`

## Checks
| check | ok | detail |
|---|---|---|
| causality | ✅ | ok (3 cut points) |
| min_trades_oos | ❌ | 0 >= 30 |
| oos_return | ❌ | 0.0000 > 0.0 |
| oos_sharpe | ❌ | 0.000 > 0.0 |
| deflated_sharpe | ❌ | DSR 0.500 > 0.5 (SR/bar 0.0000 vs SR0 0.0000, N=6) |
| oos_drawdown | ✅ | |0.0000| <= 0.25 |

## Out-of-sample (walk-forward, stitched)
bars=3841, total_return=0.00%, ann_return=0.00%, ann_vol=0.00%, sharpe=0.000, max_drawdown=0.00%, trades=0, win_rate=nan, avg_trade_bps=nan, avg_bars_held=nan

Deflated Sharpe: `{"sr_per_bar": 0.0, "sr0_per_bar": 0.0, "dsr": 0.5, "skew": 0.0, "kurt": 3.0}`

| test window | params (chosen on past) | train SR/bar | test return | test trades |
|---|---|---|---|---|
| 2026-06-29 10:00 → 2026-08-08 09:00 | `{"smooth": 8, "hold": 24, "q": 0.2}` | 0.0000 | 0.00% | 0 |
| 2026-08-08 10:00 → 2026-09-17 09:00 | `{"smooth": 8, "hold": 24, "q": 0.2}` | 0.0000 | 0.00% | 0 |
| 2026-09-17 10:00 → 2026-10-27 09:00 | `{"smooth": 8, "hold": 24, "q": 0.2}` | 0.0000 | 0.00% | 0 |
| 2026-10-27 10:00 → 2026-12-06 10:00 | `{"smooth": 8, "hold": 24, "q": 0.2}` | 0.0000 | 0.00% | 0 |

## Best params on full period (in-sample, optimistic — not evidence)
`{"smooth": 8, "hold": 24, "q": 0.2}`: bars=4801, total_return=0.00%, ann_return=0.00%, ann_vol=0.00%, sharpe=0.000, max_drawdown=0.00%, cost_total=0.00%, funding_total=-0.00%, exposure=0.00%, avg_gross=0.000, trades=0, win_rate=nan, avg_trade_bps=nan, avg_bars_held=nan
