# botterter — rules for agents

This repo is a loop that **discovers market edges and turns them into small bots**: data → scanners → research agent → validation gate → paper → live (human-approved) → monitor/retire → wiki.
Execution venue: Hyperliquid perps. Reference data: Binance USD-M, Bybit linear (public only).

## Hard rules (never break)
1. **Never edit anything in `src/`, `tests/`, `agents/`, `scripts/`, `config/` (except `config/scanners.yaml`), `CLAUDE.md`, `pyproject.toml`, or `state/*.sqlite`.** These are human-owned: the framework, the gate, the risk limits and the safety rails. Unattended runs enforce this: edits are denied, and any change is detected by hash and restored afterwards. Agents write only to `strategies/`, `wiki/`, `reports/`, `research/` (scratch) and `config/scanners.yaml`.
2. **Never place real orders, create API keys, or touch wallets/secrets.** Live deployment happens only via the deployment ladder after human approval on Discord.
3. **Never** trade/analyse prediction markets, sanctioned addresses, or mixers.
4. Record every hypothesis you test in `wiki/` — **including failures** (`wiki/failed/`). Read `wiki/index.md` and search `wiki/` before starting a new idea so you do not repeat work.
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

- `candles_1h` — 1h bars, ~200 days, all 3 venues. `funding(ts, symbol, rate, interval_h, premium, exchange)` — settled funding history (HL hourly; CEX 4h or 8h per symbol, see `interval_h`).

## Where ideas come from
- `state/candidates/latest.md` is the inbox of scanner hits, refreshed every 15 min. Read `wiki/methods/scanners.md` for each scanner's caveats.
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
- The gate's deflated Sharpe counts **all earlier trials in the same family** (`N = your grid + prior trials`). Every extra idea raises the bar for the next one in that family. Keep grids small, and prefer a genuinely new family over a 10th variant of a tired one.

## Paper results
- The ops service runs every `paper` strategy hourly, simulating taker fills against the real HL order book. `botterter paper` (or `state/paper_summary.json`) shows return, DD, fills and **measured slippage**. Use these measurements in wiki `Live notes`.
- `secrets/` is off-limits (ledger, approvals, kill switch, keys). Approvals and the kill switch are Discord-only.

## Commands
- `.venv\Scripts\botterter.exe status | gaps | compact | scan | candidates | registry | backtest <file> | sql "<query>"`
- Tests: `.venv\Scripts\python.exe -m pytest -q`
