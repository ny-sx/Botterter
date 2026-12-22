# FX rule sweep (2026-12-22 09:45)

- data: Dukascopy history (XM's own bars where Dukascopy has none) up to 2025-12-22 (the FX gate's holdout, the newest year, is never used here)
- 52639 tests (classic rule x filter x instrument x timeframe x horizon; time rules; pairs on the later 60 %; currency strength), Benjamini-Hochberg over all; lead = q <= 0.1 and mean after a spread round trip and the swaps > 0 and the same sign in >= 2/3 of the years. Few leads is the expected result.
- swaps from the newest fx_symbols snapshot for 52 of 52 instruments; paid swaps only, credits not counted; `swap_bps` = swaps paid per sample on the side traded (included in net)
- filter: `-` the rule alone, `htf` only with the higher timeframe's trend, `high_vol` / `low_vol` only while ATR(14) / ATR(100) is above / at most 1
- **Leads, not evidence**: write a strategy (strategies/fx/, fx/indicators.py, FAMILY, PARAM_GRID small) and run the FX gate. 'reversed' = the rule works against its stated direction (e.g. momentum that reverts).
- mean / net in bps of price per sample (unlevered) beyond holding the instrument (its mean return over the window is subtracted); h in bars of the timeframe

## Leads (95)

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | swap_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hour_22_long | - | GBPNZD | H1 | 1 | as signed | 1035 | +3.56 | +0.25 | 0.00 | +12.52 | 0.000 | 100% |
| hour_22_long | - | EURCHF | H1 | 4 | as signed | 1031 | +3.67 | +0.70 | 0.00 | +11.11 | 0.000 | 100% |
| hour_22_long | - | EURNZD | H1 | 1 | as signed | 1035 | +3.00 | +0.62 | 0.00 | +10.62 | 0.000 | 100% |
| hour_18_long | - | EURGBP | H1 | 4 | reversed | 1038 | -2.66 | +0.13 | 0.00 | -9.61 | 0.000 | 100% |
| hour_22_long | - | GBPCHF | H1 | 4 | as signed | 1030 | +4.25 | +0.44 | 0.00 | +9.52 | 0.000 | 100% |
| hour_22_long | - | EURGBP | H1 | 4 | as signed | 1031 | +3.19 | +0.65 | 0.00 | +9.43 | 0.000 | 100% |
| hour_22_long | - | AUDCHF | H1 | 4 | as signed | 1030 | +6.33 | +0.79 | 0.00 | +9.05 | 0.000 | 100% |
| hour_22_long | - | NZDCAD | H1 | 4 | as signed | 1031 | +5.33 | +0.28 | 0.00 | +8.94 | 0.000 | 100% |
| hour_22_long | - | AUDCAD | H1 | 4 | as signed | 1031 | +4.30 | +0.52 | 0.00 | +8.32 | 0.000 | 100% |
| hour_22_long | - | EURCAD | H1 | 4 | as signed | 1031 | +2.87 | +0.72 | 0.00 | +8.21 | 0.000 | 100% |
| hour_22_long | - | CHFJPY | H1 | 1 | as signed | 1026 | +2.27 | +0.20 | 0.00 | +8.19 | 0.000 | 100% |
| hour_22_long | - | USDCHF | H1 | 4 | as signed | 1031 | +3.56 | +1.00 | 0.00 | +7.87 | 0.000 | 100% |
| hour_18_long | - | CHFJPY | H1 | 4 | reversed | 1038 | -3.43 | +1.14 | 0.22 | -7.78 | 0.000 | 100% |
| hour_18_long | - | GBPAUD | H1 | 4 | reversed | 1038 | -2.82 | +0.35 | 0.25 | -7.55 | 0.000 | 100% |
| hour_21_long | - | EURCAD | H1 | 4 | as signed | 1028 | +2.49 | +0.16 | 0.18 | +7.12 | 0.000 | 80% |
| hour_22_long | - | GBPNZD | H1 | 4 | as signed | 1030 | +3.82 | +0.51 | 0.00 | +6.14 | 0.000 | 100% |
| hour_18_long | - | EURAUD | H1 | 4 | reversed | 1038 | -2.25 | +0.18 | 0.00 | -5.96 | 0.000 | 100% |
| squeeze_breakout | high_vol | USDTRY | H4 | 1 | reversed | 94 | -21.69 | +4.88 | 1.89 | -5.92 | 0.000 | 100% |
| hour_17_long | - | USDTRY | H1 | 4 | reversed | 1040 | -15.43 | +0.50 | 0.00 | -5.90 | 0.000 | 100% |
| star | high_vol | GBRIDXGBP | H1 | 24 | as signed | 241 | +28.42 | +23.74 | 1.62 | +4.84 | 0.000 | 100% |
| hour_22_long | - | EURNZD | H1 | 4 | as signed | 1030 | +2.99 | +0.61 | 0.00 | +4.81 | 0.000 | 100% |
| hour_22_long | - | CHFJPY | H1 | 4 | as signed | 1021 | +2.77 | +0.69 | 0.00 | +4.72 | 0.000 | 100% |
| hour_22_long | - | NZDJPY | H1 | 4 | as signed | 1031 | +4.05 | +0.35 | 0.00 | +4.42 | 0.001 | 100% |
| month_end_long | - | AUSIDXAUD | D1 | 1 | reversed | 139 | -27.79 | +24.10 | 0.00 | -4.26 | 0.002 | 83% |
| hour_20_long | - | GBRIDXGBP | H1 | 4 | reversed | 993 | -3.15 | +0.09 | 0.00 | -4.07 | 0.004 | 100% |
| momentum_5 | high_vol | NZDCHF | H4 | 6 | reversed | 487 | -11.04 | +2.49 | 0.97 | -4.00 | 0.005 | 100% |
| hour_22_long | - | XAUUSD | H1 | 1 | as signed | 408 | +3.62 | +0.19 | 0.03 | +3.96 | 0.006 | 100% |
| rsi_14_contra | low_vol | GBRIDXGBP | D1 | 5 | as signed | 448 | +5.94 | +4.78 | 0.59 | +3.80 | 0.011 | 93% |
| inside_bar_break | - | EURNZD | H1 | 24 | reversed | 550 | -8.00 | +4.84 | 0.79 | -3.75 | 0.013 | 100% |
| inside_bar_break | low_vol | EURGBP | H1 | 4 | reversed | 467 | -2.60 | +0.02 | 0.04 | -3.73 | 0.014 | 80% |
| momentum_60 | high_vol | GBPNZD | H1 | 24 | reversed | 749 | -6.82 | +2.75 | 0.76 | -3.72 | 0.014 | 80% |
| inside_bar_break | low_vol | EURNZD | H1 | 4 | reversed | 555 | -3.15 | +0.66 | 0.12 | -3.68 | 0.016 | 100% |
| trendline_break | high_vol | GBPCHF | H1 | 24 | reversed | 288 | -10.80 | +5.83 | 1.16 | -3.67 | 0.017 | 80% |
| ichimoku | high_vol | AUDCAD | H1 | 24 | reversed | 638 | -6.45 | +1.91 | 0.76 | -3.64 | 0.019 | 100% |
| bollinger_50_contra | low_vol | GBRIDXGBP | D1 | 5 | as signed | 448 | +11.64 | +9.25 | 1.26 | +3.63 | 0.020 | 93% |
| stoch_14_contra | low_vol | GBRIDXGBP | D1 | 5 | as signed | 448 | +15.05 | +11.68 | 1.84 | +3.62 | 0.020 | 80% |
| heikin_ashi | high_vol | NZDCHF | H4 | 6 | reversed | 487 | -9.93 | +1.41 | 0.95 | -3.58 | 0.022 | 100% |
| donchian_20 | high_vol | AUDCAD | H1 | 24 | reversed | 470 | -8.17 | +3.58 | 0.82 | -3.57 | 0.024 | 80% |
| donchian_55 | high_vol | AUDCAD | H1 | 24 | reversed | 330 | -9.55 | +4.96 | 0.81 | -3.56 | 0.024 | 80% |
| star | - | NZDCAD | D1 | 1 | reversed | 138 | -17.65 | +12.01 | 0.59 | -3.54 | 0.026 | 84% |
| supertrend_10_3 | low_vol | GBRIDXGBP | D1 | 5 | reversed | 448 | -27.76 | +20.37 | 4.33 | -3.52 | 0.028 | 87% |
| swing_break | low_vol | DEUIDXEUR | D1 | 5 | reversed | 110 | -67.93 | +62.29 | 3.25 | -3.51 | 0.028 | 86% |
| cci_20_contra | low_vol | DEUIDXEUR | D1 | 5 | as signed | 418 | +18.84 | +16.46 | 1.27 | +3.48 | 0.031 | 80% |
| momentum_20 | low_vol | DEUIDXEUR | D1 | 1 | reversed | 2068 | -7.22 | +4.32 | 0.50 | -3.47 | 0.032 | 87% |
| pin_bar | - | JPNIDXJPY | H1 | 4 | as signed | 2067 | +3.89 | +1.22 | 0.18 | +3.46 | 0.033 | 80% |
| month_end_long | - | EURGBP | D1 | 1 | reversed | 228 | -11.77 | +9.23 | 0.00 | -3.44 | 0.035 | 75% |
| cci_20_contra | low_vol | GBRIDXGBP | D1 | 5 | as signed | 448 | +13.82 | +10.31 | 2.14 | +3.43 | 0.036 | 80% |
| swing_break | - | BTCUSD | D1 | 5 | as signed | 163 | +314.40 | +275.86 | 23.14 | +3.41 | 0.038 | 77% |
| cci_20_contra | low_vol | DEUIDXEUR | D1 | 1 | as signed | 2068 | +3.45 | +2.11 | 0.24 | +3.40 | 0.039 | 73% |
| trendline_break | - | USDPLN | D1 | 1 | as signed | 182 | +15.02 | +1.96 | 1.07 | +3.39 | 0.040 | 92% |
| macd_12_26_9 | high_vol | AUDCAD | D1 | 5 | reversed | 421 | -22.59 | +15.06 | 3.75 | -3.38 | 0.041 | 74% |
| triangle_break | high_vol | GBPCHF | H1 | 24 | reversed | 204 | -11.09 | +6.21 | 1.07 | -3.38 | 0.042 | 100% |
| inside_bar_break | - | USDSEK | D1 | 5 | reversed | 209 | -33.11 | +16.66 | 5.14 | -3.34 | 0.046 | 79% |
| hour_22_long | - | BRENTCMDUSD | H1 | 4 | as signed | 715 | +9.43 | +3.03 | 0.00 | +3.34 | 0.046 | 80% |
| pin_bar | - | AUSIDXAUD | H4 | 6 | reversed | 434 | -12.35 | +7.30 | 1.36 | -3.32 | 0.050 | 80% |
| star | - | GBRIDXGBP | H1 | 24 | as signed | 426 | +13.61 | +9.12 | 1.42 | +3.31 | 0.051 | 80% |
| stoch_14_contra | low_vol | DEUIDXEUR | D1 | 1 | as signed | 2068 | +3.75 | +2.24 | 0.22 | +3.31 | 0.051 | 67% |
| pin_bar | - | GBPJPY | D1 | 5 | as signed | 338 | +30.33 | +22.08 | 6.21 | +3.31 | 0.051 | 79% |
| bollinger_20_contra | - | GBPNZD | H4 | 6 | as signed | 1036 | +2.18 | +0.72 | 0.27 | +3.31 | 0.051 | 80% |
| momentum_20 | low_vol | GBRIDXGBP | D1 | 5 | reversed | 448 | -26.09 | +18.45 | 4.58 | -3.30 | 0.052 | 87% |

## Portfolio tests (1856 cells, their own BH; |t| needed for q <= 0.1: 3.10)

One basket per asset class and over all instruments, each signal sized to 1 % volatility over the horizon, beyond holding the same instruments; mean / net in bps of the basket per sample (module docstring). `tsmom_<n>` = daily time-series momentum over n days (CTA trend).

### Portfolio leads (10)

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | swap_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rsi_14_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +2.39 | +1.84 | 0.23 | +3.82 | 0.028 | 93% |
| bollinger_50_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +4.30 | +3.25 | 0.45 | +3.57 | 0.045 | 80% |
| cci_20_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +5.15 | +3.64 | 0.81 | +3.48 | 0.056 | 80% |
| bollinger_20_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +4.22 | +2.97 | 0.67 | +3.43 | 0.059 | 80% |
| stoch_14_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +5.30 | +3.74 | 0.75 | +3.15 | 0.092 | 80% |
| three_soldiers | low_vol | basket:all | D1 | 5 | reversed | 61 | -27.81 | +20.88 | 3.42 | -3.15 | 0.092 | 75% |
| tsmom_21 | - | basket:index | D1 | 21 | reversed | 201 | -14.06 | +8.81 | 4.57 | -3.17 | 0.092 | 80% |
| momentum_20 | low_vol | basket:index | D1 | 5 | reversed | 577 | -8.20 | +4.99 | 1.73 | -3.18 | 0.092 | 73% |
| rsi_14_contra | low_vol | basket:index | D1 | 1 | as signed | 2684 | +0.89 | +0.07 | 0.10 | +3.13 | 0.095 | 80% |
| star | low_vol | basket:all | D1 | 5 | reversed | 117 | -17.26 | +9.76 | 3.48 | -3.10 | 0.097 | 67% |

### Strongest 20 portfolio cells by |t|

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | swap_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rsi_2_contra | low_vol | basket:forex | H4 | 1 | as signed | 5663 | +1.84 | -14.53 | 0.65 | +4.92 | 0.002 | 100% |
| bollinger_20_contra | low_vol | basket:forex | H4 | 1 | as signed | 5663 | +1.16 | -9.90 | 0.38 | +4.40 | 0.009 | 100% |
| momentum_5 | htf | basket:forex | H4 | 1 | reversed | 6193 | -2.93 | -25.43 | 0.79 | -4.34 | 0.009 | 80% |
| rsi_2_contra | - | basket:forex | H4 | 1 | as signed | 6195 | +1.54 | -13.71 | 0.54 | +4.12 | 0.014 | 80% |
| momentum_5 | low_vol | basket:forex | H4 | 1 | reversed | 5663 | -2.28 | -27.62 | 0.88 | -4.12 | 0.014 | 100% |
| momentum_5 | - | basket:forex | H4 | 1 | reversed | 6195 | -2.08 | -25.71 | 0.81 | -4.03 | 0.017 | 80% |
| bollinger_20_contra | - | basket:forex | H4 | 1 | as signed | 6195 | +1.04 | -9.43 | 0.34 | +3.86 | 0.028 | 80% |
| rsi_14_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +2.39 | +1.84 | 0.23 | +3.82 | 0.028 | 93% |
| cci_20_contra | low_vol | basket:forex | H4 | 1 | as signed | 5663 | +1.19 | -12.31 | 0.44 | +3.81 | 0.028 | 100% |
| heikin_ashi | htf | basket:forex | H4 | 1 | reversed | 6192 | -2.56 | -25.75 | 0.80 | -3.79 | 0.028 | 100% |
| pin_bar | - | basket:forex | H4 | 1 | reversed | 3876 | -4.07 | -25.05 | 0.89 | -3.70 | 0.036 | 80% |
| rsi_2_contra | low_vol | basket:all | H4 | 1 | as signed | 5739 | +1.18 | -12.18 | 0.53 | +3.62 | 0.045 | 100% |
| rsi_14_contra | low_vol | basket:forex | H4 | 1 | as signed | 5663 | +0.52 | -5.02 | 0.18 | +3.60 | 0.045 | 100% |
| bollinger_50_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +4.30 | +3.25 | 0.45 | +3.57 | 0.045 | 80% |
| bollinger_50_contra | low_vol | basket:forex | H4 | 1 | as signed | 5663 | +0.95 | -10.30 | 0.34 | +3.56 | 0.045 | 100% |
| momentum_20 | low_vol | basket:forex | H4 | 1 | reversed | 5663 | -1.90 | -28.14 | 1.00 | -3.51 | 0.053 | 100% |
| cci_20_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +5.15 | +3.64 | 0.81 | +3.48 | 0.056 | 80% |
| cci_20_contra | - | basket:forex | H4 | 1 | as signed | 6195 | +1.09 | -11.66 | 0.40 | +3.46 | 0.057 | 80% |
| bollinger_20_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +4.22 | +2.97 | 0.67 | +3.43 | 0.059 | 80% |
| macd_12_26_9 | htf | basket:forex | H4 | 1 | reversed | 6180 | -2.26 | -25.73 | 0.80 | -3.34 | 0.075 | 100% |

## Strongest 40 by |t| (incl. non-leads)

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | swap_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hour_20_long | - | USDNOK | H1 | 1 | reversed | 1036 | -6.58 | -9.95 | 0.61 | -18.62 | 0.000 | 100% |
| hour_18_long | - | USDNOK | H1 | 4 | reversed | 1038 | -11.64 | -5.21 | 0.94 | -16.80 | 0.000 | 100% |
| hour_20_long | - | USDSEK | H1 | 1 | reversed | 1036 | -5.50 | -7.04 | 1.23 | -16.74 | 0.000 | 100% |
| hour_23_long | - | USDNOK | H1 | 1 | as signed | 1033 | +4.65 | -11.26 | 0.00 | +14.93 | 0.000 | 100% |
| hour_19_long | - | USDNOK | H1 | 4 | reversed | 1038 | -8.72 | -8.13 | 0.94 | -14.70 | 0.000 | 100% |
| hour_20_long | - | USDTRY | H1 | 1 | reversed | 1036 | -8.61 | -6.32 | 0.00 | -14.69 | 0.000 | 100% |
| hour_23_long | - | USDTRY | H1 | 4 | as signed | 1027 | +6.94 | -7.99 | 0.00 | +14.12 | 0.000 | 100% |
| hour_18_long | - | USDSEK | H1 | 4 | reversed | 1038 | -9.36 | -3.84 | 1.89 | -13.98 | 0.000 | 100% |
| hour_22_long | - | USDNOK | H1 | 4 | as signed | 1015 | +9.60 | -6.32 | 0.00 | +13.83 | 0.000 | 100% |
| momentum_20 | htf | USDTRY | H1 | 1 | reversed | 17656 | -1.41 | -13.61 | 0.09 | -13.22 | 0.000 | 80% |
| hour_18_long | - | CADCHF | H1 | 4 | reversed | 1038 | -5.72 | -2.26 | 1.67 | -13.01 | 0.000 | 80% |
| hour_23_long | - | USDSEK | H1 | 1 | as signed | 1034 | +3.56 | -7.76 | 0.00 | +12.96 | 0.000 | 100% |
| hour_20_long | - | USDPLN | H1 | 1 | reversed | 1036 | -3.68 | -9.18 | 0.87 | -12.95 | 0.000 | 100% |
| hour_20_long | - | CADCHF | H1 | 1 | reversed | 1036 | -2.93 | -4.47 | 1.10 | -12.93 | 0.000 | 80% |
| hour_22_long | - | AUDNZD | H1 | 1 | as signed | 1036 | +2.74 | -0.93 | 0.00 | +12.54 | 0.000 | 100% |
| hour_22_long | - | GBPNZD | H1 | 1 | as signed | 1035 | +3.56 | +0.25 | 0.00 | +12.52 | 0.000 | 100% |
| hour_18_long | - | NZDCHF | H1 | 4 | reversed | 1038 | -6.23 | -3.22 | 1.88 | -12.47 | 0.000 | 100% |
| hour_20_long | - | USDZAR | H1 | 1 | reversed | 1036 | -4.06 | -3.86 | 0.00 | -12.46 | 0.000 | 100% |
| hour_18_long | - | GBPCHF | H1 | 4 | reversed | 1038 | -4.87 | -1.35 | 2.41 | -12.35 | 0.000 | 100% |
| hour_21_long | - | USDTRY | H1 | 4 | as signed | 1027 | +10.78 | -10.80 | 6.65 | +12.16 | 0.000 | 80% |
| hour_22_long | - | USDTRY | H1 | 4 | as signed | 1024 | +9.93 | -5.04 | 0.04 | +12.10 | 0.000 | 100% |
| momentum_5 | - | USDTRY | H4 | 1 | reversed | 6237 | -5.46 | -9.90 | 0.43 | -12.10 | 0.000 | 80% |
| hour_22_long | - | USDSEK | H1 | 4 | as signed | 1014 | +7.80 | -3.51 | 0.00 | +11.99 | 0.000 | 100% |
| hour_18_long | - | EURCHF | H1 | 4 | reversed | 1038 | -3.77 | -1.09 | 1.89 | -11.89 | 0.000 | 100% |
| hour_22_long | - | EURGBP | H1 | 1 | as signed | 1036 | +1.89 | -0.65 | 0.00 | +11.78 | 0.000 | 80% |
| hour_18_long | - | AUDCHF | H1 | 4 | reversed | 1038 | -5.85 | -2.28 | 2.59 | -11.70 | 0.000 | 100% |
| hour_22_long | - | GBPCHF | H1 | 1 | as signed | 1035 | +2.78 | -1.03 | 0.00 | +11.61 | 0.000 | 100% |
| momentum_5 | low_vol | USDTRY | H4 | 1 | reversed | 3954 | -4.94 | -10.39 | 0.40 | -11.60 | 0.000 | 100% |
| hour_21_long | - | NZDCAD | H1 | 1 | reversed | 1035 | -2.98 | -2.32 | 0.25 | -11.53 | 0.000 | 100% |
| hour_19_long | - | USDSEK | H1 | 4 | reversed | 1038 | -6.77 | -6.43 | 1.89 | -11.49 | 0.000 | 100% |
| hour_22_long | - | CADCHF | H1 | 4 | as signed | 1030 | +4.92 | -1.39 | 0.00 | +11.35 | 0.000 | 100% |
| hour_22_long | - | EURCHF | H1 | 4 | as signed | 1031 | +3.67 | +0.70 | 0.00 | +11.11 | 0.000 | 100% |
| hour_23_long | - | USDTRY | H1 | 1 | as signed | 1028 | +4.13 | -10.80 | 0.00 | +11.11 | 0.000 | 100% |
| bollinger_20_contra | htf | USDTRY | H4 | 1 | as signed | 1357 | +5.38 | -0.31 | 0.95 | +11.09 | 0.000 | 80% |
| hour_20_long | - | GBPCHF | H1 | 1 | reversed | 1036 | -2.20 | -3.19 | 1.58 | -11.06 | 0.000 | 100% |
| hour_21_long | - | AUDCHF | H1 | 1 | reversed | 1036 | -3.36 | -3.07 | 0.89 | -10.92 | 0.000 | 100% |
| hour_22_long | - | USDPLN | H1 | 4 | as signed | 1028 | +6.82 | -5.17 | 0.00 | +10.84 | 0.000 | 100% |
| momentum_20 | low_vol | USDTRY | H1 | 1 | reversed | 15523 | -1.12 | -14.15 | 0.34 | -10.71 | 0.000 | 80% |
| hour_20_long | - | EURGBP | H1 | 1 | reversed | 1036 | -1.55 | -0.99 | 0.00 | -10.70 | 0.000 | 80% |
| hour_21_long | - | USDNOK | H1 | 1 | reversed | 1036 | -4.33 | -11.91 | 0.32 | -10.69 | 0.000 | 100% |

## Per rule (tests / leads by filter)

| rule | - | htf | high_vol | low_vol |
|---|---|---|---|---|
| hour_22_long | 146 / 17 |  |  |  |
| inside_bar_break | 364 / 2 | 360 / 1 | 355 / 1 | 360 / 3 |
| star | 364 / 3 | 343 / 1 | 296 / 2 | 347 / 1 |
| trendline_break | 364 / 2 | 351 / 0 | 355 / 2 | 362 / 2 |
| bollinger_20_contra | 364 / 1 | 364 / 0 | 364 / 0 | 364 / 3 |
| hour_18_long | 156 / 4 |  |  |  |
| bollinger_50_contra | 364 / 0 | 364 / 0 | 364 / 1 | 364 / 2 |
| cci_20_contra | 364 / 0 | 364 / 0 | 364 / 0 | 364 / 3 |
| donchian_20 | 364 / 2 | 364 / 0 | 364 / 1 | 364 / 0 |
| macd_12_26_9 | 364 / 0 | 364 / 1 | 364 / 2 | 364 / 0 |
| momentum_20 | 364 / 1 | 364 / 0 | 364 / 0 | 364 / 2 |
| pin_bar | 364 / 3 | 364 / 0 | 364 / 0 | 364 / 0 |
| rsi_14_contra | 364 / 0 | 364 / 0 | 364 / 0 | 364 / 3 |
| squeeze_breakout | 351 / 0 | 301 / 0 | 188 / 2 | 316 / 1 |
| swing_break | 364 / 1 | 364 / 1 | 359 / 0 | 364 / 1 |
| donchian_55 | 364 / 1 | 364 / 0 | 356 / 1 | 362 / 0 |
| engulfing | 364 / 0 | 364 / 2 | 364 / 0 | 364 / 0 |
| month_end_long | 104 / 2 |  |  |  |
| parabolic_sar | 364 / 0 | 364 / 0 | 364 / 0 | 364 / 2 |
| stoch_14_contra | 364 / 0 | 364 / 0 | 364 / 0 | 364 / 2 |
| triangle_break | 364 / 1 | 344 / 0 | 298 / 1 | 358 / 0 |
| aroon_25 | 364 / 1 | 364 / 0 | 364 / 0 | 364 / 0 |
| heikin_ashi | 364 / 0 | 364 / 0 | 364 / 1 | 364 / 0 |
| hour_17_long | 156 / 1 |  |  |  |
| hour_20_long | 153 / 1 |  |  |  |
| hour_21_long | 153 / 1 |  |  |  |
| ichimoku | 364 / 0 | 364 / 0 | 364 / 1 | 364 / 0 |
| momentum_5 | 364 / 0 | 364 / 0 | 364 / 1 | 364 / 0 |
| momentum_60 | 364 / 0 | 364 / 0 | 364 / 1 | 364 / 0 |
| obv_20 | 364 / 0 | 364 / 0 | 364 / 1 | 364 / 0 |
| supertrend_10_3 | 364 / 0 | 364 / 0 | 364 / 0 | 364 / 1 |
| three_soldiers | 351 / 0 | 233 / 0 | 191 / 1 | 175 / 0 |
| adx_14_trend | 364 / 0 | 364 / 0 | 364 / 0 | 364 / 0 |
| currency_strength_20 | 144 / 0 |  |  |  |
| double_top_bottom | 317 / 0 | 159 / 0 | 156 / 0 | 170 / 0 |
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
| ma_cross_10_50 | 364 / 0 | 364 / 0 | 364 / 0 | 364 / 0 |
| ma_cross_20_100 | 364 / 0 | 364 / 0 | 364 / 0 | 364 / 0 |
| pair_spread_contra | 300 / 0 |  |  |  |
| range_breakout_20 | 34 / 0 | 24 / 0 |  | 33 / 0 |
| rsi_2_contra | 364 / 0 | 364 / 0 | 364 / 0 | 364 / 0 |
| rsi_divergence | 336 / 0 | 152 / 0 | 160 / 0 | 202 / 0 |
| tokyo_range_break_london | 156 / 0 | 156 / 0 | 156 / 0 | 156 / 0 |
| volume_breakout_20 | 283 / 0 | 262 / 0 | 257 / 0 | 230 / 0 |
| weekday_fri_long | 104 / 0 |  |  |  |
| weekday_mon_long | 104 / 0 |  |  |  |
| weekday_thu_long | 104 / 0 |  |  |  |
| weekday_tue_long | 104 / 0 |  |  |  |
| weekday_wed_long | 104 / 0 |  |  |  |
