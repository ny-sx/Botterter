# Discovery — screening, confirmation and the forward signal ledger

_Code: `src/botterter/discovery/` (ledger.py, estats.py). Settings: `config/settings.yaml` → `discovery` (human-owned). Runs inside every `botterter scan` (15 min). Agent-facing output: `state/discovery/leads.md` / `leads.json`. Human view: `botterter ledger`._

## Why it exists
The gate needs months of history per idea, so most scanner hits were dismissed as "not enough data", and a gate run on ~160 days detects a true annual Sharpe of 2 only about a third of the time. The ledger instead tests **every** directional scanner hit automatically, starting the moment it fires, on data nobody has seen yet. Evidence accumulates for all hypotheses in parallel while we sleep, and only hypotheses that clear a false-discovery-controlled bar reach the research agent.

## What is recorded
- **Event** = a directional scanner hit. One per (scanner, symbol, direction) per refractory window (`discovery.refractory_hours`: 24 h for funding, 2 h for liquidations and volume spikes, …), so a persisting condition counts once. Recorded before its outcome exists (decision time = when the scanner fired). The 220 inbox hits from 2026-12-06/07 were imported once as `source = 'seed'`.
- **Hypothesis** = scanner × horizon (5 m, 15 m, 1 h, 4 h, 24 h). Both sides are tested: follow and fade (see the direction table in [scanners](scanners.md)). Evidence is pooled across scanner versions (code + thresholds hash): valid under the null "no version of this scanner has an edge"; changing thresholds does not reset it.
- **Markout** of an event at horizon h:
  - entry = first HL mid quote (market_ctx, every ~60 s) at or after decision + 60 s; never a price from before the decision. Fallback: close of the first 1m bar that opened after that time.
  - exit = first quote at or after entry + h.
  - hedged = coin log-return − BTC log-return over the same span (raw for BTC itself).
  - funding = HL hourly rate known at decision time × h, paid by a long.
  - follow = direction × (hedged − funding). Cost = round-trip taker: 2 × (gate.yaml fee 4.5 bps + liquidity-tier slippage by 24 h volume; unknown = worst tier).
  - sigma = predicted SD of the hedged markout = per-minute vol of the coin's hedged mid returns **before the event** (larger of last 24 h and last 1 h) × √h.
  - No quote within the stale window once data have arrived → `missing` (reported, never silently dropped).
- **wallet_follow** (`discovery/wallets.py`, HL-only): every address flagged by `wallet_markout` is followed for 3 days after each flag. Its first taker trade per coin and hour becomes an event (direction = that trade's side), i.e. "copy the flagged wallet with a 60 s delay". Selection (the 24 h before the flag) and test (trades after it) never overlap. ~1,000 events/day from ~20 wallets.

## Statistics (estats.py)
- **Batches.** Events whose decision time falls in the same block of length max(2h, 1 h) form one batch; the batch mean is the unit of evidence (events at the same moment share market moves). A block counts only after it has ended and all its events are resolved, so the sequence only grows.
- **E-process** per side. Each batch's net edge (mean follow − mean cost, or −follow − cost) is divided by: predicted SE (from sigma) × max(1, upper-confidence SD of earlier standardised batches) × 1.15 (overlap of neighbouring windows). The data-driven factor can only widen the scale. Increments are clipped from above at +3 (valid: min(Y, c) ≤ Y), so one lucky outlier cannot create evidence; losses are never clipped. A half-normal mixture over the drift gives a closed-form e-value. Two-sided e = mean of follow and fade.
- **Anytime-valid.** Under the null, P(an e-process EVER reaches 1/a) ≤ a (Ville), so looking every 15 minutes does not inflate false positives — unlike re-running a t-test.
- **Promotion.** e-BH at FDR 10% across all hypotheses (valid under any dependence between them), plus: ≥ 20 batches, and the e-value without the single most favourable batch still ≥ 10. Otherwise `fragile`.
- **Calibration** (2026-12-07). Simulated nulls, P(ever e ≥ 10): Gaussian 0.5 %, t(3) 0.3 %, skewed "steamroller" (steady small gains, rare large losses) 0 % with the right sigma. If sigma is underestimated the steamroller case breaks: 11 % at 2×, 39 % at 3.5× too small. On the seeded events, SD(hedged / sigma) = 1.15 overall (robust 0.75), but funding_extreme at 1 h reached 1.9 with heavy tails. That is what the data-driven factor and the 20-batch minimum are for. Power: an edge of 0.5 / 0.8 batch-SDs reaches e = 100 after a median of 78 / 36 batches.

## What the agent sees, and why
The ledger covers the gate's 45-day holdout. If the agent could browse every hypothesis's outcome, it would pick ideas that happened to work in the holdout and the holdout check would mean nothing. So `leads.md` shows **promoted hypotheses with their stats and nothing about the rest** except event counts. `botterter ledger` prints the full table only outside research sessions (it refuses under `BOTTERTER_RESEARCH_CUTOFF_MS`). A strategy built from a promoted lead has a holdout that overlaps its evidence: its real out-of-sample proof is the ledger itself plus paper trading; the reviewer should check that the strategy implements the lead faithfully.

## From lead to strategy
- Horizon ≥ 1 h: reproduce the scanner's condition from data available at each bar, trade the promoted side, hold ≈ the horizon. Docstring: `ledger: <scanner>@<horizon>m <side>`.
- Horizon < 1 h: needs the event-driven runtime (not built yet; hourly strategies cannot hold 5–15 minutes). Record it in the research log.
- Hourly strategies act on an event up to an hour after it (signals at HH:11), so 240–1440 minute horizons are the realistic ones today.

## Event screens: long horizons, hourly entry, mechanism memo (2026-12-09)
- Event hypotheses may use horizons up to 7 days (10080 min). Beyond 1 day the markout includes funding: the coin's last settled Binance rate per hour minus BTC's (the hedge leg), accrued per minute held. Coins without funding data count 0. Batches become ceil(h / 1 day)-day blocks. In a null simulation with overlapping 7-day holds, one-day batches reached e ≥ 10 in ~27 % of runs; blocks reach it in ~0.5 % (`tests/test_screen.py`).
- Predicted SD for horizons > 1 day: SD of the last 30 daily hedged changes ending at the decision × √(h / 1 day) × 1.25. The 1m vol × √h rule had predicted ~30,800 bps at 7 days for Upbit-listing events whose realised SD was ~2,950, and the e-process can only widen a scale, so multi-day event hypotheses could never gather evidence. Calibration: with 60 batches, a skewed null stays ≤ 1 % false e ≥ 10 at 1.6× underestimation and breaks near 2× (`tests/test_screen.py`).
- `ENTRY = "hourly"` enters at the close of the first HH:11 bar at least 15 minutes after the decision, the way the hourly signal worker would act on announcements refreshed every 15 minutes. The forward ledger records such events at that time.
- The forward ledger also measures a confirmed hypothesis at its confirmed horizon (e.g. 3 or 7 days), not only at 5 m–24 h.
- HL forward frames now carry `ann_*`, `listed_days` and `btc_funding_rate_h`. Before this change a confirmed announcement hypothesis would never have fired on HL.
- `botterter scan` (every 15 min) refreshes `data/announcements.parquet` incrementally, at most every 10 minutes.
- `--confirm` refuses an event hypothesis without a complete `MECHANISM` memo (counterparty, why_they_lose, why_not_arbitraged, cost_budget_bps, kill_rule). See [counterparty map](counterparty_map.md).
- Screens show `density` = gross / cost. Below ~2 an edge rarely survives execution.

## Pass shape by type (write it in the docstring before exploring; from 3tomcha, Qiita botter Advent 2026)
- **Trend / momentum**: excess vs market keeps widening from 1 d to 7 d; a spike at 1 d that is gone by 7 d is not momentum.
- **Mean reversion / fade**: excess peaks within ~2 weeks and the path does not dig deep after entry (median and hit rate matter, not a mean carried by a few events).
- **Event**: the effect sits at the event and disappears on ordinary days / shifted dates (same-age excess or a same-coin placebo).
A result with the right sign but the wrong shape is a reason to drop, not to pick the horizon that looks best.

## Known simplifications
- The BTC hedge leg pays no cost and no funding in the markout. Hedging is a variance-reduction device; it is only free if the edge is idiosyncratic.
- Taker costs on both legs; maker execution would be cheaper but slower.
- Quotes every ~60 s; coins that leave the collected universe during a markout become `missing` (a mild survivorship effect, visible in the counts).

## Screening hypotheses on years of history (screen.py, added 2026-12-07)
The ledger only learns from the future, so it is slow for rare events. The screen tests a hypothesis file on
**Binance USD-M history of the 95 coins that also trade on HL** (bulk data, below) in seconds.
- A hypothesis is `hypotheses/<name>.py` (template `hypotheses/_template.py`): `events(bars)` marks the 1m bars
  at whose close it would act, with a direction. Mechanisms to draw from: `wiki/methods/hypothesis_library.md`;
  results: `wiki/hypotheses.md`.
- Markout: entry at the next bar's close (1-bar delay), exit h minutes later, minus BTC's move (hedged), minus the
  HL round-trip taker cost of the coin's current HL liquidity tier. Funding is not charged (horizons ≤ 24 h).
- **Explore** (`botterter screen <file>`): everything up to `bulk.confirm_days` (365) before today. Free and
  repeatable; every run is logged with the file's hash in `state/hypotheses.sqlite`. Shows per horizon and side:
  mean/median net bps, hit rate, day-clustered t, an e-value, years positive, coins positive.
- **Confirm** (`--confirm`): the one (horizon, side) pre-registered in `CONFIRM`, once per file version, on the
  newest year. Online FDR across all confirmations ever made (e-LOND, valid under any dependence): attempt i passes
  if e ≥ 1 / (α · γᵢ · (discoveries so far + 1)), α = 10 %. Needed e with no discoveries yet: #1 36, #2 112,
  #5 496, #10 1.5 k, #20 4.5 k, #100 39 k. Every attempt makes later ones harder, so confirm only strong
  explorations. A research session sees only the verdict (the table stays in the ledger for humans).
- **Look-ahead check**: events() is re-run on data truncated at sampled events and random bars; if earlier events
  change, the screen refuses (as the gate's causality check does).
- **Confirmed → forward-tracked on HL**: every scan runs the confirmed file version on HL 1m data (HL candles,
  market_ctx OI and premium; Binance-only columns are NaN) and records its events in the ledger as `hyp:<name>`,
  where they get the same markouts, e-values and promotion as scanner hits. Binance history proves the pattern; HL
  forward data proves it on the venue we trade.
- **Caveat: "excess vs market" for events that fire during a fast move** (found 2026-12-12). The control (`add_control` in screen.py) rounds entry and exit DOWN to the hour, so for an event at 14:38 with 1-minute entry it measures the same-age basket from 14:00, i.e. it includes the move that triggered the event. When the move is partly market-wide (liquidation cascades, alt pumps), the control moves with the coin and the excess is pushed towards the fade side. Re-explored `liq_overshoot`: excess +75 bps @4h, t 7.3 at 1-minute entry; the same events with `ENTRY = "hourly"` (`liq_overshoot_hourly`): +6 bps @1h, +21 @4h; the cross-sectional version (`xs_forced_flow_reversal`) has gross ≈ 0. Events that fire hours after the move (`stalled_pump_fade`) show ≈ 0. Read the excess only with `ENTRY = "hourly"` or for events that fire after the move; a human may want to start the control at the exact entry minute.
- Speed (2026-12-07): ~0.3 s per coin, ~30 s per exploration of all coins.
- **Pilot lane** (2026-12-09): a confirmation that misses the e-LOND bar but reaches e ≥ `discovery.pilot_confirm_e`
  (10) is recorded as tier `pilot` (`PASSED (pilot lane only)`). It is forward-tracked like a strict pass and may
  become a strategy, but on that evidence alone it can only reach a small, loss-capped live pilot (2.5 % of the
  base); full size still needs the paper floors. Why: simulating the confirm statistics, a real edge with an annual
  Sharpe of 2 passes the strict #1 bar only ~15 % of the time (Sharpe 1.5: ~6 %), so real edges were being lost.
  A fixed bar b keeps each attempt's false-pass chance ≤ 1/b (~1 % in simulations at b = 10), so expected false
  pilot-lane passes ≤ attempts / 10, shown in `reports/funnel.md`. Strict passes still count as e-LOND discoveries;
  pilot-lane passes do not.
- **Batch screening**: `botterter screen --pending` explores every hypothesis file whose current version was never
  explored, one summary line each. Write several hypotheses, then screen them together.
- **Exchange announcements** (2026-12-09, `data/announcements.parquet`, `botterter announcements`): Binance
  listing / futures-launch / delisting / monitoring-tag notices since 2020 and Upbit trade notices (Korean: KRW
  listings, caution designations, delistings), one row per (notice, coin) with a rule-based `kind`. Event bars get
  `ann_kind`, `ann_source`, `ann_effective_ms` on the minute of publication. On the 95 HL coins they are rare
  (~140 in the explore window), so such hypotheses usually set `UNIVERSE = "all"`.
- **Extended universe** (`UNIVERSE = "all"`, event hypotheses only): adds 1m klines of every other Binance USDT
  perpetual, including ~135 settled (delisted) ones (`botterter bulk --extra`, list in `data/bulk_extra.json`).
  Klines only (OI / premium / funding are NaN), costs at the worst HL tier, about 5× slower. Cross panels and the
  factor sweep stay on the HL coins (memory).

### Cross-sectional mode (cross.py, added 2026-12-09)
Event screens see one coin (and BTC) at a time, so they cannot test "rank all coins, buy the best, sell the
worst" ideas (sector diffusion, equal-risk reversal of exhausted movers, carry/crowding ranks). A file with
`KIND = "cross"` (template `hypotheses/_template_cross.py`) defines `scores(panel)` instead of `events(bars)`:
- panel = wide frames (bar time × coin) at `BAR_MINUTES` (15/60/240/1440) built from the same Binance bulk data:
  OHLC, volume, quote_volume, trades, taker_buy_quote_volume, oi_usd (≥ 5 min old), premium.
- At each rebalance (every h minutes, UTC-aligned) the top `QUANTILE` is long and the bottom short, 0.5 gross per
  leg (dollar neutral), `WEIGHTING` equal or inverse volatility; no book with fewer than `MIN_COINS` scores.
  Entry = close of the first minute after the decision; cost = turnover × one-way HL taker cost per coin.
  Funding is charged at Binance settled rates (bulk `bn_funding`, since 2026-12-09; HL rates differ, check
  them in the gate). Panels also carry `funding_h` and `age_days` (Binance listing date, `data/listings.parquet`).
- Both screen modes show **maker net**: the same result with maker fees only and no slippage. It is optimistic
  (every order filled at its posted price); an edge that exists only there needs passive execution.
- **Factor sweep** (`botterter factors`, `reports/factors.md`, refreshed by the daily bulk update): ~20 textbook
  factors × 1/3/7 days × follow/fade on liquid coins, no LLM. Under noise the best |t| of ~120 cells is ~3, so a
  candidate needs t ≥ 3.5, Sharpe ≥ 1, every year positive, both legs positive. Logged as `factor:<name>`.
- Output per horizon and side: periods, names, net mean/median per period, turnover, long / short leg gross,
  annualised net, Sharpe, max DD (simple sums), t of daily sums, e-value (one batch per period, SE from the
  coins' trailing volatility), years positive.
- Same explore / confirm windows, logging, look-ahead refusal (scores() re-run on a truncated panel) and e-LOND.
  (The output also reports funding received/paid per period.)
  A confirmed cross hypothesis is **not** forward-tracked by the ledger: implement it as a strategy and gate it.
- Speed (2026-12-09): ~5 s to build a 1h panel of 95 coins × 2 years, ~1 s to score 3 horizons.

## Bulk data (data.binance.vision, `botterter bulk`)
- `bn_klines` (1m, 3 years), `bn_premium` (1m premium index, 3 years), `bn_metrics` (5m OI, long/short ratios,
  taker buy/sell ratio, 2 years: Binance publishes it only as daily files). SHA-256 checked; one parquet per
  coin-month in `data/<dataset>/month=YYYY-MM/<COIN>.parquet`; resumable manifest `state/bulk_manifest.sqlite`.
  ~8 GB. Daily update: `scripts/install_bulk_task.ps1` (12:00).
- DuckDB views of the same names (`connect()`); research sessions see rows up to `bulk.confirm_days` before today.
- Survivorship: only coins listed on both venues today; delisted coins are missing (optimistic for long/momentum).

## Paper decisions (sequential, added 2026-12-07)
Paper days are turned into anytime-valid e-values (scaled by the backtest's daily volatility): e(edge) against "no
edge" and e(short) against "as good as the backtest". e(edge) ≥ 20 after ≥ 7 days and ≥ 3 rebalances replaces the
21-day / 7-rebalance floors (all other conditions still apply); e(short) ≥ 20 blocks the approval request and alerts
Discord. Ordinary Sharpe ratios cannot reach e(edge) = 20 within weeks: for them paper mainly checks costs and
implementation, and e(short) catches a broken one early.

## Funnel
`botterter funnel` (also refreshed after every agent run) writes `reports/funnel.md`: per week, scanner hits,
wallet_follow and hypothesis events, ledger promotions, new hypotheses, explorations, confirmation attempts and
passes, gate runs, transitions to paper and live, and confirmation hit rate by family. Counts only.
Since 2026-12-09 also: pilot-lane passes (with the bound on expected false ones), agent runs and their API-equivalent
cost per week, and new hypotheses per agent run.

## Commands
- `botterter screen hypotheses/<name>.py [--confirm]`, `botterter screen --pending`, `botterter screen --status` — screening.
- `botterter announcements [--full]` — exchange notices; `botterter bulk --extra` — extended universe.
- `botterter funnel` — discovery funnel.
- `botterter bulk [--status]` — Binance bulk history (sync is incremental).
- `botterter ledger` — full table (human).
- `botterter ledger --update` — compute due markouts, re-evaluate, rewrite leads.
- `botterter ledger --seed` — one-off import of the inbox history.

## Since 2026-12-17: broader factor sweep and HL forward watch
The factor sweep has ~35 factors, conditional pairs and BTC / ETH timing, with BH q as the candidate bar; its single
cells of runtime factors are watched forward on HL data (`reports/factor_leads.md`, paper-only leads `strategies/lead_*.py`,
FAMILY `hl_lead`). Details: [cross-domain adoptions](cross_domain_adoptions.md).
