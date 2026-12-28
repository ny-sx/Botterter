# botterter — rules for agents

This repo is a loop that **discovers market edges and turns them into small bots**: data → scanners → research agent → validation gate → paper → live (human-approved) → monitor/retire → wiki.
Execution venue: Hyperliquid perps. Reference data: Binance USD-M, Bybit linear (public only).

## Hard rules (never break)
1. **Never edit anything in `src/`, `tests/`, `agents/`, `scripts/`, `config/` (except `config/scanners.yaml`), `CLAUDE.md`, `pyproject.toml`, or `state/*.sqlite`.** These are human-owned: the framework, the gate, the risk limits and the safety rails. Unattended runs enforce this: edits are denied, and any change is detected by hash and restored afterwards. Agents write only to `hypotheses/`, `strategies/`, `wiki/`, `reports/`, `research/` (scratch) and `config/scanners.yaml`. Append-only records (gate calls, screens, confirmations, ledger events) are verified after every unattended run and restored if changed.
2. **Never place real orders, create API keys, or touch wallets/secrets.** Live deployment happens only via the deployment ladder after human approval on Discord (GOLD: or in the human's own GOLD app).
3. **Never** trade/analyse prediction markets, sanctioned addresses, or mixers.
4. Record every hypothesis you test in `wiki/` — **including failures**: strategies in `wiki/failed/`, screened hypotheses as one line each in `wiki/hypotheses.md`. Read `wiki/index.md`, `wiki/hypotheses.md` and search `wiki/` before starting a new idea so you do not repeat work.
5. Backtests must include fees and slippage (see `wiki/markets/hyperliquid.md`) and out-of-sample validation. Do not report in-sample results as evidence.

## Layout
- `src/botterter/adapters/` venue adapters (`MarketAdapter`); canonical symbol = Hyperliquid coin name (`BTC`, `kPEPE`).
- `src/botterter/collectors/` long-running data collection (`botterter collect`).
- `src/botterter/data/` Parquet lake (`data/<dataset>/exchange=<ex>/date=<YYYY-MM-DD>/`), DuckDB access via `botterter.data.query.connect()`.
- `config/settings.yaml` tunables (agents may propose edits); `config/risk_limits.yaml` human-only.
- `wiki/` shared memory for agents; `reports/` daily reports.
- `secrets/` is off-limits (ledger, approvals, kill switch, keys). Approvals and the kill switch are Discord-only; for GOLD the human's own app has them too (human decision 2026-12-25, `agents/rules/gold.md`).

## Domains (each has its own rules file: read it before working there)
- **HL crypto** (Hyperliquid perps; data views, discovery, confirmations, the HL gate, runtime, paper, live sizing): `agents/rules/hl.md`.
- **US equities via moomoo証券**: `agents/rules/eq.md`.
- **MT5 / XM Trading** (FX, metals, energy, index / stock / crypto CFDs; demo lab, FX gate): `agents/rules/fx.md`.
- **GOLD EA lane** of the MT5 domain (MQL5 modules, MT5 tester gate): `agents/rules/gold.md`.
- **Nikkei 225 lane** of the MT5 domain (Python research only): `agents/rules/jp225.md`.
- **Major currencies lane** of the MT5 domain (Python research only): `agents/rules/majors.md`.
- The research, reviewer and fixer runs of a domain receive its rules file with their prompt. The domains are completely separate (human decision 2026-12-15): a run of one domain never reads, writes or runs another domain's hypotheses, strategies, data views, commands or reports, and posts only to its own Discord channels.
- `agents/rules/` is human-owned like `agents/`. Superseded rules and dated rule history: `agents/rules/changelog.md` (only needed to read old records).

## Development (sessions working at a human's request)
Several sessions work in parallel. Before changing anything read `agents/rules/dev.md` (branches, worktrees, merging, tests, coding rules). The core:
- The main checkout is production and stays on `main`: a merge is a deployment. Human-owned files (rule 1) are changed only when the human asked for it, on an own branch `feat|fix|perf|refactor|docs/<topic>` in an own worktree `C:\claude\botterter-<topic>`, never directly on `main`. First check `git worktree list` and the open branches for the same files.
- In a worktree set `PYTHONPATH` to its `src`, else main's code is tested.
- In the main checkout only records (`wiki/`, `strategies/`, `hypotheses/`, `reports/`) are written: commit at once, own paths only, not during a research run (`state/agent.lock`). No `add -A`, `stash`, `reset`, branch switch or `--amend` there.
- Merge only with the human's OK for that branch, with `main` merged in and the full suite passed, `--no-ff`, never forced.

## Data lake (all domains)
- DuckDB views via `botterter.data.query.connect()`; all `ts` are UTC epoch ms.
- Research sessions see HL-collected data only up to `holdout_days` (45) before now, and the bulk / reference histories (Binance bulk, `eq_*`, `fx_*` as each domain's rules say) only up to `bulk.confirm_days` (365) before today ("cut like the bulk data"): the newest year is reserved for confirmations and gate holdouts. Never read hidden rows another way (raw Parquet, APIs).

## Concerns are fixed automatically (since 2026-12-19, human decision)
- After every research run (HL, equity, FX) the 日報's 懸念 go to a **fixer** (`agent/fixer.py`, prompt `agents/prompts/fixer.md`, `agent.autofix` in settings): a code / data bug is fixed with a test on a branch `autofix/<domain>-<run>` in a separate worktree, the full suite must pass, and ops posts the diff with **Merge / Discard** buttons (`ops/autofix_watch.py`; merged only on a human click, never during a research run; (since 2026-12-20, human request) after the merge ops pushes main through the user's task `botterter-autofix-push` and restarts the processes that keep old code, ops itself at a quiet minute: `ops/post_merge.py`). Gates and evidence rules, money / order paths, approvals, config and prompts (`fixer.FIX_DENY`) are proposal-only. Questions only the human can answer go to **one shared queue**, `reports/decisions.md` (Discord: one button per option, その他 with a written answer, 不要; since 2026-12-20 the answers are listed there under 最近の決定 and runs follow them).
- In the 日報's 懸念 describe a defect so it can be fixed (file or command, symptom with numbers, reproduction) and a question as one question with options. Read `reports/decisions.md` and `reports/autofix/` first and do not repeat what is already there.

## Commands
- `.venv\Scripts\botterter.exe status | gaps | compact | scan | candidates | registry | backtest <file> | sql "<query>"`
- Discovery: `screen hypotheses/<name>.py [--confirm]`, `screen --status`, `funnel`, `ledger` (full table outside research sessions), `bulk [--status]`
- Tests: `.venv\Scripts\python.exe -m pytest -q`
