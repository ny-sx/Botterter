# FX rule sweep (2026-12-18 23:04)

- data: Dukascopy history up to 2025-12-18 (the FX gate's holdout, the newest year, is never used here)
- 114 tests (classic rule x filter x instrument x timeframe x horizon; time rules; pairs on the later 60 %; currency strength), Benjamini-Hochberg over all; lead = q <= 0.1 and mean after a spread round trip > 0 and the same sign in >= 2/3 of the years. Few leads is the expected result.
- filter: `-` the rule alone, `htf` only with the higher timeframe's trend, `high_vol` / `low_vol` only while ATR(14) / ATR(100) is above / at most 1
- **Leads, not evidence**: write a strategy (strategies/fx/, fx/indicators.py, FAMILY, PARAM_GRID small) and run the FX gate. 'reversed' = the rule works against its stated direction (e.g. momentum that reverts).
- mean / net in bps of price per sample (unlevered) beyond holding the instrument (its mean return over the window is subtracted); h in bars of the timeframe

## Leads (0)

none

## Strongest 40 by |t| (incl. non-leads)

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rsi_14_contra | low_vol | EURUSD | H1 | 1 | as signed | 156 | +0.38 | +0.18 | +3.02 | 0.154 | 100% |
| bollinger_50_contra | low_vol | EURUSD | H1 | 1 | as signed | 156 | +0.79 | +0.38 | +3.00 | 0.154 | 100% |
| stoch_14_contra | low_vol | EURUSD | H1 | 1 | as signed | 156 | +1.01 | +0.22 | +2.15 | 0.958 | 100% |
| engulfing | - | EURUSD | H1 | 4 | as signed | 60 | +8.19 | +6.29 | +2.04 | 0.958 | 100% |
| cci_20_contra | low_vol | EURUSD | H1 | 1 | as signed | 156 | +0.87 | +0.17 | +1.80 | 0.958 | 100% |
| bollinger_20_contra | low_vol | EURUSD | H1 | 1 | as signed | 156 | +0.78 | +0.18 | +1.78 | 0.958 | 100% |
| momentum_5 | low_vol | EURUSD | H1 | 1 | reversed | 155 | -1.87 | -0.03 | -1.68 | 0.958 | 100% |
| rsi_14_contra | htf | EURUSD | H1 | 1 | as signed | 122 | +0.47 | +0.24 | +1.60 | 0.958 | 100% |
| parabolic_sar | low_vol | EURUSD | H1 | 1 | reversed | 156 | -1.72 | -0.18 | -1.55 | 0.958 | 100% |
| stoch_14_contra | - | EURUSD | H1 | 1 | as signed | 488 | +0.51 | -0.31 | +1.49 | 0.958 | 100% |
| obv_20 | low_vol | EURUSD | H1 | 1 | reversed | 156 | -1.64 | -0.26 | -1.48 | 0.958 | 100% |
| parabolic_sar | - | EURUSD | H1 | 4 | reversed | 124 | -3.78 | +1.88 | -1.39 | 0.958 | 100% |
| rsi_2_contra | - | EURUSD | H1 | 4 | as signed | 124 | +2.48 | +1.43 | +1.36 | 0.958 | 100% |
| ichimoku | htf | EURUSD | H1 | 1 | as signed | 110 | +2.61 | +0.71 | +1.26 | 0.958 | 100% |
| supertrend_10_3 | low_vol | EURUSD | H1 | 1 | reversed | 156 | -1.36 | -0.54 | -1.22 | 0.958 | 100% |
| obv_20 | - | EURUSD | H1 | 1 | reversed | 484 | -0.87 | -1.03 | -1.22 | 0.958 | 100% |
| adx_14_trend | htf | EURUSD | H1 | 1 | as signed | 92 | +2.82 | +0.92 | +1.21 | 0.958 | 100% |
| cci_20_contra | htf | EURUSD | H1 | 1 | as signed | 130 | +1.01 | +0.24 | +1.20 | 0.958 | 100% |
| adx_14_trend | high_vol | EURUSD | H1 | 1 | as signed | 155 | +1.81 | -0.09 | +1.19 | 0.958 | 100% |
| bollinger_20_contra | htf | EURUSD | H1 | 1 | as signed | 130 | +0.84 | +0.19 | +1.14 | 0.958 | 100% |
| bollinger_20_contra | - | EURUSD | H1 | 4 | as signed | 120 | +1.63 | +0.89 | +1.13 | 0.958 | 100% |
| stoch_14_contra | htf | EURUSD | H1 | 1 | as signed | 135 | +0.73 | +0.07 | +1.12 | 0.958 | 100% |
| cci_20_contra | - | EURUSD | H1 | 4 | as signed | 120 | +1.86 | +0.97 | +1.11 | 0.958 | 100% |
| obv_20 | - | EURUSD | H1 | 4 | reversed | 120 | -3.05 | +1.15 | -1.09 | 0.958 | 100% |
| ichimoku | high_vol | EURUSD | H1 | 1 | as signed | 150 | +1.69 | -0.21 | +1.07 | 0.958 | 100% |
| bollinger_50_contra | htf | EURUSD | H1 | 1 | as signed | 104 | +0.81 | +0.26 | +1.05 | 0.958 | 100% |
| stoch_14_contra | - | EURUSD | H1 | 4 | as signed | 121 | +1.46 | +0.62 | +1.05 | 0.958 | 100% |
| rsi_2_contra | low_vol | EURUSD | H1 | 1 | as signed | 156 | +0.73 | -0.28 | +1.03 | 0.958 | 100% |
| ma_cross_10_50 | low_vol | EURUSD | H1 | 1 | reversed | 156 | -1.12 | -0.78 | -1.00 | 0.958 | 100% |
| adx_14_trend | - | EURUSD | H1 | 1 | as signed | 244 | +1.07 | -0.83 | +1.00 | 0.958 | 100% |
| heikin_ashi | high_vol | EURUSD | H1 | 4 | reversed | 66 | -3.91 | +2.01 | -0.96 | 0.958 | 100% |
| ma_cross_20_100 | - | EURUSD | H1 | 4 | reversed | 100 | -3.07 | +1.17 | -0.95 | 0.958 | 100% |
| macd_12_26_9 | - | EURUSD | H1 | 1 | reversed | 470 | -0.68 | -1.22 | -0.94 | 0.958 | 100% |
| obv_20 | high_vol | EURUSD | H1 | 4 | reversed | 66 | -3.81 | +1.91 | -0.93 | 0.958 | 100% |
| bollinger_50_contra | - | EURUSD | H1 | 4 | as signed | 112 | +1.34 | +0.62 | +0.92 | 0.958 | 100% |
| ma_cross_20_100 | high_vol | EURUSD | H1 | 4 | reversed | 66 | -3.68 | +1.78 | -0.90 | 0.958 | 100% |
| ma_cross_20_100 | high_vol | EURUSD | H1 | 1 | reversed | 248 | -1.01 | -0.89 | -0.89 | 0.958 | 100% |
| supertrend_10_3 | - | EURUSD | H1 | 4 | reversed | 122 | -2.41 | +0.51 | -0.87 | 0.958 | 100% |
| momentum_60 | high_vol | EURUSD | H1 | 4 | reversed | 66 | -3.46 | +1.56 | -0.85 | 0.958 | 100% |
| momentum_60 | - | EURUSD | H1 | 4 | reversed | 110 | -2.52 | +0.62 | -0.85 | 0.958 | 100% |

## Per rule (tests / leads by filter)

| rule | - | htf | high_vol | low_vol |
|---|---|---|---|---|
| adx_14_trend | 2 / 0 | 1 / 0 | 1 / 0 |  |
| aroon_25 | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| bollinger_20_contra | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| bollinger_50_contra | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| cci_20_contra | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| engulfing | 2 / 0 |  |  |  |
| heikin_ashi | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| ichimoku | 2 / 0 | 1 / 0 | 1 / 0 |  |
| ma_cross_10_50 | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| ma_cross_20_100 | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| macd_12_26_9 | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| momentum_20 | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| momentum_5 | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| momentum_60 | 2 / 0 | 2 / 0 | 2 / 0 | 1 / 0 |
| obv_20 | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| parabolic_sar | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| pin_bar | 1 / 0 |  |  |  |
| rsi_14_contra | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| rsi_2_contra | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| stoch_14_contra | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
| supertrend_10_3 | 2 / 0 | 1 / 0 | 2 / 0 | 1 / 0 |
