# GOLD EA lane: superseded parts and old reviews

Moved word for word from [gold_ea.md](gold_ea.md) on 2026-12-29. **Not in force**: read it only to understand old records.
"Above" and "below" mean the old page.

### Plan A (human decision 2026-12-20 21:10) — XM's own real ticks for everything
- GOLD# real ticks from 2025-01-01: walk-forward on the days before 2026-07-13, holdout 2026-07-13 .. the gate day;
  research tests end at 2026-07-13 (`gold.history.source: xm`, `from`, `xm_real_from`; `gold.tester.history_from`
  2024-01-01 is the earliest test day). Reason: XM serves them back to 2024-01 (correction below), and the human
  wanted only the last one to two years (until 2026-12-24: "Old years" above). Plan 1 below is superseded; its code stays (`source: dukascopy`).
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
