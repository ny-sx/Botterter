# FX rule sweep (2026-12-20 10:19)

- data: Dukascopy history up to 2025-12-20 (the FX gate's holdout, the newest year, is never used here)
- 52461 tests (classic rule x filter x instrument x timeframe x horizon; time rules; pairs on the later 60 %; currency strength), Benjamini-Hochberg over all; lead = q <= 0.1 and mean after a spread round trip > 0 and the same sign in >= 2/3 of the years. Few leads is the expected result.
- filter: `-` the rule alone, `htf` only with the higher timeframe's trend, `high_vol` / `low_vol` only while ATR(14) / ATR(100) is above / at most 1
- **Leads, not evidence**: write a strategy (strategies/fx/, fx/indicators.py, FAMILY, PARAM_GRID small) and run the FX gate. 'reversed' = the rule works against its stated direction (e.g. momentum that reverts).
- mean / net in bps of price per sample (unlevered) beyond holding the instrument (its mean return over the window is subtracted); h in bars of the timeframe

## Leads (118)

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hour_22_long | - | GBPNZD | H1 | 1 | as signed | 1034 | +3.57 | +0.26 | +12.53 | 0.000 | 100% |
| hour_18_long | - | GBPCHF | H1 | 4 | reversed | 1038 | -4.87 | +1.06 | -12.35 | 0.000 | 100% |
| hour_18_long | - | EURCHF | H1 | 4 | reversed | 1038 | -3.77 | +0.80 | -11.89 | 0.000 | 100% |
| hour_18_long | - | AUDCHF | H1 | 4 | reversed | 1038 | -5.85 | +0.30 | -11.71 | 0.000 | 100% |
| hour_22_long | - | EURCHF | H1 | 4 | as signed | 1031 | +3.67 | +0.70 | +11.11 | 0.000 | 100% |
| bollinger_20_contra | htf | USDTRY | H4 | 1 | as signed | 1357 | +5.38 | +0.64 | +11.09 | 0.000 | 80% |
| hour_22_long | - | EURNZD | H1 | 1 | as signed | 1034 | +3.00 | +0.62 | +10.61 | 0.000 | 100% |
| hour_18_long | - | GBPNZD | H1 | 4 | reversed | 1038 | -4.10 | +0.79 | -10.34 | 0.000 | 100% |
| hour_18_long | - | USDCHF | H1 | 4 | reversed | 1038 | -4.38 | +1.83 | -9.69 | 0.000 | 100% |
| hour_18_long | - | EURGBP | H1 | 4 | reversed | 1038 | -2.66 | +0.13 | -9.61 | 0.000 | 100% |
| hour_22_long | - | GBPCHF | H1 | 4 | as signed | 1030 | +4.25 | +0.44 | +9.51 | 0.000 | 100% |
| hour_22_long | - | EURGBP | H1 | 4 | as signed | 1031 | +3.19 | +0.65 | +9.43 | 0.000 | 100% |
| hour_22_long | - | AUDCHF | H1 | 4 | as signed | 1030 | +6.33 | +0.79 | +9.04 | 0.000 | 100% |
| hour_22_long | - | NZDCAD | H1 | 4 | as signed | 1031 | +5.33 | +0.28 | +8.94 | 0.000 | 100% |
| hour_22_long | - | AUDCAD | H1 | 4 | as signed | 1031 | +4.30 | +0.52 | +8.31 | 0.000 | 100% |
| hour_22_long | - | CHFJPY | H1 | 1 | as signed | 1025 | +2.29 | +0.22 | +8.24 | 0.000 | 100% |
| hour_22_long | - | EURCAD | H1 | 4 | as signed | 1031 | +2.87 | +0.72 | +8.21 | 0.000 | 100% |
| hour_22_long | - | USDCHF | H1 | 4 | as signed | 1031 | +3.56 | +1.00 | +7.87 | 0.000 | 100% |
| hour_18_long | - | CHFJPY | H1 | 4 | reversed | 1038 | -3.43 | +1.36 | -7.78 | 0.000 | 100% |
| bollinger_50_contra | htf | USDTRY | H4 | 1 | as signed | 868 | +4.62 | +0.04 | +7.71 | 0.000 | 100% |
| hour_18_long | - | GBPAUD | H1 | 4 | reversed | 1038 | -2.82 | +0.60 | -7.55 | 0.000 | 100% |
| hour_18_long | - | EURNZD | H1 | 4 | reversed | 1037 | -2.86 | +0.48 | -7.17 | 0.000 | 100% |
| hour_21_long | - | EURCAD | H1 | 4 | as signed | 1027 | +2.49 | +0.34 | +7.11 | 0.000 | 80% |
| hour_21_long | - | EURGBP | H1 | 4 | as signed | 1027 | +2.67 | +0.13 | +7.06 | 0.000 | 100% |
| rsi_14_contra | htf | USDTRY | H4 | 1 | as signed | 1114 | +1.90 | +0.21 | +6.94 | 0.000 | 80% |
| hour_18_long | - | NZDJPY | H1 | 4 | reversed | 1038 | -4.35 | +0.66 | -6.49 | 0.000 | 100% |
| hour_22_long | - | GBPNZD | H1 | 4 | as signed | 1030 | +3.82 | +0.51 | +6.14 | 0.000 | 100% |
| hour_18_long | - | EURCAD | H1 | 4 | reversed | 1038 | -2.16 | +0.01 | -6.09 | 0.000 | 100% |
| hour_18_long | - | EURAUD | H1 | 4 | reversed | 1038 | -2.25 | +0.18 | -5.96 | 0.000 | 100% |
| squeeze_breakout | high_vol | USDTRY | H4 | 1 | reversed | 94 | -21.69 | +6.76 | -5.92 | 0.000 | 100% |
| hour_17_long | - | USDTRY | H1 | 4 | reversed | 1040 | -15.43 | +0.50 | -5.90 | 0.000 | 100% |
| hour_21_long | - | EURAUD | H1 | 4 | as signed | 1027 | +2.49 | +0.42 | +4.95 | 0.000 | 100% |
| star | high_vol | GBRIDXGBP | H1 | 24 | as signed | 241 | +28.42 | +25.36 | +4.84 | 0.000 | 100% |
| hour_22_long | - | EURNZD | H1 | 4 | as signed | 1030 | +2.99 | +0.62 | +4.81 | 0.000 | 100% |
| hour_22_long | - | CHFJPY | H1 | 4 | as signed | 1021 | +2.77 | +0.70 | +4.72 | 0.000 | 100% |
| hour_21_long | - | EURNZD | H1 | 4 | as signed | 1025 | +2.45 | +0.07 | +4.71 | 0.000 | 100% |
| hour_22_long | - | NZDJPY | H1 | 4 | as signed | 1031 | +4.04 | +0.35 | +4.42 | 0.001 | 100% |
| bollinger_50_contra | htf | USDTRY | H4 | 6 | as signed | 324 | +6.66 | +1.86 | +4.34 | 0.001 | 100% |
| month_end_long | - | AUSIDXAUD | D1 | 1 | reversed | 139 | -27.77 | +24.08 | -4.26 | 0.002 | 83% |
| hour_20_long | - | GBRIDXGBP | H1 | 4 | reversed | 993 | -3.16 | +0.09 | -4.07 | 0.004 | 100% |
| momentum_5 | high_vol | NZDCHF | H4 | 6 | reversed | 487 | -11.04 | +3.47 | -4.00 | 0.005 | 100% |
| hour_18_long | - | GBPJPY | H1 | 4 | reversed | 1038 | -2.19 | +0.15 | -3.95 | 0.006 | 80% |
| hour_22_long | - | XAUUSD | H1 | 1 | as signed | 407 | +3.54 | +0.14 | +3.88 | 0.008 | 100% |
| rsi_14_contra | low_vol | GBRIDXGBP | D1 | 5 | as signed | 448 | +5.93 | +5.37 | +3.79 | 0.011 | 93% |
| inside_bar_break | - | EURNZD | H1 | 24 | reversed | 550 | -8.01 | +5.63 | -3.75 | 0.013 | 100% |
| inside_bar_break | low_vol | EURGBP | H1 | 4 | reversed | 467 | -2.60 | +0.06 | -3.73 | 0.014 | 80% |
| momentum_60 | high_vol | GBPNZD | H1 | 24 | reversed | 748 | -6.79 | +3.48 | -3.70 | 0.015 | 80% |
| inside_bar_break | low_vol | EURNZD | H1 | 4 | reversed | 555 | -3.15 | +0.77 | -3.68 | 0.016 | 100% |
| trendline_break | high_vol | GBPCHF | H1 | 24 | reversed | 288 | -10.80 | +6.99 | -3.67 | 0.017 | 80% |
| ichimoku | high_vol | AUDCAD | H1 | 24 | reversed | 638 | -6.45 | +2.67 | -3.64 | 0.019 | 100% |
| bollinger_50_contra | low_vol | GBRIDXGBP | D1 | 5 | as signed | 448 | +11.63 | +10.50 | +3.62 | 0.020 | 93% |
| stoch_14_contra | low_vol | GBRIDXGBP | D1 | 5 | as signed | 448 | +15.04 | +13.51 | +3.62 | 0.020 | 80% |
| heikin_ashi | high_vol | NZDCHF | H4 | 6 | reversed | 487 | -9.93 | +2.36 | -3.58 | 0.022 | 100% |
| donchian_20 | high_vol | AUDCAD | H1 | 24 | reversed | 470 | -8.17 | +4.40 | -3.57 | 0.024 | 80% |
| donchian_55 | high_vol | AUDCAD | H1 | 24 | reversed | 330 | -9.55 | +5.77 | -3.56 | 0.024 | 80% |
| star | - | NZDCAD | D1 | 1 | reversed | 138 | -17.65 | +12.60 | -3.54 | 0.026 | 84% |
| supertrend_10_3 | low_vol | GBRIDXGBP | D1 | 5 | reversed | 448 | -27.75 | +24.69 | -3.52 | 0.028 | 87% |
| swing_break | low_vol | DEUIDXEUR | D1 | 5 | reversed | 110 | -67.93 | +65.53 | -3.51 | 0.028 | 86% |
| rsi_14_contra | htf | USDTRY | H4 | 6 | as signed | 473 | +2.00 | +0.34 | +3.50 | 0.029 | 100% |
| supertrend_10_3 | low_vol | CADCHF | H1 | 24 | reversed | 586 | -6.53 | +0.22 | -3.50 | 0.030 | 80% |

## Portfolio tests (1851 cells, their own BH; |t| needed for q <= 0.1: 3.11)

One basket per asset class and over all instruments, each signal sized to 1 % volatility over the horizon, beyond holding the same instruments; mean / net in bps of the basket per sample (module docstring). `tsmom_<n>` = daily time-series momentum over n days (CTA trend).

### Portfolio leads (8)

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rsi_14_contra | low_vol | basket:index | D1 | 5 | as signed | 576 | +2.39 | +2.07 | +3.81 | 0.023 | 93% |
| bollinger_50_contra | low_vol | basket:index | D1 | 5 | as signed | 576 | +4.30 | +3.70 | +3.57 | 0.042 | 80% |
| cci_20_contra | low_vol | basket:index | D1 | 5 | as signed | 576 | +5.16 | +4.46 | +3.48 | 0.050 | 80% |
| bollinger_20_contra | low_vol | basket:index | D1 | 5 | as signed | 576 | +4.23 | +3.65 | +3.43 | 0.055 | 80% |
| tsmom_21 | - | basket:index | D1 | 21 | reversed | 199 | -15.17 | +14.48 | -3.40 | 0.057 | 80% |
| momentum_20 | low_vol | basket:index | D1 | 5 | reversed | 576 | -8.22 | +6.73 | -3.18 | 0.084 | 73% |
| stoch_14_contra | low_vol | basket:index | D1 | 5 | as signed | 576 | +5.31 | +4.50 | +3.15 | 0.090 | 80% |
| rsi_14_contra | low_vol | basket:index | D1 | 1 | as signed | 2683 | +0.89 | +0.17 | +3.13 | 0.093 | 80% |

### Strongest 20 portfolio cells by |t|

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|
| rsi_2_contra | low_vol | basket:forex | H4 | 1 | as signed | 5656 | +1.87 | -14.12 | +5.01 | 0.001 | 100% |
| bollinger_20_contra | low_vol | basket:forex | H4 | 1 | as signed | 5656 | +1.17 | -9.70 | +4.48 | 0.006 | 100% |
| momentum_5 | htf | basket:forex | H4 | 1 | reversed | 6192 | -2.97 | -25.10 | -4.42 | 0.006 | 80% |
| momentum_5 | low_vol | basket:forex | H4 | 1 | reversed | 5656 | -2.40 | -27.13 | -4.35 | 0.006 | 100% |
| rsi_2_contra | - | basket:forex | H4 | 1 | as signed | 6194 | +1.55 | -13.41 | +4.18 | 0.011 | 80% |
| momentum_5 | - | basket:forex | H4 | 1 | reversed | 6194 | -2.12 | -25.34 | -4.14 | 0.011 | 80% |
| bollinger_20_contra | - | basket:forex | H4 | 1 | as signed | 6194 | +1.05 | -9.27 | +3.92 | 0.022 | 80% |
| cci_20_contra | low_vol | basket:forex | H4 | 1 | as signed | 5656 | +1.21 | -12.08 | +3.89 | 0.022 | 100% |
| rsi_2_contra | low_vol | basket:all | H4 | 1 | as signed | 5731 | +1.24 | -11.74 | +3.88 | 0.022 | 100% |
| heikin_ashi | htf | basket:forex | H4 | 1 | reversed | 6191 | -2.58 | -25.45 | -3.82 | 0.023 | 100% |
| rsi_14_contra | low_vol | basket:index | D1 | 5 | as signed | 576 | +2.39 | +2.07 | +3.81 | 0.023 | 93% |
| rsi_14_contra | low_vol | basket:forex | H4 | 1 | as signed | 5656 | +0.53 | -4.92 | +3.68 | 0.035 | 100% |
| pin_bar | - | basket:forex | H4 | 1 | reversed | 3817 | -4.05 | -24.65 | -3.65 | 0.035 | 80% |
| bollinger_50_contra | low_vol | basket:forex | H4 | 1 | as signed | 5656 | +0.96 | -10.12 | +3.65 | 0.035 | 100% |
| momentum_20 | low_vol | basket:forex | H4 | 1 | reversed | 5656 | -1.94 | -27.60 | -3.60 | 0.039 | 100% |
| bollinger_50_contra | low_vol | basket:index | D1 | 5 | as signed | 576 | +4.30 | +3.70 | +3.57 | 0.042 | 80% |
| momentum_5 | low_vol | basket:all | H4 | 1 | reversed | 5731 | -1.64 | -22.20 | -3.52 | 0.047 | 100% |
| cci_20_contra | - | basket:forex | H4 | 1 | as signed | 6194 | +1.10 | -11.48 | +3.49 | 0.049 | 80% |
| cci_20_contra | low_vol | basket:index | D1 | 5 | as signed | 576 | +5.16 | +4.46 | +3.48 | 0.050 | 80% |
| bollinger_20_contra | low_vol | basket:index | D1 | 5 | as signed | 576 | +4.23 | +3.65 | +3.43 | 0.055 | 80% |

## Strongest 40 by |t| (incl. non-leads)

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|
| hour_20_long | - | USDNOK | H1 | 1 | reversed | 1036 | -6.58 | -9.34 | -18.62 | 0.000 | 100% |
| hour_18_long | - | USDNOK | H1 | 4 | reversed | 1038 | -11.64 | -4.27 | -16.80 | 0.000 | 100% |
| hour_20_long | - | USDSEK | H1 | 1 | reversed | 1036 | -5.50 | -5.81 | -16.74 | 0.000 | 100% |
| hour_23_long | - | USDNOK | H1 | 1 | as signed | 1032 | +4.65 | -11.26 | +14.91 | 0.000 | 100% |
| hour_20_long | - | USDTRY | H1 | 1 | reversed | 1036 | -8.61 | -6.32 | -14.69 | 0.000 | 100% |
| hour_19_long | - | USDNOK | H1 | 4 | reversed | 1037 | -8.73 | -7.19 | -14.69 | 0.000 | 100% |
| hour_23_long | - | USDTRY | H1 | 4 | as signed | 1027 | +6.94 | -7.99 | +14.12 | 0.000 | 100% |
| hour_18_long | - | USDSEK | H1 | 4 | reversed | 1038 | -9.36 | -1.95 | -13.98 | 0.000 | 100% |
| hour_22_long | - | USDNOK | H1 | 4 | as signed | 1015 | +9.60 | -6.32 | +13.83 | 0.000 | 100% |
| momentum_20 | htf | USDTRY | H1 | 1 | reversed | 17655 | -1.41 | -13.52 | -13.21 | 0.000 | 80% |
| hour_18_long | - | CADCHF | H1 | 4 | reversed | 1038 | -5.72 | -0.58 | -13.01 | 0.000 | 80% |
| hour_20_long | - | USDPLN | H1 | 1 | reversed | 1036 | -3.68 | -8.31 | -12.95 | 0.000 | 100% |
| hour_23_long | - | USDSEK | H1 | 1 | as signed | 1033 | +3.55 | -7.76 | +12.94 | 0.000 | 100% |
| hour_20_long | - | CADCHF | H1 | 1 | reversed | 1036 | -2.93 | -3.37 | -12.93 | 0.000 | 80% |
| hour_22_long | - | AUDNZD | H1 | 1 | as signed | 1035 | +2.74 | -0.93 | +12.56 | 0.000 | 100% |
| hour_22_long | - | GBPNZD | H1 | 1 | as signed | 1034 | +3.57 | +0.26 | +12.53 | 0.000 | 100% |
| hour_18_long | - | NZDCHF | H1 | 4 | reversed | 1038 | -6.23 | -1.34 | -12.47 | 0.000 | 100% |
| hour_20_long | - | USDZAR | H1 | 1 | reversed | 1036 | -4.06 | -3.86 | -12.46 | 0.000 | 100% |
| hour_18_long | - | GBPCHF | H1 | 4 | reversed | 1038 | -4.87 | +1.06 | -12.35 | 0.000 | 100% |
| hour_21_long | - | USDTRY | H1 | 4 | as signed | 1026 | +10.79 | -4.14 | +12.16 | 0.000 | 80% |
| hour_22_long | - | USDTRY | H1 | 4 | as signed | 1024 | +9.93 | -5.00 | +12.10 | 0.000 | 100% |
| momentum_5 | - | USDTRY | H4 | 1 | reversed | 6236 | -5.46 | -9.47 | -12.09 | 0.000 | 80% |
| hour_22_long | - | USDSEK | H1 | 4 | as signed | 1014 | +7.80 | -3.51 | +11.99 | 0.000 | 100% |
| hour_18_long | - | EURCHF | H1 | 4 | reversed | 1038 | -3.77 | +0.80 | -11.89 | 0.000 | 100% |
| hour_22_long | - | EURGBP | H1 | 1 | as signed | 1035 | +1.89 | -0.65 | +11.78 | 0.000 | 80% |
| hour_18_long | - | AUDCHF | H1 | 4 | reversed | 1038 | -5.85 | +0.30 | -11.71 | 0.000 | 100% |
| hour_22_long | - | GBPCHF | H1 | 1 | as signed | 1034 | +2.79 | -1.01 | +11.68 | 0.000 | 100% |
| momentum_5 | low_vol | USDTRY | H4 | 1 | reversed | 3953 | -4.94 | -9.99 | -11.59 | 0.000 | 100% |
| hour_21_long | - | NZDCAD | H1 | 1 | reversed | 1035 | -2.98 | -2.07 | -11.53 | 0.000 | 100% |
| hour_19_long | - | USDSEK | H1 | 4 | reversed | 1037 | -6.78 | -4.53 | -11.49 | 0.000 | 100% |
| hour_22_long | - | CADCHF | H1 | 4 | as signed | 1030 | +4.92 | -1.39 | +11.35 | 0.000 | 100% |
| hour_22_long | - | EURCHF | H1 | 4 | as signed | 1031 | +3.67 | +0.70 | +11.11 | 0.000 | 100% |
| bollinger_20_contra | htf | USDTRY | H4 | 1 | as signed | 1357 | +5.38 | +0.64 | +11.09 | 0.000 | 80% |
| hour_23_long | - | USDTRY | H1 | 1 | as signed | 1027 | +4.12 | -10.81 | +11.08 | 0.000 | 100% |
| hour_20_long | - | GBPCHF | H1 | 1 | reversed | 1036 | -2.20 | -1.61 | -11.06 | 0.000 | 100% |
| hour_21_long | - | AUDCHF | H1 | 1 | reversed | 1036 | -3.36 | -2.19 | -10.92 | 0.000 | 100% |
| hour_22_long | - | USDPLN | H1 | 4 | as signed | 1028 | +6.82 | -5.17 | +10.84 | 0.000 | 100% |
| momentum_20 | low_vol | USDTRY | H1 | 1 | reversed | 15523 | -1.12 | -13.81 | -10.71 | 0.000 | 80% |
| hour_20_long | - | EURGBP | H1 | 1 | reversed | 1036 | -1.55 | -0.99 | -10.70 | 0.000 | 80% |
| hour_21_long | - | USDNOK | H1 | 1 | reversed | 1036 | -4.33 | -11.59 | -10.69 | 0.000 | 100% |

## Per rule (tests / leads by filter)

| rule | - | htf | high_vol | low_vol |
|---|---|---|---|---|
| hour_22_long | 146 / 17 |  |  |  |
| hour_18_long | 156 / 13 |  |  |  |
| inside_bar_break | 362 / 2 | 358 / 1 | 352 / 1 | 358 / 3 |
| star | 362 / 3 | 339 / 1 | 294 / 2 | 345 / 1 |
| trendline_break | 362 / 2 | 347 / 0 | 351 / 3 | 360 / 2 |
| bollinger_20_contra | 364 / 1 | 363 / 1 | 363 / 0 | 364 / 3 |
| bollinger_50_contra | 364 / 0 | 363 / 2 | 363 / 1 | 364 / 2 |
| rsi_14_contra | 364 / 0 | 363 / 2 | 363 / 0 | 364 / 3 |
| hour_21_long | 153 / 4 |  |  |  |
| pin_bar | 362 / 3 | 362 / 0 | 362 / 1 | 362 / 0 |
| cci_20_contra | 364 / 0 | 363 / 0 | 363 / 0 | 364 / 3 |
| donchian_20 | 362 / 2 | 362 / 0 | 362 / 1 | 362 / 0 |
| macd_12_26_9 | 364 / 0 | 363 / 1 | 363 / 2 | 364 / 0 |
| momentum_20 | 364 / 1 | 363 / 0 | 363 / 0 | 364 / 2 |
| squeeze_breakout | 349 / 0 | 298 / 0 | 188 / 2 | 314 / 1 |
| swing_break | 362 / 1 | 362 / 1 | 357 / 0 | 362 / 1 |
| donchian_55 | 362 / 1 | 362 / 0 | 353 / 1 | 359 / 0 |
| engulfing | 363 / 0 | 362 / 2 | 362 / 0 | 362 / 0 |
| momentum_60 | 364 / 0 | 363 / 0 | 363 / 2 | 364 / 0 |
| month_end_long | 102 / 2 |  |  |  |
| parabolic_sar | 364 / 0 | 363 / 0 | 363 / 0 | 364 / 2 |
| stoch_14_contra | 364 / 0 | 363 / 0 | 363 / 0 | 364 / 2 |
| supertrend_10_3 | 364 / 0 | 363 / 0 | 363 / 0 | 364 / 2 |
| triangle_break | 362 / 1 | 340 / 0 | 294 / 1 | 356 / 0 |
| aroon_25 | 364 / 1 | 363 / 0 | 363 / 0 | 364 / 0 |
| double_top_bottom | 313 / 0 | 159 / 0 | 154 / 1 | 170 / 0 |
| heikin_ashi | 364 / 0 | 364 / 0 | 363 / 1 | 364 / 0 |
| hour_17_long | 156 / 1 |  |  |  |
| hour_20_long | 153 / 1 |  |  |  |
| ichimoku | 364 / 0 | 363 / 0 | 363 / 1 | 363 / 0 |
| momentum_5 | 364 / 0 | 363 / 0 | 363 / 1 | 364 / 0 |
| obv_20 | 364 / 0 | 363 / 0 | 363 / 1 | 364 / 0 |
| three_soldiers | 347 / 0 | 230 / 0 | 191 / 1 | 175 / 0 |
| weekday_fri_long | 104 / 1 |  |  |  |
| adx_14_trend | 363 / 0 | 363 / 0 | 362 / 0 | 363 / 0 |
| currency_strength_20 | 144 / 0 |  |  |  |
| head_shoulders | 6 / 0 |  |  |  |
| hour_00_long | 147 / 0 |  |  |  |
| hour_01_long | 152 / 0 |  |  |  |
| hour_02_long | 153 / 0 |  |  |  |
| hour_03_long | 153 / 0 |  |  |  |
| hour_04_long | 153 / 0 |  |  |  |
| hour_05_long | 152 / 0 |  |  |  |
| hour_06_long | 153 / 0 |  |  |  |
| hour_07_long | 156 / 0 |  |  |  |
| hour_08_long | 156 / 0 |  |  |  |
| hour_09_long | 156 / 0 |  |  |  |
| hour_10_long | 156 / 0 |  |  |  |
| hour_11_long | 156 / 0 |  |  |  |
| hour_12_long | 156 / 0 |  |  |  |
| hour_13_long | 156 / 0 |  |  |  |
| hour_14_long | 156 / 0 |  |  |  |
| hour_15_long | 156 / 0 |  |  |  |
| hour_16_long | 156 / 0 |  |  |  |
| hour_19_long | 156 / 0 |  |  |  |
| hour_23_long | 147 / 0 |  |  |  |
| ma_cross_10_50 | 364 / 0 | 363 / 0 | 363 / 0 | 364 / 0 |
| ma_cross_20_100 | 364 / 0 | 363 / 0 | 363 / 0 | 364 / 0 |
| pair_spread_contra | 280 / 0 |  |  |  |
| range_breakout_20 | 34 / 0 | 24 / 0 |  | 33 / 0 |
| rsi_2_contra | 364 / 0 | 363 / 0 | 363 / 0 | 364 / 0 |
| rsi_divergence | 334 / 0 | 152 / 0 | 160 / 0 | 200 / 0 |
| tokyo_range_break_london | 156 / 0 | 156 / 0 | 156 / 0 | 156 / 0 |
| volume_breakout_20 | 283 / 0 | 261 / 0 | 256 / 0 | 230 / 0 |
| weekday_mon_long | 104 / 0 |  |  |  |
| weekday_thu_long | 104 / 0 |  |  |  |
| weekday_tue_long | 104 / 0 |  |  |  |
| weekday_wed_long | 104 / 0 |  |  |  |
