# eq_vol_managed_etf (moomoo / US equities) — FAIL

- file: `strategies/eq/eq_vol_managed_etf.py`  code hash ba3f63b1ccf3269c
- execution close, family eq_timing, period 2015-01-02 .. 2026-12-17, 250 symbols, grid 1, final params {"target_window": 756}
- costs: {"commission_bps": 13.2, "fx_bps": 0, "spread_tiers_bps": [[1000000000, 1], [200000000, 2], [50000000, 4], [0, 8]], "borrow_annual": 0.015, "delay_bars": 1, "max_gross": 1.0}
- survivorship: the universe is today's most traded names; results on the past are optimistic.
- one-side turnover 4% per month (reference: anomalies above ~50 %/month rarely survive costs, Novy-Marx & Velikov 2016)

## Checks

| check | ok | detail |
|---|---|---|
| causality | ✅ | ok for 1 param set(s); ok (11 cut points, incl. decision rows) |
| shorting | ✅ | uses short weights; allow_short=True (config/moomoo_risk_limits.yaml) |
| min_trades_oos | ✅ | 165 >= 30 |
| oos_alpha | ✅ | alpha +0.1611 (sum of daily), SR 0.32, beta -0.23; raw return -18.89% |
| deflated_sharpe | ✅ | DSR(alpha) 0.847 > 0.5 (N=1 = grid 1 + earlier equity trials in family 0 + earlier versions 0) |
| oos_drawdown | ❌ | |-0.2868| <= 0.25 |
| costs_stressed | ✅ | alpha with costs and borrow x2: +0.1363 > 0 (raw -20.86%) |
| sign_flip | ❌ | p=0.134 < 0.05 (alpha, random daily directions) |
| window_consistency | ✅ | 83% of 6 windows with positive alpha >= 67% |
| holdout | ✅ | last 365 days (hidden from research): alpha +0.0030 > 0, raw -1.77% |

## Out of sample (stitched)

bars=2579, total_return=-18.89%, ann_return=-2.02%, ann_vol=6.35%, sharpe=-0.290, max_drawdown=-28.68%, trades=165, win_rate=24.24%, avg_trade_bps=-378.198, avg_trade_bps_capital=-10.395, avg_bars_held=31.970, beta=-0.226, alpha_total=0.161, alpha_sharpe=0.323, alpha_max_drawdown=-0.154, holdout_alpha=0.003, holdout_return=-0.018, data_confidence=0.395, minbtl_years=25.916, evidence_years=10.234, monthly_turnover_one_side=0.038

## Windows

| test window | params | return | alpha |
|---|---|---|---|
| 2016-09-15 .. 2018-05-31 | {"target_window": 756} | -1.91% | +0.0451 |
| 2018-06-01 .. 2020-02-14 | {"target_window": 756} | -3.89% | +0.0221 |
| 2020-02-18 .. 2021-10-27 | {"target_window": 756} | -6.40% | +0.0401 |
| 2021-10-28 .. 2023-07-17 | {"target_window": 756} | -0.46% | +0.0084 |
| 2023-07-18 .. 2025-04-02 | {"target_window": 756} | -1.11% | +0.0482 |
| 2025-04-03 .. 2026-12-17 | {"target_window": 756} | -6.62% | -0.0029 |
