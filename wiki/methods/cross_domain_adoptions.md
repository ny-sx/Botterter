# Cross-domain adoptions (2026-12-17, human request)

type: reference
The HL and equity loops had grown apart. The human asked to carry over, in this order, what each side had and the other
lacked. Not adopted, by decision: ML gate-direct for HL, execution points / session holding for HL, a fast lane or
scanners for equity, risk-budget sizing for equity, a composite lane for equity.

## Equity #1: live performance monitoring (`ops/eq_monitor.py`, `ops/eq_runtime.py`)
- Expectation = the gate's out-of-sample **alpha** (return − beta × SPY) × `monitor_expected_haircut` (0.5).
- Each live trading day's alpha = the ledger return − beta × SPY's move between the same two snapshots. The runtime
  marks SPY at every snapshot; when the mark is missing, the raw return is used for that day.
- A daily CUSUM of the standardized shortfall works as for HL:
  - above `monitor_cusum_h` after `monitor_min_days`: the size is halved and the human is told;
  - still above `monitor_persist_days` later: the strategy is retired (actor `monitor`, approval revoked, flattened);
  - back below: full size again.
- The drawdown stop retires live strategies the same way.
- **Hibernation**: a strategy the monitor retired keeps a SIMULATE book `<name>#hib` for `hibernate_days` (at most
  `max_hibernating` books). The human is asked once when that book's e-value reaches `hibernate_min_e`.
  - Reactivation is never automatic. A retired name cannot be re-gated: use a new file name.
  - A human stop (eqstop) and a lead that failed to qualify do not hibernate.
- **Weekly re-validation**: the signal worker re-gates each live strategy every `reval_days`
  (`state/revalidation/eq/<name>.json`). A FAIL goes to the equity channel; the human decides.
- Bugs found and fixed while wiring this in:
  - `EqRuntime(sig_dir=None)` raised a TypeError in production;
  - the snapshot of a strategy that no longer runs called `base_usd(None)`;
  - HL hibernation included strategies the human had stopped on Discord;
  - the HL hibernation message suggested a re-gate, which the registry refuses.

## Equity #2: independent reviewer (`agent/review.py`, `agents/prompts/reviewer_eq.md`)
- Every equity strategy that reaches paper is reviewed by an adversarial, read-only reviewer with an equity checklist:
  - SEC acceptance-time look-ahead, corporate actions, survivorship;
  - pre / post costs ×4, borrow;
  - alpha vs factor exposure, concentration, affordability, ML fragility, counterparty.
- A `reject` with evidence sends the strategy back to rejected.
- The approval message shows the latest review.
- `eqpilot` refuses in two cases:
  - the file's hash differs from the code hash of its passing gate run (eq_lead excepted);
  - the latest review is `reject`.
- The reviewer runs with the research agent's data view (`research_env()`: HL ends `holdout_days` before now,
  Binance bulk and equity data the confirm year before now). Before 2026-12-17 it inherited the caller's environment
  and could read the holdout, in both domains.

## Other fixes found along the way (2026-12-17)
- **Atomic writes on Windows** (`botterter/fsutil.replace_atomic`): every tmp-file + `os.replace` (state JSON,
  signal files, Parquet partitions, ledgers' state) retries for up to 5 s on PermissionError. Windows refuses the
  move while another process has the destination open (ops reading a signal file the worker is replacing, DuckDB
  reading a Parquet file, antivirus). It showed up as rare test failures; in the services it could drop a write.
- **Exit to flat is charged** in cross-sectional screens, the factor sweep, timing cells and the factor watch
  (`cross.summarize`): a period in which the book went flat (too few ranked coins, a zero timing signal) paid the
  closing turnover but was dropped with the inactive periods, so exits were free. Rare, small, optimistic.
- **Binary timing features are declared** (`factors.BINARY_FEATURES`), not guessed from the number of distinct
  values.
- The reviewer prompt said `backtest --dry-run` "re-runs the gate"; it shows only the development window and the
  causality check.

## HL #1: forward watch of the factor sweep (`discovery/factor_watch.py`, `discovery/hl_leads.py`)
- Every single-factor sweep cell of a runtime factor (`factors.RUNTIME_FACTORS`) at 1 / 3 days is registered with the
  time it was first seen. Its long-top / short-bottom book is then valued only on HL data after that moment:
  - HL open entry, HL taker cost per coin, HL funding;
  - each period is standardized by the sweep's explore SD.
- Detection: one Shiryaev-Roberts statistic per test. Thresholds are weighted by a prior from q / candidate / t, so
  that all tests together give about `false_alarms_per_year` (6) false alarms a year.
- An alarm:
  - posts to the HL daily channel;
  - appears in `reports/factor_leads.md`;
  - with `auto_paper`, creates `strategies/lead_<factor>_<h>d_<side>.py` (FAMILY `hl_lead`, at most
    `max_active_leads`).
- A lead runs in paper only:
  - the gate refuses its family, and approval, pilot and hibernation skip it;
  - after `lead_min_days`, if its paper e >= `lead_min_e`, the human is told once;
  - leads retire after `lead_max_paper_days` (×3 once qualified).
- A real strategy for a lead is a new file, gated as gate-direct.

## HL #2: broader sweep (`discovery/factors.py`)
- 11 new factors:
  - rev_12h, mom_vol_adj_7d, low_skew_7d, illiquidity (Amihud);
  - oi_change_1d, funding_level_1d, dist_ma_7d, volume_trend_7d;
  - low_btc_corr_30d, premium_change_1d, low_range_7d.
- **Conditional pairs**: the 8 strongest single factors inside the high / low half of size, calm (low_vol), cheap
  funding and listing age.
- **Timing**: BTC / ETH long or short by market-wide features, each against its trailing 30-day median. The features:
  - breadth above the 7-day mean, mean funding, mean premium;
  - market OI change, cross-sectional dispersion;
  - alts vs BTC, BTC's 1-day / 30-day volatility ratio;
  - weekend.
- **Multiple testing**: a one-sided p from each cell's t_day and Benjamini-Hochberg over every cell. Candidate =
  q <= 0.10, Sharpe >= 1, every year positive, both legs positive (cross cells), mean and median net > 0.
  - Before this, the bar was t_day >= 3.5, calibrated for ~120 cells.
- Conditional and timing cells are research leads only: they are not watched forward, and each kind is logged once per
  run.

## HL #3: gate on market alpha (`backtest/gate.py`, `config/gate.yaml` `alpha_check`)
- New check `market_alpha`: the stitched OOS pnl − beta × BTC's per-bar return (beta fitted on the OOS) must be > 0
  with a Sharpe above `min_oos_sharpe`.
  - Without BTC data the benchmark is the equal-weight universe.
  - Parameter selection in the walk-forward is unchanged (raw Sharpe).
- Market-neutral books (beta ≈ 0) barely change. A book that is net long in a bull run fails.
- gate.yaml changed, so the rules hash changed. Paper strategies that passed earlier show "judged under older rules"
  in pilot / approval checks until they are re-gated.
- The weekly re-validation of live HL bots now includes this check.

## Equity #3: sequential paper evidence (`ops/eq_monitor.paper_sequential`)
- Equity paper is judged on daily alpha, as HL's `paper_sequential`. Each day is scaled by the backtest's daily alpha
  SD (no haircut).
- `paper_seq_*` in config/moomoo_risk_limits.yaml:
  - e(edge) >= 1/`paper_seq_alpha` after `paper_seq_min_days` / `_rebalances` replaces the paper_min_days /
    paper_min_rebalances floors;
  - e(below the backtest) >= 1/`paper_seq_alpha` blocks the approval and alerts the equity channel once.
- The paper z also uses alpha now. Before, it used raw returns against the raw backtest return.
- SPY is marked on SIMULATE snapshots too, and the marks are kept for 400 days.

## Equity #4: TCA (`ops/tca.run_eq` -> `reports/eq_tca.md`)
- Equity fills are compared with the gate's cost model:
  - measured: slippage vs the arrival mid + commission;
  - model: commission + FX + spread tier by the 20-day median dollar volume × the execution point's multiplier.
- The execution point is read from the order's submission time in New York.
- Results are grouped by point and by strategy × stock.
- This measures the open ×2 / pre-post ×4 assumptions in config/moomoo.yaml. A human recalibrates them.
- **SIMULATE fills are moomoo's simulation and may be optimistic.** Only REAL fills measure the market.
- The ops service writes the report daily (the live ledger is SYSTEM-only). `botterter tca` writes both reports.
