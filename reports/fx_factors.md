# FX rule sweep (2026-12-19 09:44)

- data: Dukascopy history up to 2025-12-19 (the FX gate's holdout, the newest year, is never used here)
- 163 tests (classic rule x filter x instrument x timeframe x horizon; time rules; pairs on the later 60 %; currency strength), Benjamini-Hochberg over all; lead = q <= 0.1 and mean after a spread round trip > 0 and the same sign in >= 2/3 of the years. Few leads is the expected result.
- filter: `-` the rule alone, `htf` only with the higher timeframe's trend, `high_vol` / `low_vol` only while ATR(14) / ATR(100) is above / at most 1
- **Leads, not evidence**: write a strategy (strategies/fx/, fx/indicators.py, FAMILY, PARAM_GRID small) and run the FX gate. 'reversed' = the rule works against its stated direction (e.g. momentum that reverts).
- mean / net in bps of price per sample (unlevered) beyond holding the instrument (its mean return over the window is subtracted); h in bars of the timeframe

## Leads (0)

none

## Strongest 40 by |t| (incl. non-leads)

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|
| pin_bar | low_vol | EURUSD | H1 | 1 | reversed | 62 | -4.14 | +2.24 | -2.91 | 0.328 | 100% |
| rsi_14_contra | low_vol | EURUSD | H1 | 1 | as signed | 490 | +0.28 | +0.03 | +2.81 | 0.328 | 100% |
| ma_cross_10_50 | low_vol | EURUSD | H1 | 4 | reversed | 134 | -6.06 | +4.16 | -2.64 | 0.328 | 100% |
| supertrend_10_3 | low_vol | EURUSD | H1 | 4 | reversed | 134 | -6.04 | +4.14 | -2.63 | 0.328 | 100% |
| ichimoku | low_vol | EURUSD | H1 | 4 | reversed | 89 | -7.28 | +5.38 | -2.49 | 0.328 | 100% |
| rsi_14_contra | low_vol | EURUSD | H1 | 4 | as signed | 134 | +1.02 | +0.76 | +2.48 | 0.328 | 100% |
| ichimoku | low_vol | EURUSD | H1 | 1 | reversed | 292 | -1.72 | -0.18 | -2.29 | 0.328 | 100% |
| momentum_20 | low_vol | EURUSD | H1 | 4 | reversed | 134 | -5.28 | +3.38 | -2.28 | 0.328 | 100% |
| obv_20 | low_vol | EURUSD | H1 | 4 | reversed | 134 | -5.27 | +3.37 | -2.28 | 0.328 | 100% |
| engulfing | - | EURUSD | H1 | 4 | as signed | 125 | +5.49 | +3.59 | +2.27 | 0.328 | 100% |
| ma_cross_10_50 | - | EURUSD | H1 | 4 | reversed | 232 | -4.32 | +2.42 | -2.25 | 0.328 | 100% |
| momentum_5 | low_vol | EURUSD | H1 | 1 | reversed | 488 | -1.29 | -0.61 | -2.23 | 0.328 | 100% |
| supertrend_10_3 | low_vol | EURUSD | H1 | 1 | reversed | 490 | -1.28 | -0.62 | -2.22 | 0.328 | 100% |
| bollinger_50_contra | low_vol | EURUSD | H1 | 4 | as signed | 134 | +1.76 | +1.21 | +2.19 | 0.328 | 100% |
| ma_cross_10_50 | htf | EURUSD | H1 | 4 | reversed | 137 | -5.18 | +3.28 | -2.14 | 0.349 | 100% |
| supertrend_10_3 | - | EURUSD | H1 | 4 | reversed | 242 | -3.82 | +1.92 | -2.04 | 0.394 | 100% |
| bollinger_50_contra | low_vol | EURUSD | H1 | 1 | as signed | 490 | +0.42 | -0.11 | +2.01 | 0.394 | 100% |
| supertrend_10_3 | htf | EURUSD | H1 | 4 | reversed | 127 | -5.04 | +3.14 | -2.01 | 0.394 | 100% |
| rsi_2_contra | low_vol | EURUSD | H1 | 1 | as signed | 490 | +0.71 | -0.26 | +2.00 | 0.394 | 100% |
| engulfing | low_vol | EURUSD | H1 | 1 | reversed | 109 | -2.16 | +0.26 | -1.87 | 0.495 | 100% |
| ma_cross_10_50 | - | EURUSD | H1 | 1 | reversed | 934 | -0.87 | -1.03 | -1.84 | 0.495 | 100% |
| cci_20_contra | low_vol | EURUSD | H1 | 4 | as signed | 134 | +2.07 | +1.31 | +1.82 | 0.495 | 100% |
| ma_cross_10_50 | low_vol | EURUSD | H1 | 1 | reversed | 490 | -1.05 | -0.85 | -1.81 | 0.495 | 100% |
| adx_14_trend | low_vol | EURUSD | H1 | 1 | reversed | 131 | -1.87 | -0.03 | -1.73 | 0.568 | 100% |
| ma_cross_10_50 | high_vol | EURUSD | H1 | 4 | reversed | 107 | -4.95 | +3.05 | -1.70 | 0.575 | 100% |
| momentum_5 | low_vol | EURUSD | H1 | 4 | reversed | 134 | -3.93 | +2.03 | -1.69 | 0.575 | 100% |
| stoch_14_contra | low_vol | EURUSD | H1 | 4 | as signed | 134 | +1.66 | +0.87 | +1.66 | 0.579 | 100% |
| momentum_60 | low_vol | EURUSD | H1 | 4 | reversed | 134 | -3.84 | +1.94 | -1.65 | 0.579 | 100% |
| parabolic_sar | high_vol | EURUSD | H1 | 1 | as signed | 394 | +1.32 | -0.58 | +1.58 | 0.635 | 100% |
| ma_cross_10_50 | htf | EURUSD | H1 | 1 | reversed | 543 | -1.00 | -0.90 | -1.57 | 0.635 | 100% |
| obv_20 | low_vol | EURUSD | H1 | 1 | reversed | 490 | -0.89 | -1.01 | -1.54 | 0.645 | 100% |
| heikin_ashi | low_vol | EURUSD | H1 | 4 | reversed | 134 | -3.42 | +1.52 | -1.46 | 0.675 | 100% |
| rsi_2_contra | - | EURUSD | H1 | 4 | as signed | 244 | +1.78 | +0.74 | +1.46 | 0.675 | 100% |
| ichimoku | - | EURUSD | H1 | 4 | reversed | 138 | -3.75 | +1.85 | -1.46 | 0.675 | 100% |
| momentum_60 | - | EURUSD | H1 | 4 | reversed | 230 | -2.79 | +0.89 | -1.44 | 0.675 | 100% |
| ma_cross_20_100 | - | EURUSD | H1 | 4 | reversed | 220 | -2.85 | +0.95 | -1.42 | 0.675 | 100% |
| ma_cross_20_100 | - | EURUSD | H1 | 1 | reversed | 884 | -0.69 | -1.21 | -1.41 | 0.675 | 100% |
| momentum_20 | low_vol | EURUSD | H1 | 1 | reversed | 489 | -0.81 | -1.09 | -1.41 | 0.675 | 100% |
| bollinger_20_contra | low_vol | EURUSD | H1 | 1 | as signed | 490 | +0.38 | -0.24 | +1.40 | 0.675 | 100% |
| momentum_20 | - | EURUSD | H1 | 1 | reversed | 961 | -0.63 | -1.27 | -1.36 | 0.691 | 100% |

## Per rule (tests / leads by filter)

| rule | - | htf | high_vol | low_vol |
|---|---|---|---|---|
| adx_14_trend | 2 / 0 | 2 / 0 | 2 / 0 | 1 / 0 |
| aroon_25 | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| bollinger_20_contra | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| bollinger_50_contra | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| cci_20_contra | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| donchian_20 | 1 / 0 |  |  |  |
| engulfing | 2 / 0 | 2 / 0 | 1 / 0 | 2 / 0 |
| heikin_ashi | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| ichimoku | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| ma_cross_10_50 | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| ma_cross_20_100 | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| macd_12_26_9 | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| momentum_20 | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| momentum_5 | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| momentum_60 | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| obv_20 | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| parabolic_sar | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| pin_bar | 2 / 0 |  |  | 1 / 0 |
| rsi_14_contra | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| rsi_2_contra | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| stoch_14_contra | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| supertrend_10_3 | 2 / 0 | 2 / 0 | 2 / 0 | 2 / 0 |
| tokyo_range_break_london | 1 / 0 |  |  |  |
