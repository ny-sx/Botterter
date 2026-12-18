# MT5 / XM Trading: FX and CFDs (third domain)

Status (2026-12-18): **stage 1 built (data, order-path tests on DEMO accounts) and the stage-3 engine built (one DEMO
account, every strategy, portfolio Kelly).** No FX research or gate yet (stage 2): the engine trades two plumbing
seeds with no claimed edge. Code: `src/botterter/fx/`, settings `config/fx.yaml` (human-owned), money rules
`config/fx_risk_limits.yaml` (human-only), tests `tests/test_fx.py`, `tests/test_fx_engine.py`.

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
- (later the same day, "設計の根本に戻ります") **One engine, one account, many strategies**: a resident engine watches the
  charts in real time and runs every strategy, from scalping to swing, with the money managed on ONE account:
  1. strategies are **validated code only**; no LLM decides trades (an LLM writes and improves strategies offline);
  2. **one account for all strategies, in production too** (replaces "one real account per strategy");
  3. **swing / day first** (D1 .. M5 bars), scalping later (it needs tick data, a tick backtester and the cheapest
     account type first).

## Architecture
```
[operating PC, the user's logged-in session]                    [existing services]
 MT5 terminal per account (portable install, saved login)
   ^ MetaTrader5 package (same machine only, one terminal per process)
 botterter fx bridge <name>  -- 127.0.0.1:<port> JSON -->  collector, engine
 botterter fx collect: quotes / bars / specs -> data/fx_*         research / gate / Discord as in the other domains
 botterter fx duka: Dukascopy candles -> data/fx_duka (long history)
 botterter fx engine: strategies/fx/*.py -> portfolio Kelly -> orders on ONE account (state/fx/engine.sqlite)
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
3. **Engine on a demo account (built 2026-12-18)**: below. Every strategy trades on the demo account at the probe
   Sharpe until the FX gate exists.
4. **Real money**: below. Not built; needs the code split, a separate Windows user for the real terminal and Discord
   approval.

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

## Leverage: portfolio Kelly (decisions 2026-12-18; `fx/allocator.py`)
Leverage multiplies edge and cost alike; it only scales the variance. Beyond about twice the Kelly leverage the
expected growth turns negative even with a real edge. So the size is the growth-optimal (Kelly) leverage, computed
from what each strategy holds and the current volatility and correlation of those instruments:

  sigma_s = sqrt(w_s' Sigma w_s)    the strategy's volatility at leverage 1 (w_s = its unlevered weights)
  mu_s    = SR_s x sigma_s          SR_s = the FX gate's out-of-sample Sharpe x `sharpe_haircut` (0.5), or
                                    `probe_sharpe` for strategies not validated yet (demo only)
  f       = k x C^-1 mu, f >= 0     C = W' Sigma W: the strategies' covariance; k = `kelly_fraction`

- Sigma = EWMA covariance of H1 returns (half-life ~1 trading week), refreshed hourly: when an instrument's volatility
  rises, the leverage of the strategies holding it falls ("扱う商品によって動的に").
- Uncorrelated strategies each get their own Kelly leverage SR / sigma, and the account's growth is the sum of their
  growths (g = 1/2 x sum SR^2): many weak, unrelated strategies on one account beat one strong one. Two strategies
  making the same bet share one budget instead of stacking; a dominated twin gets 0.
- **Conviction** (fixed 2026-12-18, before the first commit): Kelly is computed on each strategy's full book (its
  weights scaled to sum |w| = 1) and the strategy's own sum |w| (capped at 1) scales it. Without this the position
  did not depend on the weights' size at all (f = SR / sigma(w)): a weak signal, a first entry or an averaging-down
  add traded at full size. Now 0.3 = 30 % of the full Kelly size.
- Caps after Kelly (`config/fx_risk_limits.yaml`, human-only): per symbol, per currency (net over all forex pairs;
  the account currency is exempt), gross, and the margin level after the trade.
- Example (Sharpe 1.5 after costs, USDJPY vol 10 %/yr): 7.5x -> median x2.3 a year, 15x (Kelly) -> x3.1, 30x ->
  flat, 150x (0.1 lot on 10,000 JPY) -> ruin. The minimum lot (0.01 = 1,000 units ~ 150,000 JPY of USDJPY) is ~15x
  on 10,000 JPY: on small accounts lot granularity binds before Kelly does (a target under half the minimum lot is
  not traded; between half and one minimum lot it trades the minimum).
- XM lowers the maximum leverage as the account grows and grants less on metals, indices and stocks: sizing reads the
  live margin and notional per lot (`order_calc_margin`, `order_calc_profit`) every hour, never an assumed 1:1000.

## Engine (stage 3, built 2026-12-18; `fx/engine.py`, `botterter fx engine`)
A resident process on the operating PC, next to the bridges. Every `poll_s` (5 s):
1. **Decisions**: when a bar of a strategy's timeframe closes (server clock, + `settle_s`), the engine reads the
   strategy's closed bars from the bridge and calls its `weights()`; a bar the terminal does not have yet is retried
   for `decide_retry_s`. The strategy's **shadow return** (its own unlevered targets over its own bars, minus half the
   spread on every change) is booked at each decision: its evaluation series, independent of the money it got.
2. **Hourly**: the strategy folder (a changed file = a new version, which starts afresh: new loss limit, new
   evaluation), symbols, lot specs, instrument leverage, covariance.
3. **Allocation** (portfolio Kelly above) -> target notional per symbol, netted over strategies -> target lots.
4. **Reconcile** the account's positions under the engine's magic number (77001) with the targets: an increase opens
   a ticket, a decrease closes tickets oldest first (partly if needed), a flip closes and opens. A symbol waits when
   its quote is stale (market closed), its spread is above 4 x its recent median, the clock is within 5 min before /
   10 min after the server's midnight (rollover), or its last order failed less than a minute ago. Idempotent: it
   compares positions with targets, so a restart neither doubles nor forgets positions.
5. **Guards**: every new ticket carries a server-side **catastrophe stop** where the symbol's position would lose
   `catastrophe_loss_frac` of equity (it protects the account while the engine or the PC is down); a ticket that
   disappears without the engine closing it keeps its symbol flat until a strategy holding it decides again. A
   strategy whose attributed loss reaches `strategy_loss_limit` x the equity it started with is **disabled**; a
   strategy whose `weights()` fails `max_strategy_errors` times is disabled. Equity at `account_stop_frac` of the
   start: everything is closed and nothing opens until a human runs `botterter fx engine --resume`.

- Records: `state/fx/engine.sqlite` (strategy versions and status, decisions, shadow returns, orders with the quote
  at sending, account marks every cycle, stop / disable events), `state/fx/engine_status.json`
  (`botterter fx engine-status`), restart state `state/fx/engine_state.json`.
- Attribution is a model: a strategy's P&L = its levered share of each symbol x the symbol's return. Fills, lot
  rounding and netting make the account differ; the account's own marks are the truth.
- **Strategies** (`strategies/fx/<name>.py`, template `strategies/fx/_template.py`): one `FxStrategy` subclass with
  SYMBOLS, TIMEFRAME (M5 .. D1), LOOKBACK and `weights(bars)` = signed unlevered weights per symbol (sum |w| <= 1);
  they say what to hold, never how much money. `seed_trend_h4` and `seed_revert_m15` are **plumbing seeds with no
  claimed edge**: they make the engine trade so orders, netting, sizing, stops and the ledger are tested with real
  demo fills. Until stage 2 adds an FX gate, every strategy is "unvalidated" and trades at `probe_sharpe`.
- Strategy code runs inside the engine process, which can reach the bridge. Acceptable while the bridge refuses every
  non-demo account; not for real money (stage 4).
- Both demo accounts (Standard, KIWAMI) record spreads from day one: `botterter fx symbols` writes the comparison
  (reports/fx_symbols.md) that decides the account type the engine trades.

## Real money (stage 4 design; decision 2026-12-18: one account for every strategy)
- **One real account, every validated strategy, portfolio Kelly**: the engine above, unchanged in its money logic.
  Zero-cut bounds the loss to the deposit; `account_stop_frac`, `strategy_loss_limit` and the catastrophe stops bound
  it earlier. Adding money to the account is a human decision (the app never moves money).
- Only strategies that passed the FX gate (stage 2) trade there, at their gate Sharpe x the haircut; unvalidated
  ones stay on the demo account. Promotion is pre-registered (many strategies on demo means some look good by luck):
  a fixed rule on the demo shadow returns (e.g. >= 30 decisions, e-value >= 20 against zero, realized cost <= 1.5 x
  the cost model), then a Discord question to the human. Demo fills can be kinder than real ones: the first weeks of
  real trading also measure that gap.
- **Code split before real money** (like the HL runtime): strategy code runs in a low-privilege signal worker that
  writes weights; the engine reads numbers only. The real terminal and its bridge run under a dedicated Windows user
  (or VM) the research agent cannot reach (it runs as the same user as the demo bridges and could import MetaTrader5),
  and order requests carry a token only the engine holds (the bridge keeps its hash).
- Every order carries a server-side stop; instruments that trade at weekends keep their stop over the weekend, when
  the PC may not be watching.
- The bridge's demo-only rule is code, not config: real orders need new, reviewed code in stage 4.
- Scalping (later): tick data from `fx_quotes` at 10 s is too coarse; it needs a tick recorder, a tick backtester,
  and the account type with the lowest all-in cost (KIWAMI or the measured winner).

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
6. The engine: check that the seeds' symbols exist under these names (`reports/fx_symbols.md`; a missing symbol
   disables the strategy), then `botterter fx engine --once` on a weekday (one cycle: it opens the seeds' positions on
   the demo account) and `botterter fx engine-status`; then `install_fx_tasks.ps1 -Engine` keeps it running.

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
- Engine: XM's real symbol names (suffixes on KIWAMI?), the position ticket = opening order ticket rule (used to tell
  the engine's own closes from stops), and the server-side stop distances (`trade_stops_level`) are checked on the
  first demo days; `engine-status` shows every refused order.

## Commands
`botterter fx bridge <name> | collect | backfill [--bridge B] [--tf M1,H1] [--days N] [--symbols ..] | status |
check [--bridge B] | symbols | demo-test [SYMBOL] [--bridge B] | duka [--tf H1,M1] [--instruments ..] [--start ..] |
engine [--once] [--resume] | engine-status`
