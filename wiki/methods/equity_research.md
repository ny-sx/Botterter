# Equity research (moomoo domain, US stocks)

Stage 2 since 2026-12-15: research is open. A strategy that passes the equity gate goes to paper on moomoo's SIMULATE
account automatically and later, after a human approval, to the real margin account (see markets/moomoo.md). Read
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
6. **Gate-direct** (2026-12-20, human decision after the design re-review): hypotheses a human lists in
   `config/moomoo.yaml` `research.gate_direct` are never confirmed, because the newest year holds too few events for
   e >= 20 at a monthly effect's size (~200 directional guidance releases a year: t ~ 1.8 at a plausible effect).
   Once the explore at the pre-registered horizon / side has net > 0 and t >= 2, implement ONE strategy with
   `hypothesis: <name> gate-direct (unconfirmed)` in its docstring and gate it (the gate's holdout is the newest
   year). `--confirm` refuses a listed hypothesis and any hypothesis a strategy file names that way (the gate has
   seen its newest year). `botterter eq screen --status` shows the route. Current list: `eq_guidance_revision_drift`
   and `eq_guidance_price_disagree` (a subset of the first: gate at most one). Agents never route a hypothesis
   themselves: ask the human in the 日報's 懸念 with the event count.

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
the trading calendar, `md.dividends()` (cash dividend per share on each ex-date row, regular + special; since
2026-12-16, from moomoo's corporate-action events: the ex-date is known, the declaration date is not, so do not trade
before an ex-date on it). `md.close` returns are total returns (dividends added back on the ex-date).
**Fundamentals and earnings dates** (since 2026-12-15, SEC EDGAR, point in time; `src/botterter/equity/fundamentals.py`):
- `md.fund(field)` gives a field as known at each close. A value appears from the first close at or after the
  filing's acceptance time; restatements count only from their own filing. `md.fund_fields()` lists the fields:
  - flow items, each with the suffixes `""` (TTM), `_prev` (TTM a year earlier), `_q` (latest quarter), `_q_yoy`,
    `_sue`: revenue, net_income, eps_diluted, gross_profit, op_income, ocf, capex, rnd, dividends, buybacks.
  - balance items, each with `""` and `_prev` (a year earlier): assets, liabilities, equity, cash, lt_debt, shares.
- `md.market_cap()` = shares x unadjusted close.
- `md.earnings()` = 1 on each earnings-release reaction day (8-K item 2.02; a release after the close reacts the next
  day). `md.days_since_earnings()` counts trading days since the last one.
- (2026-12-17) **Any 8-K item as an event**: `md.filing_events(items="5.02")` (or a list; `forms=("8-K",)` by
  prefix, so 8-K/A counts; `forms=None` = 10-K / 10-Q too) = 1 on each matching filing's reaction day, causal like
  `md.earnings()`; `md.pending_filings(items)` = filed after the close of t and known before a post / pre / open
  trade; `md.filings(items, forms)` = the raw table (ts = SEC acceptance) cut like everything else. Never read
  `md._filings`. Items: 1.01 material agreement, 1.02 its termination, 2.01 acquisition / disposal completed,
  2.02 earnings, 2.03 new debt, 2.05 restructuring, 2.06 impairment, 3.01 delisting notice, 3.02 unregistered
  equity sale, 4.01 auditor change, 4.02 restatement, 5.02 officer / director change, 5.07 shareholder vote,
  7.01 Reg FD, 8.01 other. Counts 2015-2026 on the ~180 SEC names: 2.02 10,080; 8.01 8,822; 5.02 6,302;
  1.01 2,933; 2.03 1,630; 3.02 392; 2.01 328; 2.05 160.
- (2026-12-19, human decision: design review A) **Guidance read from the earnings press release.** For every 8-K
  item 2.02 the exhibit EX-99.1 (else the largest EX-99.x, else the 8-K body) is fetched from EDGAR
  (`equity/filing_text.py`, `data/eq_text/`) and an LLM (Claude Code CLI, Haiku; `equity/guidance.py`,
  `data/eq_guidance/`) copies what the text states, per metric (revenue, EPS, operating margin): action raised /
  lowered / maintained / initiated / withdrawn / none, period, old / new midpoints, unit; plus a loose one-time flag.
  Contamination control: the company's name forms and ticker are replaced by "the Company" / "TICKER" and calendar
  years by offsets from the release year (Y, Y+1, FY(Y-1)), so the model reads facts, not a company it remembers;
  the prompt asks for facts only. Each row records the model id, a hash of the prompt + masking and the extraction
  time. Pilot (2026-12-19, 200 releases): action agreement with blind hand labels 133 / 134 on 50 releases (16
  ambiguous cells excluded); known misses: a margin outlook marked withdrawn, an FFO outlook marked raised. Units
  mix growth rates and levels: `_chg` is NaN for growth-rate guidance. 17 / 200 releases were cut at 60,000
  characters (tables come last; guidance is usually in the text).
  In strategies and hypotheses: `md.guidance(field, hold_days=0)` = the value on the reaction day (the first close
  at or after the SEC acceptance), `md.pending_guidance(field)` = a release after the close of t known before a
  post / pre / open trade, fields `md.guidance_fields()`: `eps_dir`, `rev_dir`, `opm_dir` (+1 raised, -1 lowered or
  withdrawn, 0 maintained or initiated), `eps_chg` / `rev_chg` / `opm_chg` (midpoint change %, level units only),
  `eps_new` / ... (1 initiated), `dir` (sign of eps_dir + rev_dir), `one_time`. Features `guid_dir_63`,
  `guid_eps_dir_63`, `guid_rev_dir_63`, `guid_eps_chg_63`, `guid_rev_chg_63`, `pending_guid_post`, `pending_guid_pre`
  (category `text`). Releases not read yet are NaN. The daily `eq update` / `eq fundamentals` fetch and read the
  releases of the last 60 days (`config/moomoo.yaml` `guidance:`). Never read `data/eq_text/` or
  `data/eq_guidance/` directly.
- Coverage: ~180 of the 250 names. ETFs and foreign issuers (TSM, ASML, BABA, ARM, SPOT, ...) are NaN. About 125
  names have TTM revenue in 2015, 170 today (IPOs start later).
- `_sue` = the latest quarter's change vs the same quarter a year before, divided by the std of the previous 8 such
  changes. It is a seasonal random walk surprise: no analyst consensus exists in the data.
- A fiscal Q4 is derived as FY - 9M (approximate for EPS).
- (2026-12-18) **The fundamental fields update at the 10-Q / 10-K, not at the earnings release.** In the data the 10-Q
  follows the 8-K 2.02 release by a median 2 days (41 % the same day, 25 % >= 9 days, 10 % >= 18 days). A signal that
  reads `_sue` / `_q` on the reaction day or the days right after often sees the PREVIOUS quarter (eq_sue_recent_ls
  ranked on days 1-10 and was partly stale). Use the first close at which the field changes as the event (as in
  eq_10q_surprise_agree_drift).
- Recipes: P/E = `md.market_cap() / md.fund("net_income")`, book-to-market = `md.fund("equity") / md.market_cap()`,
  accruals = `(md.fund("net_income") - md.fund("ocf")) / md.fund("assets")`, asset growth =
  `md.fund("assets") / md.fund("assets_prev") - 1`, net payout = `(md.fund("dividends") + md.fund("buybacks")) /
  md.market_cap()`.
- Views for SQL: `eq_fund(ts, symbol, field, value)` (ts = known ms), `eq_filings(ts, symbol, cik, accn, form,
  items, report_date)`.
- **Survivorship is stronger for fundamentals**: today's large, liquid names were mostly profitable growers. A
  quality / profitability / growth tilt looks better than it was. Prefer long-short books within the universe
  (alpha vs the universe, not vs SPY), events (earnings reaction days), and say so in the MECHANISM.
**Extended hours** (since 2026-12-15, human decision: every session is in scope): `eq_klines` ktype `60m_ext` =
hourly bars of every session (overnight 20:00-04:00, pre 04:00-09:30, regular, post 16:00-20:00 ET; unadjusted, ts =
bar open, ts_close = bar end) since ~2019 (overnight since ~2023), for SQL research on gaps and after-hours moves.
A strategy or hypothesis says when it trades with `EXECUTION` (src/botterter/equity/sessions.py):
| EXECUTION | information cut | fill (screen / gate) | live orders (ET) |
|---|---|---|---|
| `close` (default) | close of t | close of t+1 | t+1, 15:45-15:57 |
| `post` | 17:00 t | last trade 19-20 h of t | t, 19:00-19:50 (not on half days) |
| `pre` | 06:30 t+1 | last trade 08-09 h of t+1 | t+1, 08:00-08:50 |
| `open` | 06:30 t+1 | open of t+1 | t+1, 09:31-09:45 |
- Positions are held from fill to fill at the same point. pre / post pay the spread tier x 4, open x 2
  (`costs.session_spread_mult`, an assumption until paper fills measure it); live limits are wider there.
- `md.pending_earnings()` (post / pre / open): 1 on row t when an earnings release was accepted after the close of t
  and before the information cut: an after-hours or pre-market reaction is tradable the same night / morning.
  The live system refreshes SEC filings at 07:30 JST and again at 20:40 JST (before the US pre-market).
- pre / post start ~2019: the gate's walk-forward covers ~7 years instead of ~12, so their data confidence is lower.
  An overnight session point is not offered yet (history since ~2023 only).
Do not have: analyst estimates, index membership, short interest, options. Do not invent proxies that need them
without saying so in the MECHANISM.
**Survivorship**: the universe is today's ~250 most traded names. Momentum, size, "buy the dip in big names" look
better than they were. ETF-only timing ideas (SPY, TLT, sector ETFs) do not have this bias.

## Factor sweep and ML strategies (since 2026-12-15)
- `reports/eq_factors.md` (`botterter eq factors`, **daily** since 2026-12-15, human decision: do not miss short-lived
  edges): ~90 features (equity/features.py, incl. short-term reversal / streak / volatility-scaled / volume-backed
  moves / gap fill) x targets (every execution point x 1 / 5 / 21 days, plus `rt_<a>_<b>` session holding: enter
  at point a, close at the next point b, e.g. `rt_close_open` = overnight only), conditional pairs (the strongest
  features inside thirds of size, liquidity, volatility, beta, earnings proximity, pre-market activity, trend) and
  ETF timing against market-wide features (breadth, dispersion, the stocks' mean pre-market / after-hours moves,
  volatility, credit, small vs large, leveraged-ETF flow, calendar). Explore data only; `q` = Benjamini-Hochberg over
  every test of the run.
- Read it as leads. A row becomes evidence only (a) as a pre-registered hypothesis with a MECHANISM confirmed once
  on the hidden year, or (b) inside an ML strategy judged once by the gate.
- First run (2026-12-15, regular-session features only): long-term momentum (`mom_12_1`, `ret_252`) predicted the
  "next overnight" return (t ~ 10). That target bought at the close of t, which no execution point can do (close
  trades at t+1); it was replaced on 2026-12-15 by `rt_close_open` (buy the close of t+1, sell the open of t+2).
  Re-read the effect there.
- **Session holding** (since 2026-12-15): a strategy / hypothesis may set `EXIT` (a point other than EXECUTION): the
  book is closed at the next EXIT point after each entry, both sides paid every day (`md.round_trip()`, gate, screen,
  runtime). Hypotheses with EXIT need `HORIZONS = [1]`, ML strategies `HORIZON = 1`.
- **Short-term leads: forward watch** (`equity/forward.py`, daily after the sweep): every 1- and 5-day test of the
  sweep (both directions, ~4,000) is watched on data AFTER it was registered (nothing there was ever searched) with
  a Shiryaev-Roberts change detector; the false-alarm budget (`forward.false_alarms_per_year` in
  config/moomoo.yaml) is spent across tests, more on tests the explore sweep supported. An alarm is posted to the
  equity channel, listed in `reports/eq_leads.md` and traded on the SIMULATE account as `strategies/eq/lead_*.py`
  (FAMILY `eq_lead`, auto-generated: do not edit or gate them). A lead reaches money only if its own paper e-value
  >= runtime `lead_min_e` after `lead_min_days`, `lead_live_enabled` is 1 (human-only) and a human approves; leads
  that do not qualify in `lead_max_paper_days` retire. Statistical limit: with ~4,000 tests only strong edges (daily
  Sharpe of the book >= ~0.3) are detected within a few months; weak ones need the hypothesis route.
  Forward results of tests that never alarmed are not stored or shown.
- **ML strategies** (human decision 2026-12-15: allowed without a MECHANISM): subclass `MLStrategy`
  (`strategies/eq/_template_ml.py`): LightGBM on cross-sectional feature ranks, label = the forward return rank at
  EXECUTION over HORIZON, refit every 63 days on labels known by then, top / bottom N names. FAMILY `eq_ml`. A
  first walk-forward on explore data (close, 5 days, all features) had an out-of-sample rank IC of 0.045 (t 4.0,
  8 of 9 years positive) before costs: promising, not evidence. One file per idea (execution point, horizon,
  feature families); never re-tune after a gate run. A recorded gate run takes ~20-30 minutes.
  (2026-12-17) **Whole shares at a small allotment**: the runtime buys whole shares from capital_jpy (1,000,000 JPY ~ USD 6,200 since 2026-12-18; 100,000 JPY before),
  and the first live stage uses pilot_fraction (0.5) of it. `MLStrategy.AFFORDABLE` (default True) keeps only
  stocks of which `MIN_SHARES` (1) whole shares fit one name's slice (`md.affordable(n_names)`), in training and
  trading. Today (2026-12-18): 2 + 2 names -> ~USD 775 per name, ~237 of 250 stocks; 3 + 3 -> ~USD 515, ~220;
  5 + 5 -> ~USD 310, ~185; 10 + 10 -> ~USD 155, ~120 (at 100,000 JPY it was ~USD 77 / ~60 stocks for 2 + 2). The template uses 2 + 2. A hand-written strategy needs the same care: `md.affordable(n)` in its universe.
- (2026-12-17) **Sparse cross books pay exit and re-entry**: a cross hypothesis whose scores exist only on some
  days (calendar: month-end, pre-earnings windows) is flat between batches; the screen now charges each batch its
  exit at its exit day and the next one a full entry (before, only the change versus the previous batch was
  charged). Re-measured every explored cross hypothesis: only eq_stress_residual_reversal moved (cost +1.2 bps);
  no eligibility or confirmation changed.

## Who pays in US stocks (start here, counterparty first)
| # | counterparty / flow | why they pay | testable here? |
|---|---|---|---|
| E1 | liquidity demanders after large one-day moves (short-term reversal) | they need immediacy; market makers charge for it | yes (cross / event); well known and decayed in large caps, so costs decide |
| E2 | month-end / quarter-end pension and balanced-fund rebalancing (stocks vs bonds after a big month) | rule-based, calendar-dated, price-insensitive | yes (timing on SPY / TLT around month ends) |
| E3 | turn-of-month inflows (payroll, 401k contributions) | scheduled buying in the first days of a month | yes (timing on SPY / QQQ / IWM) |
| E4 | leveraged and inverse ETF daily rebalancing (TQQQ, SOXL, SQQQ, SOXS in the universe) | must trade in the direction of the day's move near the close | partly: daily bars miss the last hour; 60m bars only since 2024 |
| E5 | dividend-driven flows (capture before ex-date, selling after) | tax and mandate constraints | yes: `md.dividends()` dates the ex-dates (on the ex-date row only) |
| E6 | slow reaction to large gap + volume days (earnings-like news) | attention limits; drift after information days | yes as events (gap + volume shock), without earnings dates |
| E7 | Russell reconstitution (late June) and S&P index changes | index funds trade at the close on the effective date | dates only for Russell (rule-based); membership is not in the data |
| E8 | post-earnings drift (PEAD): investors underreact to earnings news | attention limits, anchoring; drift lasts weeks | yes: `md.earnings()` + `_sue` or the reaction-day return; well known, weaker in large caps since 2010 |
| E9 | the earnings-announcement premium: stocks earn more in the days around scheduled releases | holders demand a premium for the event risk; dates are predictable from last year's | yes: predict the next date from `days_since_earnings()` (~63 trading days); never use the actual future date |
| E10 | accruals / earnings quality: high accruals (profit not backed by cash) underperform | investors fixate on reported earnings | yes: accruals recipe above, cross-sectional, monthly |
| E12 | after-hours earnings reactions: most releases come after the close or before the open; the first prints are thin and driven by headlines | retail and algos react to the headline number; liquidity providers widen; the regular session reprices with full information | yes: `EXECUTION = "post"` / `"pre"` + `md.pending_earnings()`; costs x4: needs a large move |
| E13 | overnight vs intraday returns: stocks earn their premium overnight, intraday returns are weak or reversed | intraday liquidity demand by retail and day traders; overnight risk premium | partly: close -> open needs two points a day (not supported yet); test the daily pattern with `open` vs `close` execution |
| E11 | net payout and buybacks: firms that buy back shares or raise payout outperform; issuers lag | management times its own stock; buybacks are a steady price-insensitive bid | yes: `buybacks`, `dividends`, `shares` vs `shares_prev` |
- (2026-12-16, survey #10) The equity gate report shows one-side monthly turnover (reference only): anomalies above ~50 %/month rarely survive costs (Novy-Marx & Velikov 2016). The survey's other stage-2 inputs: long-only below $2,500 was NOT adopted (human decision 2026-12-15 allows shorts); costs are already moomoo's 0.132 %/side + spread tiers; a survivorship-free ETF universe is open.
- (2026-12-17, cross-domain adoptions) Live equity strategies are monitored like HL bots (CUSUM on alpha, hibernation, weekly re-validation), every strategy at paper gets an independent equity review, paper is judged on alpha with sequential e-values, and `reports/eq_tca.md` measures fills against the cost model by execution point: [cross-domain adoptions](cross_domain_adoptions.md).
