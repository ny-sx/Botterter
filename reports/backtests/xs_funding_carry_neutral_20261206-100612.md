# Gate report: xs_funding_carry_neutral — **FAIL → rejected**

- strategy file: `strategies\xs_funding_carry_neutral.py`
- family: funding_oi / timeframe: 1h / symbols: 94
- period: 2026-05-20 10:00:00+00:00 → 2026-12-06 10:00:00+00:00
- trials (grid size): 6
- costs: `{"fee_bps": 4.5, "default_slippage_bps": 5.0, "l2_estimates": 21, "delay_bars": 1, "funding": true, "max_gross": 3.0}`
- deployment params (best on full period): `{"smooth": 72, "hold": 72, "q": 0.2}`

## Checks
| check | ok | detail |
|---|---|---|
| causality | ✅ | ok (3 cut points) |
| min_trades_oos | ✅ | 811 >= 30 |
| oos_return | ✅ | 0.0564 > 0.0 |
| oos_sharpe | ✅ | 0.666 > 0.0 |
| deflated_sharpe | ❌ | DSR 0.319 > 0.5 (SR/bar 0.0071 vs SR0 0.0147, N=6) |
| oos_drawdown | ✅ | |-0.1794| <= 0.25 |

## Out-of-sample (walk-forward, stitched)
bars=3841, total_return=5.64%, ann_return=13.34%, ann_vol=22.68%, sharpe=0.666, max_drawdown=-17.94%, trades=811, win_rate=51.29%, avg_trade_bps=0.555, avg_bars_held=119.157

Deflated Sharpe: `{"sr_per_bar": 0.00711, "sr0_per_bar": 0.01472, "dsr": 0.31874, "skew": -0.0716, "kurt": 9.15521}`

| test window | params (chosen on past) | train SR/bar | test return | test trades |
|---|---|---|---|---|
| 2026-06-29 10:00 → 2026-08-08 09:00 | `{"smooth": 72, "hold": 24, "q": 0.2}` | 0.0082 | -1.02% | 224 |
| 2026-08-08 10:00 → 2026-09-17 09:00 | `{"smooth": 72, "hold": 24, "q": 0.2}` | 0.0019 | -11.26% | 204 |
| 2026-09-17 10:00 → 2026-10-27 09:00 | `{"smooth": 72, "hold": 72, "q": 0.2}` | -0.0154 | 6.15% | 147 |
| 2026-10-27 10:00 → 2026-12-06 10:00 | `{"smooth": 72, "hold": 24, "q": 0.2}` | -0.0035 | 13.30% | 236 |

## Best params on full period (in-sample, optimistic — not evidence)
`{"smooth": 72, "hold": 72, "q": 0.2}`: bars=4801, total_return=9.21%, ann_return=17.45%, ann_vol=21.98%, sharpe=0.842, max_drawdown=-15.65%, cost_total=4.99%, funding_total=6.78%, exposure=97.67%, avg_gross=0.977, trades=781, win_rate=50.83%, avg_trade_bps=1.255, avg_bars_held=158.335
