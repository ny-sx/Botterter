# FX rule sweep (2026-12-23 09:36)

- data: Dukascopy history (XM's own bars where Dukascopy has none) up to 2025-12-23 (the FX gate's holdout, the newest year, is never used here)
- 52644 tests (classic rule x filter x instrument x timeframe x horizon; time rules; pairs on the later 60 %; currency strength), Benjamini-Hochberg over all; lead = q <= 0.1 and mean after a spread round trip and the swaps > 0 and the same sign in >= 2/3 of the years. Few leads is the expected result.
- swaps from the newest fx_symbols snapshot for 52 of 52 instruments; paid swaps only, credits not counted; `swap_bps` = swaps paid per sample on the side traded (included in net)
- filter: `-` the rule alone, `htf` only with the higher timeframe's trend, `high_vol` / `low_vol` only while ATR(14) / ATR(100) is above / at most 1
- **Leads, not evidence**: write a strategy (strategies/fx/, fx/indicators.py, FAMILY, PARAM_GRID small) and run the FX gate. 'reversed' = the rule works against its stated direction (e.g. momentum that reverts).
- mean / net in bps of price per sample (unlevered) beyond holding the instrument (its mean return over the window is subtracted); h in bars of the timeframe

## Leads (96)

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | swap_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hour_22_long | - | GBPNZD | H1 | 1 | as signed | 1036 | +3.56 | +0.25 | 0.00 | +12.54 | 0.000 | 100% |
| hour_22_long | - | EURCHF | H1 | 4 | as signed | 1032 | +3.67 | +0.70 | 0.00 | +11.10 | 0.000 | 100% |
| hour_22_long | - | EURNZD | H1 | 1 | as signed | 1036 | +3.00 | +0.62 | 0.00 | +10.62 | 0.000 | 100% |
| hour_18_long | - | EURGBP | H1 | 4 | reversed | 1039 | -2.65 | +0.12 | 0.00 | -9.58 | 0.000 | 100% |
| hour_22_long | - | GBPCHF | H1 | 4 | as signed | 1031 | +4.25 | +0.44 | 0.00 | +9.52 | 0.000 | 100% |
| hour_22_long | - | EURGBP | H1 | 4 | as signed | 1032 | +3.18 | +0.64 | 0.00 | +9.42 | 0.000 | 100% |
| hour_22_long | - | AUDCHF | H1 | 4 | as signed | 1031 | +6.33 | +0.78 | 0.00 | +9.05 | 0.000 | 100% |
| hour_22_long | - | NZDCAD | H1 | 4 | as signed | 1032 | +5.33 | +0.28 | 0.00 | +8.95 | 0.000 | 100% |
| hour_22_long | - | AUDCAD | H1 | 4 | as signed | 1032 | +4.31 | +0.53 | 0.00 | +8.34 | 0.000 | 100% |
| hour_22_long | - | EURCAD | H1 | 4 | as signed | 1032 | +2.88 | +0.72 | 0.00 | +8.23 | 0.000 | 100% |
| hour_22_long | - | CHFJPY | H1 | 1 | as signed | 1027 | +2.27 | +0.19 | 0.00 | +8.17 | 0.000 | 100% |
| hour_22_long | - | USDCHF | H1 | 4 | as signed | 1032 | +3.55 | +0.99 | 0.00 | +7.86 | 0.000 | 100% |
| hour_18_long | - | CHFJPY | H1 | 4 | reversed | 1039 | -3.41 | +1.13 | 0.22 | -7.75 | 0.000 | 100% |
| hour_18_long | - | GBPAUD | H1 | 4 | reversed | 1039 | -2.83 | +0.36 | 0.25 | -7.57 | 0.000 | 100% |
| hour_21_long | - | EURCAD | H1 | 4 | as signed | 1029 | +2.49 | +0.16 | 0.18 | +7.13 | 0.000 | 80% |
| hour_22_long | - | GBPNZD | H1 | 4 | as signed | 1031 | +3.83 | +0.51 | 0.00 | +6.15 | 0.000 | 100% |
| hour_18_long | - | EURAUD | H1 | 4 | reversed | 1039 | -2.24 | +0.17 | 0.00 | -5.95 | 0.000 | 100% |
| squeeze_breakout | high_vol | USDTRY | H4 | 1 | reversed | 94 | -21.69 | +4.88 | 1.89 | -5.92 | 0.000 | 100% |
| hour_17_long | - | USDTRY | H1 | 4 | reversed | 1041 | -15.41 | +0.49 | 0.00 | -5.90 | 0.000 | 100% |
| star | high_vol | GBRIDXGBP | H1 | 24 | as signed | 242 | +28.43 | +23.74 | 1.63 | +4.87 | 0.000 | 100% |
| hour_22_long | - | EURNZD | H1 | 4 | as signed | 1031 | +2.99 | +0.61 | 0.00 | +4.81 | 0.000 | 100% |
| hour_22_long | - | CHFJPY | H1 | 4 | as signed | 1022 | +2.75 | +0.68 | 0.00 | +4.69 | 0.000 | 100% |
| hour_22_long | - | NZDJPY | H1 | 4 | as signed | 1032 | +4.03 | +0.33 | 0.00 | +4.40 | 0.001 | 100% |
| month_end_long | - | AUSIDXAUD | D1 | 1 | reversed | 139 | -27.81 | +24.13 | 0.00 | -4.26 | 0.002 | 83% |
| hour_20_long | - | GBRIDXGBP | H1 | 4 | reversed | 995 | -3.15 | +0.09 | 0.00 | -4.07 | 0.004 | 100% |
| hour_22_long | - | XAUUSD | H1 | 1 | as signed | 409 | +3.69 | +0.26 | 0.03 | +4.03 | 0.005 | 100% |
| momentum_5 | high_vol | NZDCHF | H4 | 6 | reversed | 487 | -11.04 | +2.49 | 0.97 | -4.00 | 0.005 | 100% |
| rsi_14_contra | low_vol | GBRIDXGBP | D1 | 5 | as signed | 448 | +5.94 | +4.79 | 0.59 | +3.80 | 0.011 | 93% |
| inside_bar_break | - | EURNZD | H1 | 24 | reversed | 550 | -8.01 | +4.84 | 0.79 | -3.75 | 0.013 | 100% |
| inside_bar_break | low_vol | EURGBP | H1 | 4 | reversed | 467 | -2.60 | +0.02 | 0.04 | -3.73 | 0.014 | 80% |
| momentum_60 | high_vol | GBPNZD | H1 | 24 | reversed | 749 | -6.82 | +2.75 | 0.76 | -3.72 | 0.014 | 80% |
| inside_bar_break | low_vol | EURNZD | H1 | 4 | reversed | 556 | -3.18 | +0.68 | 0.12 | -3.71 | 0.015 | 100% |
| trendline_break | high_vol | GBPCHF | H1 | 24 | reversed | 288 | -10.80 | +5.83 | 1.16 | -3.67 | 0.017 | 80% |
| ichimoku | high_vol | AUDCAD | H1 | 24 | reversed | 638 | -6.45 | +1.91 | 0.76 | -3.64 | 0.019 | 100% |
| bollinger_50_contra | low_vol | GBRIDXGBP | D1 | 5 | as signed | 448 | +11.65 | +9.26 | 1.25 | +3.63 | 0.019 | 93% |
| stoch_14_contra | low_vol | GBRIDXGBP | D1 | 5 | as signed | 448 | +15.06 | +11.70 | 1.83 | +3.63 | 0.019 | 80% |
| heikin_ashi | high_vol | NZDCHF | H4 | 6 | reversed | 487 | -9.93 | +1.41 | 0.95 | -3.58 | 0.022 | 100% |
| donchian_20 | high_vol | AUDCAD | H1 | 24 | reversed | 470 | -8.17 | +3.58 | 0.81 | -3.57 | 0.024 | 80% |
| donchian_55 | high_vol | AUDCAD | H1 | 24 | reversed | 330 | -9.55 | +4.96 | 0.81 | -3.56 | 0.024 | 80% |
| star | - | NZDCAD | D1 | 1 | reversed | 138 | -17.65 | +12.01 | 0.58 | -3.54 | 0.026 | 84% |
| supertrend_10_3 | low_vol | GBRIDXGBP | D1 | 5 | reversed | 448 | -27.78 | +20.40 | 4.31 | -3.52 | 0.028 | 87% |
| swing_break | low_vol | DEUIDXEUR | D1 | 5 | reversed | 110 | -67.94 | +62.31 | 3.23 | -3.51 | 0.028 | 86% |
| cci_20_contra | low_vol | DEUIDXEUR | D1 | 5 | as signed | 418 | +18.84 | +16.47 | 1.26 | +3.48 | 0.031 | 80% |
| momentum_20 | low_vol | DEUIDXEUR | D1 | 1 | reversed | 2069 | -7.21 | +4.31 | 0.50 | -3.47 | 0.032 | 87% |
| pin_bar | - | JPNIDXJPY | H1 | 4 | as signed | 2069 | +3.88 | +1.21 | 0.19 | +3.45 | 0.034 | 80% |
| month_end_long | - | EURGBP | D1 | 1 | reversed | 228 | -11.77 | +9.23 | 0.00 | -3.44 | 0.035 | 75% |
| cci_20_contra | low_vol | GBRIDXGBP | D1 | 5 | as signed | 448 | +13.82 | +10.33 | 2.14 | +3.43 | 0.036 | 80% |
| swing_break | - | BTCUSD | D1 | 5 | as signed | 163 | +314.40 | +275.98 | 23.02 | +3.41 | 0.039 | 77% |
| cci_20_contra | low_vol | DEUIDXEUR | D1 | 1 | as signed | 2069 | +3.44 | +2.11 | 0.24 | +3.40 | 0.039 | 73% |
| trendline_break | - | USDPLN | D1 | 1 | as signed | 182 | +15.02 | +1.96 | 1.06 | +3.39 | 0.040 | 92% |
| macd_12_26_9 | high_vol | AUDCAD | D1 | 5 | reversed | 421 | -22.59 | +15.07 | 3.75 | -3.38 | 0.041 | 74% |
| triangle_break | high_vol | GBPCHF | H1 | 24 | reversed | 204 | -11.09 | +6.21 | 1.07 | -3.38 | 0.042 | 100% |
| hour_22_long | - | BRENTCMDUSD | H1 | 4 | as signed | 716 | +9.48 | +3.08 | 0.00 | +3.36 | 0.044 | 80% |
| inside_bar_break | - | USDSEK | D1 | 5 | reversed | 209 | -33.11 | +16.66 | 5.13 | -3.34 | 0.046 | 79% |
| star | - | GBRIDXGBP | H1 | 24 | as signed | 427 | +13.65 | +9.16 | 1.43 | +3.33 | 0.048 | 80% |
| pin_bar | - | AUSIDXAUD | H4 | 6 | reversed | 434 | -12.35 | +7.31 | 1.36 | -3.32 | 0.050 | 80% |
| stoch_14_contra | low_vol | DEUIDXEUR | D1 | 1 | as signed | 2069 | +3.74 | +2.24 | 0.22 | +3.31 | 0.051 | 67% |
| bollinger_20_contra | - | GBPNZD | H4 | 6 | as signed | 1037 | +2.18 | +0.72 | 0.27 | +3.31 | 0.051 | 80% |
| pin_bar | - | GBPJPY | D1 | 5 | as signed | 338 | +30.33 | +22.08 | 6.20 | +3.31 | 0.051 | 79% |
| momentum_20 | low_vol | GBRIDXGBP | D1 | 5 | reversed | 448 | -26.11 | +18.48 | 4.57 | -3.30 | 0.052 | 87% |

## Portfolio tests (1856 cells, their own BH; |t| needed for q <= 0.1: 3.10)

One basket per asset class and over all instruments, each signal sized to 1 % volatility over the horizon, beyond holding the same instruments; mean / net in bps of the basket per sample (module docstring). `tsmom_<n>` = daily time-series momentum over n days (CTA trend).

### Portfolio leads (10)

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | swap_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rsi_14_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +2.39 | +1.84 | 0.23 | +3.82 | 0.031 | 93% |
| bollinger_50_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +4.30 | +3.26 | 0.45 | +3.58 | 0.046 | 80% |
| cci_20_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +5.15 | +3.65 | 0.81 | +3.48 | 0.055 | 80% |
| bollinger_20_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +4.23 | +2.98 | 0.67 | +3.43 | 0.058 | 80% |
| stoch_14_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +5.30 | +3.74 | 0.75 | +3.15 | 0.092 | 80% |
| three_soldiers | low_vol | basket:all | D1 | 5 | reversed | 61 | -27.82 | +20.89 | 3.42 | -3.15 | 0.092 | 75% |
| tsmom_21 | - | basket:index | D1 | 21 | reversed | 201 | -14.07 | +8.81 | 4.57 | -3.17 | 0.092 | 80% |
| momentum_20 | low_vol | basket:index | D1 | 5 | reversed | 577 | -8.20 | +4.99 | 1.73 | -3.18 | 0.092 | 73% |
| rsi_14_contra | low_vol | basket:index | D1 | 1 | as signed | 2685 | +0.89 | +0.07 | 0.10 | +3.13 | 0.095 | 80% |
| star | low_vol | basket:all | D1 | 5 | reversed | 117 | -17.26 | +9.76 | 3.48 | -3.10 | 0.097 | 67% |

### Strongest 20 portfolio cells by |t|

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | swap_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| rsi_2_contra | low_vol | basket:forex | H4 | 1 | as signed | 5669 | +1.83 | -14.56 | 0.65 | +4.88 | 0.002 | 100% |
| bollinger_20_contra | low_vol | basket:forex | H4 | 1 | as signed | 5669 | +1.15 | -9.92 | 0.38 | +4.37 | 0.010 | 100% |
| momentum_5 | htf | basket:forex | H4 | 1 | reversed | 6199 | -2.91 | -25.48 | 0.79 | -4.31 | 0.010 | 80% |
| rsi_2_contra | - | basket:forex | H4 | 1 | as signed | 6201 | +1.53 | -13.73 | 0.54 | +4.10 | 0.018 | 80% |
| momentum_5 | low_vol | basket:forex | H4 | 1 | reversed | 5669 | -2.25 | -27.67 | 0.88 | -4.07 | 0.018 | 100% |
| momentum_5 | - | basket:forex | H4 | 1 | reversed | 6201 | -2.06 | -25.75 | 0.81 | -4.00 | 0.019 | 80% |
| bollinger_20_contra | - | basket:forex | H4 | 1 | as signed | 6201 | +1.04 | -9.45 | 0.34 | +3.84 | 0.031 | 80% |
| rsi_14_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +2.39 | +1.84 | 0.23 | +3.82 | 0.031 | 93% |
| cci_20_contra | low_vol | basket:forex | H4 | 1 | as signed | 5669 | +1.18 | -12.33 | 0.44 | +3.78 | 0.032 | 100% |
| heikin_ashi | htf | basket:forex | H4 | 1 | reversed | 6198 | -2.54 | -25.79 | 0.80 | -3.76 | 0.032 | 100% |
| pin_bar | - | basket:forex | H4 | 1 | reversed | 3880 | -4.05 | -25.10 | 0.90 | -3.68 | 0.039 | 80% |
| rsi_14_contra | low_vol | basket:forex | H4 | 1 | as signed | 5669 | +0.52 | -5.03 | 0.18 | +3.59 | 0.046 | 100% |
| rsi_2_contra | low_vol | basket:all | H4 | 1 | as signed | 5745 | +1.16 | -12.21 | 0.53 | +3.58 | 0.046 | 100% |
| bollinger_50_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +4.30 | +3.26 | 0.45 | +3.58 | 0.046 | 80% |
| bollinger_50_contra | low_vol | basket:forex | H4 | 1 | as signed | 5669 | +0.94 | -10.30 | 0.34 | +3.56 | 0.046 | 100% |
| momentum_20 | low_vol | basket:forex | H4 | 1 | reversed | 5669 | -1.90 | -28.16 | 1.00 | -3.51 | 0.051 | 100% |
| cci_20_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +5.15 | +3.65 | 0.81 | +3.48 | 0.055 | 80% |
| bollinger_20_contra | low_vol | basket:index | D1 | 5 | as signed | 577 | +4.23 | +2.98 | 0.67 | +3.43 | 0.058 | 80% |
| cci_20_contra | - | basket:forex | H4 | 1 | as signed | 6201 | +1.08 | -11.68 | 0.40 | +3.43 | 0.058 | 80% |
| macd_12_26_9 | htf | basket:forex | H4 | 1 | reversed | 6186 | -2.25 | -25.75 | 0.80 | -3.32 | 0.081 | 100% |

## Strongest 40 by |t| (incl. non-leads)

| rule | filter | symbol | tf | h | side | n | mean_bps | net_bps | swap_bps | t | q | years_same_sign |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| hour_20_long | - | USDNOK | H1 | 1 | reversed | 1037 | -6.57 | -9.96 | 0.61 | -18.61 | 0.000 | 100% |
| hour_18_long | - | USDNOK | H1 | 4 | reversed | 1039 | -11.65 | -5.21 | 0.94 | -16.82 | 0.000 | 100% |
| hour_20_long | - | USDSEK | H1 | 1 | reversed | 1037 | -5.50 | -7.05 | 1.23 | -16.73 | 0.000 | 100% |
| hour_23_long | - | USDNOK | H1 | 1 | as signed | 1034 | +4.66 | -11.26 | 0.00 | +14.96 | 0.000 | 100% |
| hour_19_long | - | USDNOK | H1 | 4 | reversed | 1039 | -8.73 | -8.13 | 0.94 | -14.72 | 0.000 | 100% |
| hour_20_long | - | USDTRY | H1 | 1 | reversed | 1037 | -8.60 | -6.32 | 0.00 | -14.69 | 0.000 | 100% |
| hour_23_long | - | USDTRY | H1 | 4 | as signed | 1028 | +6.95 | -7.98 | 0.00 | +14.15 | 0.000 | 100% |
| hour_18_long | - | USDSEK | H1 | 4 | reversed | 1039 | -9.34 | -3.86 | 1.89 | -13.96 | 0.000 | 100% |
| hour_22_long | - | USDNOK | H1 | 4 | as signed | 1016 | +9.59 | -6.34 | 0.00 | +13.83 | 0.000 | 100% |
| momentum_20 | htf | USDTRY | H1 | 1 | reversed | 17677 | -1.41 | -13.60 | 0.09 | -13.24 | 0.000 | 80% |
| hour_18_long | - | CADCHF | H1 | 4 | reversed | 1039 | -5.73 | -2.25 | 1.67 | -13.03 | 0.000 | 80% |
| hour_23_long | - | USDSEK | H1 | 1 | as signed | 1035 | +3.55 | -7.76 | 0.00 | +12.96 | 0.000 | 100% |
| hour_20_long | - | USDPLN | H1 | 1 | reversed | 1037 | -3.68 | -9.18 | 0.87 | -12.95 | 0.000 | 100% |
| hour_20_long | - | CADCHF | H1 | 1 | reversed | 1037 | -2.93 | -4.47 | 1.09 | -12.93 | 0.000 | 80% |
| hour_22_long | - | AUDNZD | H1 | 1 | as signed | 1037 | +2.74 | -0.93 | 0.00 | +12.55 | 0.000 | 100% |
| hour_22_long | - | GBPNZD | H1 | 1 | as signed | 1036 | +3.56 | +0.25 | 0.00 | +12.54 | 0.000 | 100% |
| hour_18_long | - | NZDCHF | H1 | 4 | reversed | 1039 | -6.24 | -3.20 | 1.88 | -12.50 | 0.000 | 100% |
| hour_20_long | - | USDZAR | H1 | 1 | reversed | 1037 | -4.05 | -3.86 | 0.00 | -12.47 | 0.000 | 100% |
| hour_18_long | - | GBPCHF | H1 | 4 | reversed | 1039 | -4.88 | -1.34 | 2.41 | -12.39 | 0.000 | 100% |
| hour_21_long | - | USDTRY | H1 | 4 | as signed | 1028 | +10.77 | -10.81 | 6.66 | +12.16 | 0.000 | 80% |
| momentum_5 | - | USDTRY | H4 | 1 | reversed | 6243 | -5.47 | -9.89 | 0.43 | -12.13 | 0.000 | 80% |
| hour_22_long | - | USDTRY | H1 | 4 | as signed | 1025 | +9.94 | -5.03 | 0.04 | +12.12 | 0.000 | 100% |
| hour_22_long | - | USDSEK | H1 | 4 | as signed | 1015 | +7.80 | -3.51 | 0.00 | +12.00 | 0.000 | 100% |
| hour_18_long | - | EURCHF | H1 | 4 | reversed | 1039 | -3.77 | -1.09 | 1.89 | -11.90 | 0.000 | 100% |
| hour_22_long | - | EURGBP | H1 | 1 | as signed | 1037 | +1.89 | -0.65 | 0.00 | +11.80 | 0.000 | 80% |
| hour_18_long | - | AUDCHF | H1 | 4 | reversed | 1039 | -5.85 | -2.28 | 2.59 | -11.73 | 0.000 | 100% |
| hour_22_long | - | GBPCHF | H1 | 1 | as signed | 1036 | +2.78 | -1.03 | 0.00 | +11.63 | 0.000 | 100% |
| momentum_5 | low_vol | USDTRY | H4 | 1 | reversed | 3957 | -4.95 | -10.38 | 0.40 | -11.63 | 0.000 | 100% |
| hour_21_long | - | NZDCAD | H1 | 1 | reversed | 1036 | -2.98 | -2.32 | 0.25 | -11.56 | 0.000 | 100% |
| hour_19_long | - | USDSEK | H1 | 4 | reversed | 1039 | -6.76 | -6.44 | 1.89 | -11.48 | 0.000 | 100% |
| hour_22_long | - | CADCHF | H1 | 4 | as signed | 1031 | +4.91 | -1.40 | 0.00 | +11.34 | 0.000 | 100% |
| bollinger_20_contra | htf | USDTRY | H4 | 1 | as signed | 1358 | +5.40 | -0.29 | 0.95 | +11.13 | 0.000 | 80% |
| hour_23_long | - | USDTRY | H1 | 1 | as signed | 1029 | +4.13 | -10.80 | 0.00 | +11.10 | 0.000 | 100% |
| hour_22_long | - | EURCHF | H1 | 4 | as signed | 1032 | +3.67 | +0.70 | 0.00 | +11.10 | 0.000 | 100% |
| hour_20_long | - | GBPCHF | H1 | 1 | reversed | 1037 | -2.19 | -3.19 | 1.58 | -11.04 | 0.000 | 100% |
| hour_21_long | - | AUDCHF | H1 | 1 | reversed | 1037 | -3.36 | -3.07 | 0.89 | -10.94 | 0.000 | 100% |
| hour_22_long | - | USDPLN | H1 | 4 | as signed | 1029 | +6.82 | -5.18 | 0.00 | +10.85 | 0.000 | 100% |
| hour_21_long | - | USDNOK | H1 | 1 | reversed | 1037 | -4.35 | -11.89 | 0.32 | -10.73 | 0.000 | 100% |
| hour_18_long | - | USDPLN | H1 | 4 | reversed | 1039 | -7.00 | -6.32 | 1.33 | -10.69 | 0.000 | 100% |
| hour_20_long | - | EURGBP | H1 | 1 | reversed | 1037 | -1.54 | -0.99 | 0.00 | -10.69 | 0.000 | 80% |

## Per rule (tests / leads by filter)

| rule | - | htf | high_vol | low_vol |
|---|---|---|---|---|
| hour_22_long | 146 / 17 |  |  |  |
| star | 364 / 4 | 343 / 1 | 296 / 2 | 347 / 1 |
| inside_bar_break | 364 / 2 | 360 / 1 | 355 / 1 | 360 / 3 |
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
| pair_spread_contra | 302 / 0 |  |  |  |
| range_breakout_20 | 34 / 0 | 24 / 0 |  | 33 / 0 |
| rsi_2_contra | 364 / 0 | 364 / 0 | 364 / 0 | 364 / 0 |
| rsi_divergence | 336 / 0 | 152 / 0 | 160 / 0 | 205 / 0 |
| tokyo_range_break_london | 156 / 0 | 156 / 0 | 156 / 0 | 156 / 0 |
| volume_breakout_20 | 283 / 0 | 262 / 0 | 257 / 0 | 230 / 0 |
| weekday_fri_long | 104 / 0 |  |  |  |
| weekday_mon_long | 104 / 0 |  |  |  |
| weekday_thu_long | 104 / 0 |  |  |  |
| weekday_tue_long | 104 / 0 |  |  |  |
| weekday_wed_long | 104 / 0 |  |  |  |
