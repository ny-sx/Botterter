# Equity research (moomoo domain, US stocks)

Stage 2 since 2026-12-15: research is open, nothing equity is traded or paper-traded yet. Read
[markets/moomoo.md](../markets/moomoo.md) for data and costs.

## Procedure (same discipline as HL, separate records)
1. Grep `wiki/` and `botterter eq screen --status` so you do not repeat an idea.
2. Write `hypotheses/eq/<name>.py` from `_template_cross.py` (rank stocks) or `_template_event.py` (dated events), with
   `CONFIRM` (one horizon in days, one side) and the `MECHANISM` memo BEFORE the first explore.
3. `botterter eq screen hypotheses/eq/<name>.py`: explore, repeatable, on data older than one year (the window is
   fixed by the version's first explore). Read net bps, t and e per horizon and side, and the per-year line.
4. Only when the pre-registered row has net > 0 and t >= 2: `--confirm`, ONCE per file version, on the newest year
   at e >= 20. A new file version re-explores before it can confirm.
5. A confirmed hypothesis becomes `strategies/eq/<name>.py` (template `_template.py`): `botterter eq backtest
   ... --dry-run` for debugging (development window only), then the one recorded run. Record every result,
   including failures, in `wiki/hypotheses.md` (one line, prefix `eq:`) or `wiki/failed/`.

## What the gate counts
- **Alpha, not return**: return - beta x SPY. A long-only book that just holds stocks has no alpha.
- **Shorts are allowed** (`allow_short: true` since 2026-12-15, human decision: a moomoo margin account dedicated to
  the app). Long-short books and short event sides are tradable. Shorts pay borrow (1.5 %/yr in the model; hard-to-
  borrow names cost more and some cannot be borrowed at all, which the data cannot show), so keep short legs on
  liquid large names and prefer horizons of days to weeks. Gross (long + |short|) stays <= 1 (no leverage).
- Costs: ~28-30 bps round trip on liquid names (commission 0.132 % per side dominates). An edge that needs daily
  turnover must earn > 30 bps per trade; weekly or monthly holding is the natural speed for this account.
- Timing: decide at the close of day t, trade at the close of t+1. Overnight-only or open-to-close ideas cannot be
  expressed on daily closes yet.

## Data you have / do not have
Have: daily adjusted OHLC, dollar volume (2015-), 60m bars (2024-), SPY / QQQ / IWM / sector and bond ETFs, USD/JPY,
the trading calendar, `adj_factor` jumps (= split and ex-dividend dates, usable as events).
Do not have: earnings dates, fundamentals, index membership, short interest, options. Do not invent proxies that
need them without saying so in the MECHANISM.
**Survivorship**: the universe is today's ~250 most traded names. Momentum, size, "buy the dip in big names" look
better than they were. ETF-only timing ideas (SPY, TLT, sector ETFs) do not have this bias.

## Who pays in US stocks (start here, counterparty first)
| # | counterparty / flow | why they pay | testable here? |
|---|---|---|---|
| E1 | liquidity demanders after large one-day moves (short-term reversal) | they need immediacy; market makers charge for it | yes (cross / event); well known and decayed in large caps, so costs decide |
| E2 | month-end / quarter-end pension and balanced-fund rebalancing (stocks vs bonds after a big month) | rule-based, calendar-dated, price-insensitive | yes (timing on SPY / TLT around month ends) |
| E3 | turn-of-month inflows (payroll, 401k contributions) | scheduled buying in the first days of a month | yes (timing on SPY / QQQ / IWM) |
| E4 | leveraged and inverse ETF daily rebalancing (TQQQ, SOXL, SQQQ, SOXS in the universe) | must trade in the direction of the day's move near the close | partly: daily bars miss the last hour; 60m bars only since 2024 |
| E5 | dividend-driven flows (capture before ex-date, selling after) | tax and mandate constraints | yes: `adj_factor` jumps date the ex-dates |
| E6 | slow reaction to large gap + volume days (earnings-like news) | attention limits; drift after information days | yes as events (gap + volume shock), without earnings dates |
| E7 | Russell reconstitution (late June) and S&P index changes | index funds trade at the close on the effective date | dates only for Russell (rule-based); membership is not in the data |
