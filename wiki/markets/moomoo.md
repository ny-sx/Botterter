# moomoo証券: US equities (second domain)

Status: **stage 2, research open** (2026-12-15): data, `botterter eq screen` (hypotheses/eq/) and `botterter eq
backtest` (strategies/eq/) exist; there is no equity runtime (no paper, no live) yet. How to research:
[methods/equity_research.md](../methods/equity_research.md).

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
`config/moomoo_risk_limits.yaml` (human-only): `capital_jpy` (100,000 JPY at the start) is the only money the app may
use. The account also holds the human's discretionary money and positions: the app will only touch positions it
opened (orders tagged with `order_remark_prefix`), and app equity = allotment + the P&L of its own positions.

## Data (views; research sessions see them up to `bulk.confirm_days` before now, like the Binance bulk data)
- `eq_klines(ts, ts_close, date, symbol, market, open, high, low, close, volume, turnover, adj_factor, ktype, year)`:
  regular-session bars, `ktype` = `1d` (since 2015) or `60m` (since 2024). `symbol` is the moomoo code
  (`US.AAPL`). Prices are **unadjusted**; `close * adj_factor` is the split/dividend-adjusted series
  (backward adjusted, stable over time). Use `ts_close` for causality: it is when the bar was final. Daily `ts_close`
  is conservative (16:00 ET even on early-close days).
- `eq_universe(ts, date, market, symbol, name, stock_type, exchange_type, last_price, turnover, volume, market_cap,
  lot_size, suspended, selected)`: point-in-time snapshot of every listed stock/ETF at each refresh (weekly).
- `eq_calendar(ts, market, date, kind)`: trading days (`kind` WHOLE / MORNING / AFTERNOON = half day); since 2016-12.
- `usdjpy(ts, rate)`: Fed noon NY USD/JPY per US business day; the rate of day D is known only after D's noon ET.

## Caveats
- **History quota**: moomoo gives history for a limited number of distinct symbols per 30 days (account-dependent;
  `botterter eq status`). The selected universe = core ETFs + the most traded names at selection time, capped per
  (250 US symbols). That is **survivorship-biased** for the past: today's large, liquid names. Prefer the point-in-time
  `eq_universe` once it has history, and treat cross-sectional results on the backfilled years as optimistic.
- Intraday bars are keyed by their close (`intraday_time_key: end`), verified on US.SPY 2026-12-15: 10:30 ... 15:30,
  then a 30-minute bar keyed 16:00.
- Costs (config/moomoo.yaml, from moomoo's schedule 2026-12): commission 0.132 % per side (min USD 0.01), FX free
  (may change), spread tier 1-8 bps per side by dollar volume, short borrow 1.5 %/yr (~900 of ~1100 margin names;
  none intraday). Round trip on a liquid name ~ 28-30 bps: daily turnover needs > 30 bps per trade of edge.
- The 100,000 JPY allotment (~USD 620 at 161 JPY) limits the number of positions (fractional shares through the API
  are unverified).

## Commands
`botterter eq status | update [--symbols ..] [--ktype ..] | universe | probe <code> [--ktype 60m]` (needs OpenD).
`botterter eq fundamentals [--symbols ..]`: SEC EDGAR filings and company facts -> `data/eq_fund/` (no OpenD; also
run by the daily `eq update`). Filings are refreshed every run, facts when a new 10-Q / 10-K appears or every 30 days.
Issuers that re-registered (new CIK) need their predecessor in `config/moomoo.yaml` `fundamentals.extra_ciks` (XOM,
AVGO, DIS, LIN, BLK, MRVL so far): a name whose history starts years after its listing is the sign.
