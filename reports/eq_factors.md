# Equity factor sweep (2026-12-16)

Explore window 2015-01-02 .. 2025-12-15 (newest 2025-12-16 and later hidden). 10760 tests, 89 features, 211 stocks, 627.3 s, version 4c39cf4c5078.

Read: `IC` = mean daily rank correlation of the feature with the target return (timing rows: the correlation with the ETF's return); `t` on non-overlapping dates; `q` = Benjamini-Hochberg over every test of this run; `years` = share of calendar years with the same sign; gross / net = a top-minus-bottom quintile book per rebalance (timing: in or out of the ETF by the feature's side of its 1-year median), net of moomoo costs at the target's execution point. Targets `<point>_<h>d` trade at that point (equity/sessions.py); `rt_<a>_<b>` = session holding (enter at a, close at the next b: rt_close_open = overnight only, rt_open_close = intraday only), both sides charged every row; a strategy trades it with EXECUTION = a, EXIT = b.

**This is a list of leads.** With this many tests some rows are noise even at small q. A lead becomes evidence only through a pre-registered hypothesis confirmed once on the hidden year, or an ML strategy judged once by the gate.

## Candidates (q <= 0.05, net > 0 with t >= 2, same sign in >= 70 % of years): 35

| kind | feature (better side) | condition / ETF | target | IC / corr | t | q | years | gross bps | net bps | net t | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| single | amihud_21 (high) |  | close_5d | +0.037 | +4.5 | 0.000 | 82% | +26.2 | +22.6 | +4.0 | 508 |
| single | amihud_21 (high) |  | close_21d | +0.054 | +3.4 | 0.010 | 82% | +109.2 | +98.2 | +3.9 | 121 |
| single | amihud_21 (high) |  | open_21d | +0.056 | +3.4 | 0.011 | 82% | +107.9 | +96.0 | +3.7 | 121 |
| single | amihud_21 (high) |  | open_5d | +0.032 | +4.0 | 0.001 | 82% | +25.9 | +22.0 | +3.7 | 509 |
| single | amihud_21 (high) |  | close_1d | +0.016 | +4.3 | 0.000 | 82% | +5.1 | +3.9 | +3.6 | 2544 |
| single | amihud_21 (high) |  | pre_5d | +0.033 | +3.2 | 0.017 | 88% | +32.0 | +27.6 | +3.5 | 349 |
| single | amihud_21 (high) |  | open_1d | +0.017 | +4.8 | 0.000 | 91% | +5.2 | +3.8 | +3.5 | 2544 |
| single | amihud_21 (high) |  | post_5d | +0.037 | +3.6 | 0.006 | 86% | +31.3 | +26.9 | +3.4 | 349 |
| single | amihud_21 (high) |  | post_21d | +0.061 | +3.1 | 0.027 | 86% | +126.5 | +113.5 | +3.4 | 83 |
| single | amihud_21 (high) |  | pre_21d | +0.062 | +3.1 | 0.026 | 88% | +129.1 | +116.2 | +3.4 | 83 |
| single | log_dv (low) |  | close_5d | -0.017 | -3.7 | 0.004 | 82% | +13.7 | +10.2 | +3.3 | 509 |
| single | log_mcap (low) |  | close_5d | -0.032 | -3.9 | 0.002 | 82% | +20.1 | +17.8 | +3.2 | 509 |
| single | log_dv (low) |  | open_5d | -0.019 | -4.2 | 0.001 | 91% | +13.9 | +10.1 | +3.1 | 510 |
| single | amihud_21 (high) |  | pre_1d | +0.014 | +3.2 | 0.019 | 75% | +6.1 | +4.5 | +3.1 | 1748 |
| single | range_21 (high) |  | close_5d | +0.039 | +3.1 | 0.029 | 82% | +32.7 | +28.5 | +3.1 | 509 |
| single | idio_vol_63 (high) |  | close_5d | +0.035 | +3.2 | 0.022 | 73% | +28.6 | +25.1 | +3.1 | 509 |
| single | log_dv (low) |  | close_21d | -0.031 | -3.0 | 0.038 | 91% | +58.5 | +47.4 | +3.1 | 121 |
| single | log_mcap (low) |  | open_1d | -0.015 | -4.0 | 0.001 | 100% | +4.1 | +3.4 | +3.1 | 2549 |
| single | log_mcap (low) |  | open_21d | -0.049 | -2.9 | 0.050 | 82% | +84.3 | +75.8 | +3.1 | 121 |
| single | log_dv (low) |  | close_1d | -0.009 | -4.3 | 0.000 | 100% | +2.9 | +1.9 | +3.1 | 2549 |
| single | log_mcap (low) |  | close_1d | -0.013 | -3.6 | 0.005 | 100% | +3.9 | +3.3 | +3.0 | 2549 |
| single | log_dv (low) |  | open_21d | -0.032 | -3.1 | 0.031 | 91% | +58.0 | +46.0 | +3.0 | 121 |
| single | log_mcap (low) |  | open_5d | -0.027 | -3.4 | 0.012 | 82% | +20.3 | +17.9 | +3.0 | 510 |
| single | accruals (low) |  | open_1d | -0.008 | -3.1 | 0.029 | 73% | +2.9 | +2.3 | +2.9 | 2549 |
| single | log_dv (low) |  | pre_5d | -0.018 | -3.3 | 0.013 | 88% | +16.8 | +12.5 | +2.9 | 349 |
| single | log_dv (low) |  | open_1d | -0.009 | -4.2 | 0.000 | 100% | +2.9 | +1.8 | +2.9 | 2549 |
| single | log_dv (low) |  | post_5d | -0.018 | -3.2 | 0.021 | 100% | +16.8 | +12.4 | +2.7 | 349 |
| single | accruals (low) |  | close_1d | -0.009 | -3.5 | 0.006 | 82% | +2.7 | +2.1 | +2.7 | 2549 |
| single | log_dv (low) |  | post_21d | -0.036 | -3.0 | 0.039 | 100% | +67.9 | +54.4 | +2.7 | 83 |
| single | log_dv (low) |  | pre_21d | -0.037 | -2.9 | 0.044 | 100% | +68.6 | +55.2 | +2.7 | 83 |
| single | log_mcap (low) |  | post_5d | -0.030 | -3.0 | 0.033 | 100% | +23.3 | +20.5 | +2.6 | 349 |
| single | vol_21 (high) |  | close_5d | +0.038 | +2.9 | 0.045 | 82% | +29.6 | +23.1 | +2.5 | 509 |
| single | log_dv (low) |  | post_1d | -0.009 | -3.3 | 0.015 | 100% | +3.6 | +2.3 | +2.5 | 1733 |
| single | beta_252 (high) |  | close_5d | +0.045 | +2.9 | 0.046 | 82% | +26.9 | +24.4 | +2.4 | 509 |
| single | min_ret_21 (low) |  | close_5d | -0.035 | -3.0 | 0.032 | 82% | +25.3 | +16.9 | +2.1 | 509 |

## Strongest by q (any net): 846 with q <= 0.05, top 60

| kind | feature (better side) | condition / ETF | target | IC / corr | t | q | years | gross bps | net bps | net t | n |
|---|---|---|---|---|---|---|---|---|---|---|---|
| conditional | peer_resid_1 (low) | dist_ma200 high third | rt_pre_open | -0.063 | -17.6 | 0.000 | 100% | +4.5 | -35.9 | -96.6 | 1749 |
| conditional | sector_resid_1 (low) | dist_ma200 high third | rt_pre_open | -0.059 | -15.9 | 0.000 | 100% | +4.3 | -36.1 | -98.5 | 1749 |
| conditional | idio_ret_1 (low) | dist_ma200 high third | rt_pre_open | -0.063 | -15.1 | 0.000 | 100% | +4.4 | -35.9 | -88.3 | 1749 |
| conditional | peer_resid_1 (low) | ret_21 high third | rt_pre_open | -0.054 | -14.9 | 0.000 | 100% | +3.4 | -37.3 | -97.9 | 1749 |
| conditional | sector_resid_1 (low) | ret_21 high third | rt_pre_open | -0.055 | -14.6 | 0.000 | 100% | +3.6 | -37.1 | -93.3 | 1749 |
| conditional | ret_1 (low) | dist_ma200 high third | rt_pre_open | -0.065 | -14.2 | 0.000 | 100% | +4.6 | -35.7 | -81.4 | 1749 |
| conditional | ret_1_z (low) | dist_ma200 high third | rt_pre_open | -0.059 | -13.9 | 0.000 | 88% | +4.1 | -36.0 | -91.0 | 1749 |
| conditional | post_ret_5 (high) | beta_63 low third | rt_close_post | +0.054 | +13.5 | 0.000 | 100% | +1.8 | -35.9 | -135.6 | 1495 |
| conditional | peer_resid_1 (low) | vol_21 high third | rt_pre_open | -0.047 | -13.1 | 0.000 | 100% | +3.5 | -38.3 | -88.2 | 1749 |
| single | bm (high) |  | rt_close_post | +0.033 | +12.9 | 0.000 | 86% | +1.1 | -36.6 | -142.6 | 1505 |
| single | peer_resid_1 (low) |  | rt_pre_open | -0.033 | -12.8 | 0.000 | 100% | +2.8 | -38.0 | -118.3 | 1749 |
| conditional | vol_move_1 (low) | dist_ma200 high third | rt_pre_open | -0.049 | -12.6 | 0.000 | 88% | +3.4 | -36.9 | -96.7 | 1749 |
| conditional | idio_ret_1 (low) | ret_21 high third | rt_pre_open | -0.053 | -12.5 | 0.000 | 88% | +3.6 | -37.0 | -86.1 | 1749 |
| conditional | gp_assets (low) | log_mcap low third | rt_close_post | -0.067 | -12.5 | 0.000 | 100% | +nan | +nan | +nan | 1504 |
| conditional | sector_resid_1 (low) | vol_21 high third | rt_pre_open | -0.047 | -12.4 | 0.000 | 100% | +3.6 | -38.1 | -85.2 | 1749 |
| conditional | peer_resid_1 (low) | beta_63 high third | rt_pre_open | -0.044 | -12.4 | 0.000 | 100% | +3.2 | -38.2 | -94.1 | 1749 |
| conditional | sector_resid_1 (low) | pre_vol_share high third | rt_pre_open | -0.045 | -12.2 | 0.000 | 100% | +3.1 | -35.9 | -98.8 | 1747 |
| single | sector_resid_1 (low) |  | rt_pre_open | -0.032 | -12.2 | 0.000 | 100% | +2.8 | -38.1 | -120.8 | 1749 |
| conditional | intraday_1 (low) | dist_ma200 high third | rt_pre_open | -0.053 | -12.2 | 0.000 | 100% | +3.5 | -36.8 | -90.2 | 1749 |
| conditional | days_since_earn (high) | log_dv high third | rt_close_post | +0.048 | +12.1 | 0.000 | 86% | +1.4 | -32.4 | -84.8 | 1503 |
| conditional | ret_1 (low) | ret_21 high third | rt_pre_open | -0.056 | -12.1 | 0.000 | 100% | +3.7 | -37.0 | -79.8 | 1749 |
| conditional | peer_resid_1 (low) | pre_vol_share high third | rt_pre_open | -0.043 | -12.1 | 0.000 | 100% | +2.9 | -35.9 | -100.2 | 1747 |
| conditional | ret_1_z (low) | beta_63 high third | rt_pre_open | -0.048 | -11.9 | 0.000 | 88% | +3.5 | -37.6 | -86.8 | 1749 |
| conditional | sector_resid_1 (low) | beta_63 high third | rt_pre_open | -0.045 | -11.8 | 0.000 | 100% | +3.2 | -38.1 | -90.4 | 1749 |
| single | days_since_earn (high) |  | rt_close_post | +0.027 | +11.7 | 0.000 | 100% | +1.6 | -36.0 | -111.9 | 1506 |
| conditional | ret_1_z (low) | vol_21 high third | rt_pre_open | -0.048 | -11.7 | 0.000 | 88% | +3.7 | -37.8 | -80.5 | 1749 |
| conditional | ret_1_z (low) | ret_21 high third | rt_pre_open | -0.050 | -11.7 | 0.000 | 88% | +3.3 | -37.1 | -88.3 | 1749 |
| conditional | bm (high) | vol_21 high third | rt_close_post | +0.047 | +11.5 | 0.000 | 86% | +1.4 | -37.5 | -84.7 | 1505 |
| conditional | intraday_sum_21 (low) | dist_ma200 low third | rt_close_post | -0.049 | -11.5 | 0.000 | 86% | +1.9 | -36.6 | -89.2 | 1504 |
| conditional | ret_1 (low) | vol_21 high third | rt_pre_open | -0.049 | -11.4 | 0.000 | 100% | +3.6 | -38.1 | -76.6 | 1749 |
| conditional | gp_assets (low) | log_dv low third | rt_close_post | -0.061 | -11.4 | 0.000 | 86% | +2.8 | -42.2 | -32.5 | 1504 |
| conditional | intraday_sum_21 (low) | ret_21 low third | rt_close_post | -0.050 | -11.3 | 0.000 | 86% | +2.7 | -35.6 | -79.7 | 1504 |
| conditional | ret_1 (low) | beta_63 high third | rt_pre_open | -0.048 | -11.3 | 0.000 | 100% | +3.5 | -37.8 | -81.9 | 1749 |
| conditional | idio_ret_1 (low) | vol_21 high third | rt_pre_open | -0.047 | -11.2 | 0.000 | 75% | +3.6 | -38.1 | -78.4 | 1749 |
| conditional | vol_move_1 (low) | ret_21 high third | rt_pre_open | -0.045 | -11.1 | 0.000 | 88% | +3.0 | -37.5 | -95.6 | 1749 |
| conditional | peer_resid_1 (low) | dv_shock high third | rt_pre_open | -0.043 | -11.1 | 0.000 | 100% | +3.0 | -37.6 | -89.2 | 1749 |
| conditional | idio_ret_1 (low) | beta_63 high third | rt_pre_open | -0.046 | -11.0 | 0.000 | 88% | +3.5 | -37.8 | -82.5 | 1749 |
| conditional | sector_resid_1 (low) | dv_shock high third | rt_pre_open | -0.044 | -11.0 | 0.000 | 100% | +3.2 | -37.5 | -87.2 | 1749 |
| conditional | intraday_1 (low) | ret_21 high third | rt_pre_open | -0.046 | -10.7 | 0.000 | 100% | +2.8 | -37.9 | -84.6 | 1749 |
| conditional | idio_vol_63 (low) | log_mcap low third | rt_pre_open | -0.053 | -10.6 | 0.000 | 88% | +3.9 | -43.1 | -78.2 | 1749 |
| conditional | bm (high) | log_dv high third | rt_close_post | +0.045 | +10.6 | 0.000 | 100% | +0.9 | -32.8 | -93.2 | 1503 |
| conditional | post_ret_5 (high) | dist_ma200 low third | rt_close_post | +0.049 | +10.6 | 0.000 | 100% | +2.2 | -36.3 | -81.4 | 1495 |
| single | post_ret_5 (high) |  | rt_close_post | +0.039 | +10.6 | 0.000 | 100% | +2.3 | -36.1 | -94.1 | 1495 |
| conditional | idio_ret_1 (low) | pre_vol_share high third | rt_pre_open | -0.044 | -10.6 | 0.000 | 86% | +3.2 | -35.5 | -87.9 | 1747 |
| conditional | bm (high) | ret_21 low third | rt_close_post | +0.042 | +10.5 | 0.000 | 100% | +1.1 | -36.9 | -95.6 | 1504 |
| conditional | post_ret_5 (high) | pre_vol_share high third | rt_close_post | +0.052 | +10.5 | 0.000 | 100% | +3.4 | -33.6 | -65.5 | 1495 |
| conditional | roa (high) | pre_vol_share high third | rt_pre_open | +0.042 | +10.5 | 0.000 | 100% | +2.2 | -36.4 | -100.9 | 1747 |
| conditional | post_ret_5 (high) | vol_21 high third | rt_close_post | +0.046 | +10.3 | 0.000 | 100% | +3.4 | -35.8 | -72.0 | 1495 |
| conditional | ret_1_z (low) | pre_vol_share high third | rt_pre_open | -0.042 | -10.3 | 0.000 | 86% | +3.0 | -35.8 | -94.8 | 1747 |
| conditional | gp_assets (low) | vol_21 high third | rt_close_post | -0.051 | -10.3 | 0.000 | 100% | +1.7 | -38.0 | -59.4 | 1504 |
| conditional | idio_ret_1 (low) | dv_shock high third | rt_pre_open | -0.046 | -10.3 | 0.000 | 100% | +3.1 | -37.3 | -81.0 | 1749 |
| conditional | sector_resid_1 (low) | log_dv high third | rt_pre_open | -0.039 | -10.2 | 0.000 | 100% | +2.2 | -33.0 | -106.6 | 1749 |
| conditional | vol_move_1 (low) | vol_21 high third | rt_pre_open | -0.039 | -10.2 | 0.000 | 88% | +3.0 | -38.3 | -85.1 | 1748 |
| conditional | vol_move_1 (low) | beta_63 high third | rt_pre_open | -0.038 | -10.1 | 0.000 | 88% | +2.8 | -38.2 | -92.9 | 1748 |
| conditional | days_since_earn (high) | log_mcap high third | rt_close_post | +0.042 | +10.1 | 0.000 | 86% | +1.3 | -33.0 | -99.4 | 1504 |
| conditional | post_ret_z (high) | beta_63 low third | rt_close_post | +0.042 | +10.1 | 0.000 | 100% | +1.0 | -36.6 | -154.7 | 1495 |
| conditional | vol_move_1 (low) | dv_shock high third | rt_pre_open | -0.046 | -10.1 | 0.000 | 88% | +3.5 | -37.1 | -76.6 | 1749 |
| conditional | mom_12_1 (high) | vol_21 low third | rt_close_open | +0.053 | +10.0 | 0.000 | 100% | +1.6 | -32.3 | -83.9 | 2501 |
| conditional | post_ret_5 (high) | log_dv low third | rt_close_post | +0.041 | +10.0 | 0.000 | 100% | +2.7 | -41.4 | -103.3 | 1495 |
| single | intraday_sum_21 (low) |  | rt_close_post | -0.032 | -10.0 | 0.000 | 100% | +1.5 | -36.7 | -98.8 | 1506 |

## Tests by category (single)

| category | tests | q <= 0.05 |
|---|---|---|
| cross | 216 | 26 |
| event | 90 | 17 |
| fund | 456 | 94 |
| session | 312 | 40 |
| tech | 1032 | 208 |
