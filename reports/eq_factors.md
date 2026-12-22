# Equity factor sweep (2026-12-21)

Explore window 2015-01-02 .. 2025-12-19 (newest 2025-12-21 and later hidden). 10838 tests, 96 features, 211 stocks, 451.1 s, version 9439c030c660.

Read: `IC` = mean daily rank correlation of the feature with the target return (timing rows: the correlation with the ETF's return); `t` on non-overlapping dates; `q` = Benjamini-Hochberg over every test of this run; `years` = share of calendar years with the same sign; gross / net = a top-minus-bottom quintile book per rebalance (timing: in or out of the ETF by the feature's side of its 1-year median), net of moomoo costs at the target's execution point. Targets `<point>_<h>d` trade at that point (equity/sessions.py); `rt_<a>_<b>` = session holding (enter at a, close at the next b: rt_close_open = overnight only, rt_open_close = intraday only), both sides charged every row; a strategy trades it with EXECUTION = a, EXIT = b.

**This is a list of leads.** With this many tests some rows are noise even at small q. A lead becomes evidence only through a pre-registered hypothesis confirmed once on the hidden year, or an ML strategy judged once by the gate.

## Candidates (q <= 0.05, net > 0 with t >= 2, same sign in >= 70 % of years): 29

| kind | feature (better side) | condition / ETF | target | IC / corr | t | q | years | gross bps | net bps | net t | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| single | amihud_21 (high) |  | close_5d | +0.033 | +4.2 | 0.001 | 82% | +23.1 | +19.5 | +3.7 | 548 |
| single | amihud_21 (high) |  | close_21d | +0.048 | +3.2 | 0.023 | 82% | +99.0 | +87.8 | +3.7 | 130 |
| single | amihud_21 (high) |  | open_21d | +0.049 | +3.2 | 0.022 | 82% | +97.7 | +85.7 | +3.5 | 130 |
| single | amihud_21 (high) |  | open_5d | +0.030 | +3.8 | 0.002 | 82% | +23.2 | +19.1 | +3.5 | 548 |
| single | amihud_21 (high) |  | pre_5d | +0.032 | +3.2 | 0.019 | 88% | +31.7 | +27.3 | +3.5 | 350 |
| single | amihud_21 (high) |  | post_21d | +0.061 | +3.1 | 0.027 | 86% | +126.5 | +113.5 | +3.4 | 83 |
| single | amihud_21 (high) |  | pre_21d | +0.062 | +3.1 | 0.026 | 88% | +129.1 | +116.2 | +3.4 | 83 |
| single | amihud_21 (high) |  | post_5d | +0.036 | +3.5 | 0.008 | 86% | +30.8 | +26.4 | +3.4 | 350 |
| single | amihud_21 (high) |  | close_1d | +0.014 | +4.1 | 0.001 | 82% | +4.6 | +3.4 | +3.3 | 2742 |
| single | amihud_21 (high) |  | open_1d | +0.015 | +4.5 | 0.000 | 82% | +4.6 | +3.2 | +3.1 | 2742 |
| single | amihud_21 (high) |  | pre_1d | +0.014 | +3.2 | 0.022 | 75% | +6.0 | +4.4 | +3.1 | 1752 |
| single | log_mcap (low) |  | close_5d | -0.030 | -3.7 | 0.003 | 82% | +18.4 | +16.1 | +3.1 | 549 |
| single | log_mcap (low) |  | open_1d | -0.013 | -3.9 | 0.002 | 91% | +3.8 | +3.1 | +3.0 | 2748 |
| single | log_dv (low) |  | pre_5d | -0.018 | -3.4 | 0.011 | 88% | +17.1 | +12.7 | +3.0 | 350 |
| single | log_mcap (low) |  | close_1d | -0.013 | -3.6 | 0.006 | 100% | +3.7 | +3.0 | +3.0 | 2748 |
| single | log_mcap (low) |  | open_5d | -0.026 | -3.3 | 0.013 | 82% | +18.6 | +16.2 | +2.9 | 549 |
| single | log_dv (low) |  | close_5d | -0.015 | -3.3 | 0.014 | 82% | +12.1 | +8.6 | +2.9 | 549 |
| single | range_21 (high) |  | close_5d | +0.035 | +2.9 | 0.048 | 82% | +29.0 | +24.8 | +2.9 | 548 |
| single | idio_vol_63 (high) |  | close_5d | +0.031 | +2.9 | 0.047 | 73% | +25.7 | +22.1 | +2.8 | 537 |
| single | accruals (low) |  | open_1d | -0.008 | -3.2 | 0.022 | 82% | +2.7 | +2.1 | +2.8 | 2748 |
| single | log_dv (low) |  | post_5d | -0.018 | -3.2 | 0.018 | 100% | +17.1 | +12.7 | +2.8 | 350 |
| single | log_dv (low) |  | post_21d | -0.036 | -3.0 | 0.038 | 100% | +67.9 | +54.4 | +2.7 | 83 |
| single | log_dv (low) |  | pre_21d | -0.037 | -2.9 | 0.043 | 100% | +68.6 | +55.2 | +2.7 | 83 |
| single | log_dv (low) |  | open_5d | -0.015 | -3.4 | 0.010 | 82% | +12.1 | +8.3 | +2.7 | 549 |
| single | accruals (low) |  | close_1d | -0.009 | -3.8 | 0.003 | 91% | +2.5 | +2.0 | +2.6 | 2748 |
| single | log_mcap (low) |  | post_5d | -0.030 | -3.0 | 0.038 | 100% | +22.9 | +20.2 | +2.5 | 350 |
| single | log_dv (low) |  | close_1d | -0.008 | -3.9 | 0.002 | 91% | +2.5 | +1.5 | +2.5 | 2748 |
| single | log_dv (low) |  | post_1d | -0.008 | -3.2 | 0.019 | 100% | +3.5 | +2.3 | +2.4 | 1737 |
| single | log_dv (low) |  | open_1d | -0.008 | -3.8 | 0.002 | 91% | +2.5 | +1.4 | +2.3 | 2748 |

## Strongest by q (any net): 873 with q <= 0.05, top 60

| kind | feature (better side) | condition / ETF | target | IC / corr | t | q | years | gross bps | net bps | net t | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| conditional | peer_resid_1 (low) | dist_ma200 high third | rt_pre_open | -0.063 | -17.7 | 0.000 | 100% | +4.6 | -35.9 | -96.7 | 1753 |
| conditional | sector_resid_1 (low) | dist_ma200 high third | rt_pre_open | -0.060 | -16.0 | 0.000 | 100% | +4.4 | -36.1 | -98.6 | 1753 |
| conditional | idio_ret_1 (low) | dist_ma200 high third | rt_pre_open | -0.063 | -15.2 | 0.000 | 100% | +4.4 | -35.9 | -88.3 | 1753 |
| conditional | peer_resid_1 (low) | ret_21 high third | rt_pre_open | -0.054 | -15.0 | 0.000 | 100% | +3.4 | -37.3 | -98.0 | 1753 |
| conditional | sector_resid_1 (low) | ret_21 high third | rt_pre_open | -0.055 | -14.6 | 0.000 | 100% | +3.6 | -37.1 | -93.4 | 1753 |
| conditional | ret_1 (low) | dist_ma200 high third | rt_pre_open | -0.066 | -14.2 | 0.000 | 100% | +4.6 | -35.7 | -81.5 | 1753 |
| conditional | ret_1_z (low) | dist_ma200 high third | rt_pre_open | -0.059 | -14.0 | 0.000 | 88% | +4.2 | -36.0 | -90.9 | 1753 |
| conditional | post_ret_5 (high) | beta_63 low third | rt_close_post | +0.055 | +13.6 | 0.000 | 100% | +1.8 | -35.9 | -135.4 | 1499 |
| conditional | peer_resid_1 (low) | vol_21 high third | rt_pre_open | -0.047 | -13.2 | 0.000 | 100% | +3.5 | -38.3 | -88.2 | 1753 |
| single | peer_resid_1 (low) |  | rt_pre_open | -0.033 | -12.9 | 0.000 | 100% | +2.8 | -38.0 | -118.4 | 1753 |
| single | bm (high) |  | rt_close_post | +0.033 | +12.9 | 0.000 | 86% | +1.2 | -36.6 | -142.7 | 1509 |
| conditional | vol_move_1 (low) | dist_ma200 high third | rt_pre_open | -0.050 | -12.6 | 0.000 | 88% | +3.4 | -36.9 | -96.8 | 1753 |
| conditional | gp_assets (low) | log_mcap low third | rt_close_post | -0.068 | -12.6 | 0.000 | 100% | +nan | +nan | +nan | 1508 |
| conditional | idio_ret_1 (low) | ret_21 high third | rt_pre_open | -0.054 | -12.6 | 0.000 | 88% | +3.6 | -36.9 | -86.1 | 1753 |
| conditional | sector_resid_1 (low) | vol_21 high third | rt_pre_open | -0.047 | -12.4 | 0.000 | 100% | +3.7 | -38.1 | -85.2 | 1753 |
| conditional | peer_resid_1 (low) | beta_63 high third | rt_pre_open | -0.044 | -12.4 | 0.000 | 100% | +3.2 | -38.2 | -94.2 | 1753 |
| conditional | sector_resid_1 (low) | pre_vol_share high third | rt_pre_open | -0.045 | -12.3 | 0.000 | 100% | +3.1 | -35.9 | -98.9 | 1751 |
| single | sector_resid_1 (low) |  | rt_pre_open | -0.032 | -12.3 | 0.000 | 100% | +2.8 | -38.1 | -120.9 | 1753 |
| conditional | intraday_1 (low) | dist_ma200 high third | rt_pre_open | -0.053 | -12.3 | 0.000 | 100% | +3.6 | -36.8 | -90.2 | 1753 |
| conditional | ret_1 (low) | ret_21 high third | rt_pre_open | -0.057 | -12.2 | 0.000 | 100% | +3.7 | -36.9 | -79.9 | 1753 |
| conditional | peer_resid_1 (low) | pre_vol_share high third | rt_pre_open | -0.043 | -12.2 | 0.000 | 100% | +2.9 | -35.9 | -100.3 | 1751 |
| conditional | days_since_earn (high) | log_dv high third | rt_close_post | +0.048 | +12.1 | 0.000 | 86% | +1.4 | -32.4 | -84.9 | 1507 |
| conditional | ret_1_z (low) | beta_63 high third | rt_pre_open | -0.048 | -11.9 | 0.000 | 88% | +3.5 | -37.6 | -86.8 | 1753 |
| conditional | sector_resid_1 (low) | beta_63 high third | rt_pre_open | -0.045 | -11.9 | 0.000 | 100% | +3.2 | -38.1 | -90.5 | 1753 |
| conditional | ret_1_z (low) | vol_21 high third | rt_pre_open | -0.049 | -11.8 | 0.000 | 88% | +3.7 | -37.8 | -80.5 | 1753 |
| conditional | ret_1_z (low) | ret_21 high third | rt_pre_open | -0.050 | -11.8 | 0.000 | 88% | +3.3 | -37.1 | -88.4 | 1753 |
| single | days_since_earn (high) |  | rt_close_post | +0.027 | +11.6 | 0.000 | 100% | +1.5 | -36.1 | -111.9 | 1510 |
| conditional | intraday_sum_21 (low) | dist_ma200 low third | rt_close_post | -0.050 | -11.6 | 0.000 | 86% | +1.9 | -36.5 | -89.1 | 1508 |
| conditional | bm (high) | vol_21 high third | rt_close_post | +0.047 | +11.5 | 0.000 | 86% | +1.4 | -37.4 | -84.8 | 1509 |
| conditional | ret_1 (low) | vol_21 high third | rt_pre_open | -0.049 | -11.5 | 0.000 | 100% | +3.6 | -38.0 | -76.6 | 1753 |
| conditional | gp_assets (low) | log_dv low third | rt_close_post | -0.061 | -11.4 | 0.000 | 86% | +2.8 | -42.2 | -32.5 | 1508 |
| conditional | intraday_sum_21 (low) | ret_21 low third | rt_close_post | -0.050 | -11.4 | 0.000 | 86% | +2.8 | -35.5 | -79.3 | 1508 |
| conditional | ret_1 (low) | beta_63 high third | rt_pre_open | -0.048 | -11.3 | 0.000 | 100% | +3.5 | -37.8 | -82.0 | 1753 |
| conditional | idio_ret_1 (low) | vol_21 high third | rt_pre_open | -0.047 | -11.3 | 0.000 | 75% | +3.6 | -38.0 | -78.4 | 1753 |
| conditional | vol_move_1 (low) | ret_21 high third | rt_pre_open | -0.045 | -11.2 | 0.000 | 88% | +3.0 | -37.5 | -95.7 | 1753 |
| conditional | peer_resid_1 (low) | dv_shock high third | rt_pre_open | -0.043 | -11.2 | 0.000 | 100% | +3.0 | -37.5 | -89.3 | 1753 |
| conditional | idio_ret_1 (low) | beta_63 high third | rt_pre_open | -0.046 | -11.1 | 0.000 | 88% | +3.5 | -37.8 | -82.6 | 1753 |
| conditional | sector_resid_1 (low) | dv_shock high third | rt_pre_open | -0.044 | -11.1 | 0.000 | 100% | +3.2 | -37.5 | -87.3 | 1753 |
| conditional | intraday_1 (low) | ret_21 high third | rt_pre_open | -0.046 | -10.7 | 0.000 | 100% | +2.8 | -37.9 | -84.6 | 1753 |
| conditional | idio_ret_1 (low) | pre_vol_share high third | rt_pre_open | -0.045 | -10.7 | 0.000 | 86% | +3.2 | -35.4 | -87.9 | 1751 |
| conditional | idio_vol_63 (low) | log_mcap low third | rt_pre_open | -0.053 | -10.6 | 0.000 | 88% | +3.9 | -43.1 | -78.3 | 1753 |
| conditional | bm (high) | log_dv high third | rt_close_post | +0.045 | +10.6 | 0.000 | 100% | +0.9 | -32.8 | -93.4 | 1507 |
| conditional | post_ret_5 (high) | dist_ma200 low third | rt_close_post | +0.049 | +10.6 | 0.000 | 100% | +2.2 | -36.3 | -81.5 | 1499 |
| conditional | bm (high) | ret_21 low third | rt_close_post | +0.042 | +10.6 | 0.000 | 100% | +1.1 | -36.9 | -95.8 | 1508 |
| single | post_ret_5 (high) |  | rt_close_post | +0.039 | +10.5 | 0.000 | 100% | +2.3 | -36.2 | -93.8 | 1499 |
| conditional | roa (high) | pre_vol_share high third | rt_pre_open | +0.042 | +10.5 | 0.000 | 100% | +2.2 | -36.4 | -101.1 | 1751 |
| conditional | ret_1_z (low) | pre_vol_share high third | rt_pre_open | -0.042 | -10.4 | 0.000 | 86% | +3.0 | -35.7 | -94.7 | 1751 |
| conditional | idio_ret_1 (low) | dv_shock high third | rt_pre_open | -0.046 | -10.3 | 0.000 | 100% | +3.1 | -37.3 | -81.0 | 1753 |
| conditional | gp_assets (low) | vol_21 high third | rt_close_post | -0.051 | -10.3 | 0.000 | 100% | +1.8 | -38.0 | -59.4 | 1508 |
| conditional | sector_resid_1 (low) | log_dv high third | rt_pre_open | -0.039 | -10.3 | 0.000 | 100% | +2.2 | -33.0 | -106.6 | 1753 |
| conditional | vol_move_1 (low) | vol_21 high third | rt_pre_open | -0.040 | -10.3 | 0.000 | 88% | +3.0 | -38.3 | -85.2 | 1752 |
| conditional | post_ret_5 (high) | pre_vol_share high third | rt_close_post | +0.051 | +10.3 | 0.000 | 100% | +3.3 | -33.7 | -65.3 | 1499 |
| conditional | vol_move_1 (low) | beta_63 high third | rt_pre_open | -0.038 | -10.2 | 0.000 | 88% | +2.8 | -38.2 | -93.0 | 1752 |
| conditional | post_ret_z (high) | beta_63 low third | rt_close_post | +0.042 | +10.2 | 0.000 | 100% | +1.0 | -36.6 | -154.3 | 1499 |
| conditional | vol_move_1 (low) | dv_shock high third | rt_pre_open | -0.046 | -10.1 | 0.000 | 88% | +3.5 | -37.1 | -76.7 | 1753 |
| single | intraday_sum_21 (low) |  | rt_close_post | -0.032 | -10.1 | 0.000 | 100% | +1.6 | -36.7 | -98.6 | 1510 |
| conditional | post_ret_5 (high) | vol_21 high third | rt_close_post | +0.045 | +10.1 | 0.000 | 100% | +3.3 | -35.9 | -71.8 | 1499 |
| conditional | days_since_earn (high) | log_mcap high third | rt_close_post | +0.042 | +10.1 | 0.000 | 86% | +1.3 | -33.0 | -99.5 | 1508 |
| conditional | gp_assets (low) | days_since_earn low third | rt_close_post | -0.052 | -10.1 | 0.000 | 100% | +3.1 | -36.4 | -44.6 | 1508 |
| conditional | post_ret_5 (high) | log_dv low third | rt_close_post | +0.041 | +10.1 | 0.000 | 100% | +2.7 | -41.4 | -103.1 | 1499 |

## Tests by category (single)

| category | tests | q <= 0.05 |
|---|---|---|
| cross | 216 | 29 |
| event | 90 | 18 |
| fund | 456 | 102 |
| session | 312 | 42 |
| tech | 1032 | 212 |
| text | 78 | 5 |
