# Major currencies research lane (rules)

(2026-12-28) The human chose the major currencies as the next market to **research**, as one group. Design, data check and weak points: `wiki/fx_gold/fx_majors_design_20261228.md`.

- **Research only.** Python on XM KIWAMI's M1 bars. No tester run, demo, live order or MT5 terminal. The step after a sealed pass (ticks, the newest 90 days, a demo) is the human's decision.
- **One group**: USDJPY, EURUSD, GBPUSD, EURJPY, GBPJPY are traded; CHFJPY, USDCHF, USDCAD are only looked at. An idea is one rule with the same numbers on every pair its reason covers, and `PAIRS` is fixed in the file before the first test. It is judged on the group's result per day. Never keep the pairs that did well: other pairs are a new trial.
- **Separate from GOLD, the Nikkei lane and the paused `fx` domain**: own ideas, records, reports and trial count.
- **Eras**: `old` 2018-10-01 .. 2020 and `new` 2024 .. 90 days ago are for research. 2015-2016 and 2021-2023 are **sealed**: one look per idea, four in all, answered with 合格 or 不合格 only. The newest 90 days are hidden from everyone and not on the disk. The view `fx_majors_m1` shows the research years only. Never read `data/fx_majors_sealed/`, `fx_bars`, `fx_duka`, `fx_quotes`, `usdjpy` or any other source of currency prices.
- **2017 to 2018-09 and the years before 2015 are used by nobody**: the terminal's minutes there hold daily and hourly bars, which tell the close up to a day early. `market.py` `minutes_only` also takes such bars out of 2015-2016.
- **One judge**: `botterter fx majors test strategies/majors/mj_<idea>.py` (`src/botterter/fx/majors/lab.py`). It alone measures what a rule earns. Pass lines and costs: `config/fx_majors.yaml`.
- **Every measured version is a trial** (`state/majors/registry.sqlite`, append-only), also one changed number. At most 2 a run.
- **It ends by itself** at 40 trials, 8 weeks after the first one or 4 seals, whichever comes first. Only the human restarts it (the limits in `config/fx_majors.yaml`).
- **Seen before on hourly bars, 2021-12 to 2025-12**: buying before the Tokyo fixing on 五十日, the return after London 16:00, the break of Tokyo's range, crosses that went too far (all without a pass). An idea of these kinds has the KIND `fixing` or `seen_h1`; the seal then judges it on 2015-2016 alone. The same goes for the mirror image of such a rule, and for one narrowed to certain hours, days or pairs. Calling it anything else is cheating the count.
- **Closed, do not measure again**: daily trends, pullbacks, breakouts, month ends, currency strength and candle shapes on daily bars (2007-2025); GOLD's modules moved to the pairs; the Fed's words. See `wiki/hypotheses.md` `fx:` and `wiki/fx_gold/`.
- **Central-bank texts are not part of the lane yet.** Never score a past text or event from memory: you know what the market did next.
- Posts go to GOLD's channel and app, marked 主要通貨. (since 2026-12-29, human request) The app's page 研究 also has the lane's 日報 and its used limits, and the human answers its questions and fixes there.
