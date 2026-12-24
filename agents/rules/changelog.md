# Rule history (superseded rules, dated changes)

Moved out of CLAUDE.md on 2026-12-20 (cleanup, human decision). Not loaded by any run: read it only to interpret old records (screens, gate reports, wiki pages written under earlier rules). Human-owned.

- **2026-12-17 .. 12-20**: L2: the top-20 coins were stored at 20 levels, and ranks 21-50 at 2 levels every 5 s (for the quote simulator). Since 2026-12-20 (human decision, cleanup): 5 levels, no ranks 21-50 stream.
- **2026-12-11**: `universe` / `positions`: the collector ran old code until 2026-12-11, so these start then.
- **2026-12-17**: Factor sweep candidate rule: BH q <= 0.10 over every cell replaced t_day >= 3.5.
- **2026-12-17 .. 12-20**: Execution lane stage 1 (`discovery/quote_sim.py`, `botterter quotesim`, `reports/quote_sim.md`) and carry measurement (`discovery/carry.py`, `botterter carry`, `reports/carry.md`) ran daily after the factor sweep; shelved 2026-12-17, code removed 2026-12-20.
- **before 2026-12-15**: Confirmation rule: e-LOND online FDR (`PASSED` strict, each attempt raised the bar for the next) plus a pilot lane at e >= 10 (`PASSED (pilot lane only)`); attempt #1 was judged under it.
- **2026-12-11 .. 12-12**: Excess vs market: the control was rounded down to the hour at entry and exit, which overstated the excess of 1m-entry events during market-wide moves (squeeze_exhaustion 4h fade +139 → +24 bps, lottery_fade +66 → +14, liq_overshoot +75 → +39; hourly-entry results barely changed). Fixed 2026-12-12.
- **2026-12-07 .. 12-19**: HL gate: `respect_cutoff` was inverted, so the recorded run also ignored the holdout; fixed with design review B1 (gate window = all HL 1h history).
- **2026-12-23 .. 12-24**: GOLD forward demo: 10 slots, live versions counted, every waiting pass (strong ones too) waited for a free slot; 1 % risk a trade, 2 % daily loss per module and the shared limits of the live account (3 % open risk, 5 % account day loss); an improved version replaced the old one only by a human's decision (`fx gold replace`), never both.
- **2026-12-22 .. 12-24**: GOLD real account: a version left only at 2 x the gate's largest drawdown or e(far below the backtest) >= 20 (the forward rules), judged once a day after the worker's gate jobs; このモジュールを外す took effect at the next host build; alerts and a one-line daily summary went to the GOLD approvals channel; the FOMC minutes had no release window. No version was ever live under it.
- **2026-12-24**: GOLD real account: without `DISCORD_CHANNEL_GOLD_OPS` / `DISCORD_CHANNEL_GOLD_RESULTS` its alerts and results went to the GOLD approvals channel; since then to the GOLD channel (human request: approvals only there).
- **before 2026-12-18**: Equity live slice: ~USD 77 per name on the earlier 100,000 JPY capital.
- **2026-12-23 .. 12-24**: GOLD evidence tiers: the DSR counted only the grid points of the same FAMILY and earlier versions of the file (N = 2 .. 21); a live candidacy counted every forward trade, also those too large for the live trial at 300,000 JPY, and did not look at the holdout again.
