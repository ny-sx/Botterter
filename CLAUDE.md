# botterter — rules for agents

This repo is a loop that **discovers market edges and turns them into small bots**: data → scanners → research agent → validation gate → paper → live (human-approved) → monitor/retire → wiki.
Execution venue: Hyperliquid perps. Reference data: Binance USD-M, Bybit linear (public only).

## Hard rules (never break)
1. **Never edit anything in `src/`, `tests/`, `agents/`, `scripts/`, `config/` (except `config/scanners.yaml`), `CLAUDE.md`, `pyproject.toml`, or `state/*.sqlite`.** These are human-owned: the framework, the gate, the risk limits and the safety rails. Unattended runs enforce this: edits are denied, and any change is detected by hash and restored afterwards. Agents write only to `hypotheses/`, `strategies/`, `wiki/`, `reports/`, `research/` (scratch) and `config/scanners.yaml`. Append-only records (gate calls, screens, confirmations, ledger events) are verified after every unattended run and restored if changed.
2. **Never place real orders, create API keys, or touch wallets/secrets.** Live deployment happens only via the deployment ladder after human approval on Discord.
3. **Never** trade/analyse prediction markets, sanctioned addresses, or mixers.
4. Record every hypothesis you test in `wiki/` — **including failures**: strategies in `wiki/failed/`, screened hypotheses as one line each in `wiki/hypotheses.md`. Read `wiki/index.md`, `wiki/hypotheses.md` and search `wiki/` before starting a new idea so you do not repeat work.
5. Backtests must include fees and slippage (see `wiki/markets/hyperliquid.md`) and out-of-sample validation. Do not report in-sample results as evidence.

## Layout
- `src/botterter/adapters/` venue adapters (`MarketAdapter`); canonical symbol = Hyperliquid coin name (`BTC`, `kPEPE`).
- `src/botterter/collectors/` long-running data collection (`botterter collect`).
- `src/botterter/data/` Parquet lake (`data/<dataset>/exchange=<ex>/date=<YYYY-MM-DD>/`), DuckDB access via `botterter.data.query.connect()`.
- `config/settings.yaml` tunables (agents may propose edits); `config/risk_limits.yaml` human-only.
- `wiki/` shared memory for agents; `reports/` daily reports.

## Data available (DuckDB views)
- `candles(ts, symbol, open, high, low, close, volume, trades, exchange, date)` — 1m closed bars, all 3 venues.
- `market_ctx(ts, symbol, mark, index, mid, funding_rate, funding_interval_h, open_interest, open_interest_usd, premium, day_volume_usd, exchange, date)` — HL every 60s, refs every 300s. **Funding rates are per interval** (HL 1h; Binance/Bybit 4h or 8h depending on the symbol, given in `funding_interval_h` / `interval_h`): normalise before comparing. `md.funding_rate_hourly()` already does this.
- `trades(ts, symbol, side, px, sz, tid, hash, buyer, seller, exchange, date)` — all HL trades with addresses.
- `l2(ts, symbol, side, level, px, sz, n, exchange, date)` — HL top-20 coins, top-20 levels, every 5s.
All `ts` are UTC epoch ms.

- `universe(ts, symbol, day_volume_usd, mark, is_delisted, in_universe)` — hourly point-in-time list of all HL assets (since **2026-12-11**: the collector ran old code until then).
- `positions(ts, address, symbol, szi, entry_px, position_value, liquidation_px, leverage, unrealized_pnl, account_value)` — the top-100 HL traders (by 24h taker+maker volume) positions every 15 min; only accounts holding positions have rows (since **2026-12-11**).
- Research sessions see HL-collected data only up to `holdout_days` (45) before now: the first `positions` / `universe` rows become visible to you around **2027-01-25**, and a useful history weeks after that. Do not plan on them earlier.
- HL trades with the all-zero `hash` are TWAP slices (inferred 2026-12-11); the `twap_flow` scanner tracks running TWAPs.
- `candles_1h` — 1h bars, ~200 days, all 3 venues. `funding(ts, symbol, rate, interval_h, premium, exchange)` — settled funding history (HL hourly; CEX 4h or 8h per symbol, see `interval_h`).
- Binance bulk history (`botterter bulk`, 95 coins that also trade on HL; delisted coins missing): `bn_klines(ts, symbol, open, high, low, close, volume, quote_volume, trades, taker_buy_volume, taker_buy_quote_volume)` 1m since 2023-12, `bn_premium(ts, symbol, open, high, low, close)` 1m premium index, `bn_metrics(ts, symbol, oi, oi_usd, top_ls_accounts, top_ls_positions, ls_accounts, taker_buy_sell_ratio)` 5m since 2024-12, `bn_funding(ts, symbol, rate, interval_h)` settled funding since 2023-12 (monthly archives: the current month appears after it ends). Research sessions see rows up to `bulk.confirm_days` (365) before today: the newest year is reserved for confirmations.

## Where ideas come from
- **Hypotheses** (`hypotheses/<name>.py`, template `hypotheses/_template.py`, mechanisms in `wiki/methods/hypothesis_library.md`): `botterter screen <file>` explores on Binance history up to a year ago (free, logged); `--confirm` tests the pre-registered `CONFIRM` once per file version on the hidden newest year, with online FDR control across all confirmations ever (each attempt raises the bar for the next). Confirmed hypotheses are forward-tracked on HL by the ledger. See `wiki/methods/discovery.md`.
- **Cross-sectional hypotheses** (since 2026-12-09): `KIND = "cross"` files (template `hypotheses/_template_cross.py`) rank all coins with `scores(panel)` and screen a long-top / short-bottom book with turnover costs. Same explore / confirm rules; funding is charged at Binance rates (`bn_funding`); confirmed ones are not forward-tracked (gate them as strategies).
- **Factor sweep** (since 2026-12-09): `reports/factors.md` (`botterter factors`, refreshed by the daily bulk update) screens ~20 textbook factors (momentum, reversal, volatility, beta, liquidity, volume shock, OI, funding carry, premium, taker flow, listing age) × 1/3/7 days, without an LLM. Its candidates still need a hypothesis file and a confirmation.
- **Exchange announcements** (since 2026-12-09, `botterter announcements`, refreshed by the daily bulk update): `data/announcements.parquet`, one row per (notice, coin): `ts, source (binance|upbit), catalog, kind, symbol, ticker, effective_ms, title, id`. Binance listing / futures-launch / delisting / monitoring-tag notices since 2020, Upbit trade notices (Korean: KRW listing, caution designation, delisting). `kind` is a rule-based first label; read titles when it matters. Event bars carry `ann_kind`, `ann_source`, `ann_effective_ms` on the minute of publication. Notices are rare on the 95 HL coins: set `UNIVERSE = "all"` in an event hypothesis to screen every Binance USDT perpetual incl. ~135 delisted ones (1m klines only, worst-tier HL costs; `data/bulk_extra.json`).
- **Confirmation tiers** (since 2026-12-09): `PASSED` = the strict e-LOND bar; `PASSED (pilot lane only)` = missed it but reached the fixed `discovery.pilot_confirm_e` (10). Both are forward-tracked and may become strategies. A strategy resting on a pilot-lane pass can reach only a small, loss-capped live pilot until paper evidence accumulates. `botterter screen --pending` explores every hypothesis file not yet explored at its current version (batch).
- **Pre-registration and the confirmation queue** (since 2026-12-09): a new hypothesis file must state `CONFIRM` (one horizon, one side) and `MECHANISM` before its first explore (event and cross); `screen` refuses it otherwise. Confirmations are decided by a fixed rule at the pre-registered (horizon, side): `botterter screen --queue` ranks every file and says why each is not eligible (`reports/confirm_queue.md`), `--confirm-next` confirms the top eligible one, and `--confirm` refuses anything not eligible. Optional `REGIME = {since, cause, earlier_years, post_hoc}` limits "every year positive" to the years since a dated change. Names in `discovery.queue.blocked` (config, human-only) stay dropped. An empty queue is a normal result.
- (since 2026-12-11) Event screens show **excess vs market (t)** for horizons ≥ 1 h: the move minus what the average coin of the same universe and the same listing age (< 90 d / 90-365 d / ≥ 365 d) did over the same hours, BTC-hedged, with its batch t. Read it before the pooled mean: a large net with a small excess t is alt bleed or an alt season, not the event. Prefer it to hand-written control scripts (a daily-close replication of hourly events can disagree with it). Since 2026-12-12 the control is measured at the entry and exit minute (before, both were rounded down to the hour, which overstated the excess of 1m-entry events that fire during market-wide moves: squeeze_exhaustion 4h fade +139 → +24 bps, lottery_fade +66 → +14, liq_overshoot +75 → +39; hourly-entry results barely changed). Excess figures of `ENTRY = "next_bar"` explores from 2026-12-11/12 are stale: re-explore before relying on them.
- (since 2026-12-12) The explore window end is fixed by a version's first exploration: re-exploring an unchanged file reproduces its numbers (a new version gets the current window). `discovery.queue.held` lists hypotheses a human decided not to confirm for now (xs_volume_shock_follow): they are not eligible; do not raise them as a concern again unless you have new evidence (forward results, a much stronger new version). Event bars and cross panels also carry Binance `ls_accounts` (all accounts' long/short account ratio: the retail crowd) and `top_ls_accounts` (top traders') since 2024-12; the factor sweep has `retail_contrarian`, `retail_ls_change_3d`, `top_vs_retail`.
- Screens also show **maker net** (maker fees only, optimistic): an edge that exists only there needs passive execution. Event bars have `funding_rate_h` and `listed_days`; cross panels `funding_h` and `age_days` (`data/listings.parquet`, Binance listing dates).
- **Counterparty first** (since 2026-12-09): start a hypothesis from who pays (forced, constrained or one-off flows you can observe or date), not from a price pattern. Read `wiki/methods/counterparty_map.md`. Every event hypothesis needs a `MECHANISM` memo (counterparty, why_they_lose, why_not_arbitraged, cost_budget_bps, kill_rule); `--confirm` refuses it otherwise. Event screens support horizons up to 7 days (funding charged beyond 1 day) and `ENTRY = "hourly"` (realistic entry for the hourly runtime; use it for announcement events).
- **Leads**: `state/discovery/leads.md` lists what the forward signal ledger promoted on live HL data (scanner hits, wallet_follow, confirmed hypotheses), with false-discovery control. Unpromoted outcomes are hidden from research sessions. (since 2026-12-09) Hypotheses a human lists in `discovery.watch` are also recorded on HL as `watch:<name>`, evidence only: never promoted, never a confirmation.
- `reports/funnel.md` (`botterter funnel`): how many ideas enter and survive each stage per week.
- `state/candidates/latest.md` is the inbox of scanner hits, refreshed every 15 min. Read `wiki/methods/scanners.md` for each scanner's caveats. Directional hits are forward-tested by the ledger automatically.
- `botterter candidates [--status new|picked|tested|dismissed|all]`. Mark the one you work on with `--set <id> picked --note "..."`, and close it with `tested` or `dismissed`.

## Writing a strategy
- One file per strategy in `strategies/`, one `botterter.strategy.Strategy` subclass; template: `strategies/funding_carry.py`.
- Implement `weights(md) -> DataFrame` (bar open time × symbol, fraction of capital, + long / − short). Row t may use only data up to the **close of bar t**. Use `md.close`, `md.bars()`, `md.ref_close(ex)`, `md.funding_rate_hourly(ex)`, `md.ctx(field, ex)` — they are already aligned without look-ahead. Never use `shift(-n)`, centred rolling windows, or full-sample statistics (e.g. z-scores over the whole period).
- Keep `PARAM_GRID` small: every combination is a trial and raises the deflated-Sharpe bar.
- Validate: `.venv\Scripts\botterter.exe backtest strategies/<file>.py` → walk-forward OOS, costs (fee + L2 slippage + 1-bar delay + funding), DSR, causality check. Writes `reports/backtests/*.md` and moves the strategy to `paper` or `rejected` in `state/registry.sqlite`.
- **`--dry-run` is for debugging only and shows only the development window** (the first ~40 days, training data for every fold) plus the causality check. Out-of-sample results stay hidden until the single recorded run, so you cannot tune to them.
- Do not call `evaluate()` or other gate functions from Python yourself. Every full evaluation is logged with a hash of the strategy file. Each distinct version of a file that was evaluated counts as extra trials in the deflated Sharpe of the next version, so peeking makes your own strategy harder to pass.
- The gate also requires (since 2026-12-07):
  - OOS return still > 0 with **fees and slippage ×2**.
  - **≥ 70% of walk-forward test windows** positive (one lucky stretch is not enough).
  - **Long history** (reference only, not a pass condition): the walk-forward re-run on ~3 years of Binance 1h data, charged HL costs. Profitable in ≥ 4 of 6 windows = persistent edge; otherwise the edge is regime-specific and its data confidence drops. It is `n/a` for strategies that only work on HL-only data (HL funding, OI, trades). Delisted coins are missing there, so treat it as optimistic.
  - (since 2026-12-07, review) **Holdout**: the research agent's data view ends `holdout_days` before now (env `BOTTERTER_RESEARCH_CUTOFF_MS`); the recorded run must be positive over those days.
  - The deflated Sharpe uses at least the null variance 1/(T−1) for the trials' SR spread, so a 1-point grid is still deflated by all earlier trials. `FAMILY` must be one of `funding_oi | wallet | listing_event | lead_lag | other`.
  - The causality check cuts at decision rows (where weights change) and checks every parameter set the walk-forward trades.
  - (since 2026-12-09) **Point-in-time slippage**: when a coin's trailing 7-day volume tier at a bar was worse than its tier now (typically its first weeks after listing), the bar is charged today's estimate × (tier then / tier now). Listing-event strategies pay for the thin early book.
  - Backtests see a coin only while its trailing 7-day volume is above `backtest.universe_min_day_volume_usd`; prices stale for > 48h become NaN.
  - **Data confidence** = evidence years ÷ MinBTL (the years needed so the best of N trials is not luck). It scales live size (floor 25%, then the smallest size that clears the $10 minimum). Strategies that work on plain price/volume data get the long history and therefore more confidence; prefer them when you have a choice.
- After a strategy passes, an **independent reviewer agent** (read-only, told to break it) checks for look-ahead, data errors, cost realism, concentration and fragility. A `reject` with evidence sends it back to `rejected`. Write docstrings and wiki pages so a sceptical reader can follow the hypothesis.
- Then write the wiki page (template `wiki/_templates/edge.md`) and add one line to `wiki/index.md` — for rejected ideas too.
- Do not tweak a rejected strategy's parameters until it passes: that is overfitting the gate. Change the hypothesis instead and say why.

## Live sizing (risk budget) and deployability
- Live bots are sized by **risk budget** (`config/risk_limits.yaml`): bot capital = 10% of $500 ÷ (|your OOS max DD| floored at 5% × 1.5). Your weights are fractions of that bot capital.
  - xs_reversal_3d (DD 9%): ≈ $370.
  - A strategy with DD 40%: ≈ $83.
  - **A lower OOS drawdown buys a bigger live size.**
- The HL minimum order is **$10**. Positions between $8 and $10 are rounded up to $10, and smaller ones are dropped. If less than 50% of target gross survives, the strategy is not traded.
  - So check `|weight| × bot capital ≥ $8` for your typical positions.
  - Wide baskets work only when the drawdown is small. Volatile concentrated bets get small sizes.
  - **Do not narrow a hypothesis just to fit the $500 base** (decided 2026-12-09): the human will add capital for a strategy that works, and the approval message shows the capital it needs. Choose the number of coins the mechanism calls for.
- The gate's deflated Sharpe counts **all earlier trials in the same family** (`N = your grid + prior trials`). Every extra idea raises the bar for the next one in that family. Keep grids small, and prefer a genuinely new family over a 10th variant of a tired one.

## Runtime layout (since 2026-12-07)
- **Signal worker** (`botterter signals`, service `botterter-signals`, low-privilege account): the only process that executes strategy code. Writes `state/signals/<name>.json` (weights + code hash) at HH:11 and weekly re-validations to `state/revalidation/`.
- **Ops service** (`botterter ops`, SYSTEM, holds secrets): reads signal files as numbers, never imports strategies. Live trades only when the signal's code hash and params equal what the human approved on Discord. Approval requires the file to be the exact version that passed the gate and the latest review not to be `reject`.
- Execution is maker-first: post-only at best bid/ask for 120 s, then IOC for the rest; exchange-side reduce-only stops; ledger vs exchange reconciliation.

## Paper results
- The ops service runs every `paper` strategy hourly, simulating maker fills against the real HL trade tape (only volume that printed through our price fills) and the rest as taker against the real book.
- Approval is requested only after `paper_min_days` (21), `paper_min_rebalances` (7) and paper z ≥ `paper_min_z` vs the backtest (config/gate.yaml). Sequential paper evidence (e-values on complete days) can replace the 21-day / 7-rebalance floors when e(edge) ≥ 1/`paper_seq_alpha` after `paper_seq_min_days`, and blocks approval with a Discord alert when paper is significantly below the backtest. `botterter paper` (or `state/paper_summary.json`) shows return, DD, fills and **measured slippage**. Use these measurements in wiki `Live notes`.
- **Pilot** (since 2026-12-08): once a strategy has passed the gate and its independent review, the human is asked on Discord whether to trade it live at a small size in parallel with paper (25% of the full risk-budget size, loss budget 2.5% of the base, `config/risk_limits.yaml` `pilot`). A pilot stops itself at its loss budget or when paper is significantly below the backtest. Full size still needs the paper floors above. A strategy whose smallest deployable size is far above 25% (a very wide basket) cannot be piloted at the current base; the approval message then states the capital it needs, and the human decides whether to add it.
- `secrets/` is off-limits (ledger, approvals, kill switch, keys). Approvals and the kill switch are Discord-only.

## Commands
- `.venv\Scripts\botterter.exe status | gaps | compact | scan | candidates | registry | backtest <file> | sql "<query>"`
- Discovery: `screen hypotheses/<name>.py [--confirm]`, `screen --status`, `funnel`, `ledger` (full table outside research sessions), `bulk [--status]`
- Tests: `.venv\Scripts\python.exe -m pytest -q`
