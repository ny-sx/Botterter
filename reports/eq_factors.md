# Equity factor sweep (2026-12-15)

Explore window 2015-01-02 .. 2025-12-12 (newest 2025-12-15 and later hidden). 10760 tests, 89 features, 211 stocks, 973.3 s, version 75ac74f8475d.

Read: `IC` = mean daily rank correlation of the feature with the target return (timing rows: the correlation with the ETF's return); `t` on non-overlapping dates; `q` = Benjamini-Hochberg over every test of this run; `years` = share of calendar years with the same sign; gross / net = a top-minus-bottom quintile book per rebalance (timing: in or out of the ETF by the feature's side of its 1-year median), net of moomoo costs at the target's execution point. Targets `<point>_<h>d` trade at that point (equity/sessions.py); `rt_<a>_<b>` = session holding (enter at a, close at the next b: rt_close_open = overnight only, rt_open_close = intraday only), both sides charged every row; a strategy trades it with EXECUTION = a, EXIT = b.

**This is a list of leads.** With this many tests some rows are noise even at small q. A lead becomes evidence only through a pre-registered hypothesis confirmed once on the hidden year, or an ML strategy judged once by the gate.

## Candidates (q <= 0.05, net > 0 with t >= 2, same sign in >= 70 % of years): 58

| kind | feature (better side) | condition / ETF | target | IC / corr | t | q | years | gross bps | net bps | net t | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| single | amihud_21 (high) |  | close_5d | +0.042 | +4.6 | 0.000 | 82% | +25.9 | +22.5 | +4.0 | 508 |
| single | amihud_21 (high) |  | close_21d | +0.063 | +3.6 | 0.005 | 82% | +106.5 | +95.9 | +3.8 | 121 |
| single | amihud_21 (high) |  | open_5d | +0.037 | +4.1 | 0.001 | 82% | +25.7 | +22.0 | +3.7 | 508 |
| single | amihud_21 (high) |  | open_21d | +0.063 | +3.5 | 0.007 | 82% | +105.3 | +93.9 | +3.6 | 121 |
| single | amihud_21 (high) |  | close_1d | +0.019 | +4.5 | 0.000 | 82% | +5.0 | +3.9 | +3.6 | 2543 |
| single | amihud_21 (high) |  | pre_5d | +0.035 | +3.2 | 0.020 | 88% | +31.0 | +26.8 | +3.4 | 349 |
| single | amihud_21 (high) |  | open_1d | +0.019 | +4.9 | 0.000 | 91% | +5.1 | +3.8 | +3.4 | 2543 |
| single | amihud_21 (high) |  | post_21d | +0.070 | +3.2 | 0.020 | 86% | +126.3 | +113.7 | +3.4 | 83 |
| single | amihud_21 (high) |  | pre_21d | +0.070 | +3.2 | 0.019 | 88% | +127.8 | +115.2 | +3.3 | 83 |
| single | amihud_21 (high) |  | post_5d | +0.041 | +3.6 | 0.005 | 86% | +30.1 | +26.0 | +3.3 | 349 |
| single | log_mcap (low) |  | close_5d | -0.035 | -4.0 | 0.001 | 91% | +19.4 | +17.1 | +3.3 | 509 |
| single | log_dv (low) |  | close_5d | -0.020 | -4.0 | 0.001 | 82% | +13.3 | +9.9 | +3.2 | 509 |
| single | idio_vol_63 (high) |  | close_5d | +0.045 | +3.6 | 0.005 | 82% | +30.5 | +27.2 | +3.2 | 509 |
| single | log_mcap (low) |  | close_21d | -0.051 | -2.9 | 0.042 | 82% | +83.0 | +74.9 | +3.2 | 121 |
| single | accruals (low) |  | close_5d | -0.019 | -3.2 | 0.018 | 73% | +14.1 | +11.6 | +3.2 | 509 |
| single | accruals (low) |  | open_5d | -0.018 | -3.1 | 0.029 | 82% | +14.0 | +11.4 | +3.2 | 509 |
| single | log_mcap (low) |  | open_21d | -0.053 | -3.0 | 0.034 | 82% | +81.6 | +73.1 | +3.2 | 121 |
| single | vol_63 (high) |  | close_5d | +0.050 | +3.4 | 0.009 | 82% | +32.7 | +29.4 | +3.1 | 509 |
| single | idio_vol_63 (high) |  | open_5d | +0.038 | +3.1 | 0.022 | 82% | +30.4 | +26.7 | +3.1 | 509 |
| single | range_21 (high) |  | close_5d | +0.040 | +3.0 | 0.029 | 82% | +31.5 | +27.3 | +3.1 | 509 |
| single | log_mcap (low) |  | close_1d | -0.015 | -3.9 | 0.002 | 91% | +3.8 | +3.2 | +3.1 | 2548 |
| single | accruals (low) |  | open_1d | -0.008 | -3.2 | 0.018 | 82% | +3.0 | +2.5 | +3.1 | 2548 |
| single | accruals (low) |  | close_1d | -0.011 | -4.1 | 0.001 | 82% | +2.8 | +2.3 | +3.1 | 2548 |
| single | log_mcap (low) |  | open_1d | -0.015 | -4.1 | 0.001 | 100% | +4.0 | +3.4 | +3.0 | 2548 |
| single | log_mcap (low) |  | open_5d | -0.030 | -3.5 | 0.006 | 82% | +19.7 | +17.2 | +3.0 | 509 |
| single | log_dv (low) |  | open_5d | -0.018 | -3.9 | 0.002 | 82% | +13.6 | +9.7 | +3.0 | 509 |
| single | log_dv (low) |  | close_21d | -0.034 | -3.3 | 0.016 | 91% | +57.1 | +46.0 | +3.0 | 121 |
| single | ep (low) |  | close_5d | -0.028 | -3.3 | 0.014 | 82% | +18.4 | +15.6 | +3.0 | 509 |
| single | vol_63 (high) |  | open_5d | +0.043 | +3.0 | 0.035 | 82% | +32.4 | +28.9 | +3.0 | 509 |
| single | accruals (low) |  | open_21d | -0.036 | -2.9 | 0.041 | 82% | +55.1 | +45.3 | +3.0 | 121 |
| single | log_dv (low) |  | open_21d | -0.035 | -3.3 | 0.015 | 91% | +56.5 | +44.5 | +3.0 | 121 |
| single | log_dv (low) |  | close_1d | -0.010 | -4.7 | 0.000 | 100% | +2.8 | +1.8 | +2.9 | 2548 |
| single | accruals (low) |  | post_1d | -0.009 | -2.9 | 0.045 | 86% | +3.5 | +2.9 | +2.9 | 1730 |
| single | beta_252 (high) |  | close_5d | +0.056 | +3.5 | 0.007 | 82% | +31.0 | +28.6 | +2.9 | 509 |
| single | idio_vol_63 (high) |  | close_1d | +0.016 | +2.9 | 0.043 | 82% | +5.8 | +4.8 | +2.9 | 2548 |
| single | vol_21 (high) |  | close_5d | +0.048 | +3.4 | 0.010 | 82% | +32.0 | +26.1 | +2.8 | 509 |
| single | idio_vol_63 (high) |  | open_1d | +0.018 | +3.4 | 0.012 | 91% | +6.1 | +5.0 | +2.8 | 2548 |
| single | beta_252 (high) |  | open_5d | +0.050 | +3.2 | 0.019 | 82% | +31.1 | +28.5 | +2.8 | 509 |
| single | vol_63 (high) |  | open_1d | +0.020 | +3.2 | 0.019 | 91% | +6.5 | +5.5 | +2.8 | 2548 |
| single | log_dv (low) |  | pre_5d | -0.018 | -3.2 | 0.018 | 88% | +16.2 | +11.8 | +2.8 | 349 |
| single | beta_252 (high) |  | close_1d | +0.023 | +3.2 | 0.021 | 82% | +6.0 | +5.4 | +2.8 | 2548 |
| single | log_dv (low) |  | post_5d | -0.019 | -3.2 | 0.017 | 100% | +16.2 | +11.9 | +2.6 | 349 |
| single | vol_21 (high) |  | open_5d | +0.041 | +2.9 | 0.040 | 82% | +31.5 | +24.9 | +2.6 | 509 |
| single | log_dv (low) |  | post_21d | -0.039 | -3.1 | 0.023 | 100% | +65.3 | +51.8 | +2.6 | 83 |
| single | log_mcap (low) |  | post_5d | -0.032 | -3.0 | 0.029 | 100% | +21.9 | +19.2 | +2.6 | 349 |
| single | log_dv (low) |  | pre_21d | -0.040 | -3.0 | 0.029 | 100% | +66.1 | +52.6 | +2.6 | 83 |
| single | log_dv (low) |  | open_1d | -0.009 | -4.1 | 0.001 | 100% | +2.8 | +1.7 | +2.6 | 2548 |
| single | beta_252 (high) |  | open_1d | +0.023 | +3.5 | 0.007 | 82% | +6.0 | +5.3 | +2.6 | 2548 |
| single | max_ret_21 (high) |  | close_5d | +0.042 | +3.4 | 0.012 | 82% | +28.6 | +21.3 | +2.6 | 509 |
| single | share_change (high) |  | close_5d | +0.019 | +2.9 | 0.044 | 82% | +14.5 | +12.1 | +2.6 | 509 |
| single | beta_63 (high) |  | close_5d | +0.049 | +3.1 | 0.027 | 82% | +27.7 | +23.5 | +2.4 | 509 |
| single | min_ret_21 (low) |  | close_5d | -0.044 | -3.4 | 0.011 | 82% | +28.1 | +20.2 | +2.4 | 509 |
| single | max_ret_21 (high) |  | open_5d | +0.037 | +3.0 | 0.035 | 82% | +27.9 | +19.6 | +2.4 | 509 |
| single | log_dv (low) |  | post_1d | -0.009 | -3.2 | 0.017 | 100% | +3.4 | +2.1 | +2.3 | 1732 |
| single | min_ret_21 (low) |  | open_5d | -0.037 | -2.9 | 0.041 | 82% | +27.9 | +18.9 | +2.2 | 509 |
| single | max_ret_21 (high) |  | open_1d | +0.017 | +3.2 | 0.017 | 91% | +5.9 | +3.7 | +2.2 | 2548 |
| single | rev_growth (high) |  | close_5d | +0.032 | +3.3 | 0.013 | 82% | +14.6 | +12.2 | +2.1 | 509 |
| single | vol_21 (high) |  | open_1d | +0.018 | +3.0 | 0.031 | 91% | +6.1 | +3.9 | +2.0 | 2548 |

## Strongest by q (any net): 931 with q <= 0.05, top 60

| kind | feature (better side) | condition / ETF | target | IC / corr | t | q | years | gross bps | net bps | net t | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| conditional | peer_resid_1 (low) | dist_ma200 high third | rt_pre_open | -0.063 | -17.5 | 0.000 | 100% | +4.6 | -35.9 | -95.1 | 1748 |
| conditional | sector_resid_1 (low) | dist_ma200 high third | rt_pre_open | -0.058 | -15.5 | 0.000 | 100% | +4.4 | -36.2 | -95.4 | 1748 |
| conditional | peer_resid_1 (low) | ret_21 high third | rt_pre_open | -0.054 | -15.1 | 0.000 | 100% | +3.8 | -36.9 | -97.1 | 1748 |
| conditional | idio_ret_1 (low) | dist_ma200 high third | rt_pre_open | -0.063 | -15.1 | 0.000 | 100% | +4.4 | -36.0 | -88.9 | 1748 |
| conditional | sector_resid_1 (low) | ret_21 high third | rt_pre_open | -0.055 | -14.7 | 0.000 | 100% | +4.0 | -36.8 | -93.6 | 1748 |
| conditional | ret_1_z (low) | dist_ma200 high third | rt_pre_open | -0.059 | -14.0 | 0.000 | 88% | +4.2 | -36.1 | -91.4 | 1748 |
| conditional | ret_1 (low) | dist_ma200 high third | rt_pre_open | -0.064 | -13.9 | 0.000 | 100% | +4.7 | -35.8 | -79.6 | 1748 |
| conditional | post_ret_5 (high) | beta_63 low third | rt_close_post | +0.057 | +13.7 | 0.000 | 100% | +1.7 | -35.8 | -140.5 | 1494 |
| conditional | peer_resid_1 (low) | vol_21 high third | rt_pre_open | -0.048 | -13.5 | 0.000 | 100% | +nan | +nan | +nan | 1748 |
| single | bm (high) |  | rt_close_post | +0.033 | +13.0 | 0.000 | 100% | +1.1 | -36.6 | -144.0 | 1504 |
| conditional | idio_ret_1 (low) | ret_21 high third | rt_pre_open | -0.055 | -13.0 | 0.000 | 100% | +3.7 | -36.9 | -87.4 | 1748 |
| conditional | peer_resid_1 (low) | beta_63 high third | rt_pre_open | -0.046 | -12.9 | 0.000 | 100% | +nan | +nan | +nan | 1748 |
| conditional | sector_resid_1 (low) | vol_21 high third | rt_pre_open | -0.049 | -12.9 | 0.000 | 100% | +nan | +nan | +nan | 1748 |
| single | peer_resid_1 (low) |  | rt_pre_open | -0.032 | -12.8 | 0.000 | 100% | +inf | +inf | +nan | 1748 |
| conditional | vol_move_1 (low) | dist_ma200 high third | rt_pre_open | -0.049 | -12.7 | 0.000 | 88% | +3.5 | -36.9 | -95.1 | 1748 |
| conditional | gp_assets (low) | log_mcap low third | rt_close_post | -0.068 | -12.6 | 0.000 | 100% | +nan | +nan | +nan | 1503 |
| single | sector_resid_1 (low) |  | rt_pre_open | -0.032 | -12.4 | 0.000 | 100% | +inf | +inf | +nan | 1748 |
| conditional | ret_1_z (low) | beta_63 high third | rt_pre_open | -0.050 | -12.4 | 0.000 | 88% | +inf | +inf | +nan | 1748 |
| conditional | sector_resid_1 (low) | beta_63 high third | rt_pre_open | -0.048 | -12.3 | 0.000 | 100% | +nan | +nan | +nan | 1748 |
| conditional | sector_resid_1 (low) | pre_vol_share high third | rt_pre_open | -0.045 | -12.3 | 0.000 | 100% | +3.3 | -35.7 | -100.4 | 1746 |
| conditional | ret_1 (low) | ret_21 high third | rt_pre_open | -0.057 | -12.3 | 0.000 | 100% | +3.9 | -36.9 | -79.9 | 1748 |
| conditional | intraday_1 (low) | dist_ma200 high third | rt_pre_open | -0.053 | -12.2 | 0.000 | 100% | +3.6 | -36.8 | -87.8 | 1748 |
| conditional | days_since_earn (high) | log_dv high third | rt_close_post | +0.048 | +12.1 | 0.000 | 86% | +1.4 | -32.4 | -84.9 | 1502 |
| conditional | ret_1_z (low) | vol_21 high third | rt_pre_open | -0.049 | -12.1 | 0.000 | 88% | +inf | +inf | +nan | 1748 |
| conditional | peer_resid_1 (low) | pre_vol_share high third | rt_pre_open | -0.042 | -12.1 | 0.000 | 100% | +3.0 | -35.9 | -103.0 | 1746 |
| conditional | ret_1_z (low) | ret_21 high third | rt_pre_open | -0.051 | -11.9 | 0.000 | 88% | +3.5 | -37.0 | -89.6 | 1748 |
| conditional | ret_1 (low) | vol_21 high third | rt_pre_open | -0.050 | -11.9 | 0.000 | 88% | +inf | +inf | +nan | 1748 |
| single | days_since_earn (high) |  | rt_close_post | +0.028 | +11.8 | 0.000 | 100% | +1.6 | -36.0 | -111.9 | 1505 |
| conditional | ret_1 (low) | beta_63 high third | rt_pre_open | -0.050 | -11.7 | 0.000 | 100% | +inf | +inf | +nan | 1748 |
| conditional | idio_ret_1 (low) | beta_63 high third | rt_pre_open | -0.048 | -11.6 | 0.000 | 88% | +inf | +inf | +nan | 1748 |
| conditional | idio_ret_1 (low) | vol_21 high third | rt_pre_open | -0.047 | -11.5 | 0.000 | 75% | +inf | +inf | +nan | 1748 |
| conditional | gp_assets (low) | log_dv low third | rt_close_post | -0.061 | -11.4 | 0.000 | 86% | +2.8 | -42.1 | -32.6 | 1503 |
| conditional | vol_move_1 (low) | ret_21 high third | rt_pre_open | -0.046 | -11.4 | 0.000 | 88% | +3.2 | -37.4 | -95.4 | 1748 |
| conditional | post_ret_5 (high) | vol_21 low third | rt_close_post | +0.047 | +11.3 | 0.000 | 100% | +1.2 | -36.6 | -158.4 | 1494 |
| conditional | intraday_sum_21 (low) | dist_ma200 low third | rt_close_post | -0.048 | -11.2 | 0.000 | 86% | +1.9 | -36.6 | -89.7 | 1503 |
| conditional | sector_resid_1 (low) | dv_shock high third | rt_pre_open | -0.044 | -11.2 | 0.000 | 100% | +inf | +inf | +nan | 1748 |
| conditional | intraday_sum_21 (low) | ret_21 low third | rt_close_post | -0.049 | -11.1 | 0.000 | 86% | +2.8 | -35.6 | -83.6 | 1503 |
| conditional | peer_resid_1 (low) | dv_shock high third | rt_pre_open | -0.043 | -11.1 | 0.000 | 100% | +inf | +inf | +nan | 1748 |
| conditional | intraday_1 (low) | ret_21 high third | rt_pre_open | -0.047 | -11.0 | 0.000 | 100% | +2.9 | -37.8 | -84.3 | 1748 |
| conditional | mom_12_1 (high) | ret_21 high third | rt_close_open | +0.057 | +10.8 | 0.000 | 90% | +3.1 | -31.2 | -41.1 | 2500 |
| conditional | idio_ret_1 (low) | pre_vol_share high third | rt_pre_open | -0.045 | -10.8 | 0.000 | 86% | +3.4 | -35.4 | -88.7 | 1746 |
| conditional | bm (high) | vol_21 high third | rt_close_post | +0.042 | +10.8 | 0.000 | 86% | +1.9 | -37.6 | -82.5 | 1504 |
| conditional | mom_12_1 (high) | days_since_earn high third | rt_close_open | +0.056 | +10.7 | 0.000 | 100% | +4.3 | -29.2 | -37.1 | 2500 |
| conditional | vol_move_1 (low) | vol_21 high third | rt_pre_open | -0.040 | -10.7 | 0.000 | 88% | +inf | +inf | +nan | 1747 |
| conditional | post_ret_5 (high) | dist_ma200 low third | rt_close_post | +0.049 | +10.7 | 0.000 | 100% | +2.3 | -36.2 | -82.6 | 1494 |
| conditional | bm (high) | log_dv high third | rt_close_post | +0.045 | +10.6 | 0.000 | 100% | +0.9 | -32.8 | -93.3 | 1502 |
| single | post_ret_5 (high) |  | rt_close_post | +0.039 | +10.6 | 0.000 | 100% | +2.3 | -36.1 | -94.2 | 1494 |
| single | mom_12_1 (high) |  | rt_close_open | +0.053 | +10.5 | 0.000 | 100% | +3.6 | -30.7 | -39.4 | 2500 |
| conditional | post_ret_z (high) | beta_63 low third | rt_close_post | +0.044 | +10.5 | 0.000 | 100% | +0.9 | -36.5 | -163.3 | 1494 |
| conditional | idio_ret_1 (low) | dv_shock high third | rt_pre_open | -0.046 | -10.5 | 0.000 | 100% | +inf | +inf | +nan | 1748 |
| conditional | bm (high) | ret_21 low third | rt_close_post | +0.042 | +10.5 | 0.000 | 100% | +1.4 | -36.7 | -100.6 | 1503 |
| conditional | roa (high) | pre_vol_share high third | rt_pre_open | +0.042 | +10.4 | 0.000 | 100% | +2.2 | -36.4 | -100.8 | 1746 |
| conditional | vol_move_1 (low) | beta_63 high third | rt_pre_open | -0.039 | -10.4 | 0.000 | 88% | +nan | +nan | +nan | 1747 |
| conditional | post_ret_5 (high) | pre_vol_share high third | rt_close_post | +0.052 | +10.4 | 0.000 | 100% | +3.3 | -33.6 | -65.6 | 1494 |
| conditional | ret_252 (high) | ret_21 high third | rt_close_open | +0.055 | +10.4 | 0.000 | 90% | +3.3 | -31.0 | -40.7 | 2500 |
| conditional | mom_12_1 (high) | log_dv low third | rt_close_open | +0.055 | +10.4 | 0.000 | 100% | +3.1 | -35.3 | -49.3 | 2500 |
| conditional | ret_1_z (low) | pre_vol_share high third | rt_pre_open | -0.042 | -10.3 | 0.000 | 86% | +2.9 | -35.8 | -95.0 | 1746 |
| conditional | ret_252 (high) | days_since_earn high third | rt_close_open | +0.053 | +10.1 | 0.000 | 100% | +3.8 | -29.7 | -38.1 | 2500 |
| conditional | days_since_earn (high) | log_mcap high third | rt_close_post | +0.042 | +10.1 | 0.000 | 86% | +1.3 | -33.0 | -99.6 | 1503 |
| conditional | intraday_sum_21 (low) | vol_21 low third | rt_close_post | -0.038 | -10.1 | 0.000 | 86% | +1.1 | -36.2 | -179.1 | 1503 |

## Tests by category (single)

| category | tests | q <= 0.05 |
|---|---|---|
| cross | 216 | 31 |
| event | 90 | 17 |
| fund | 456 | 127 |
| session | 312 | 38 |
| tech | 1032 | 245 |
