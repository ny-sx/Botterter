# Equity factor sweep (2026-12-18)

Explore window 2015-01-02 .. 2025-12-18 (newest 2025-12-18 and later hidden). 10760 tests, 89 features, 211 stocks, 437.6 s, version 76663279ba6a.

Read: `IC` = mean daily rank correlation of the feature with the target return (timing rows: the correlation with the ETF's return); `t` on non-overlapping dates; `q` = Benjamini-Hochberg over every test of this run; `years` = share of calendar years with the same sign; gross / net = a top-minus-bottom quintile book per rebalance (timing: in or out of the ETF by the feature's side of its 1-year median), net of moomoo costs at the target's execution point. Targets `<point>_<h>d` trade at that point (equity/sessions.py); `rt_<a>_<b>` = session holding (enter at a, close at the next b: rt_close_open = overnight only, rt_open_close = intraday only), both sides charged every row; a strategy trades it with EXECUTION = a, EXIT = b.

**This is a list of leads.** With this many tests some rows are noise even at small q. A lead becomes evidence only through a pre-registered hypothesis confirmed once on the hidden year, or an ML strategy judged once by the gate.

## Candidates (q <= 0.05, net > 0 with t >= 2, same sign in >= 70 % of years): 32

| kind | feature (better side) | condition / ETF | target | IC / corr | t | q | years | gross bps | net bps | net t | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| single | amihud_21 (high) |  | close_5d | +0.036 | +4.4 | 0.000 | 82% | +25.8 | +22.2 | +4.0 | 509 |
| single | amihud_21 (high) |  | close_21d | +0.054 | +3.4 | 0.010 | 82% | +109.2 | +98.2 | +3.9 | 121 |
| single | amihud_21 (high) |  | open_21d | +0.056 | +3.4 | 0.011 | 82% | +107.9 | +96.0 | +3.7 | 121 |
| single | amihud_21 (high) |  | open_5d | +0.033 | +4.1 | 0.001 | 82% | +25.7 | +21.7 | +3.7 | 509 |
| single | amihud_21 (high) |  | close_1d | +0.016 | +4.3 | 0.000 | 82% | +5.0 | +3.8 | +3.6 | 2547 |
| single | amihud_21 (high) |  | pre_5d | +0.032 | +3.2 | 0.019 | 88% | +31.7 | +27.3 | +3.5 | 350 |
| single | amihud_21 (high) |  | open_1d | +0.017 | +4.8 | 0.000 | 91% | +5.1 | +3.8 | +3.4 | 2547 |
| single | amihud_21 (high) |  | post_21d | +0.061 | +3.1 | 0.027 | 86% | +126.5 | +113.5 | +3.4 | 83 |
| single | log_dv (low) |  | close_5d | -0.018 | -3.7 | 0.004 | 82% | +14.0 | +10.5 | +3.4 | 510 |
| single | amihud_21 (high) |  | pre_21d | +0.062 | +3.1 | 0.027 | 88% | +129.1 | +116.2 | +3.4 | 83 |
| single | amihud_21 (high) |  | post_5d | +0.036 | +3.5 | 0.008 | 86% | +30.8 | +26.4 | +3.4 | 350 |
| single | log_dv (low) |  | open_5d | -0.017 | -3.8 | 0.003 | 91% | +14.1 | +10.3 | +3.2 | 510 |
| single | log_mcap (low) |  | close_5d | -0.032 | -3.9 | 0.002 | 82% | +19.9 | +17.6 | +3.2 | 510 |
| single | log_dv (low) |  | close_21d | -0.031 | -3.0 | 0.038 | 91% | +58.5 | +47.4 | +3.1 | 121 |
| single | amihud_21 (high) |  | pre_1d | +0.014 | +3.2 | 0.022 | 75% | +6.0 | +4.4 | +3.1 | 1751 |
| single | log_mcap (low) |  | open_21d | -0.049 | -2.9 | 0.050 | 82% | +84.3 | +75.8 | +3.1 | 121 |
| single | log_mcap (low) |  | open_1d | -0.015 | -4.0 | 0.001 | 100% | +4.0 | +3.4 | +3.0 | 2552 |
| single | log_dv (low) |  | close_1d | -0.009 | -4.3 | 0.000 | 100% | +2.9 | +1.9 | +3.0 | 2552 |
| single | log_mcap (low) |  | close_1d | -0.013 | -3.6 | 0.005 | 100% | +3.9 | +3.3 | +3.0 | 2552 |
| single | log_dv (low) |  | open_21d | -0.032 | -3.1 | 0.031 | 91% | +58.0 | +46.0 | +3.0 | 121 |
| single | log_mcap (low) |  | open_5d | -0.028 | -3.4 | 0.010 | 82% | +20.2 | +17.7 | +3.0 | 510 |
| single | idio_vol_63 (high) |  | close_5d | +0.034 | +3.1 | 0.029 | 73% | +27.7 | +24.2 | +3.0 | 510 |
| single | range_21 (high) |  | close_5d | +0.038 | +3.0 | 0.039 | 82% | +31.5 | +27.3 | +3.0 | 510 |
| single | log_dv (low) |  | pre_5d | -0.018 | -3.4 | 0.011 | 88% | +17.1 | +12.7 | +3.0 | 350 |
| single | accruals (low) |  | open_1d | -0.008 | -3.1 | 0.029 | 73% | +2.9 | +2.3 | +2.9 | 2552 |
| single | log_dv (low) |  | open_1d | -0.009 | -4.2 | 0.000 | 100% | +2.9 | +1.8 | +2.9 | 2552 |
| single | log_dv (low) |  | post_5d | -0.018 | -3.2 | 0.018 | 100% | +17.1 | +12.7 | +2.8 | 350 |
| single | accruals (low) |  | close_1d | -0.009 | -3.6 | 0.006 | 82% | +2.7 | +2.1 | +2.7 | 2552 |
| single | log_dv (low) |  | post_21d | -0.036 | -3.0 | 0.039 | 100% | +67.9 | +54.4 | +2.7 | 83 |
| single | log_dv (low) |  | pre_21d | -0.037 | -2.9 | 0.044 | 100% | +68.6 | +55.2 | +2.7 | 83 |
| single | log_mcap (low) |  | post_5d | -0.030 | -3.0 | 0.039 | 100% | +22.9 | +20.2 | +2.5 | 350 |
| single | log_dv (low) |  | post_1d | -0.009 | -3.3 | 0.016 | 100% | +3.6 | +2.3 | +2.5 | 1735 |

## Strongest by q (any net): 846 with q <= 0.05, top 60

| kind | feature (better side) | condition / ETF | target | IC / corr | t | q | years | gross bps | net bps | net t | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| conditional | peer_resid_1 (low) | dist_ma200 high third | rt_pre_open | -0.063 | -17.6 | 0.000 | 100% | +4.6 | -35.9 | -96.6 | 1752 |
| conditional | sector_resid_1 (low) | dist_ma200 high third | rt_pre_open | -0.060 | -16.0 | 0.000 | 100% | +4.4 | -36.1 | -98.6 | 1752 |
| conditional | idio_ret_1 (low) | dist_ma200 high third | rt_pre_open | -0.063 | -15.2 | 0.000 | 100% | +4.4 | -35.9 | -88.2 | 1752 |
| conditional | peer_resid_1 (low) | ret_21 high third | rt_pre_open | -0.054 | -15.0 | 0.000 | 100% | +3.4 | -37.3 | -98.0 | 1752 |
| conditional | sector_resid_1 (low) | ret_21 high third | rt_pre_open | -0.055 | -14.6 | 0.000 | 100% | +3.6 | -37.1 | -93.4 | 1752 |
| conditional | ret_1 (low) | dist_ma200 high third | rt_pre_open | -0.066 | -14.2 | 0.000 | 100% | +4.6 | -35.7 | -81.5 | 1752 |
| conditional | ret_1_z (low) | dist_ma200 high third | rt_pre_open | -0.059 | -14.0 | 0.000 | 88% | +4.2 | -36.0 | -90.9 | 1752 |
| conditional | post_ret_5 (high) | beta_63 low third | rt_close_post | +0.055 | +13.5 | 0.000 | 100% | +1.8 | -35.9 | -135.1 | 1498 |
| conditional | peer_resid_1 (low) | vol_21 high third | rt_pre_open | -0.047 | -13.2 | 0.000 | 100% | +3.5 | -38.3 | -88.2 | 1752 |
| single | bm (high) |  | rt_close_post | +0.033 | +13.0 | 0.000 | 86% | +1.2 | -36.5 | -141.3 | 1508 |
| single | peer_resid_1 (low) |  | rt_pre_open | -0.033 | -12.9 | 0.000 | 100% | +2.8 | -38.0 | -118.3 | 1752 |
| conditional | vol_move_1 (low) | dist_ma200 high third | rt_pre_open | -0.050 | -12.6 | 0.000 | 88% | +3.4 | -36.9 | -96.7 | 1752 |
| conditional | idio_ret_1 (low) | ret_21 high third | rt_pre_open | -0.054 | -12.6 | 0.000 | 88% | +3.6 | -36.9 | -86.1 | 1752 |
| conditional | gp_assets (low) | log_mcap low third | rt_close_post | -0.067 | -12.5 | 0.000 | 100% | +nan | +nan | +nan | 1507 |
| conditional | sector_resid_1 (low) | vol_21 high third | rt_pre_open | -0.047 | -12.4 | 0.000 | 100% | +3.7 | -38.1 | -85.2 | 1752 |
| conditional | peer_resid_1 (low) | beta_63 high third | rt_pre_open | -0.044 | -12.4 | 0.000 | 100% | +3.2 | -38.2 | -94.2 | 1752 |
| conditional | sector_resid_1 (low) | pre_vol_share high third | rt_pre_open | -0.045 | -12.3 | 0.000 | 100% | +3.1 | -35.9 | -98.8 | 1750 |
| single | sector_resid_1 (low) |  | rt_pre_open | -0.032 | -12.3 | 0.000 | 100% | +2.8 | -38.1 | -120.8 | 1752 |
| conditional | intraday_1 (low) | dist_ma200 high third | rt_pre_open | -0.053 | -12.3 | 0.000 | 100% | +3.6 | -36.8 | -90.2 | 1752 |
| conditional | ret_1 (low) | ret_21 high third | rt_pre_open | -0.057 | -12.2 | 0.000 | 100% | +3.7 | -37.0 | -79.8 | 1752 |
| conditional | peer_resid_1 (low) | pre_vol_share high third | rt_pre_open | -0.043 | -12.2 | 0.000 | 100% | +3.0 | -35.9 | -100.3 | 1750 |
| conditional | days_since_earn (high) | log_dv high third | rt_close_post | +0.049 | +12.2 | 0.000 | 86% | +1.4 | -32.4 | -84.9 | 1506 |
| conditional | ret_1_z (low) | beta_63 high third | rt_pre_open | -0.048 | -11.9 | 0.000 | 88% | +3.5 | -37.6 | -86.8 | 1752 |
| conditional | sector_resid_1 (low) | beta_63 high third | rt_pre_open | -0.045 | -11.8 | 0.000 | 100% | +3.2 | -38.1 | -90.5 | 1752 |
| conditional | ret_1_z (low) | vol_21 high third | rt_pre_open | -0.049 | -11.8 | 0.000 | 88% | +3.7 | -37.8 | -80.5 | 1752 |
| single | days_since_earn (high) |  | rt_close_post | +0.028 | +11.8 | 0.000 | 100% | +1.6 | -36.0 | -111.5 | 1509 |
| conditional | ret_1_z (low) | ret_21 high third | rt_pre_open | -0.050 | -11.8 | 0.000 | 88% | +3.3 | -37.1 | -88.4 | 1752 |
| conditional | bm (high) | vol_21 high third | rt_close_post | +0.047 | +11.6 | 0.000 | 86% | +1.5 | -37.4 | -84.1 | 1508 |
| conditional | intraday_sum_21 (low) | dist_ma200 low third | rt_close_post | -0.049 | -11.5 | 0.000 | 86% | +1.9 | -36.6 | -89.3 | 1507 |
| conditional | ret_1 (low) | vol_21 high third | rt_pre_open | -0.049 | -11.5 | 0.000 | 100% | +3.6 | -38.0 | -76.6 | 1752 |
| conditional | gp_assets (low) | log_dv low third | rt_close_post | -0.061 | -11.4 | 0.000 | 86% | +2.8 | -42.2 | -32.5 | 1507 |
| conditional | ret_1 (low) | beta_63 high third | rt_pre_open | -0.048 | -11.3 | 0.000 | 100% | +3.5 | -37.8 | -81.9 | 1752 |
| conditional | intraday_sum_21 (low) | ret_21 low third | rt_close_post | -0.050 | -11.3 | 0.000 | 86% | +2.7 | -35.6 | -79.1 | 1507 |
| conditional | idio_ret_1 (low) | vol_21 high third | rt_pre_open | -0.047 | -11.2 | 0.000 | 75% | +3.6 | -38.0 | -78.4 | 1752 |
| conditional | vol_move_1 (low) | ret_21 high third | rt_pre_open | -0.045 | -11.2 | 0.000 | 88% | +3.0 | -37.5 | -95.6 | 1752 |
| conditional | peer_resid_1 (low) | dv_shock high third | rt_pre_open | -0.043 | -11.2 | 0.000 | 100% | +3.0 | -37.5 | -89.3 | 1752 |
| conditional | sector_resid_1 (low) | dv_shock high third | rt_pre_open | -0.044 | -11.1 | 0.000 | 100% | +3.2 | -37.5 | -87.3 | 1752 |
| conditional | idio_ret_1 (low) | beta_63 high third | rt_pre_open | -0.046 | -11.1 | 0.000 | 88% | +3.5 | -37.8 | -82.5 | 1752 |
| conditional | intraday_1 (low) | ret_21 high third | rt_pre_open | -0.046 | -10.7 | 0.000 | 100% | +2.8 | -37.9 | -84.6 | 1752 |
| conditional | bm (high) | log_dv high third | rt_close_post | +0.046 | +10.7 | 0.000 | 100% | +0.9 | -32.8 | -92.1 | 1506 |
| conditional | idio_ret_1 (low) | pre_vol_share high third | rt_pre_open | -0.045 | -10.7 | 0.000 | 86% | +3.2 | -35.4 | -87.9 | 1750 |
| conditional | post_ret_5 (high) | dist_ma200 low third | rt_close_post | +0.049 | +10.7 | 0.000 | 100% | +2.2 | -36.3 | -81.4 | 1498 |
| conditional | idio_vol_63 (low) | log_mcap low third | rt_pre_open | -0.053 | -10.6 | 0.000 | 88% | +3.9 | -43.1 | -78.3 | 1752 |
| single | post_ret_5 (high) |  | rt_close_post | +0.039 | +10.6 | 0.000 | 100% | +2.3 | -36.1 | -92.6 | 1498 |
| conditional | bm (high) | ret_21 low third | rt_close_post | +0.042 | +10.5 | 0.000 | 100% | +1.1 | -36.9 | -95.6 | 1507 |
| conditional | roa (high) | pre_vol_share high third | rt_pre_open | +0.042 | +10.5 | 0.000 | 100% | +2.2 | -36.4 | -101.0 | 1750 |
| conditional | post_ret_5 (high) | pre_vol_share high third | rt_close_post | +0.052 | +10.5 | 0.000 | 100% | +3.4 | -33.6 | -64.8 | 1498 |
| conditional | ret_1_z (low) | pre_vol_share high third | rt_pre_open | -0.042 | -10.4 | 0.000 | 86% | +3.0 | -35.7 | -94.7 | 1750 |
| conditional | sector_resid_1 (low) | log_dv high third | rt_pre_open | -0.039 | -10.3 | 0.000 | 100% | +2.2 | -33.0 | -106.5 | 1752 |
| conditional | idio_ret_1 (low) | dv_shock high third | rt_pre_open | -0.046 | -10.3 | 0.000 | 100% | +3.1 | -37.3 | -81.0 | 1752 |
| conditional | post_ret_5 (high) | vol_21 high third | rt_close_post | +0.046 | +10.3 | 0.000 | 100% | +3.4 | -35.8 | -71.5 | 1498 |
| conditional | gp_assets (low) | vol_21 high third | rt_close_post | -0.051 | -10.3 | 0.000 | 100% | +1.8 | -38.0 | -59.4 | 1507 |
| conditional | vol_move_1 (low) | vol_21 high third | rt_pre_open | -0.040 | -10.3 | 0.000 | 88% | +3.0 | -38.3 | -85.2 | 1751 |
| conditional | vol_move_1 (low) | beta_63 high third | rt_pre_open | -0.038 | -10.2 | 0.000 | 88% | +2.8 | -38.2 | -92.9 | 1751 |
| conditional | days_since_earn (high) | log_mcap high third | rt_close_post | +0.043 | +10.2 | 0.000 | 86% | +1.4 | -32.9 | -99.1 | 1507 |
| conditional | vol_move_1 (low) | dv_shock high third | rt_pre_open | -0.046 | -10.1 | 0.000 | 88% | +3.5 | -37.1 | -76.6 | 1752 |
| conditional | post_ret_z (high) | beta_63 low third | rt_close_post | +0.042 | +10.1 | 0.000 | 100% | +1.0 | -36.6 | -154.1 | 1498 |
| conditional | post_ret_5 (high) | log_dv low third | rt_close_post | +0.041 | +10.1 | 0.000 | 100% | +2.7 | -41.4 | -102.7 | 1498 |
| conditional | mom_12_1 (high) | vol_21 low third | rt_close_open | +0.053 | +10.0 | 0.000 | 100% | +1.7 | -32.3 | -83.9 | 2504 |
| conditional | mom_12_1 (high) | ret_21 high third | rt_close_open | +0.054 | +10.0 | 0.000 | 100% | +2.6 | -31.6 | -39.3 | 2504 |

## Tests by category (single)

| category | tests | q <= 0.05 |
|---|---|---|
| cross | 216 | 27 |
| event | 90 | 16 |
| fund | 456 | 94 |
| session | 312 | 42 |
| tech | 1032 | 206 |
