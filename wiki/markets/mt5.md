# MT5 / XM Trading: FX and CFDs (third domain)

Status (2026-12-18): **stage 1 built: data only, plus order-path tests on DEMO accounts.** No research, no strategies,
no runtime yet. Code: `src/botterter/fx/`, settings `config/fx.yaml` (human-owned), tests `tests/test_fx.py`.

## Human decisions (2026-12-18)
- **Broker XM Trading** (overseas, not registered in Japan: no trust protection; profits are 雑所得 (総合課税), the same
  category as the HL crypto P&L, so they can be netted against it). Zero-cut: an account can never go below zero.
- **This lane is deliberately high risk / high return** (the exception to "steady profit first" for HL / equity).
  Small accounts (about 10,000 JPY to start), XM's high maximum leverage.
- **Leverage is decided per instrument and over time** ("扱う商品によって動的に"): see Leverage below. XM's maximum
  (up to 1:1000) is headroom, not the size.
- **Account type** (Standard vs KIWAMI極): run both as demo accounts side by side, measure the spreads, then decide.
- **Every instrument XM offers is in scope** (FX, metals, energy, index, stock and crypto CFDs).
- **The operating PC runs 24/5** (weekdays around the clock).
- **Testing on demo accounts, a lot**: XM demo accounts are free; strategies trade there before any real money.

## Architecture
```
[operating PC, the user's logged-in session]                    [existing services]
 MT5 terminal per account (portable install, saved login)
   ^ MetaTrader5 package (same machine only, one terminal per process)
 botterter fx bridge <name>  -- 127.0.0.1:<port> JSON -->  collector now; the runtime later (stage 3)
 botterter fx collect: quotes / bars / specs -> data/fx_*         research / gate / Discord as in the other domains
 botterter fx duka: Dukascopy candles -> data/fx_duka (long history)
```
- **Python decides, MT5 only executes and serves data.** No MQL5 expert advisors: the gate, the causality checks and
  the research loop work only on Python strategies, and nothing could validate LLM-written MQL5. (MetaQuotes' VPS runs
  only EAs, so the terminals must run on the operating PC.)
- **The bridge** (`fx/bridge.py`) is the only module that imports MetaTrader5, like `equity/broker.py` is the only
  one that calls moomoo's trading API; it plays the role of moomoo's OpenD. It binds 127.0.0.1, needs
  `Content-Type: application/json` and a loopback Host header (a web page cannot drive it), and refuses orders unless
  the terminal's account is a DEMO account. Orders need a magic number and the comment prefix `botterter`; the app
  never touches other positions.
- MT5 reports times in the **server clock** as if it were UTC (XM: UTC+2 winter / UTC+3 summer). `fx/servertime.py`
  converts everything to UTC; the collector measures the live offset from the freshest tick and flags a mismatch.

## Stages
1. **Data (built 2026-12-18).** Bridges, collector, Dukascopy download, `fx check`, `fx symbols`, `fx demo-test`.
2. **Research**: `hypotheses/fx/`, an FX gate (walk-forward on Dukascopy history with XM's measured costs, own trial
   counts in `state/fx_registry.sqlite`), a `--domain fx` research agent, own Discord channel. Not built.
3. **Demo lane and runtime**: below. Not built.
4. **Real money**: below. Not built; needs `config/fx_risk_limits.yaml` (human-only) and Discord approval.

## Data (views; HL-collected cut for fx_quotes / fx_bars / fx_symbols, bulk cut for fx_duka)
- `fx_quotes(ts, symbol, bid, ask, exchange, date)`: every selected symbol every 10 s (stocks 60 s), a row only when
  the tick changed; `exchange` = the bridge (`xm_std_demo`, `xm_kiwami_demo`). The cost truth: XM's spread by hour,
  around the 00:00 server rollover and news.
- `fx_bars(ts, symbol, tf, open, high, low, close, tick_volume, spread, real_volume, exchange, date)`: XM's bid bars
  M1 / H1 / D1, closed bars only; ts = bar open in UTC (D1 opens at the server's midnight = 21:00 / 22:00 UTC the
  evening before). History by `fx backfill` (the terminal serves a limited depth).
- `fx_symbols(...)`: point-in-time specs per symbol every 6 h: class, contract size, lot steps, swaps (and the
  triple-swap weekday), stops level, filling modes, quoted spread, **margin and notional of 1 lot in the account
  currency -> `leverage`**, the account's leverage. The instrument leverage XM grants is data, not an assumption.
- `fx_duka(ts, bid_open .. bid_close, ask_open .. ask_close, volume, tf, symbol)`: Dukascopy H1 since 2015 (~55
  instruments) and M1 since 2024 (10 instruments). Dukascopy's prices, not XM's: signals and return shapes, never
  costs. The newest year is hidden from research sessions (for confirmations), like the Binance bulk data.
- US stock CFDs: their long history is the equity domain's `eq_klines` (moomoo), not Dukascopy.

## Leverage (decision 2026-12-18; implemented with the runtime, stage 3)
Leverage multiplies edge and cost alike; it only scales the variance. Beyond about twice the Kelly leverage the
expected growth turns negative even with a real edge. So the size is the growth-optimal (Kelly) leverage, computed
per strategy x instrument and updated with the instrument's current volatility:

  L(t) = k x mu / sigma(t)^2, capped by the instrument's leverage in fx_symbols, the margin rule and the lot step

- mu = the gate's out-of-sample mean return per unit of notional x 0.5 (live earns about half the backtest, the
  haircut the HL / equity monitors use); sigma(t) = the instrument's current realized volatility (EWMA).
- k = 1 (full Kelly) by default, set by the human in `config/fx_risk_limits.yaml`. Under full Kelly the account
  halves at some point with probability 1/2 (half Kelly: 1/8).
- Example (Sharpe 1.5 after costs, USDJPY vol 10 %/yr): 7.5x -> median x2.3 a year, 15x (Kelly) -> x3.1, 30x ->
  flat, 150x (0.1 lot on 10,000 JPY) -> ruin. With 10,000 JPY the minimum lot (0.01 = 1,000 units ~ 150,000 JPY of
  USDJPY) is already ~15x: lot granularity binds before Kelly does on small accounts.
- XM lowers the maximum leverage as the account grows and grants less on metals, indices and stocks: sizing reads the
  live margin per lot (`order_calc_margin`) every time, never an assumed 1:1000.

## Demo lane (stage 3 design)
- Every FX strategy file the research agent writes trades on a demo account automatically, before the gate (like HL
  leads and the equity SIMULATE book). The runtime places the orders from signal files; agents never place orders,
  not even on demo.
- **One demo account, many virtual sub-accounts**: each strategy gets a virtual 10,000 JPY account in the app's
  ledger, sized from it; XM's margin call / stop-out (the account's `margin_so_call` / `margin_so_so`, expected 50 % /
  20 % margin level) is replayed per sub-account. A busted
  sub-account counts one lost "bullet" and restarts. One terminal then carries dozens of strategies (an MT5 terminal
  holds one account, so one demo account per strategy would not scale).
- Measured per strategy: return per bullet, ruin rate, growth by leverage, fills (slippage vs the quote, rejects,
  requotes, filling mode).
- Both demo accounts (Standard, KIWAMI) record spreads from day one: `botterter fx symbols` writes the comparison
  (reports/fx_symbols.md) that decides the account type.
- **Promotion is pre-registered**: many strategies on demo means some look good by luck, so a strategy is proposed for
  real money only by a fixed rule (e.g. >= 30 closed trades, e-value >= 20 on its own returns, realized cost <= 1.5 x
  the cost model), then a Discord question to the human. Demo fills can be kinder than real ones: the first real
  bullet also measures that gap.

## Real money (stage 4 design)
- **One strategy = one real XM account = one bullet.** Zero-cut works per account, so a busted strategy cannot take
  others with it; the deposit is that strategy's maximum loss. Refilling an account is a human decision (the app
  never moves money). One terminal and one bridge per real account.
- Every order carries a server-side stop loss; positions of weekend-trading instruments are closed before the weekend
  or protected by their stop, because the PC runs 24/5.
- **Before the first real account**: the real terminals must not be reachable by the research agent, which runs as
  the same Windows user as the bridges (it could import MetaTrader5 and use a logged-in terminal directly). Planned:
  a dedicated Windows user (or VM) for the real terminals and their bridges, and order requests authenticated with a
  token only the ops service holds (the bridge keeps only its hash). The demo bridges of stage 1-3 need neither.
- The bridge's demo-only rule is code, not config: real orders need new, reviewed code in stage 4.

## Setup on the operating PC (human)
1. Open the demo accounts at XM (MT5; Standard and KIWAMI), JPY, the highest leverage.
2. Install one MT5 terminal per account in portable mode, e.g. `C:\MT5\xm_std_demo\` and `C:\MT5\xm_kiwami_demo\`
   (paths and ports in `config/fx.yaml`), start each with `/portable`, log in with "save password", Tools > Options >
   Expert Advisors > "Allow algorithmic trading", Charts > "Max bars in chart" = Unlimited.
3. `.venv\Scripts\python.exe -m pip install -e .[mt5]`
4. `powershell -ExecutionPolicy Bypass -File scripts\install_fx_tasks.ps1` (bridges + collector at logon, kept
   alive; Dukascopy daily). Windows: automatic logon of this user, no sleep.
5. `botterter fx check` (terminal, algo trading, server clock), `botterter fx demo-test --bridge xm_std_demo`
   (order path), after a day `botterter fx symbols` (instrument list, leverage by class, spreads) and
   `botterter fx backfill`.

## Caveats and things to verify in stage 1
- **Server clock rule**: `ny_close` (New York + 7 h) is the usual broker convention; XM's is not verified. `fx check`
  confirms today's offset; the weeks where US and EU DST differ (March, Oct/Nov) decide between ny_close and eet:
  compare fx_bars H1 with fx_duka H1 across them in stage 2.
- XM's symbol paths (asset classes), suffixes per account type and filling modes are unknown until the first
  `fx symbols`; the bridge tries FOK, IOC, RETURN in that order (the broker names the accepted one only by rejecting
  the others). XM's MT5 accounts are expected to be hedging accounts: positions are closed by ticket.
- Dukascopy answers bursts with HTTP 503 (seen 2026-12-18 after ~10 quick requests): the download is paced (2 s) and
  resumable; the first H1 pass of ~55 instruments x 12 years takes many hours over several daily runs. Price scales
  differ per instrument (BTC 1e1, natural gas 1e4); `fx check` compares each with XM's price once both exist.
- MT5 bar `spread` is a single number per bar; the cost model uses `fx_quotes`.
- Demo accounts may be closed by XM after inactivity; the collector's status shows a bridge that cannot log in.

## Commands
`botterter fx bridge <name> | collect | backfill [--bridge B] [--tf M1,H1] [--days N] [--symbols ..] | status |
check [--bridge B] | symbols | demo-test [SYMBOL] [--bridge B] | duka [--tf H1,M1] [--instruments ..] [--start ..]`
