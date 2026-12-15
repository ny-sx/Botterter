# moomoo証券: US equities (second domain)

Status: **stage 1, data only** (since 2026-12-15, human decision). There is no equity screen, gate, cost model or
runtime yet: **do not write equity hypotheses or strategies until stage 2 is announced in CLAUDE.md.** Reading the
data to plan stage-2 ideas is fine.

## Why a second domain
The human wants every edge the system can find. Equities are a separate domain: own data, own money limit, own gate
trials, own runtime. Nothing is shared with HL except the lake, statistics, wiki and Discord.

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
- Costs (to be pinned in stage 2 from moomoo's published schedule): commission, the FX spread on JPY<->USD, short
  borrow, overnight gaps; the 100,000 JPY allotment (~USD 620 at 161 JPY) limits the number of positions.

## Commands
`botterter eq status | update [--symbols ..] [--ktype ..] | universe | probe <code> [--ktype 60m]` (needs OpenD).
