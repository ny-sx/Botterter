# moomoo証券: US equities (second domain)

Status (2026-12-15): **research open, runtime built** (paper on SIMULATE, live on the margin account after a human
approval). How to research: [methods/equity_research.md](../methods/equity_research.md).

## Ladder and runtime (stages 3/4, built 2026-12-15)
`eq backtest` PASS -> **paper** (moomoo SIMULATE account, play money) -> after `paper_min_days` (20 trading days),
`paper_min_rebalances` (4), paper vs backtest z >= `paper_min_z` (-1) and median fill slippage vs arrival mid <=
`paper_max_slippage_bps` (15): a button in the equity channel -> **live_small** (REAL margin account,
`pilot_fraction` 0.5 of full size) -> after `pilot_min_days` (20): a button -> **live** (full size) -> retired.
- Accounts (`botterter eq broker-check`, read-only): REAL = the one MARGIN account with US rights (separate account
  id from the human's cash account; the human deposits the allotment there), SIMULATE = moomoo's paper account.
- Sizing: allotment `capital_jpy` / USD/JPY / number of running strategies of that environment (max
  `max_strategies`), plus the strategy's own P&L from the app's ledger (paper: state/eq_paper.sqlite; REAL:
  secrets/runtime/eq_live.sqlite). Whole shares; targets under `min_position_usd` are dropped; if rounding keeps
  less than `min_target_survival` of the book the strategy skips the day (allotment too small for the book).
- Timing: each strategy's `EXECUTION` point (close / post / pre / open, src/botterter/equity/sessions.py and
  methods/equity_research.md). close: day t+1 from `exec_minutes_before_close` (15) to
  `order_deadline_minutes_before_close` (3) before the close; post: t 19:00-19:50 ET; pre: t+1 08:00-08:50 ET; open:
  t+1 09:31-09:45 ET. Marketable limit orders (ask + 20 bps / bid - 20 bps; pre / post `ext_limit_offset_bps` 50 from
  the session's last trade, moomoo session ETH), the rest cancelled. Half days (13:00 close) from the calendar: no post
  session. Signals: the signal worker (checks every minute) after the daily bars and filings of the 07:30 JST update;
  pre / open strategies again after the 20:40 JST filings refresh (task `botterter-eq-fund`).
- Checks before orders: global /kill or /eq_kill (flatten everything), account = ledger (REAL exactly; SIMULATE at
  least), signal for the right day, approval code hash and params (live), gross <= `max_gross` (1.0, no leverage),
  per name <= `max_weight_per_name`, turnover <= `max_daily_turnover`, buying power / short power (else closes only).
- After the close: daily marks, drawdown stop (`strategy_max_drawdown` of base capital from the P&L peak: live is
  retired and flattened), REAL daily loss > `daily_loss_pct` of the allotment -> /eq_kill, approval requests, a
  daily summary. All messages go to the equity channel. Discord: /eq_status, /eq_kill, /eq_resume.
- `botterter eq sim-test [US.SPY]` buys and sells one share on SIMULATE (a human runs it during US hours to check the
  order path); `eq paper` shows the paper ledger; `eq signals` prints what running strategies want now.
- Extended-hours orders (pre / post) on SIMULATE and REAL are not verified yet; short sales outside regular hours may be
  refused by moomoo (the error is reported and the leg skipped).
- Not verified before the first REAL order (SIMULATE ignores them): `jp_acc_type` (JP_TOKUTEI / _SHORT), closing
  margin lots by `position_id`, the minimum margin deposit. The first pilot order is the test: watch it on Discord.
- Not modelled in the ledger: dividends (paid / received on shorts), borrow fees, margin interest on longs bought on
  margin. They show in the account, not in the app's P&L.

## Why a second domain
The human wants every edge the system can find. Equities are a separate domain: own data, own money limit, own gate
trials, own runtime. Nothing is shared with HL except the lake and statistics code.

**Separate reporting** (human decision 2026-12-15): every equity message goes only to the equity Discord channel
(`DISCORD_CHANNEL_EQUITY` in secrets; without it equity messages are dropped, never sent to an HL channel): equity
research runs (`botterter agent run --domain eq`, task `botterter-agent-eq`, 日報 in `reports/eq_daily/`), the daily
data update and its failures, equity confirmations and equity gate results (`src/botterter/ops/equity_watch.py`).
The HL research agent does not touch equities and the equity agent does not touch HL.

**Short selling allowed** (human decision 2026-12-15): the human opens a moomoo margin (信用) account, deposits the
allotment and entrusts it to the app; `allow_short: true`. Caveats recorded for stage 3: the margin account is part
of the same 証券総合口座 as the human's own holdings (moomoo counts held US stocks as 70 % collateral), so the order
path must check the account's margin ratio, not only the app's ledger; initial margin 50 %, maintenance 30 %; the
minimum deposit for margin trading at moomoo was not verified (other brokers require 300,000 JPY or USD 2,500);
whether OpenAPI accepts margin short orders for a JP account must be tested on SIMULATE first.

**US stocks only** (human decision 2026-12-15): the account has no OpenAPI quote rights for Japanese stocks or ETFs
and they are hard to obtain, so JP is disabled in `config/moomoo.yaml` (the code still supports it). Japan exposure
is available only through US-listed proxies (EWJ) and `usdjpy`.

## Money
`config/moomoo_risk_limits.yaml` (human-only): `capital_jpy` (100,000 JPY at the start; 1,000,000 JPY since 2026-12-18, human decision) is the only money the app may
use. The account also holds the human's discretionary money and positions: the app will only touch positions it
opened (orders tagged with `order_remark_prefix`), and app equity = allotment + the P&L of its own positions.

## Data (views; research sessions see them up to `bulk.confirm_days` before now, like the Binance bulk data)
- `eq_klines(ts, ts_close, date, symbol, market, open, high, low, close, volume, turnover, adj_factor, ktype, year)`:
  regular-session bars, `ktype` = `1d` (since 2015) or `60m` (since 2024). `symbol` is the moomoo code
  (`US.AAPL`). Prices are **unadjusted**; `close * adj_factor` is the split/dividend-adjusted total-return series
  (backward adjusted, stable over time; since 2026-12-16 a multiplicative factor built from moomoo's corporate-action
  events, `src/botterter/equity/adjust.py`: the factor changes only on split and ex-dividend dates). Use `ts_close` for causality: it is when the bar was final. Daily `ts_close`
  is conservative (16:00 ET even on early-close days).
- `eq_universe(ts, date, market, symbol, name, stock_type, exchange_type, last_price, turnover, volume, market_cap,
  lot_size, suspended, selected)`: point-in-time snapshot of every listed stock/ETF at each refresh (weekly).
- `eq_calendar(ts, market, date, kind)`: trading days (`kind` WHOLE / MORNING / AFTERNOON = half day); since 2016-12.
- `usdjpy(ts, rate)`: Fed noon NY USD/JPY per US business day; the rate of day D is known only after D's noon ET.

## Caveats
- **(found and FIXED 2026-12-16) `adj_factor` was additive**: moomoo's HFQ prices add cumulative dividends
  (hfq = A x raw + B), so the old `close * adj_factor` damped dividend payers' daily returns (T x0.44, KO x0.72,
  SPY x0.92; the inverse ETFs SOXS / SQQQ also had wrong days). Fixed the same evening: every stored factor was
  recomputed from `data/eq_rehab.parquet` (moomoo `get_rehab`: ex-date, split ratio, cash dividend, per-event forward
  factor; refreshed by every `eq update`, `botterter eq readjust` recomputes all). Ex-dividend dates and amounts:
  `md.dividends()` (known on the ex-date row; declaration dates are not in the data). **Every equity explore,
  confirmation, gate run and the factor sweep before 2026-12-16 20:00 JST used the damped returns: re-explore before
  relying on them** (eq_accruals_ls' monthly long-short barely changed per the research run's own check).
- **(found and FIXED 2026-12-16) zero-price extended-hours bars** (60m_ext close = 0, e.g. US.HWM 2020-03-23): deleted
  from the lake and no longer stored or read.
- **History quota**: moomoo gives history for a limited number of distinct symbols per 30 days (account-dependent;
  `botterter eq status`). The selected universe = core ETFs + the most traded names at selection time, capped per
  (250 US symbols). That is **survivorship-biased** for the past: today's large, liquid names. Prefer the point-in-time
  `eq_universe` once it has history, and treat cross-sectional results on the backfilled years as optimistic.
- Intraday bars are keyed by their close (`intraday_time_key: end`), verified on US.SPY 2026-12-15: 10:30 ... 15:30,
  then a 30-minute bar keyed 16:00.
- Costs (config/moomoo.yaml, from moomoo's schedule 2026-12): commission 0.132 % per side (min USD 0.01), FX free
  (may change), spread tier 1-8 bps per side by dollar volume, short borrow 1.5 %/yr (~900 of ~1100 margin names;
  none intraday). Round trip on a liquid name ~ 28-30 bps: daily turnover needs > 30 bps per trade of edge.
- Leveraged ETFs (asked by the eq research run 2026-12-17 for `eq_levetf_decay_short`): the human checked in the moomoo
  app on 2026-12-17 that **SQQQ, SOXS, TQQQ and SOXL show as shortable**. The borrow rate was not reported: it
  is still unknown, and the inverse ETFs often cost far more than the modelled 1.5 %/yr. A strategy that
  shorts them must state the borrow rate it assumes and survive a high-borrow case (e.g. 10 %/yr on SQQQ / SOXS).
  moomoo's answer (relayed by the human, 2026-12-17): TQQQ and SOXL can be margin-shorted, but **shortability and
  the borrow rate change daily with the lending inventory and regulation; there is no fixed rate to quote**. So:
  (1) no historical borrow series exists to backtest with: use a stressed constant and say so; (2) a short can
  become unavailable or recalled (forced cover) on any day, which a daily-rebalanced pair must survive (the runtime
  then holds an unhedged leg); (3) the inverse ETFs (SQQQ, SOXS) are the usual hard-to-borrow side.
- moomoo's published schedule (read 2026-12-19, https://www.moomoo.com/jp/pricing and support topic7_282; this is
  as far as public data goes: ask the human for one stock's rate only when a strategy depends on it): 売建貸借料 is **"1.5 % ~" per year, per stock, changing
  daily** (no upper figure, no per-ETF rates published; the order screen shows the current rate). The modelled
  1.5 %/yr is the **floor**, i.e. optimistic for any short. Margin interest on longs 4.5 %/yr (FAQ dated 2024-10);
  same-day margin trades pay neither. Margin call when the maintenance ratio < 30 % or the deposit < USD 2,500.
  FX: manual real-time conversion free + ~3 sen/USD spread; scheduled auto conversion 25 sen/USD.
- **Advanced course** (アドバンスコース, same page; the human's account uses the basic course): per order
  USD 0.00539/share (min 1.08) + system fee 0.0055/share (min 1.1) + clearing 0.006/share, incl. tax. About
  USD 2.2 per order below ~200 shares: cheaper than basic 0.132 % only above ~USD 1,650 per order (USD 3,200 in one
  name ~ 0.07 %, USD 6,400 ~ 0.04 %), far dearer for small orders (USD 800 ~ 0.28 %; a USD 100 rebalance ~ 2 %).
  Fractional-share fills always pay basic. The gate models both (`costs.commission_course` in config/moomoo.yaml,
  default `basic` = the account's course; `advanced` charges each order of |weight change| x the smallest live
  size, equity/costs.py, 2026-12-19). Screens, the sweep and the forward watch keep the flat commission_bps.
  **Commission drag per year, basic vs advanced** (2015-2025, USD 3,200 smallest live size, costs only, computed
  2026-12-19): eq_accruals_ls 0.7 % vs 3.3 %, eq_announcement_volume_premium 4.6 vs 11.7, eq_ml_shortflow_21d 2.1
  vs 8.6, eq_vol_managed_etf 0.1 vs 2.6 (many small adjustments), 2+2 daily 32 vs 69, 5+5 monthly 2.9 vs 11.9;
  only whole-allotment moves in one instrument win (SPY in / out weekly 6.7 vs 2.8). So at this allotment the
  basic course is right for every multi-name book; advanced pays only for a one-instrument timing strategy that
  moves the whole book (or at ~10x the capital). Do not design strategies around the advanced course unless the
  human switches the account.
- The allotment (1,000,000 JPY ~ USD 6,200 since 2026-12-18; 100,000 JPY ~ USD 620 before) limits the number of positions (fractional shares through the API
  are unverified).

## Commands
`botterter eq status | update [--symbols ..] [--ktype ..] | universe | probe <code> [--ktype 60m]` (needs OpenD).
`botterter eq fundamentals [--symbols ..]`: SEC EDGAR filings and company facts -> `data/eq_fund/` (no OpenD; also
run by the daily `eq update`). Filings are refreshed every run, facts when a new 10-Q / 10-K appears or every 30 days.
Guidance backfill (human decision 2026-12-20, `eq-guidance-backfill` (a)): the history is read to the end, in chunks of about 2000 releases outside research runs (the Claude usage limit is shared with them). The first pass (12-19/20) stopped at the 5-hour usage limit: 4317 rows of 2015-2021 carry `usage_limit_reached` errors and are retried, 2023-2025 was still unread; expected about 730 directional events in the research window when done. Do not ask this question again.

Since 2026-12-19 both also fetch the earnings press releases of the last 60 days and read their guidance with the Claude Code CLI (`data/eq_text/`, `data/eq_guidance/`; wiki/methods/equity_research.md). Issuers that re-registered (new CIK) need their predecessor in `config/moomoo.yaml` `fundamentals.extra_ciks` (XOM,
AVGO, DIS, LIN, BLK, MRVL so far): a name whose history starts years after its listing is the sign.
