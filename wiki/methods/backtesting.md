# Backtesting & validation gate — how it works

_Code: `src/botterter/backtest/` (human-owned). Thresholds: `config/gate.yaml` (human-owned)._

## Timing (no look-ahead)
- `weights` row t = decision at the close of bar t. Executed at the close of bar t+1 (`delay_bars: 1`); the position earns returns from bar t+2.
- Funding is charged to whoever holds over the settlement time (HL hourly; CEX 8h/4h).
- The gate recomputes weights on truncated data at 3 cut points. Any difference = look-ahead → automatic FAIL.

## Costs
- Taker fee 4.5 bps per side, plus slippage. Slippage is the measured L2 median half-spread when a symbol has at least 100 L2 samples (floor 1.5 bps). Otherwise it comes from a liquidity tier based on daily HL notional (`slippage_tiers_bps` in `config/gate.yaml`, calibrated from real spreads on 2026-12-06): >$50M 1 bps, $10–50M 3 bps, $2–10M 4 bps, <$2M 8 bps.
- The collector stores REST L2 snapshots for every coin every 5 minutes, so measured spreads replace the tiers over time.
- `md.index` is ns-resolution UTC (fixed 2026-12-06; pandas 3 defaulted to µs and broke `.asi8` arithmetic).
- Weights are scaled so that gross ≤ `risk_limits.max_leverage`.

## Walk-forward
- The period is split into 5 chunks. For each of chunks 1–4, the grid point with the best Sharpe on all earlier data is selected and applied to that chunk. The stitched result of chunks 1–4 is the OOS.
- Deflated Sharpe: the OOS SR must exceed the expected maximum SR of N noise trials, where N = grid size and the variance is taken across grid SRs.

## Pass criteria (standard, D9)
OOS trades ≥ 30, OOS return > 0, OOS Sharpe > 0, DSR > 0.5, OOS max DD ≤ 25%, causality ok.

## Robustness checks (added 2026-12-07)
Added after reviewing an external guide ("one-person hedge fund on Claude"). Every check must pass.
- **costs_stressed**: re-run the walk-forward with fees and slippage x2. The OOS return must stay > 0.
- **window_consistency**: at least 70% of the 4 test windows must be positive (3 of 4).
- **long_history** (reference only since the user decision of 2026-12-07; the goal is short-lived edges): re-run the walk-forward on about 3 years of **Binance** 1h history (`md.venue = "binanceusdm"`), charged HL costs. "Pass" = 6 windows, at least 4 positive, positive total = a persistent edge. A failure does not reject; it marks the edge as regime-specific and lowers data confidence (live size).
  - It is `n/a` (not required) when the strategy is inactive before HL history starts, i.e. it needs HL-only data.
  - The Binance universe is today's coins, so delisted coins are missing (survivorship bias): treat the result as optimistic.
  - Binance history was loaded with `botterter backfill-long` (one-shot); the collector keeps the recent part current.
- **DSR N** counts earlier trials in the same family (`Registry.prior_family_trials`).

- **sign_flip** (added 2026-12-07, from a Qiita article on an LLM rule-search loop): the direction-dependent part of each OOS day's PnL (price moves and funding) gets a random sign; costs are always paid. The real mean daily PnL must beat 95% of 1000 such runs (p < 0.05). xs_reversal_3d: p = 0.007.

## Information firewall (added 2026-12-07)
- `backtest --dry-run` shows only the development window (the first walk-forward chunk, which is training data for every fold) and causality. It writes no report.
- Every full `evaluate()` is logged in `gate_calls` with a hash of the strategy file. Earlier evaluated versions of the same file add their grid to the DSR's N ("earlier versions of this file"). Other strategies in the family count by their evaluated versions too.
- Why: before this, an agent could re-run dry runs that showed OOS results, tune until they passed, then record once; the DSR never saw those trials.
## Data confidence (MinBTL)
- MinBTL = (max(E[max t over N trials], 1.645) / Sharpe)^2 years (Bailey, Borwein, Lopez de Prado & Zhu 2014). It is the history needed before the best of N worthless strategies stops looking this good by luck.
- data_confidence = evidence years / MinBTL, capped at 1. Evidence comes from the long history when available, else the HL OOS.
- (2026-12-20, human decision after the design re-review) The long history counts as evidence only its out-of-sample bars from the strategy's **first position** (the first bar where any parameter set of the grid holds a weight), and the Sharpe used for MinBTL is measured over the same bars. Before, a strategy whose input starts late (builder fills since 2025-12-16, a coin listed last year) was credited with every OOS year of the re-run although it could not trade in most of them (a builder-flow strategy: 2.5 years claimed). The long history's pass / fail reference check (4 of 6 windows) is unchanged; the report shows "OOS since the first position <date>".
- Live size is multiplied by it (`risk_limits.yaml`), floored at 25%. A wide basket is never cut below the smallest size that clears the $10 minimum.
- Example: xs_reversal_3d with N=36 trials and Sharpe 2.7 needs 0.63 years. The HL OOS alone is 0.44 years (70%); the long history raises it.

## Independent review
- After a strategy passes, a second agent session (read-only, told "you did not write this, find why it fails") reviews it. It looks for look-ahead, data errors, cost realism, concentration, fragility and the counterparty story.
- The verdict is `ok`, `concern` or `reject`. A reject needs evidence and moves the strategy to `rejected`; concerns are shown in the Discord approval request.
- Reports are in `reports/reviews/`. Run it manually with `botterter agent review --name <strategy>`.
## Fixes after the 2026-12-07 review
- **DSR variance floor.** The SR variance across trials is at least 1/(T−1), the sampling variance of an SR estimate under the null. Before, a 1-point grid had variance 0 and the deflation switched off however many earlier trials N counted.
- **Family whitelist.** `FAMILY` ∈ {funding_oi, wallet, listing_event, lead_lag, other}. A free-text family started its own trial count at zero.
- **Causality check** cuts at decision rows (rows where weights change), not only at 50/70/90% of the sample. A strategy that rebalances on a fixed clock and peeks one bar ahead at decision time was missed before. Every parameter set the walk-forward trades is checked, not only the best.
- **Holdout.** The research agent's data view ends `holdout_days` (45) before now. The recorded run must be positive over those days: the only stretch nobody saw while forming the idea.
- **Point-in-time universe.** A coin is visible at bar t only while its trailing 7-day average daily notional (known at t) is ≥ $500k. Prices not updated for 48h become NaN instead of a flat fake price.
- **Avg trade bps** in reports is now per traded notional (what you compare with the ~10–20 bps round-trip cost); the old capital-weighted figure is `avg_trade_bps_capital`.
- **Rule versions.** Every gate run records `rules` (hash of gate.yaml, reviewer prompt, risk limits) and `code_hash`. Approval is refused for a file that differs from the passing version, and flagged when the passing run used older rules. Change rules for the *next* strategy, not to rescue the current one.

## Parameter ensembles instead of picking a grid point (survey #2, 2026-12-16)
- When a mechanism has a free lookback / threshold, average the signal over a few pre-chosen values inside ONE
  parameter set (e.g. the mean of the 1-, 3- and 7-day scores, or of trend signals at 1/3/12 months) and keep
  `PARAM_GRID` at a single point. That is one trial instead of k, so the deflated-Sharpe bar is lower, and the result
  does not hinge on which lookback won in-sample (`tsmom_majors` died of lookback instability).
- Evidence: equal-weight 1/3/12-month trend was positive every decade since 1880 (Hurst, Ooi & Pedersen 2017);
  picking recent winners among 1,023 trend specifications gave no consistent gain over the ensemble (Newfound 2019).
- Choose the members of the ensemble before any result (from the mechanism's natural horizons), never from a grid
  you already ran. Apply to new hypotheses and strategies, not to re-parameterise a rejected one.

## Known limitations (keep in mind when interpreting results)
- **Maker edges are adverse-selected** (external measurements, Qiita botter Advent 2026): lead-lag maker orders filled on 3 of 19 signals with −27.9 bps mean on the fills while unfilled signals moved +8.4 bps the right way; a +5–6 bps cross-venue board gap vanished conditioned on own fills; HL BTC market-making net −2.2 bps after adverse selection (45 min, 70k fills), positive only on thin HIP-3 books. An edge that appears only in a screen's `maker net` column is presumptively this artefact; paper fills (tape-through only) are the test.
- **Survivorship bias**: reduced, not gone. HL coins below the floor or delisted are collected from 2026-12-07 (`universe`, 1h candles, funding), and the point-in-time filter hides coins until they are liquid. History before that still lacks coins that were delisted earlier, and the Binance long-history check has the same gap.
- Slippage is top-of-book only. Large size relative to depth is not modelled; this matters little at our $10–25 bot size.
- HL 1h history starts 2026-05-10 (it grows every day), and 1m history only exists since collection started (2026-12-06). Since 2026-12-19 (human decision, design review B1) the recorded gate run and the weekly re-validation use all of it (`config/gate.yaml` `history_days: 0`): OOS = 0.8 x the HL history (178 days on 2026-12-19, one year around 2027-08). Before, a fixed 200-day window capped the OOS at 160 days, and from 2026-12-07 to 2026-12-19 the research agent's recorded runs also stopped `holdout_days` before now (an inverted flag in `cmd_backtest`), so their holdout was data the agent had seen.
- Per-trade stats split costs approximately when a position flips sign directly. The pnl series itself is exact.
