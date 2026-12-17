# eq_announcement_volume_premium (moomoo / US equities) — FAIL

- file: `strategies/eq/eq_announcement_volume_premium.py`  code hash 845e023fc428065a
- execution close, family eq_event, period 2015-01-02 .. 2026-12-16, 250 symbols, grid 1, final params {"slots": 4}
- costs: {"commission_bps": 13.2, "fx_bps": 0, "spread_tiers_bps": [[1000000000, 1], [200000000, 2], [50000000, 4], [0, 8]], "borrow_annual": 0.015, "delay_bars": 1, "max_gross": 1.0}
- survivorship: the universe is today's most traded names; results on the past are optimistic.
- one-side turnover 137% per month (reference: anomalies above ~50 %/month rarely survive costs, Novy-Marx & Velikov 2016)

## Checks

| check | ok | detail |
|---|---|---|
| causality | ✅ | ok for 1 param set(s); ok (11 cut points, incl. decision rows) |
| shorting | ✅ | long only |
| min_trades_oos | ✅ | 777 >= 30 |
| oos_alpha | ✅ | alpha +0.4982 (sum of daily), SR 0.26, beta 0.41; raw return +151.46% |
| deflated_sharpe | ✅ | DSR(alpha) 0.802 > 0.5 (N=1 = grid 1 + earlier equity trials in family 0 + earlier versions 0) |
| oos_drawdown | ❌ | |-0.3317| <= 0.25 |
| costs_stressed | ❌ | alpha with costs and borrow x2: -0.0951 > 0 (raw +38.95%) |
| sign_flip | ✅ | p=0.031 < 0.05 (alpha, random daily directions) |
| window_consistency | ❌ | 67% of 6 windows with positive alpha >= 67% |
| holdout | ❌ | last 365 days (hidden from research): alpha -0.0489 > 0, raw -4.89% |

## Out of sample (stitched)

bars=2578, total_return=151.46%, ann_return=9.43%, ann_vol=19.93%, sharpe=0.551, max_drawdown=-33.17%, trades=777, win_rate=52.90%, avg_trade_bps=68.441, avg_trade_bps_capital=15.151, avg_bars_held=5.014, beta=0.413, alpha_total=0.498, alpha_sharpe=0.263, alpha_max_drawdown=-0.360, holdout_alpha=-0.049, holdout_return=-0.049, data_confidence=0.262, minbtl_years=39.003, evidence_years=10.230, monthly_turnover_one_side=1.374

## Windows

| test window | params | return | alpha |
|---|---|---|---|
| 2016-09-15 .. 2018-05-31 | {"slots": 4} | +24.65% | +0.1188 |
| 2018-06-01 .. 2020-02-13 | {"slots": 4} | +2.84% | -0.0689 |
| 2020-02-14 .. 2021-10-27 | {"slots": 4} | +11.50% | -0.0177 |
| 2021-10-28 .. 2023-07-14 | {"slots": 4} | +14.00% | +0.1822 |
| 2023-07-17 .. 2025-04-01 | {"slots": 4} | +30.35% | +0.1944 |
| 2025-04-02 .. 2026-12-16 | {"slots": 4} | +18.40% | +0.0895 |
