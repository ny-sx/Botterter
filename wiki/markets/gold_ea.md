# GOLD EA lane (MT5 / XM KIWAMI極) — design

Human decisions 2026-12-20. A lane of the FX domain for **GOLD only**: daily research finds EA ideas → MT5's strategy
tester judges them on XM's real ticks (automatically; when it cannot run, a human is asked) → a demo account runs the
passes forward → a human approves a live candidate (Discord or the GOLD app) → the worker builds it into the live host
on the real account (since 2026-12-22; before, a human loaded each build). It overrides "No MQL5 expert advisors" in
`wiki/markets/mt5.md` for GOLD only; the Python engine, the demo lab, the FX gate and the sweep are unchanged.

## Why an EA lane, why GOLD
- The human has traded GOLD by hand for years and can comment on results; GOLD's spread is small against its
  volatility (median spread 0.63 bps on KIWAMI, 1.38 bps on Standard), which suits scalping EAs.
- MT5's tester with "every tick based on real ticks" replays XM's recorded ticks one by one with the spread of each
  moment: a module cannot see the future, and the cost is the real one. That is the validator the earlier "nothing
  could validate LLM-written MQL5" concern lacked.

## Decisions
| | |
|---|---|
| account type | KIWAMI極 for the tester, the forward demo and live |
| style | M1 .. M15 scalping to day trading; a stop and a target on every order; closed before the daily break and the weekend, except a module whose header says `OVERNIGHT: yes`, which keeps its position over weekday nights ("Overnight modules" below); H1 .. D1 as filters |
| research | its own run `botterter agent run --domain gold` (01:00 / 13:00 / 19:00 since 2026-12-21; 2026-12-26 and 12-27 also 05:00 / 09:00 / 16:00; back to the three on 2026-12-27, human decision: the extra triggers of the task `botterter-agent-gold` were removed), prompt `agents/prompts/research_gold.md`, 日報 `reports/fx_gold/daily/`, Discord `DISCORD_CHANNEL_GOLD` / `DISCORD_CHANNEL_GOLD_STRATEGY`; every research tester run → `DISCORD_CHANNEL_GOLD_BACKTEST` (human request 2026-12-20); after each 日報 the forward demo's trades and P&L per strategy → `DISCORD_CHANNEL_GOLD_FORWARD`, gate results and manual gate jobs → `DISCORD_CHANNEL_GOLD_GATE` (else the GOLD channel) (human requests 2026-12-23; written by the research wrapper to `state/fx/gold/forward_status/`, not to `reports/`: research runs do not see forward P&L) |
| comments | the human writes or replies in the GOLD channel; the bot stores admins' messages (`state/fx/gold/comments.sqlite`, insert-only), screenshots under `reports/fx_gold/comments/att/`; the next GOLD run must answer every open comment |
| forward | one **host EA** on a KIWAMI demo account (¥3,000,000 since 2026-12-23, ¥100,000 before), attached once by the human; gate passes are added and it is recompiled automatically, but the running terminal does not reload it (found 2026-12-22): since 2026-12-22 (human request, `gold.forward.restart`) the worker's "host load" step restarts the forward demo terminal once per build the EA has not loaded (closed like its close button, started again; the chart comes back with the new build), since 2026-12-23 only once the host is flat (a position adopted after a restart is logged without its stop distance, R = 0; at most 6 h of waiting). The daily evaluation counts the entry day too, with what closed after the entry (human decision 2026-12-23), and keeps logged trades without a stop distance out of R and those without a signal price out of the entry cost; 30 min after that restart it alerts on the GOLD channel and the human attaches GoldHostFwd again |
| live | capital ¥300,000 (human decision 2026-12-23, was ¥100,000: at 0.01 lots a trade risked ¥632-1,769 in the forward, so the live trial's 1 % cap of that day would have skipped ~5 of 7 trades at ¥100,000); (human decision 2026-12-24) 1 % of the balance at the stop, and 0.01 lot where the balance is too small for that, never a skip (**Lots** under "Live" below); (human decision 2026-12-22) one host EA `GoldHostLive` on a portable terminal of the real KIWAMI account (`gold.live.terminal`), attached once by the human; approvals on `DISCORD_CHANNEL_GOLD_APPROVALS` go in automatically (`fx/gold/live.py`). Python never sends an order and never connects to the real account. Since 2026-12-23 the worker's first step starts the live terminal (/portable) when it is not running after a reboot / logon or a crash (`gold.live.autostart`; the worker itself runs only after a logon) and ops posts it |

## Pieces
```
strategies/gold/gold_<idea>.mqh   one class : CGoldSignal (agent-written; lint: src/botterter/fx/gold/mql.py)
mql5/Include/Botterter/Gold/      Framework / Context / News / Risk (human-owned, protected)
config/fx_gold_risk_limits.yaml   money rules (human-only) -> GoldRiskLimits.mqh (#define + hash) in every build
mql5/Experts/Botterter/Gold/      GoldTest.mq5.tmpl (one module, tester) / GoldHost.mq5.tmpl (many modules, forward / live)
botterter fx gold test            one tester run (research: end cut at the holdout; 10 per run, 6 per version)
botterter fx gold gate            the one gate run of a file version -> queued -> the worker
botterter fx gold worker          (operating PC, every 15 min) journal scan -> taints, gate jobs, forward host, evaluation
botterter fx gold replace a:b     (operating PC, a human's decision) the waiting module b runs in the forward host instead of a
botterter fx gold exclude <pos>   (operating PC, a human's decision) a forward trade that the kill switch closed does not count
botterter fx gold bundle          (operating PC, read-only) the frozen bundle's score, a result only from its look dates on (`bundle_v1.md`)
botterter fx gold live --rehearse (operating PC, a human) the live lane on a demo account (`gold_live_runbook.md`); --off ends it
state/fx/gold/                    registry.sqlite (records), runs/ (raw tester logs, holdout included: hidden from agents),
                                  modules/ (pinned gated files), manual/ (manual test packages), live/ (live builds)
reports/fx_gold/                  gate/ (reports + the exact gated files), tests/, daily/, profile.md, forward.md, comments.md
```

## The framework (what a module never does itself)
- **Sizing**: lots = risk % × balance × conviction ÷ (stop distance × value of 1 lot per price unit); half to one minimum
  lot → the minimum lot; below half of it → the minimum lot on both hosts (the forward demo and, since 2026-12-24, live:
  **Lots** below), a skip in the tester; capped by `max_lots` and the open-risk cap (not on the forward demo). In the
  tester: fixed lots (`gold.tester.fixed_lots`) so every grid point and window is comparable; results are also given in R.
- **Orders**: market orders with server-side stop and target, magic 78000 + id (the tester: 78000; forward: 78000 + its
  forward slot), comment `bg:<name>`, filling mode fallback. On charts (since 2026-12-24) entries are sent without
  waiting for the server's answer (`OrderSendAsync`; the answer comes to `Transaction`, a refused order is sent once
  more when that can help, else logged as the skip `order_failed`) and the modules without a position are worked first:
  with several modules on one tick the 2nd and 3rd order had filled ~0.3 worse than the 1st (20 fills). The tester
  keeps the waiting call.
- **Spread guard**: no entry when the spread is above `spread_guard_max_points` or `spread_guard_mult` × the recent median.
- **US releases**: importance ≥ `news_min_importance`, `news_before_min` / `news_after_min`: no new entries and positions
  closed when the window starts. (2026-12-22, human decision) The major releases — event codes starting with
  `news_major_codes` (nonfarm-payrolls, consumer-price-index*, fed-interest-rate-decision, fomc-press-conference) —
  block from `news_major_before_min` (30) before to `news_major_after_min` (60) after. On a chart a calendar that could
  not be read for `news_calendar_stale_min` (6 h) blocks new entries (fails closed; before, the rule switched off).
  (2026-12-24, human decision) `news_extra_codes` names releases that count at any importance, with the normal window:
  the FOMC minutes are only 2 in the calendar, and gold's range in the 30 min after them was 1.9 x the usual one (2024 -
  2025; PPI is similar; ECB / BoJ / BoE decisions 1.0 .. 1.25 x: left out). The key is optional; the tester, the forward
  demo and the live account follow the same list, and passed modules are not gated again for it.
  The tester reads `Common\Files\botterter_gold_news.tsv` (written by botterter before each run from `fx_calendar`
  with each release's own server time and its event code; the calendar export uses one offset for every row); charts
  use `CalendarValueHistory`.
- **Clock**: flat `eod_flat_min` before the daily break, no entries `no_entry_before_close_min` before it or
  `open_quiet_min` after the open, flat on Friday from `friday_flat_hour`, `max_hold_min` per trade.
- **Loss limits**: per module per day, per account per day (not on the forward demo since 2026-12-24), the account
  stop (from the start balance, kept in a file so a recompile does not reset it). Since 2026-12-22 a reload on a chart rebuilds today's losses from the deal
  history. Live builds only (human decision 2026-12-22): the week (−8 %), the month (−15 %), the balance peak (−20 %)
  and the start balance (80 %, `live_account_stop_pct`) **halt** the live host: `botterter_gold\halt_<login>.txt`,
  every position closed, no entry until a human presses 再開 (Discord, app) or runs `fx gold resume`; the measurements
  start again from the resume. (2026-12-25) A position closed by hand (phone, web) counts in its module's day and
  trial too: that deal has the magic number 0, so it goes to the module that opened the position (`Opener` in the EA,
  `fetch_deals` in Python).
- **Kill switch**: `Common\Files\botterter_gold_kill` (`botterter fx gold kill`) → close everything and stop; live
  builds also read `botterter_gold_kill_live` (`fx gold kill --live`, Discord 本番を全停止: the live account only). Checked every 5 s on ticks and, since 2026-12-20, on a 5 s timer too (a quiet or closed market sends no ticks; found in handoff Step 7-5).
  Discord's `/kill` is Hyperliquid's and never reaches GOLD; `/gold_stop` does (2026-12-24).
- **Control file** (live builds, human decision 2026-12-24; `Control.mqh`): `botterter_gold\control_live.txt`, read every
  5 s, with or without ticks: `pause=1` no new trade, `window=<from>-<to>` closed and no new trade inside, `stop=<magic>`
  one module closed and stopped. Only a complete file (`end=1`) changes something; a restart reads it again. The host
  answers with its number (`control=`) in the status file.
- **Real accounts refused** unless the build defines `BOTTERTER_GOLD_LIVE` (only the live builds do, only for approved
  versions). A host (live, and since 2026-12-24 the forward one) closes positions with a GOLD-lane magic that none of
  its modules owns (a module dropped from the build).
- **Status file** (charts, 2026-12-22): `botterter_gold\status_<login>.txt` every 30 s (on the timer, so also without
  ticks): build, login, demo / real, algo trading switches, balance, equity, day / week / month, peak, halts, calendar
  state, the next release window. The ops service alerts on it. Live builds (2026-12-24) also list the open positions and
  what was set on Discord, and write it at once when a position, a stop or the connection changes. (2026-12-25) Their
  week and month come from the deal history also while the host is stopped and before the first tick after a start (a
  closed market), and the calendar is read on while it is stopped; before, they stood still or at 0 then.
- **Logs**: `Common\Files\botterter_gold\<run>.csv` (one row per closed trade: signal bid / ask, fill, stop, target,
  reason, profit, R), `<run>_daily.csv` (ticks per server day: the real-tick quality) and `<run>_summary.csv`
  (hashes, skip counts, the tester's own net and trade count for reconciliation).

- (2026-12-24) **Market closed (10018):** the framework sends no order and no stop change for `BG_CLOSED_WAIT_S` (60 s) after a "market closed" refusal, and a failed trailing-stop change waits `BG_RETRY_S` like a failed close. Before, an overnight module's trailing stop asked once a tick over the daily break (5,768 refused requests in one tester run); on a real account that is a stream of requests to the broker.

- (2026-12-24) **Terminals the lane needs:** the worker (every 15 min) starts the live, the forward and the collector's terminal (the calendar source) again when one does not run, 3 tries 30 s apart, NOTICE / FAILED to Discord (`ensure_live_terminal`, `ensure_other_terminals`).

**To do with the next change of the framework (found 2026-12-29, put off on purpose, no code changed):** the last bar before a holiday counts as "just closed" at the first tick after it, and `Work` in `Framework.mqh` does not look at the bar's age, so a module can enter on that old signal. It happens only when the last bar opened 02:00 .. 21:59 (server) **and** the market opens again after 01:20 (a 01:00 open is covered by `open_quiet_min`): 2024-12-26, 2025-01-02, 2025-12-26, 2026-01-02 since 2024. Not expected on 2027-01-04 (when the holiday was a Friday, the market opened on Monday 01:00). Of the 12 forward modules it can hit 9: gold_bb_reentry, gold_h1_bb_follow_h, gold_kama_vol, gold_level_break_hv, gold_level_break_vol_be75, gold_lowvol_fade, gold_psar_vol, gold_slow_pool, gold_week_stretch (not gold_asia_follow, gold_asia_impulse, gold_round_asia). Fix: no `OnBar` signal when the bar closed more than 10 minutes ago. It changes the framework hash, so the demo host is built again: do it together with another change, with the human's OK. Details: [gold_night_long](../fx_gold/gold_night_long.md).

## The gate (`fx/gold/gate.py`, values in `config/fx.yaml` `gold.gate`)
Every grid point on XM's real ticks from `gold.history.from` (2025-01-01) to the gate day, fixed lots, 250 ms. The newest
90 days are the holdout (`gold.holdout_days`; 365 until 2026-12-21). Walk-forward on daily P&L before it: 1 + 6 chunks,
each test window traded with the point whose daily Sharpe was best before it. Checks: out-of-sample net > 0; still > 0
with one more spread per trade; ≥ 4 of 6 windows positive; ≥ 200 out-of-sample trades; DSR ≥ 0.5 with N = grid +
every other gate trial of the lane (since 2026-12-24; before: of the FAMILY + earlier versions of the file); the holdout
> 0 with ≥ 50 trades at the point chosen before it; ≥ 95 % real-tick days (else `history`); the trade logs match the
tester's own figures. A version whose file was run in the tester outside botterter's records (the journal scan) is
tainted and refused. (2026-12-25) A run that botterter started and that a reboot cut off is no such run: it is recorded
as `aborted` from the note in its folder (`started.json`) and counts as a test. What the journals gave is kept in
`state/fx/gold/journal_cache.json`, so only the files that changed are read.
**Until 2026-12-21 a pass needed all of them. Since then (human decision: weigh the recent past, send more modules to the
forward demo)** it needs only `gold.gate.required`: the newest 2 walk-forward windows positive in sum (`recent_windows`), still positive with
one more spread (`recent_costs_stressed`), the holdout positive with ≥ 50 trades (since 2026-12-24 also with fewer:
"Old years" below), real-tick quality and matching logs. The whole walk-forward, ≥ 4 of 6 windows, ≥ 200 trades and the DSR are still computed and shown in the report
("shown only"), not required. Reason: gold's volatility in 2026 is several times 2024's, so rules that work now
often lost in calm 2024 (gold_level_break_hv: 2024H2 −6.3 R, 2026H1 +42.8 R). Live candidacy is the forward
lane's confirmation (since 2026-12-22; before, an e-value rule) and the live trial after it.
A gate run that stops without the framework's logs (a ~10 s tester flake; jobs 4 and 5 on 2026-12-21 failed so,
never evaluated) is run again by the next worker run, up to 3 times a job, before it fails the version (2026-12-22).
When the tester cannot run (not installed, MetaEditor gives no result, two timeouts), the job becomes manual: a
package under `state/fx/gold/manual/<job>/` and a request on the GOLD channel; `botterter fx gold import <job>`.

### Old years: 2015-08 .. 2023-12 (human decision 2026-12-24, `fx/gold/old_years.py`)
- **Why**: a review of the research ran the forward modules unchanged on XM's M1 bars of these years, which no research
  run had seen. Most made nothing there; following a move of several days made money in most years, and the gate's 50
  trades in 90 days kept exactly those ideas out (`wiki/fx_gold/old_years_20261224.md`).
- **Data**: `fx_gold_m1_old` (data/fx_gold_m1_old/<YYYY-MM>.parquet), read once by the worker like `fx_gold_m1`. Research
  sees it up to 2020; 2021-2023 are hidden (`GOLD_OLD_HIDDEN_FROM` in `data/query.py`) and stay out of reports/ and the wiki.
- **Day bars among the minutes**: until 2018-04-04 the history holds 658 "minutes" at 00:00 server time with the range, the
  volume and the close of the whole day that begins there. The view leaves them out (`GOLD_OLD_MAX_TICKS`). The tester
  cannot: it would trade on the day's close in advance, and on 2017-02-02 it stalls with 5 to 6 GB of memory (seen with two
  modules). So the tester starts at **2018-07-01**; Python uses the bars from 2015-08.
- **Cost**: the recorded spread is 0 until mid-2018, and gold moved a fraction of what it moves now. Python charges a share of
  the range (`COST_SHARE`: 0.0394 x the mean true range of the last 480 M15 bars, 0.30 USD at the median since 2025). A
  tester run gets its recorded spread back and pays the share of the stop that a round trip costs in the module's own gate
  log before the holdout.
- **Tester**: MT5 replays the bars themselves (`Model=1`, 1 minute OHLC; real ticks begin in 2024), recorded in
  `tester_runs` with kind `old`, deposit 3,000,000 JPY at the usual fixed 0.01 lots, so that no account stop ends the run;
  2018-07 .. 2023-12 takes about a minute.
- **Gate**: a module with 15 .. 49 holdout trades (`gold.gate.slow_holdout_min_trades`) whose other checks pass is run once at
  the chosen point and passes when 2021-2023 are above 0 over at least 50 trades (`slow_old_min_trades`). No result after 6
  tries is a fail. From 50 holdout trades on nothing changed.
- **Existing and fast passes**: the worker runs each once, live candidates first (`old_years` in `forward_events`, no change
  of status); `reports/fx_gold/old_years.md` lists them, and the question 本番に昇格 shows the figures. To weigh, no condition.

### Data now: rolling holdout (human decision 2026-12-21)
- The holdout is the newest 90 days before the gate day (`gold.holdout_days: 90`, `xm_real_from: null`); research
  tests and Python's GOLD data end at today's holdout start (90 days before today), so research now sees the
  high-volatility months after 2026-07-13 up to then. Gate jobs started before the change keep the holdout they
  stored (job 3: from 2026-07-13). The 2026-07-13 .. 2026-09 days were earlier gates' holdout; research had seen
  only their pass / fail, a small leak the human accepted.

### Plan A (human decision 2026-12-20 21:10) — XM's own real ticks for everything
- GOLD# real ticks from 2025-01-01: walk-forward on the days before 2026-07-13, holdout 2026-07-13 .. the gate day;
  research tests end at 2026-07-13 (`gold.history.source: xm`, `from`, `xm_real_from`; `gold.tester.history_from`
  2024-01-01 is the earliest test day). Reason: XM serves them back to 2024-01 (correction below), and the human
  wanted only the last one to two years (until 2026-12-24: "Old years" above). Plan 1 below is superseded; its code stays (`source: dukascopy`).
- `fx_gold_m1` (2026-12-20): XM KIWAMI's GOLD# M1 bars since 2024 (data/fx_gold_m1/<YYYY-MM>.parquet). A terminal
  hands Python only "Max bars in chart" bars (100,000 = ~70 days of M1), so the worker step "m1 bars" starts the
  tester terminal with a startup config raising MaxBars for that session (common.ini unchanged), reads month by
  month and stops it; once a day, under the tester lock, only when the terminal is closed and memory is free.
- Python's data in GOLD research runs (human decision 2026-12-20, "gold-python-data-cutoff" (b)): `fx_gold_m1`, `fx_duka` XAUUSD
  and `fx_calendar` end where the holdout starts (2026-07-13 00:00 UTC − 3 h), like the tester, instead of at the
  365-day bulk cut; other instruments keep the bulk cut (`BOTTERTER_GOLD_CUTOFF_MS`, `data/query.py`).

### Superseded: Dukascopy for the walk-forward, XM for the holdout (plan 1, human decisions 2026-12-20)
- Found on the operating PC (handoff Step 5, 2026-12-20): XM serves GOLD# real ticks to the tester only from
  **2026-07-13** (tester journal "GOLD# : real ticks begin from 2026.07.13"; ticks files 202607 .. 202612, ~190 MB,
  backed up to `data/fx_gold_ticks/xm_kiwami/`). Before that MT5 silently replays ticks generated from M1 bars, about
  as many per day as real ones (2025 median ~250k vs ~350k real), so the old tick-count rule called 2020 .. 2025
  "100 % real". Fixed: a day counts as real only from the run's "real ticks begin from" date (`tester.real_ticks_from`;
  probe 2020 .. 2026 → 6.4 %).
- The human: only the last one to two years of gold matter (its moves are much larger than before). So
  (`gold.history`, `fx/gold/history.py`): the walk-forward runs on **GOLD_DK**, a tester custom symbol of Dukascopy
  XAUUSD real ticks 2025-01-01 .. 2026-07-12 (+ 14 days of warm-up before: the tester spends a symbol's first day
  as warm-up), times on the server clock, prices rounded outwards to 0.01, spread widened to at least KIWAMI's
  median of 23 points (Dukascopy's own when wider); contract, tick value, margin and sessions copied from GOLD#. The
  holdout is GOLD# on XM's own real ticks from 2026-07-13 to the gate day, at the point chosen on GOLD_DK. Research
  tests run on GOLD_DK only (end cut at 2026-07-13).
- The worker downloads Dukascopy slowly (one request per 3 s, ≤ 6 min per run; the datafeed blocked this PC's IP
  on 2026-12-20 after the daily H1 download) and imports finished days into the tester terminal with the [StartUp]
  script `mql5/Scripts/Botterter/Gold/GoldImportTicks.mq5`. The gate waits until every day is in. Status:
  `botterter fx gold history`. Dry run on the real terminal (2026-12-20, synthetic ticks from XM M1 bars into
  GOLD_DKTEST): import, tester run, journal and reconciliation OK.
- **Correction (2026-12-20 21:00)**: XM does serve older GOLD# real ticks. A tester run starting on 2025-07-01
  downloaded real ticks back to that date, and a probe over 2024-01 .. 2025-06 downloaded them back to **2024-01-02**
  (36 monthly files, ~1 GB). The probe that started in 2020 got none before 2026-07-13: MT5 seems to fall back when
  the window starts before the broker's tick history. Probe in windows of a year or two. Plan 1's premise ("XM keeps
  only 5 months") is therefore wrong; the human chose plan A (above).
- XM Standard's GOLD was probed too (2026-12-20, the tester terminal briefly on a Standard demo login): real ticks
  also begin on 2026-07-13, so XM's server keeps about five months whatever the account. The worker therefore keeps
  XM's own GOLD# tick files (`fx/gold/xm_ticks.py`, worker step `xm ticks`): settled `Bases/*/ticks/GOLD#/*.tkc` are
  copied to `data/fx_gold_ticks/xm_kiwami/` with SHA256SUMS, never shrunk or deleted, the current month again at
  most weekly, and the previous month is fetched by one ProbeOnly run when neither place has it. If XM drops July
  2026, the holdout's tick quality falls: using the kept files then (custom symbol or restore) is a human decision.
- Caveat: Dukascopy's feed is not XM's. Its ticks are real and its spreads at least KIWAMI's, so costs are
  conservative; the XM holdout is the check that the edge exists on XM's own prices.

## Forward (`fx/gold/forward.py`, `gold.forward`)
The host runs the gate passes (30 slots since 2026-12-24, see "Strong passes enter at once" below; was 10), each pinned
to its file and the parameters chosen before the holdout, on the
`xm_gold_fwd` demo account (bridge role `ea_host`: the engine and the lab may not use it). Daily, on complete server
days: P&L from the account's deals (bridge `POST /deals`, read only) ÷ the balance at the day's start → e(edge)
(`self_scaled_e`); e(R per trade below half the gate's); entry cost vs the tester's. **Live candidate (pre-registered;
human decision 2026-12-22: the forward confirms the gate instead of proving the edge again)**: the business days and closes
of its evidence tier (below), cost ≤ 1.5 × the tester's, drawdown in R within the gate's out-of-sample maximum, e(far below
the backtest) < 5, the forward's own net in R > 0 (added the same day: e(far below) measures against the gate's R per
trade, which the recent-weighted gate lets be ≤ 0, e.g. gold_lowvol_fade −0.02 R), unseen t ≥ 1.5 ("The evidence behind a
live candidate" below) → one question on the GOLD approvals channel (本番に昇格 / 見送り, admins; the GOLD channel when it is
not set). **Removed**: drawdown in R beyond 2 × the gate's, e(far below) ≥ 20, while every slot is taken its own net in
R ≤ 0 after 20 business days (`early_remove_days`), no candidacy after 364 days (since 2026-12-28; 120, a slow pass 180, before), a 見送り, an independent
reviewer's reject, a strong pass that takes its slot, or a human's replacement by a waiting version
(`fx gold replace <old>:<new>`, since 2026-12-24: the new one gets the free slot first and starts its own forward record;
answering the question on Discord does not run it, a human runs the command).

### Looks, free slots, slow passes, 3 live modules (human decisions 2026-12-25, after the overall review)
- **A look every 10 business days** (`look_every_days`, `look_due`): a version is judged when it has the business days of its
  tier and then every 10. Before, every morning: a module without an edge got a new chance each day. A look that falls on a
  day without an evaluation (the PC was off) is made up for; the business day of the last one judged is `look_day` in
  `forward_state.json`, so a version whose tier changes keeps its ten days between two looks.
- **unseen t ≥ 1.5** (was 1.0).
- **No early removal while slots are free**: the rule of 2026-12-23 was made for 10 slots; with 11 of 30 taken it only threw
  out good modules after four bad weeks.
- Simulated together on the trades of the gate's passes before the holdout: of the modules as good as their backtest 60 %
  become a candidate (before: 56 %), of those with half of it 41 % (44 %), of those without an edge 21 % (31 %).
- **Slow passes** (the gate's `slow`: 15 .. 49 holdout trades; `gold.forward.slow`, `rules_for`): at about 0.3 trades a day a
  weak one could never reach 60 closes in 120 days, a standard one 30 in about one case of ten. Theirs: 20 / 40 / 60 business
  days and 8 / 12 / 18 closes (strong / standard / weak), 180 days (364 since 2026-12-28), no early removal. Of the standard ones 45 % as good as
  their backtest become a candidate, 22 % without an edge.
- **At most 3 modules on the real account** (`gold.live.max_modules`; approved ones count): 本番に昇格 is refused for a
  fourth until a human takes one out. The cap on the open risk (3 %) counts a trade of 0.01 lot that risks more than 1 % as
  1 %, so the real open risk goes above it: at 300,000 JPY up to 10 % with 3 modules, 14 % with 5, 21 % with 11 in a year of
  the forward modules. Raise it when the balance has grown.

### Up to 52 weeks on the demo (human decision 2026-12-28)
- **Why**: a module with a real but ordinary edge (annual Sharpe 1) was mostly removed at day 120 before it could show it. Simulated
  per 1,000 ideas: candidates with an edge 95 → 156, without one 2.5 → 4.2, so the share of the good ones stays the same
  (`wiki/fx_gold/prereg_20261228_robust_gate.md`). Slots become free more slowly.
- **Rule**: `max_days` 364 calendar days for every version, also those on the demo that day. Looks (`look_days`): as before up to
  business day `late_from_days` (85, slow passes 130: about where the old limits were), then every `late_look_every_days` (20)
  from the last of those. Weak: 40, 50, 60, 70, 80, 100, 120 ... 240 (52 weeks are at most 260 business days). Nothing about the looks before the old limits changed.
- Every other candidate and removal rule is the same: unseen t, closes, cost, drawdown, removal at 2 × the drawdown.

**Left out of the record** (human request 2026-12-24, `fx/gold/excluded.py`): a forward trade that a human closed with the
kill switch, after `fx gold exclude <position id>`. Only the close reason `kill` is accepted: what the module, its stop or
a loss limit closed always counts. The status post shows the number and the money of these trades, and the account's
balance keeps them. First used for two positions closed for the switch to the 30-slot host (one of gold_asia_follow, one of
gold_bb_reentry).

### Strong passes enter at once (human decision 2026-12-24)
The human: 「強い戦略をどんどんfwdテストしていくべき」. With 10 slots, all taken (half of them by standard and weak passes), a
strong pass would have waited about four weeks. Now:
- **30 slots** (`gold.forward.max_modules`); versions approved for live or live keep running here without a slot.
- **Full host**: a strong pass enters at once and the weakest version leaves (`removed`, final): weak passes before
  standard ones, the lowest forward R of the last daily evaluation first; never a strong one or a live candidate.
  Standard and weak passes wait for a free slot (`plan_host`).
- **The demo's own limits** (`forward_*` in `config/fx_gold_risk_limits.yaml`; builds with `BOTTERTER_GOLD_FORWARD`):
  0.3 % risk a trade (was 1 %), 1.2 % daily loss per module (was 2 %), the minimum lot instead of a skip, no open-risk cap
  and no daily limit of the account. Simulated with the framework's rules on the gate trades of 2026-01 .. 09-21 (30
  modules, 11 of them doubled): the old limits stop 41 % of the entries, 0.3 % with the shared limits 6 %, the new rules
  none (0 of 7,368); the worst day −8 % of the balance. The 50 % account stop stays. R and every rule in R are unchanged.
- **Checked in the tester on real ticks (2026-12-24)**: the 10 forward modules in one host, 2026-08-03 .. 08-13: all 134
  entries of their gate runs. 19 modules in the worst week for the old limits (2026-03-16 .. 19): no entry stopped by a
  limit (old rules: 20), and the same 83 entries when the modules run in two halves. Refused, requoted and unanswered
  entries were played through with a patched copy. The gate is unchanged: three modules alone under the gate's wrapper
  gave the same trades as before the change in every column (7, 36 and 49 trades).
- **Improved versions run beside the old one**, without a question. On the **real account** only one of the versions that
  make the same trades: at least half of the entries (`gold.live.same_trades_max`) on the same side within 15 min, the
  larger share of the two, on the forward demo since both entered (`same_as` in `fx/gold/forward.py`). The promotion
  question names them, and 本番に昇格 is refused while the other one is approved or live (このモジュールを外す first).
- **The gate first gets the modules that look strong**, since 2026-12-25 those with the highest expected DSR
  (`tier_preview` in `fx/gold/gate.py`, also printed by `fx gold test` for a test over the whole visible history): the
  gate's windows, deflated Sharpe and trial count on one parameter point.
  On the 21 modules gated until then it gave the gate's tier for 16; the other five were near a border.
- A new build waits at most 6 h for a flat host, counted from the oldest build the EA has not loaded (`waiting_since`).

Why the rule changed (2026-12-22, simulated with the gate's numbers of the two passes, 4,000 paths): with the old rule
(e ≥ 20 on daily returns, ≥ 50 closes) gold_level_break_vol at its backtest's strength (+0.14 R a trade, 1.5 trades a
day) needed a median ~283 business days and became a candidate before the 120-day removal in only 13 % of paths
(gold_level_break_hv 7 %); a module with no edge passed in ~1-2 %. Lowering the closes or e ≥ 10 hardly helped
(14 %, 21 %). The confirmation lets through most modules with no edge that slipped past the (recent-weighted) gate
too: 30 closes cannot tell +0.14 R from 0. That is what the live trial is for.

### Overnight modules (2026-12-23, human decision)
- XM sets no holding limit on the swap-free KIWAMI GOLD# (checked by the human). A module whose header says `OVERNIGHT: yes` keeps its position over the weekday daily break, up to `overnight_max_hold_min` (4,320 = 3 days; human-only limit, 0 = none may). The framework still closes it on Friday from `friday_flat_hour`, at the weekend, on the days in `early_closes` (now also the Thursdays before Good Friday: a normal close, then 3 days closed) and when a US release window starts. Intraday modules are unchanged.
- Why: the 2026-12-23 probe of gold_level_break_vol's entries held over weekday nights with a 2.5 ATR trailing stop made about +206 R (PF 1.43) against +156 R closed before the break (Python, M1, visible data); weekday daily-break gaps are small (99th percentile 1.3 H1 ATR) and the spread at 01:00-01:09 server is about 1.4x the day's median. To be confirmed in the tester (overnight modules are new module names).

### Machine screen (2026-12-23, human request)
- `botterter fx gold screen` (`src/botterter/fx/gold/screen.py`): every trigger x filter x exit of `strategies/gold/screen_spec.yaml` (12 triggers x 108 filter combinations x 4 exits = 5,184) simulated in Python on XM GOLD# M1 bars, only before the gate's holdout (also on the operating PC) and the research cut. The newest 3 months of that data are the screen's own check part (shown, not used to rank). The simulation is `research/gold_lib.simulate` vectorised (a test checks it trade by trade against the loop); about 30 s and a few hundred MB, in a child process.
- Report `reports/fx_gold/screen/<day>.md`: the over-selection guide (combinations beating 90 % of same-size placebo draws from bars that pass the same filters, against the number chance gives), **new leads** (< 30 % of trades shared with the forward-module references in the spec and with better leads) and variants of the forward modules; `<day>.csv` holds every combination.
- The worker runs it once a day (not during a gold research run; one try a day, a failure is posted). A lead is not evidence: M1 bars flatter tight stops and far targets (the 2026-12-23 exit study), so a lead becomes a module, a tester run before the holdout and the gate.
- First run (2026-12-23, data to 2026-09-23): the screen found gold_level_break_vol again (same rule +159 R in the fit part, daily correlation 1.00 with the reference), 284 candidates, 27 new leads; the check part (2026-06-25 .. 09-23) is weak for breakouts in general (39 % of all evaluated combinations positive).

### Evidence tiers (human decision 2026-12-23, after an interactive review of the lane)
The recent-weighted gate passed three modules whose whole walk-forward lost (gold_bb_reentry −0.0 R / DSR 0.05,
gold_h1_bb_follow −19,513 JPY / DSR 0.01, gold_lowvol_fade −12.7 R / DSR 0.01), and the confirmation above (positive R
after 30 closes) lets roughly half of the modules without an edge through. So the gate's own evidence now sets the
forward length (`evidence_tier`, `tier_needs` in `fx/gold/forward.py`; keys `strong_*` / `weak_*` in `gold.forward`):

| tier | gate evidence | live candidacy after |
|---|---|---|
| strong | walk-forward out of sample > 0 in JPY and R, DSR ≥ 0.5, ≥ 4 of 6 windows positive | 10 business days, 20 closes |
| standard | the rest | 20 business days, 30 closes |
| weak | out of sample ≤ 0 in JPY or R, or DSR < 0.2 | 40 business days, 60 closes |

A slow pass needs 20 / 40 / 60 business days and 8 / 12 / 18 closes (since 2026-12-25, above). The other conditions are the
same for all. Waiting passes enter strongest first (tier, DSR, out-of-sample R), not in pass
order (since 2026-12-24 a strong one does not wait, see above). On 2026-12-23: gold_level_break_vol and gold_psar_vol strong, gold_level_break_hv standard (DSR 0.41), the three
above weak. Since 2026-12-25 (the research ideas count, below) gold_level_break_vol_be75 and gold_slow_pool are standard and
the other ten on the forward weak.

Same day: research runs must show that an idea beats the random H4-direction busy-bar baseline (+0.03 R a trade) and
overlaps the forward modules little before it gets a module (`research/gold_lib.py` `vs_placebo`, `overlap`), and the
holdout figures that research runs had copied from the old gate reports were removed from the wiki, the research log,
the 日報 and the reviews (commit 817bc14). How the baseline is judged changed on 2026-12-28:

### The research bar: stable instead of high (human decision 2026-12-28)
Until then an idea had to beat 90 % of the random draws over the whole data since 2024. A high result chosen among hundreds of
ideas is mostly luck: of 34,776 library rules the high but unstable ones made +0.001 R a trade in the next period, the stable
ones with a middling result +0.040 R (`wiki/fx_gold/prereg_20261228_robust_gate.md`, with its weak points). Now all of:
- at least 70 % of the draws over the whole data since 2024 (`vs_placebo`), and R above 0 in the newest 180 days (as before).
  200 draws with a fixed seed (`placebo(..., reps=200, seed=1)`), once per idea: with 20 the share moves by about 10 points by
  luck, with 200 by about 3 (21 s for gold_psar_vol);
- at least two thirds of the half years since 2024 above 0 (5 trades or more to count, at least 4 half years);
- 4 to 6 neighbouring settings, named before looking, each with one change: mean t since 2024 above 0.5. They are never
  chosen, so they are no ideas of their own and the DSR does not count them.

The last two are `robust` in `src/botterter/fx/gold/robust.py` (not in `research/`: a run cannot move its own bar). The machine
screen still lists its leads by 90 % of the draws, which only keeps the list of 5,184 combinations short: a lead meets the bar
above like any idea.

### How often the hidden days were used (human decision 2026-12-28)
With every version judged on the same hidden days a pass is a little more likely to be luck. The gate report therefore counts the
versions judged so far on a holdout that overlaps its own by at least half (`holdout_uses` in `fx/gold/registry.py`; a count, no
figures, no part of the pass rule). Looks outside the gate stand in `wiki/fx_gold/hidden_use.md`, one line each.

### The evidence behind a live candidate (human decision 2026-12-24, after a review of the way to live)
- **Why**: research chooses its ideas on all the days before the holdout, so a positive walk-forward says little about a
  new module; only the holdout and the forward are unseen. Simulated on the gate trades before the holdout (days drawn at
  random, so a guide only), a module without an edge passed "holdout > 0", then "forward R > 0", in 22 % of the paths, one
  as good as its backtest in 46 %.
- **unseen t** = (net R of the holdout + of the forward) / (the gate's SD of R x sqrt(trades)); a candidacy needs
  ≥ `min_unseen_t` (1.5 since 2026-12-25, 1.0 before), on top of every other condition. Since 2026-12-27 a version whose
  own t over 2021-2023 (`old_years.py`) is below `old_years_min_t` (1.0), or not measured yet, needs
  `min_unseen_t_recent` (2.0): simulated, that asks about 6 instead of 17 % of the weak passes without an edge and 18
  instead of 34 % of those with an annual Sharpe of 1 (`wiki/fx_gold/prereg_20261227_funnel.md`).
- **Ideas born from a look** (human decision 2026-12-29): a module whose header says `SEEN: yes` came from the demo's trades or
  from gold's market in the newest 90 days, so the holdout is no evidence for it. The gate is the same, but the holdout counts
  as 0 trades in its unseen t (`grade_passes` reads the mark from the pinned file), which is not known before its first
  trade on the demo. When to set the mark: `agents/rules/gold.md`. No version gated before that day has it.
- **Only trades the live account can take** (`live_risk`, at `gold.tester.deposit`) count for the closes, the R and
  unseen t of a candidacy. Since the lot rule of the same day (**Lots** under "Live" below) those are all trades of
  today's modules; before it, a trade whose minimum lot risked more than 1 % of 300,000 JPY did not count. Removal from
  the forward looks at every trade.
- **DSR**: N counts every gate trial of the lane and, since 2026-12-25 (human decision after an external review), every
  idea research tried, a line `- gold:` each in `wiki/hypotheses.md` (`research_ideas` in `fx/gold/gate.py`): 59 + 355 =
  414 that day. A module is the best of all of them, not only of the gate calls, and 60 to 120 ideas a day left the bar
  almost where it was. The number never falls below one counted before, because research writes that file. It decides the
  tier only, not the pass. The effect of that day: gold_level_break_vol_be75 (DSR 0.66 → 0.39) and gold_slow_pool (0.74 →
  0.46) strong → standard, gold_round_asia (0.42 → 0.12) and gold_psar_vol (0.25 → 0.08) standard → weak.
  - What a tier asks of the walk-forward's t, about: strong 2.3 at N = 59, 3.0 at 414, 3.3 at 1,000, 3.5 at 2,000; standard
    0.85 less. So most new passes are weak from now on (40 business days).
  - The count is a rough one: an idea that became a module counts twice, the variants inside a line and the combinations of
    the machine screen not at all. Between N = 310 and 2,700 these four keep the same tier.
- `grade_passes` (worker step `evidence`, before the host) grades each pass once from its recorded gate logs and writes a
  `regraded` record; `gate_results` is not changed. An ungraded pass cannot become a candidate. When something else
  counts as tried (`TRIALS`, last on 2026-12-25), every version is graded once more; what is tried later does not change a
  grading. When the live account begins to take other trades (`LIVE_RULE`), only the holdout trades are added up once more.
- The holdout's figures stay in `state/` and in the posts to the human; `forward.md` has neither them nor unseen t.

## Live (`fx/gold/live.py`, `gold.live`; human decision 2026-12-22: automatic management)
- **Setup (human, once; channels, heartbeat and secrets: `gold_live_runbook.md`)**: a portable MT5 at
  `C:/MT5/xm_gold_live` logged in to the real KIWAMI account (nothing else runs on that account), `botterter fx gold live` (builds `GoldHostLive`, also with no module), `GoldHostLive`
  on one GOLD# chart (any timeframe), algo trading on, DLLs off. `DISCORD_CHANNEL_GOLD_APPROVALS` in the secrets.
  Done 2026-12-22 (server XMTrading-MT5 3); the restart, the status file, kill and resume were checked
  on the real terminal with no module.
- **The terminal must be started with `/portable`**: without it MT5 keeps its data in
  `AppData\Roaming\MetaQuotes\Terminal\<hash>` and never sees the host built into `C:/MT5/xm_gold_live/MQL5`, and the
  restart (`/portable`) would open the portable data logged out (the first start on 2026-12-22 had no `/portable`).
  The worker builds nothing while the live terminal runs without it, and ops alerts (`live_portable`).
- **An account funded after the start** (balance 0 when the host started, as on 2026-12-22): the start balance and
  today's baselines are taken from the first balance after the deposit (`Funded()` in the framework), so the stops
  measure from the deposit without a reload.
- **Promotion**: 本番に昇格 on Discord or in the app (journaled by ops in
  `C:/ProgramData/botterter/gold_approvals.jsonl`, which only SYSTEM and Administrators can write, since 2026-12-25,
  before in `secrets/`: only such approvals count; since 2026-12-24 refused while a live version makes the same
  trades, since 2026-12-25 for a fourth module) → the worker (every 15 min) rebuilds `GoldHostLive` with every approved version (gate parameters,
  the forward magic) into the live terminal and recompiles. A running terminal does not reload a recompiled EA
  (found on the forward terminal 2026-12-22), so the worker then closes the live terminal gracefully and starts it
  again (`gold.live.restart`); its chart comes back with the new build. Ops alerts when the status file does not
  show the new build within 15 min. A build that adds a module waits while
  the live host holds a position (status file); a removal goes ahead. `live_entered` / `live_retired` in
  `forward_events`; statuses `approved` → `live` → `retired`.
- **Lots** (human decision 2026-12-24: 「通常の資産管理でエントリーできる場合は今までと同じルールで管理」「資金不足による
  エントリー拒否の場合のみ最小ロットである0.01でのエントリーを認める」): 1 % of the balance at the stop as before, at most 0.10
  lot. Where that is less than the minimum lot the entry goes in with 0.01 lot, whatever it risks (before: refused below
  half the minimum lot, and in the live trial whenever 0.01 lot risked more than 1 %). The open risk of all modules
  stays at most 3 %; such a trade counts as 1 % in it (`CapRisk`), or the cap would refuse it for the small balance
  after all. Checked on XM's real ticks (2026-08-10 .. 08-13, throwaway modules with stops of 4 .. 100 USD).
  The daily limits, the halts, the release windows and the spread guard are unchanged. A year (to 2026-09-24) of the ten
  forward modules at 300,000 JPY, M1 bars with costs (`research/gold_live_min_lot_20261224.py`), before → since:

  | live modules | entries refused for size | day −5 % | halts until 再開 | largest risk of one trade |
  |---:|---:|---:|---:|---:|
  | 1 | 32 → 0 | 0.0 → 0.3 | 0.0 → 0.3 | 1.9 → 5.2 % |
  | 3 | 57 → 0 | 0.8 → 2.5 | 1.1 → 2.3 | 2.0 → 5.9 % |
  | 5 | 71 → 0 | 3.7 → 6.3 | 3.2 → 5.0 | 2.0 → 5.7 % |
  | 10 | 96 → 0 | 16 → 19 | 9 → 11 | 2.0 → 4.5 % |

  Entries whose 0.01 lot risked more than 1 %: gold_asia_follow 80 %, gold_h1_bb_follow 40 %, gold_kama_vol 30 %,
  gold_bb_reentry, gold_psar_vol and gold_asia_impulse 21-23 %, gold_level_break_hv 16 %, gold_round_asia 14 %,
  gold_level_break_vol 10 %, gold_lowvol_fade 2 %. The largest were in January to March 2026 (up to 11 % for
  gold_asia_follow): there the account's day limit of 5 % closes the position before its stop.
- **Live trial** (human decision 2026-12-22, option A; `live_trial_*` in config/fx_gold_risk_limits.yaml): each
  module's first 30 closes on the live account (counted from the account's deal history by magic, so a restart keeps
  them). If its net in them plus its open trade loses 10 % of the balance (human decision 2026-12-24, was 5 %; without
  its own trial trades), the host closes it and takes no new trade for it at once, and the worker retires it
  (`check_trials`, every cycle, from `trial=` in the status file). A finished trial is recorded once
  (`live_trial_passed`, posted). (2026-12-25) Its last close is judged like the others: when the trial is over, the host
  compares its net with the budget at the balance right after that close, from the account's deals (only while they add
  up to the balance), so a restart gives the same answer. Why not a smaller size: on
  ~100,000 JPY the minimum lot (0.01) already risks ~500-2,500 JPY a trade (median ~1,300-1,500, gate logs of the two
  passes), so 0.25 % (250 JPY) would skip almost every trade; even "1 %" is in fact the minimum lot almost always.
  Bad luck retires good modules too: of the stretches of 30 closes in the year above, 5 % of 300,000 JPY was lost in
  50 % (gold_asia_follow), 37 % (gold_h1_bb_follow), 35 % (gold_bb_reentry) and 8-17 % (the others), 10 % in 12, 0, 5
  and 0-1 %.
- **Removal** (human decision 2026-12-24, 標準; `live.decide_live`, `gold.live.remove_*`): from the first live close, on
  the host's own trade log. A version leaves when its total R falls from its best by 1.5 × the gate's largest drawdown
  or by 15 R, whichever is less (25 R instead of 15 for a version whose trades vary by 1.5 R or more in its gate run,
  see below); when its total R is negative at the 60th close or at every 20th after it; when e(far
  below the backtest) ≥ `gold.forward.remove_e_short`; when it left the forward demo; when its trial failed; when a human
  takes it out. Ops looks every 2 minutes and stops the module on the host at once (control file), the worker records
  it and builds the host without it (its live steps now run before the gate jobs). It comes back only through the gate.
  Simulated year at 300,000 JPY (the forward modules' gate results, real lot sizes): a module without an edge is still
  live after it in 4 % of the cases (55 % with the rule before, 2 × the gate's drawdown), its mean effect on the balance
  is −1.7 % (−4.8 %); 47 % of the good ones leave by bad luck (10 %). The live version keeps running on the forward demo:
  the difference over the same signals is the real account's fills (`demo_gap`).
  **25 R for wide trades** (human decision 2026-12-25; `remove_wide_sd_r`, `remove_wide_max_r`): today only
  gold_slow_pool (standard deviation 2.1 R a trade, the other passes 0.9-1.3; 19.5 R down in its own gate test). Its
  simulated year alone at 300,000 JPY (gate trades 2025-01 .. 2026-09-21, so in-sample): with 15 R it leaves in 76 % of
  the cases although it earns as tested, with 25 R in 30 %; without an edge in 100 % and 95 %. The price: the worst
  tenth of the years without an edge loses 12 % of the balance (10 %), and an account halt comes in 20 % of the years as
  tested (9 %). Table: `../fx_gold/external_review_20261225.md`.
- **Account halts by the number of live modules** (`HALTS_A_YEAR`, from the year under **Lots**, when all trade as
  backtested): 0.3 a year with 1, 1 with 2, 2 with 3, 5 with 5, 11 with 10. The question 本番に昇格 says so, with the risk
  of one trade at today's balance and the share of trades that go in with 0.01 lot above 1 %. Since 2026-12-25 it also
  gives buys and sells apart (`live.by_side`: the gate run before the holdout, and the forward), like the reports of a
  test and a gate: to weigh, no condition. A trend follower leans to the side the market went.
- **Discord** (2026-12-24): only 本番に昇格 / 見送り go to the approvals channel. The operations channel
  (`DISCORD_CHANNEL_GOLD_OPS`) has the panel (`ops/gold_panel.py`: 本番を全停止, 再開, 新規だけ止める, 今すぐ決済して休む,
  イベントを登録, モジュールを外す, MT5 を再起動; what holds the account is in `gold_holds.py`, a silent EA and the restart in
  `gold_faults.py`) and every alert of the real account; the results channel
  (`DISCORD_CHANNEL_GOLD_RESULTS`) the results. Unset = the GOLD channel. Every operation answers after at most 60 s
  whether the EA did it (`control.wait_effect`), else what is in the way and how to close by phone. The human's guide:
  `gold_live_runbook.md`. The manual channel (`DISCORD_CHANNEL_GOLD_MANUAL`) says what each GOLD channel is for and what
  can be done there (text: `ops/gold_manual.py`; ops posts it at its start and edits it there when it changed).
- **App** (2026-12-25, human request; `ops/gold_app/`, `gold_app` in `config/settings.yaml`): what the GOLD channels show,
  as the human's own app on their iPhone and PC. Tabs: 本番 (state, open questions, balance, operations, room, positions),
  成績 (results and trades), 戦略 (every strategy once, by the stage its furthest version has reached; its page says in
  Japanese what it is about, from `strategies/gold/details_ja.yaml`), フォワード (what the demo has to decide about and what
  is missing for a live candidacy; live versions run on the demo too, but are listed in 戦略 only), バックテスト (research
  tests and gates), 研究 (日報 and comments); all posts behind the bell. It runs inside ops on `127.0.0.1:8788`; `tailscale serve`
  gives it an https address for the human's own devices, never the internet. A device is registered with a code from
  Discord's `/gold_app` (10 minutes, admins). Notifications go by Web Push, encrypted for the device. Every event of ops
  goes to Discord first, then to the app (`fan.py`), and the screens use the functions behind the Discord posts, so both
  say the same. No emoji (`text.py` takes them out of the posts; human wish). Set-up, faults, off switch: runbook
  section 10.
- **Operations from the app** (`ops/gold_app/actions.py`, human decision 2026-12-25): the panel's functions, with
  `app:<device id>` where Discord's buttons record `discord:<user id>`. Stopping needs one press (the stop file is written
  before anything else can fail); what cannot be taken back is asked once more, and the press counts only for the question
  as it stands at that moment; whatever lets the account trade again, a promotion and a merge need the PIN (scrypt, 5
  wrong ones in a row lock it for 15 minutes and are told on Discord). The outcome goes to the page, to Discord, the inbox
  and the other devices. The EA alone sends orders, as before.
- **Alerts** (`ops/gold_watch.py`): the host's halts; a stale status file (> `stale_min`) with the reason (nobody is
  logged on after a reboot, or MT5 is down), algo trading off, disconnected for longer than ~2 minutes (MT5 drops for
  5-35 s about once a day), no calendar, a demo login; a position still open 2 minutes into a release window or a rest;
  the EA's next window more than an hour away from the collected calendar's. Each is told once, and once when it is over.
  (since 2026-12-26, human decision) A connection lost in XM's weekly maintenance is not told, for either host: Saturdays
  10:05-10:40 on the server's clock (17:05-17:40 JST, in summer 16:05-16:40); still lost after it, it is
  (`control.maintenance`).
- **Results** (`ops/gold_live_report.py`): after every server day (Friday's on Saturday morning), week and month:
  JPY, % and R, deposits and withdrawals apart, room to the limits, every module against its gate, costs, the demo's same
  signals, skips, operations, the next releases; `state/fx/gold/live_daily.jsonl`.
- **Heartbeat** (human decision 2026-12-24): ops calls `HEALTHCHECK_URL_GOLD` every 2 minutes while the live EA answers
  and is connected (or XM is in its weekly maintenance, since 2026-12-26); healthchecks.io tells the human when the
  calls stop. Nothing but the call is sent. No auto-logon and no remote desktop (human decision): after a
  reboot a human logs on, then the worker starts the terminals.
- **Rehearsal** (`fx/gold/rehearse.py`, `botterter fx gold live --rehearse`): the live code with every forward version on a
  demo account of its own, with a copy of the registry; required before the first deposit (checklist in the runbook).
- **Checked before the merge** (2026-12-24, real ticks). (1) Two gated modules in the tester with the framework before and
  after (`gold_bb_reentry` k=1.5, 2025-01/02, 121 trades; `gold_week_stretch` be=0, 2025-03/04, 38 trades): identical
  trades, daily ticks and skips. With `fomc-minutes` only the two trades in its windows changed (one closed at 20:45
  server time instead of 23:30, one not taken; both had won: 2,504 JPY less over the two months). (2) The live build
  itself in the tester, six modules with positions open (a copy of the framework that takes the tester for a chart, with
  file names of its own; the files written as `control.py` / `live.py` write them): 本番を全停止 and 再開, 新規だけ止める, a
  rest, registered events, a module taken out, a withdrawal while stopped, the PC-wide kill file, a position no module
  owns, one opened by hand (it stays), a half-written and a missing control file. Positions were closed 0.3-5.2 s after
  the file changed (at a registered event in the second it began), nothing was opened until it was lifted, only the
  module concerned was touched, and the withdrawal was not taken for a loss. All 41 positions open at the start of the 34 release windows of those weeks were closed
  within 1 s, none was opened inside one. With small limits the host halted itself 10 times: what was open closed in the
  same second, nothing opened until 再開, and a withdrawal and a deposit in between set nothing off; four modules used up
  their trial and took no trade after it, one passed at its 30th close. (3) The daily and weekly posts and the panel, made
  from the files that EA wrote on 19 days, add up to the yen, with the withdrawal and the deposit apart from the profit.
  **Not covered there, so for the rehearsal**: a restart with open positions, algo trading off, a lost connection, Discord
  itself.

## Open items for the human
- ~~The KIWAMI symbol name~~: `GOLD#` (2026-12-20).
- ~~The risk limits~~: accepted as proposed (2026-12-20; XM's GOLD break is 23:59 .. 01:00 server time).
- ~~The production location and monitoring~~: the operating PC, managed automatically (2026-12-22).

## Operations notes (2026-12-23)
- Positions adopted after a reload: the framework now takes the stop distance, lots and risk from the position itself
  (`Adopt`), so the host's log keeps its R (a stop already trailed to the profit side still gives no risk; Python keeps
  such rows out of R).
- Skipped entry signals are logged per module in `Common\Files\botterter_gold\skips_<login>.csv` (charts only). The
  forward evaluation counts them per module (`skips`, `skips_shared` = `open_risk` + `account_loss`, the skips that
  the other modules on the shared demo account caused and the tester never has; no new ones since 2026-12-24, when the
  demo lost its shared limits); `reports/fx_gold/forward.md` shows them. `lots` = smaller than the minimum lot;
  `no_price` (since 2026-12-25; `lots` before) = the terminal had no exchange rate to price the stop in JPY. Both hosts
  ask for that rate when they start and every 5 s, because a terminal without USDJPY in its Market Watch answers the
  first question wrongly: the first signal after a start was lost on the rehearsal's account.
- Ops watches the forward host's status file too (stale > 10 min, algo trading off, disconnected, no calendar, no
  exchange rate).
- A host that does not compile is a FAILED worker line (posted on the GOLD channel); the old build keeps running.
- **The tester terminal must be closed between runs** (2026-12-25): an open one holds up the gate, the research tests and
  the M1 bars. botterter closes every process of it after its own runs and sessions (`Launcher.close`), not only the one
  it started: MT5 opens itself again after an update, and the MetaTrader5 package opens one after a crash at start. Open
  for 2 hours without a test = a FAILED worker line, posted; it is not closed then, a human may be using it.
- Known limit (review 2026-12-25): what a module itself remembers of its open trade is lost when the terminal stops or
  restarts while the position is open. The stop and the target stay at XM and the framework's plan is kept
  (`pos_<login>_<magic>.txt`), but `gold_level_break_vol_be75`, `gold_h1_bb_follow_h` and `gold_slow_pool` (holds up to a
  day) forget that the price had already gone 75 % of the way to the target, so their break-even exit is off until it gets
  there again. Left as is: a change would be a new version with a new gate run. A new build waits for a flat host, so only
  a crash or a reboot can cause it.
- Backups (human decision 2026-12-23): the ops service copies state/ once a day (every *.sqlite through SQLite's
  backup API, *.json / *.jsonl, the pinned modules; not secrets/, state/agent_runs/, state/fx/gold/runs/) into
  `C:/botterter_backup/<YYYYMMDD>/` and keeps 14 days (`ops/backup.py`). Restore = stop the processes, copy the files
  back into state/.
- Windows Update: `NoAutoRebootWithLoggedOnUsers` is set (human, 2026-12-23), but
  [Microsoft's page](https://learn.microsoft.com/en-us/windows/deployment/update/waas-restart) asks for `AUOptions` = 4
  with it, which is not set: do not rely on it (checked 2026-12-25; no restart by itself in the 30 days before, although
  an update has been waiting for one since 2026-12-20). After a restart the research, the worker and the MT5 terminals
  stand still until someone logs on. Restart by hand on a weekend (GOLD is closed from Saturday ~07:00 to Monday ~08:00
  JST, in summer an hour earlier), and before an absence pause the updates after it.
- The Claude sign-in of this PC ends on a fixed day (`claude auth status`: `loginExpiresAt`; the human signed in
  again on 2026-12-25: 2027-01-22 JST, and the CLI says that it may end up to three days earlier). After it every research, reviewer and fixer run fails
  until a human runs `claude auth login` at the PC: look at it before an absence.

## Review 2026-12-23 (Opus 5.6) and its fixes
- **Release file 2 h early**: the calendar terminal started at 15:22:25 and exported the history 3 s later, before it knew
  the server's offset (times in UTC). Only gate job 17's second point (`gold_bb_reentry` k=1.5) ran on it; the chosen
  point did not. An export's offset now comes from its own US 08:30 releases, a calendar that fits none stops the tester.
- **Server clock**: XM follows EU summer time (`eet`), not New York + 7 h. In the ~4 weeks a year between the two changes
  the market closes at 23:00 server time, so the 23:40 flat rule never fired and positions crossed the daily break;
  releases were one hour off. The EA shifts its open, close and Friday hour by itself; `fx_gold_m1` was converted.
- **Early closes** (`early_closes`): 12-24 and 12-31 close at 20:00, US holidays at 19:55 / 21:25 / 21:40. Positions were
  held over them (e.g. -2.96 R from 2025-12-31 to 2026-01-02). 12 of the 15 evaluated gate runs held 1-7 trades overnight
  for one of these two reasons. Verdicts before 2026-12-23 stay as recorded.
- **Framework**: closes for the account's daily loss, the account stop and a failed trial are repeated until done; the
  open trade's plan (`botterter_gold\pos_<login>_<magic>.txt`) survives a reload, and a trade closed while the terminal was
  down is logged; an empty calendar counts as not read; a partial fill is a fill.
- **Builds**: a failed compile keeps the old `.ex5` and is reported as FAILED.
- **Gate**: JPY and R (above), deposit 300,000 JPY; full reports in `state/fx/gold/gate_reports/` (Discord), without holdout
  figures in `reports/fx_gold/gate/`.
- Known and left as is: a module without any edge still passes the recent-weighted gate about 1 time in 10 (rough
  simulation), and the six forward modules share the H4 trend filter, so their losses come together. The live trial and
  the account halts are what limits this.

## Review 2026-12-25 (the whole lane, for bugs) and its fixes
Read: the framework and its hosts, gate, tester driver, forward, live, Discord, the research wrapper, the 12 modules on the
demo, settings, rules and tests. No error in the order path, the lot sizes, the gate's verdicts or the account's loss
limits; the demo's 28 closes agree with XM's deal history. Sixteen defects, all fixed (branch `fix/gold-review-1225b`; each
has a test in `tests/test_fx_gold_review_1225b.py` that failed before its fix). Nothing traded on the real account yet.

| # | what was wrong | since the fix |
|---:|---|---|
| 1 | after an update of MT5 or a crash at its start another process of the tester terminal stayed open and held up the gate, the tests and the M1 bars; nothing said so | every process of it is closed; open for 2 h without a test = told |
| 2 | a position closed by hand did not count in its module's day limit and live trial | it goes to the module that opened it |
| 3 | a trial whose last close went beyond the budget passed | that close is judged, also after a restart |
| 4 | a resume lifted the kill switch before the old baselines were gone: after a withdrawal it could halt again at once | the baselines go first |
| 5 | a tester run cut off by a reboot tainted its version | recorded as `aborted`, counts as a test |
| 6 | the lint did not look at `#include` / `#define` inside the class: code past the framework would have passed (no module has any) | every `#` but the template's include is refused, and what the compiler may read in another way than the lint (a lone carriage return, invisible characters, a backslash at a line end); also IND_CUSTOM, MessageBox, signal, tester and calendar functions |
| 7 | `fx gold profile` run by a human took the holdout's 90 days into a report that research reads | cut where research data end, whoever runs it |
| 8 | the unattended fixer could change `excluded.py`, `cli.py` and `ops/gold_watch.py` | proposals only |
| 9 | a research run that began while the live host was compiled removed `live_entered` for good: the version was never judged for the removal | the lock is checked again before the records |
| 10 | a change of the evidence tier moved the next look (day 70 instead of 40) | the day of the last look is kept |
| 11 | the message of an automatic removal was lost when the control file could not be read | told, and the failure with it |
| 12 | a change of `GoldHost.mq5.tmpl` alone was never built | the template is part of the build hash |
| 13 | the worker read all tester journals every 15 minutes (330 MB, 5 s, growing) | only those that changed |
| 14 | `old_years.md` missed the results before a wait | written before the wait |
| 15 | a lock that was just being deleted gave an error instead of "busy" (9 of 13,300 under load) | tried again |
| 16 | the start time of a recorded test was its end | the driver notes it |

**Checked** (the EA on XM's real ticks). (1) Old and new framework with throwaway modules that use every kind of exit,
2026-07-13 .. 08-28: 607 trades by day, 437 with `OVERNIGHT: yes` (13 held over the daily break) and 275 with ten times the
lots (the day limit closed 5), all identical. (2) A renamed live build, 08-03 .. 08-07, every trade closed by hand at
−0.8 %: before, 15 of 40 closes counted and a day of −20,048 JPY as −4,011; now all of them, and the module stops for the
day. A trial of three closes that ends at −8,435 with a budget of 7,500 was "passed", now "failed", also after a restart of
the EA. That judgment needs all deals to add up to the balance: they do on XM's server (the forward demo's 59 deals, to the
yen). (3) The real tester terminal, closed during a session or at its start and opened again by another process: it stayed
open before, now it is closed and the bars are read. (4) MetaEditor compiles a `#define` in the middle of a line and what
stands behind a lone carriage return in a comment, so the lint refuses both. (5) Tester, forward, live and rehearsal builds:
0 errors, 0 warnings.
**Left as is**: a signal in the same direction on the very bar of a time exit is skipped (about 0.2 % of the trades; a change
would alter tested modules).
