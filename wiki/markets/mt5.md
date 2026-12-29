# MT5 / XM Trading: FX and CFDs (third domain)

Status (2026-12-18): **stage 1 built (data, order-path tests on DEMO accounts), the stage-3 engine built (one DEMO
account, every strategy, portfolio Kelly) and stage 2 built (rule sweep, FX gate, research agent `--domain fx`).**
No strategy has passed the FX gate yet: the engine trades two plumbing seeds with no claimed edge. **Demo lab**
(same day, option A): a second demo account trades every version not proven yet (see "Demo lab"). Code:
`src/botterter/fx/`, settings `config/fx.yaml` (human-owned), money rules `config/fx_risk_limits.yaml` (human-only),
tests `tests/test_fx.py`, `tests/test_fx_engine.py`, `tests/test_fx_gate.py`, `tests/test_fx_indicators.py`,
`tests/test_fx_research.py`, `tests/test_fx_lab.py`.

## Human decisions (2026-12-18)
- **Broker XM Trading** (overseas, not registered in Japan: no trust protection; profits are 雑所得 (総合課税), the same
  category as the HL crypto P&L, so they can be netted against it). Zero-cut: an account can never go below zero.
- **This lane is deliberately high risk / high return** (the exception to "steady profit first" for HL / equity).
  Small accounts (about 10,000 JPY to start), XM's high maximum leverage.
- **Leverage is decided per instrument and over time** ("扱う商品によって動的に"): see Leverage below. XM's maximum
  (up to 1:1000) is headroom, not the size.
- **Account type** (Standard vs KIWAMI極): run both as demo accounts side by side, measure the spreads, then decide.
- (2026-12-19, human decision) **Standard only from now on**: the PC's 16 GB of RAM could not keep two terminals that both load every instrument's M1 (both stopped responding while paging, and quotes were missing). `xm_kiwami_demo` has `collect: false`; its terminal is closed and its bridge task `botterter-fx-bridge-xm_kiwami_demo` is disabled (scripts/install_fx_tasks.ps1 would register it again). KIWAMI spreads recorded 2026-12-18 .. 12-19 stay in the lake. Move to KIWAMI later if swap-based strategies stop mattering.
- **Every instrument XM offers is in scope** (FX, metals, energy, index, stock and crypto CFDs).
- **The operating PC runs 24/5** (weekdays around the clock).
- **Testing on demo accounts, a lot**: XM demo accounts are free; strategies trade there before any real money.
- (later the same day, "設計の根本に戻ります") **One engine, one account, many strategies**: a resident engine watches the
  charts in real time and runs every strategy, from scalping to swing, with the money managed on ONE account:
  1. strategies are **validated code only**; no LLM decides trades (an LLM writes and improves strategies offline);
  2. **one account for all strategies, in production too** (replaces "one real account per strategy");
  3. **swing / day first** (D1 .. M5 bars), scalping later (it needs tick data, a tick backtester and the cheapest
     account type first).
- (the same day) **FX research builds on long-used technical methods, with the AI's strengths on top**, not on
  crypto-style edge hunting: trend following, ranges, chart patterns, candlesticks, support / resistance, sessions;
  the AI combines them (higher-timeframe direction, volatility regime, confirmations, conviction, many instruments)
  and tests them honestly. **Few leads is acceptable.** Hence the indicator library `fx/indicators.py` and the widened
  sweep below.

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
  **Exception since 2026-12-20 (human decision): GOLD only, the GOLD EA lane** (`wiki/markets/gold_ea.md`). MT5's
  strategy tester replays XM's real ticks one by one with the real spread, so it cannot look ahead: it is the
  validator the concern above lacked. Agent-written MQL5 modules (`strategies/gold/*.mqh`) run inside a human-owned
  framework (`mql5/Include/Botterter/Gold/`: sizing, stops, spread guard, release windows, no overnight, loss limits,
  demo-only unless built for live) and are judged by the tester (`botterter fx gold gate`). Everything else in this
  page (the Python engine, the lab, the FX gate, the sweep) is unchanged.
- **The bridge** (`fx/bridge.py`) is the only module that imports MetaTrader5, like `equity/broker.py` is the only
  one that calls moomoo's trading API; it plays the role of moomoo's OpenD. It binds 127.0.0.1, needs
  `Content-Type: application/json` and a loopback Host header (a web page cannot drive it), and refuses orders unless
  the terminal's account is a DEMO account. Orders need a magic number and the comment prefix `botterter`; the app
  never touches other positions.
- MT5 reports times in the **server clock** as if it were UTC (XM: UTC+2 winter / UTC+3 summer). `fx/servertime.py`
  converts everything to UTC; the collector measures the live offset from the freshest tick and flags a mismatch.

## Stages
1. **Data (built 2026-12-18).** Bridges, collector, Dukascopy download, `fx check`, `fx symbols`, `fx demo-test`.
2. **Research (built 2026-12-18)**: the rule sweep, the FX gate (walk-forward on Dukascopy history with XM-like
   costs, own trial counts in `state/fx_registry.sqlite`), a `--domain fx` research agent with its own Discord
   channels. Section "Research and the FX gate" below.
3. **Engine on a demo account (built 2026-12-18)**: below. A file version that passed the FX gate trades at its gate
   Sharpe; a never-gated file at the probe Sharpe; a version the gate failed not at all.
4. **Real money**: below. Not built; needs the code split, a separate Windows user for the real terminal and Discord
   approval.

## Data (views; bulk cut for fx_duka, fx_calendar and, since 2026-12-20, fx_quotes / fx_bars; HL-collected cut for fx_symbols)
- (2026-12-20, human decision after the design re-review) Research sessions see `fx_bars` and `fx_quotes` only up to
  the bulk cutoff (the newest 365 days hidden), like `fx_duka`: XM's backfilled bars (D1 since ~2007) are the FX
  gate's history and its holdout year, and before this they were visible up to 45 days ago. `fx_symbols` keeps the
  45-day cut (research needs specs, swaps and leverage) but its price columns (`price`, `notional_1lot`,
  `margin_1lot`) are NULL in research sessions. The gate, the engine, the lab and the sweep read everything.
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
- (2026-12-19, human decision: design review C) **XM's own bars as history** where Dukascopy has none: the Dukascopy
  download stopped with HTTP 503 after two months of EURUSD (2026-12-18/19). `fx/xm_history.py` (`botterter fx
  xm-history`, also after every `fx duka`) reads `fx_bars` (~130,000 small files) once into
  `data/fx_xm_hist/exchange=xm_std_demo/tf=<H1|D1>/symbol=<sym>.parquet` and incrementally after that. `FxHistory`
  uses it when Dukascopy has no candles for a symbol or starts more than a year after XM's H1: H1 / H4 from XM H1
  (since 2021-12-20, ~5 years), D1 from XM D1 (forex since ~2007, indices ~2011, Brent / gas 2017). Spread = the
  bar's spread in points x point; volume = tick volume; cut at the bulk cutoff in research sessions. Caveats: XM's
  prices (the engine's own) but no delisted CFDs, and H1 strategies get ~4 years before the gate's holdout. The gate
  report lists every substituted symbol. Dukascopy names map to XM's CFDs in code (`XM_FOR_DUKA`: XAUUSD -> GOLD,
  XAGUSD -> SILVER, USA500IDXUSD -> US500Cash, USATECHIDXUSD -> US100Cash, USA30IDXUSD -> US30Cash, JPNIDXJPY ->
  JP225Cash, DEUIDXEUR -> GER40Cash, GBRIDXGBP -> UK100Cash, FRAIDXEUR -> FRA40Cash, EUSIDXEUR -> EU50Cash,
  HKGIDXHKD -> HK50Cash, AUSIDXAUD -> AUS200Cash, BRENTCMDUSD -> BRENTCash, LIGHTCMDUSD -> OILCash, GASCMDUSD ->
  NGASCash).
- `fx_calendar(ts, value_id, event_id, time_mode, currency, country, importance, sector, event_code, name, actual,
  forecast, prev, revised_prev, unit, multiplier)`: MT5's economic calendar (below) since 2015, importance >=
  moderate; ts = release time UTC. Bulk cut. It is the latest snapshot: `actual` is known only from `ts`, and
  `forecast` is the last one before the release (earlier revisions are not kept).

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
   evaluation), the FX gate's verdicts, symbols, lot specs, instrument leverage, covariance.
3. **Allocation** (portfolio Kelly above) -> target notional per symbol, netted over strategies -> target lots.
4. **Reconcile** the account's positions under the engine's magic number (77001) with the targets: an increase opens
   a ticket, a decrease closes tickets oldest first (partly if needed), a flip closes and opens. A symbol waits when
   its quote is stale (market closed), its spread is above 4 x its recent median, the clock is within 5 min before /
   10 min after the server's midnight (rollover), or its last order failed less than a minute ago. Idempotent: it
   compares positions with targets, so a restart neither doubles nor forgets positions. Around **economic releases**
   (next section) a symbol is only taken toward flat.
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
  they say what to hold, never how much money. **Several timeframes** (2026-12-18): `EXTRA_TIMEFRAMES = {"D1": 200}`
  (at most 3, each M5 .. D1, not TIMEFRAME) gives the strategy those closed bars too: `bars.tf_bars("D1")`, and
  `bars.align(x, "D1")` puts a D1 value on the strategy's rows using only D1 bars closed by each row's close (the
  trend on D1, the entry on H1). The strategy still decides at each close of TIMEFRAME.
- `seed_trend_h4` and `seed_revert_m15` are **plumbing seeds with no claimed edge**: they make the engine trade so
  orders, netting, sizing, stops and the ledger are tested with real demo fills. They are never gated, so they trade
  at `probe_sharpe`.
- **The FX gate's verdict per file version** (state/fx_registry.sqlite, read hourly): passed -> the main engine,
  the gate's params at its out-of-sample Sharpe x `sharpe_haircut`; failed, rejected by the reviewer or never
  gated -> the demo lab ("Demo lab" below; seeds stay on main at `probe_sharpe`). Without a lab: failed ->
  not traded (`engine.trade_rejected: true` would trade it), never gated -> its PARAMS at `probe_sharpe`. An
  edit is a new version: unvalidated again until it is gated.
- Strategy code runs inside the engine process, which can reach the bridge. Acceptable while the bridge refuses every
  non-demo account; not for real money (stage 4).
- Both demo accounts (Standard, KIWAMI) record spreads from day one: `botterter fx symbols` writes the comparison
  (reports/fx_symbols.md) that decides the account type the engine trades.

## Demo lab (built 2026-12-18, human decision option A; `fx/lab.py`, `botterter fx engine --lane lab`)
FX demo accounts are free, unlike HL or moomoo, so everything not proven yet trades forward on its own demo account
instead of being argued about. Two lanes, two engines (the same `fx/engine.py`), two DEMO accounts:

| | main (本番想定, `engine.bridge`) | lab (実験室, `lab.bridge` = xm_lab_demo) |
|---|---|---|
| trades | versions that passed the FX gate (its params), the plumbing seeds (`lab.main_patterns`), lab files a human promoted (`lab.promoted`) | every other file of `strategies/fx/` (never gated, failed, reviewer-rejected: their record goes on) and every file of `strategies/fx/lab/` |
| balance | like the real plan (about 10,000 JPY) | large (about 1,000,000 JPY) |
| sizing | portfolio Kelly (gate Sharpe x haircut; probe Sharpe for seeds / promoted) | every strategy's full book = `lab.strategy_leverage` (0.5) x equity, times its conviction; no Kelly, so results compare |
| records | `state/fx/engine.sqlite`, `engine_status.json` | `state/fx/lab/engine.sqlite`, `engine_status.json`, `lab_eval.json` |

- A version moves by itself: a gate PASS of that exact file takes it to main within the hour (the lab closes what it
  held); an edit is a new version and starts over in the lab. A lab file with the name of a `strategies/fx/` file is
  skipped. `lab.bridge: null` turns the lab off: then the main engine trades every `strategies/fx/` file as before
  (never-gated at the probe Sharpe, failed versions not at all) and `strategies/fx/lab/` is not read.
- Money rules: the same `config/fx_risk_limits.yaml` caps, catastrophe stop, account stop and release rule;
  `strategy_loss_limit` applies to each lab strategy's sleeve (0.5 x equity), not the whole account. At most
  `lab.max_strategies` (60) active; more files wait. The lab reads the economic calendar from the main terminal.
- **Judging (pre-registered 2026-12-18)**: per version, the daily sums (server day = the FX day) of its shadow returns
  (unlevered, half the spread per change; swaps NOT included) -> a sequential e-value that the mean is positive
  (`self_scaled_e`, valid at any time it is looked at). **Alarm** = e >= 20 with >= 20 days and >= 30 trades (entries
  and reversals) -> Discord once per version. e-BH at 0.10 over every version the lab ever ran says whether it also
  survives the many-strategies correction. The human decides: H1 .. D1 -> the FX gate (a lab file is first moved
  unchanged to `strategies/fx/`: the same name and content keep its lab record); M5 .. M30 (the gate cannot judge
  them) -> `lab.promoted` only if it survives e-BH. For a strategy chosen by a lab alarm the gate's holdout overlaps
  the lab period, so its holdout result is not independent (the reviewer is told).
- **What research sees**: `reports/fx_lab.md` (written only while the lab runs; absent since it stands still) and the strategy status carry counts and alarms only; unalarmed results
  cover the gate's holdout period and choosing what to gate from them would bias it. `botterter fx lab` shows every
  version outside a research session. The research agent may add at most 3 lab files per run (every version raises
  the e-BH bar).
- **Sweep cells** (`sync_sweep`, after each daily `fx sweep`): the strongest single-instrument cells (leads first, then
  |t|; net > 0, same sign in >= 2/3 of >= 3 years; one per rule x instrument x timeframe, at most 3 per rule; FX pairs
  by name, other instruments through `dukascopy.xm_map` or `XM_FOR_DUKA`; since 2026-12-19 also the sweep's portfolio
  cells, as `BasketRule` files: the rule on every member, inverse-volatility sized, gross 1) become `strategies/fx/lab/sweep_*.py` (`SweepRule`: the rule
  as tested, signal x side kept for h bars, the `htf` filter through EXTRA_TIMEFRAMES), at most 20 at a time. Each runs
  >= 90 days, leaves when out of the top after that or at 180 days (kept after an alarm: a human decides), and a cell
  that left is never generated again (one forward test per cell). The files embed a hash of `fx/sweep.py` +
  `fx/indicators.py`: a change of the rules' code makes them new versions. They are machine-local (`.gitignore`);
  `state/fx/lab/sweep_manifest.json` records every cell.
- Discord (`ops/fx_watch.py`): the lab engine's alerts labelled 実験室 (silent, account stop, calendar off, disabled
  strategies grouped in one message) and each alarm with what the human may do next.

## Economic calendar and the event rule (2026-12-18; `fx/calendar.py`, `mql5/BotterterCalendar.mq5`)
- Why: around a high-importance release (NFP, CPI, rate decisions) spreads widen, prices gap and stops slip.
  Positions are cleared before the release and come back after it.
- Source: MT5's built-in calendar. The MetaTrader5 Python package has no calendar functions (checked on 5.0.6231), so
  a read-only **MQL5 service** in the bridge's terminal writes it to `<terminal>\MQL5\Files` every 10 minutes:
  - `botterter_calendar.tsv`: the last 3 and the next 14 days, importance >= low. The engine reads this one.
  - `botterter_calendar_history.tsv`: since 2015, importance >= moderate, once a day.
  The collector copies both into `fx_calendar` every 10 minutes. Times in the files are the server clock; Python
  converts them to UTC.
- **Rule** (`config/fx_risk_limits.yaml`, human-only):
  - When: from `event_before_min` (10) before to `event_after_min` (15) after a release with an exact time and
    importance >= `event_min_importance` (3 = high).
  - Which symbols: every symbol whose base or quote currency is the release's currency. Index, metal and crypto CFDs
    count by their MT5 base / profit currency, so US releases also cover US500, GOLD and BTCUSD. Currency "ALL"
    covers every symbol.
  - What happens: the position is held at most at `event_scale` x the target and never increased, opened or flipped.
    0 = flatten; 1 = keep but add nothing.
  - (2026-12-19, human decision: design review C) **By timeframe**: H1 and faster strategies flatten, H4 / D1 keep
    their position and add nothing. Optional keys `event_scale_slow` (the scale for strategies on bars of at least
    `event_slow_min_tf_hours` hours) in config/fx_risk_limits.yaml (human-only; absent = `event_scale` for every
    timeframe). The engine splits each symbol's target into the part H4 / D1 books hold and the rest and scales each
    before the sum; the gate charges by the strategy's timeframe (scale 1 = nothing lost, nothing charged; the
    engine's "add nothing inside a window" is not modelled). Measured 2026-12-19: flattening an always-held book
    costs ~11-20 % a year (22-39 % at the gate's costs x 2); ~300 high-importance USD windows a year. Holding H4 / D1
    books through releases means the catastrophe stop can slip on the release gap.
  - The strategies' targets are unchanged: after the window the engine trades back to them.
  - Every window is an `event_window` row in the engine's events; `engine-status` shows the symbols held now and the
    next high releases.
- Cost: the engine pays a round trip of the spread on whatever it closes. At 8x gross in USD pairs with 1.5-2 pip
  spreads that is about 0.1-0.2 % of equity per USD release (more when the spread has already widened), and there are
  several high USD releases a week. The FX gate (stage 2) charges the same rule on history, so a strategy is judged
  with this cost included. A strategy that trades the release itself would need its own rule (not built).
- **Fail-open**: a calendar file that is missing, unreadable or older than `engine.calendar_stale_h` (36 h) turns the
  rule OFF. Trading goes on, and the status, the log and an event say so. This is deliberate for the demo stage;
  stage 4 may need fail-closed (no new positions without a calendar).
- Install (human, once per terminal the engine uses): see the setup step 7 below.

## Research and the FX gate (stage 2, built 2026-12-18; `fx/sweep.py`, `fx/gate.py`, `fx/backtest.py`)
The loop: **sweep -> leads -> a strategy file -> the FX gate -> the demo engine**. An LLM writes and improves
strategies offline; the engine runs only the code (no LLM trade decisions).
- **Indicator library** (`fx/indicators.py`, `from botterter.fx import indicators as ta`): ~60 classic indicators
  and signals for strategies and the sweep: averages (SMA, EMA, WMA, Hull), MACD, RSI, stochastic, Williams %R, CCI,
  ADX, Aroon, Ichimoku, parabolic SAR, supertrend, Heikin-ashi, ATR, Bollinger, Keltner, Donchian, squeeze, realized
  volatility, tick-volume tools (volume ratio, OBV, MFI, VWAP), swings, trendlines, triangle / trendline / swing
  breaks, head-and-shoulders and double tops, pivot points, Fibonacci, round numbers, candlesticks, divergence,
  sessions / session ranges / fixes / weekday / month end, currency strength, pair z-scores, crossover / hold.
  - Every one is **causal** (tests/test_fx_indicators.py: equal rows on a series cut at any point) and works per
    symbol on wide frames (rows where a symbol has no bar stay NaN).
  - Ichimoku is made causal: the cloud at bar t is the one charted at t; the lagging span becomes close - close 26
    bars ago. Swings and patterns are known only k bars after the swing.
  - Recursive ones (EMA, RSI, ATR, ADX, MACD, SAR, supertrend, Heikin-ashi) depend slightly on where the data starts:
    the gate's LOOKBACK check needs LOOKBACK >= ~10x their period; bounded holds (`ta.hold`) keep a strategy's state
    inside LOOKBACK.
  - **Tick volume** (`bars.volume`): XM's tick count live, Dukascopy's volume in history; the scales differ, so only
    relative use (volume vs its own average).
- **Rule sweep** (`botterter fx sweep`, daily after the Dukascopy download -> `reports/fx_factors.md`): every
  classic rule x filter x instrument x timeframe (H1, H4, D1) x horizon on Dukascopy history older than the gate's
  holdout.
  - Trend: momentum, MA cross, MACD, Donchian / turtle breakout, ADX direction, Ichimoku, SAR, supertrend,
    Heikin-ashi, Aroon. Reversion: Bollinger z, RSI 2 / 14, stochastic, CCI (contrarian).
  - Ranges (持ち合い): a breakout after the range contracted, the Bollinger-in-Keltner squeeze breakout, the Tokyo
    range broken during London (H1).
  - Patterns on confirmed swings: head-and-shoulders, double top / bottom, triangle / wedge, trendline, swing break,
    RSI divergence. Candlesticks: engulfing, pin bar, stars, three soldiers / crows, inside-bar break. Tick volume:
    breakout on 1.5x volume, OBV.
  - **Filters** (each a separate test): `htf` = only with the higher timeframe's trend (H4 for H1, D1 for H4, the
    200-day SMA for D1), `high_vol` / `low_vol` = by ATR(14) / ATR(100).
  - Time: hour of day (H1), weekday and the month's last trading day (D1). Across instruments: pairs whose daily
    returns correlated >= 0.6 in the first 40 % of the window (spread z-score, contrarian, tested on the later 60 %),
    currency strength (base minus quote, H4 / D1).
  - Test: the rule's return **beyond holding the instrument** (the mean return over the window is subtracted, so a
    long-only rule on a rising market scores nothing), non-overlapping samples (events spaced by the horizon),
    t-statistic, Benjamini-Hochberg over every cell (~60,000). A **lead** = q <= 0.10, positive after a spread round
    trip and the swaps, the same sign in >= 2/3 of the years: about |t| >= 5. Few leads is the expected result. Leads,
    not evidence.
  - (2026-12-20, human decision after the design re-review) **Swaps** as the gate charges them: the newest
    `fx_symbols` snapshot of the gate's bridge, paid swaps only (credits not counted), per rollover the h bars cross
    (x3 on the triple day), on the side the rule is traded; column `swap_bps`, included in `net`. Before, the sweep
    charged none, and carry / crypto-CFD cells held for days looked better than they are. The lab's shadow returns
    still exclude swaps (the gate does not).
- **The FX gate** (`botterter fx backtest strategies/fx/<name>.py [--dry-run]`; the same principles as the HL and
  equity gates, `gate:` in config/fx.yaml overrides `fx/backtest.py` GATE_DEFAULTS):
  - Walk-forward over PARAM_GRID (at most 24 combinations): 6 test windows, each trading the params with the best
    Sharpe on everything before it.
  - Deflated Sharpe with N = the grid + earlier FX trials of the FAMILY + earlier versions of the file
    (`state/fx_registry.sqlite`; FX trials never mix with HL or equity trials). FAMILY is one of fx_trend,
    fx_reversion, fx_carry, fx_session, fx_pattern, fx_pairs, fx_event, fx_ml, fx_other.
  - Costs: half the spread on every change = max(Dukascopy spread x 1.5, a floor per asset class, XM's median spread
    from `fx_quotes` once >= 1000 quotes exist) / 2, plus 0.2 bps slippage; swaps from the newest `fx_symbols` per
    server-midnight rollover (x3 on the triple day; credits are not counted), as one fraction of the snapshot's price
    for the whole history (human decision 2026-12-21; before 2026-12-22 today's swap was divided by each bar's close
    and old years paid several times today's rate; the sweep uses the same rates; research sessions, where that price
    is hidden, divide by the newest visible close); the release rule of the engine on
    `fx_calendar`, with a round trip x 2 for each window.
  - Pass: out-of-sample return > 0, still > 0 with costs x 2, >= 67 % of windows positive, a random-direction test
    (p <= 0.05), DSR >= 0.5, >= 30 out-of-sample trades, >= 3 years of out-of-sample history, the holdout (the newest
    365 days: research sessions never see them) positive.
  - Causality: weights recomputed on history cut at decision rows equal the full run's, and the engine's view (only
    LOOKBACK bars, each EXTRA_TIMEFRAMES lookback) gives the same last row.
  - Returns are unlevered: the engine's Kelly leverage scales return and cost alike.
  - `--dry-run` shows only the development window (the first fold's training data) and the causality checks.
  - Timeframes M5 .. M30 have minute history since 2024 only: too short for the gate's 3 years. Use H1, H4, D1.
- **After a PASS** the strategy is `paper` in the FX registry. The research run re-validates it and the independent
  reviewer (`agents/prompts/reviewer_fx.md`) may reject it with evidence. The demo engine trades that exact file
  version at the gate's params and its out-of-sample Sharpe x `sharpe_haircut`.
- **Research agent** (`botterter agent run --domain fx`, prompt `agents/prompts/research_fx.md`, task
  `botterter-agent-fx` at 07:00 and 19:00): reads the sweep, writes strategies in `strategies/fx/`, gates them, writes
  wiki pages and the FX 日報 (`reports/fx_daily/`); M5 .. M30 ideas and variants go to `strategies/fx/lab/`
  (forward only, at most 3 per run). It never runs the bridge, collector, demo-test or engine.
- **Discord**: everything FX goes to `DISCORD_CHANNEL_FX` (research runs, gate results, the sweep, engine alerts:
  account stop, calendar off, a strategy disabled, the engine silent for 30 min) and the strategy status to
  `DISCORD_CHANNEL_FX_STRATEGY` (`ops/fx_watch.py`). Without them FX messages are logged and dropped, never posted to
  an HL or equity channel.
- Not built: hypothesis files with a one-time confirmation for FX (the sweep plus the gate's holdout play that role),
  real-money promotion (stage 4).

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
7. The economic calendar service, in the engine's terminal (`engine.bridge`, xm_std_demo). Also install it in the
   other terminal so the history does not depend on one terminal.
   - Copy `mql5\BotterterCalendar.mq5` to `<terminal folder>\MQL5\Services\`.
   - Open it in MetaEditor (F4 in the terminal) and Compile (F7): 0 errors.
   - In the terminal's Navigator > Services, right-click BotterterCalendar > Add service > OK. It restarts with the
     terminal.
   - Within a minute `<terminal folder>\MQL5\Files\botterter_calendar.tsv` exists, and `engine-status` shows
     "economic calendar on" and the next high releases.
   - Check the time conversion once: in winter, US NFP (first Friday of the month) shows as 13:30 UTC, i.e. 15:30 on
     the server clock.
8. Stage 2: re-run `install_fx_tasks.ps1` (the daily task then runs `fx sweep` after the download), create two Discord
   channels and put their ids in the ops service's secrets as `DISCORD_CHANNEL_FX` and `DISCORD_CHANNEL_FX_STRATEGY`
   (restart the ops service), and register the research agent:
   `powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1 -Domain fx`.
9. The demo lab ("Demo lab" above):
   - Check the main demo account's balance is about the real plan (about 10,000 JPY); if not, open a new XM demo
     account with that deposit and put its terminal under `engine.bridge`.
   - Open one more XM demo account (MT5, the same account type as the main one, JPY, the highest leverage, about
     1,000,000 JPY) and install its terminal as in step 2 at `C:\MT5\xm_lab_demo\` (port 18803 in
     `config/fx.yaml`, `collect: false`: the collector skips it). Log in with "save password", allow algorithmic
     trading, Max bars in chart = Unlimited. No calendar service is needed there (the lab reads the main one).
   - Re-run `install_fx_tasks.ps1 -Engine -Lab` (it registers the lab's bridge once the terminal exists, and
     botterter-fx-engine-lab), after a check by hand on a weekday: `botterter fx engine --lane lab --once` and
     `botterter fx engine-status --lane lab`.
   - XM may close a demo account after a period without activity: the engines trade daily, but check XM's
     current rule and the bridges' status if one stops logging in.

Resident tasks and memory (2026-12-20, operating-PC memory work): the bridges, the collector and the
engines start `.venv\Scripts\botterterw.exe` directly (no console, no PowerShell wrapper; `pip install -e .` creates
it, then re-run `install_fx_tasks.ps1` with the same switches); output that is not logged (a crash's traceback) goes to
`logs\<command>.err.log`. **Solved 2026-12-24** (the CPU core, see "Cause of the 0x80000004 crashes found" below;
the notes up to there are what was seen before). A terminal that the bridge starts from its scheduled task
crashes at startup (exception 0x80000004 in the Windows Application log, before the journal's first line), so a
bridge whose terminal closed does not reconnect ("IPC initialize failed, Pipe server didn't answer in 60 sec").
Seen with botterterw, a PowerShell wrapper (12-19), `conhost --headless botterter.exe` (tried and reverted 12-23)
and a task handing the start to explorer.exe; a start from the desktop session always works. Workaround: keep the
terminals open; after a reboot or a close, start `C:\MT5\<name>\terminal64.exe /portable` by hand (the bridge then
connects within a request). The GOLD worker starts the live terminal twice when it does not stay. **2026-12-24:** not only scheduled tasks: the Windows log holds dozens of terminal64 / metaeditor64 crashes (0x80000004) in 3 days from every kind of start (tasks, a hidden console window, a background shell, the worker), and the same start works minutes later; a console does not help (a background-shell compile that crashed at 00:16 worked 3 of 3 at 12:00). So the GOLD lane retries instead: the live / forward terminal start is checked and tried 3 times 30 s apart (`fx/gold/live.py` `START_TRIES`), and a tester terminal that ends within 30 s without a summary is not counted and runs once more after 60 s (`fx/gold/tester.py` `TERMINAL_CRASH_S`). Since 2026-12-24 the worker also starts the forward host's and every collecting bridge's terminal (xm_std_demo, which writes the calendar) when they do not run (`fx/gold/live.py` `ensure_other_terminals`; `gold.terminals_autostart: false` turns it off; bridges with `collect: false` are never started). A bridge with `collect: false` that is neither `engine.bridge` nor `lab.bridge` (and has no
`role`) gets no task, so a re-run no longer starts a terminal nothing reads (KIWAMI, stopped 2026-12-19). These
processes run with one BLAS thread and four DuckDB threads (`cli.RESIDENT_ENV`). `scripts\mem_watch.ps1` measures
every process (terminals labelled by folder); `fx engine-status` shows the engine process's memory. Not changed, for a
human decision with the measurements: "Max bars in chart" (Unlimited), M1 bars of the stock CFDs, stock CFDs in Market
Watch.

**Cause of the 0x80000004 crashes found (2026-12-24):** terminal64.exe and MetaEditor64.exe (builds 6363, 6410) die about
2 s after a start on one of the CPU's efficiency cores (i7-12700F), always at the same offset. Isolated copies:
performance cores 19 of 19 starts fine; efficiency cores 3 of 19; no choice (Windows picks) 3 of 19. Letting a started
terminal use every core afterwards is fine (9 of 9). So every start by our code runs inside `child.fast_cores()` (the
program inherits the performance cores). By hand: `cmd /c start "" /affinity FFFF C:\MT5\<name>\terminal64.exe /portable`.

Windows on the desktop (2026-12-24, human request): MT5 has no headless mode, so our code starts terminals minimised and
without focus (`child.background_window`; not hidden: a hidden terminal has no main window and the worker's graceful
restart closes it through that window; checked on a copy of terminal64.exe, a minimised one closes, one with an open
dialog does not). The GOLD worker and the research tasks start `botterterw.exe`, which runs the command in a hidden
console (`child.run_hidden`; output in `logs\<command>.console.log`, the exit code is kept). `conhost.exe --headless`
returns 0 when the command fails, so it is not used. The tasks still need a signed-in user.

## Caveats and things to verify in stage 1
- **Server clock rule**: `ny_close` (New York + 7 h) is the usual broker convention; XM's is not verified. `fx check`
  confirms today's offset; the weeks where US and EU DST differ (March, Oct/Nov) decide between ny_close and eet:
  compare fx_bars H1 with fx_duka H1 across them in stage 2. **Settled 2026-12-23: XM follows the EU (`eet`)** (GOLD# M1
  2024-2026: open 00:00 - 22:58 server time in those weeks, US releases one hour earlier). The GOLD lane uses eet
  (`gold.server_time`). To do before the FX domain resumes: set `server_time: eet` and convert the stored fx_bars /
  fx_quotes of those weeks (now one hour early in UTC).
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
- Calendar: the MQL5 service was written without a compiler on the development PC. The first compile on the
  operating PC is its first test. Check also that MT5's calendar times are the server clock, as MQL5's documentation
  says (the NFP check in setup step 7).

## Commands
`botterter fx bridge <name> | collect | backfill [--bridge B] [--tf M1,H1] [--days N] [--symbols ..] | status |
check [--bridge B] | symbols | demo-test [SYMBOL] [--bridge B] | duka [--tf H1,M1] [--instruments ..] [--start ..] |
engine [--once] [--resume] [--lane lab] | engine-status [--lane lab] | lab | sweep |
backtest strategies/fx/<name>.py [--dry-run]`;
`botterter agent run|history|review --domain fx`
