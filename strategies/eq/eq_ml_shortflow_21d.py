"""eq_ml_shortflow_21d: ML combination of short-horizon, flow, session, earnings-event and peer/sector features only,
monthly (21-day) long-short at the close. Unconfirmed (an ML strategy, human decision 2026-12-15: no single MECHANISM
needed; judged once by the gate as one trial).

Why this feature set (chosen before any gate run, from the 2026-12-16 screens and factor sweep, not from results of
this file): the universe is today's ~250 most traded US names. In it, every feature that measures size, liquidity,
volatility / beta levels or long look-back price paths "predicts" returns because the past small, illiquid, risky or
beaten-down names that are in today's list are, by selection, the ones that later grew (sweep 2026-12-16: amihud_21
high, log_dv / log_mcap low, vol_21 / idio_vol_63 / beta_252 high all net > 0 with q < 0.05; the 52-week-high,
gross-profitability and dividend screens of 2026-12-16 came out reversed for the same reason). A model trained on
those features would learn the survivorship bias, and the gate (same universe) would not catch it. So this file
EXCLUDES log_dv, log_mcap, amihud_21, vol_21, vol_63, idio_vol_63, beta_63, beta_252, max_ret_21, min_ret_21,
skew_63, range_21, ret_63, ret_252, mom_12_1, dist_ma200, near_high_252 and every level fundamental (ep, bm, sp, cfp,
fcf_yield, roa, roe, gp_assets, payout, share_change, asset_growth, leverage, rnd_intensity, rev_growth). What is
left are features about recent flows and information (short-term reversal / continuation, volume shocks, the
overnight vs intraday split, extended-hours activity, earnings surprises and reactions, accruals, peer and sector
relations), whose cross-sectional effects are less tied to which names survived.
Horizon 21 days (monthly rebalance): the 2026-12-16 screens showed weekly turnover of even slow signals costs
~13 bps per week on moomoo's 0.132 % commission; a monthly book keeps costs near 2-3 % a year.
Kill: the gate's verdict; in paper, 6 months of alpha <= 0.

Capital is ~USD 620: 5 long + 5 short names at ~USD 31 each (above the USD 20 minimum position).
  .venv\\Scripts\\botterter.exe eq backtest strategies/eq/eq_ml_shortflow_21d.py --dry-run
  .venv\\Scripts\\botterter.exe eq backtest strategies/eq/eq_ml_shortflow_21d.py
"""
from botterter.equity.ml import MLStrategy


class EqMlShortflow21d(MLStrategy):
    NAME = "eq_ml_shortflow_21d"
    EXECUTION = "close"
    EXIT = None
    HORIZON = 21
    FEATURES = [
        # short-horizon technical / flow
        "ret_1", "ret_2", "ret_3", "ret_5", "ret_21", "rsi_2", "rsi_14", "streak", "ret_1_z", "ret_3_z",
        "idio_ret_1", "idio_ret_5", "vol_move_1", "gap_fill", "range_shock", "close_loc", "close_loc_5",
        "dist_ma20", "dist_ma50", "up_share_21", "gap_1", "intraday_1", "overnight_sum_21", "intraday_sum_21",
        "dv_shock", "dv_trend", "vol_ratio_5_63",
        # extended-hours sessions
        "pre_ret_z", "post_ret_z", "pre_ret", "pre_to_open", "post_ret", "pre_vol_share", "post_vol_share",
        "post_ret_5", "pre_ret_5", "post_vs_day", "ext_vol_shock",
        # earnings information (changes, not levels)
        "accruals", "ni_growth", "sue_eps", "sue_rev", "days_since_earn", "earn_react", "earn_react_excess",
        # peer / sector relations
        "sector_resid_1", "sector_resid_5", "sector_mom_21", "sector_ret_1", "peer_resid_1", "peer_resid_5",
        "peer_ret_1", "peer_mom_21", "peer_pre_ret", "corr_spy_change",
    ]
    N_LONG = 5
    N_SHORT = 5
