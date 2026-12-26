# GOLD app, batch 2: questions, reviews, the page 研究 (section D)

Part of the hand-over [../handoff_gold_app.md](../handoff_gold_app.md), for the app project only. Read from the code of
`main` 48284e2 (batch 1 = c3bbe98) on 2026-12-26, not run: line numbers are of that commit, check a claim before you build
on it. `web/` = `src/botterter/ops/gold_app/web/`; other names without a folder are in `src/botterter/ops/gold_app/` or
`src/botterter/ops/`. Size: small = a few lines, medium = one function and its tests, large = many places.

| # | Item | State | Size |
|---|---|---|---|
| 1 | 昇格の質問: facts, fold, buttons, 見送る | partly | medium |
| 2 | 戦略・昇格の質問: 独立レビュー and 2018〜2023 | open | medium |
| 3 | 自動修正の質問: a title instead of a number | open | small |
| 4 | フォワード: 強い合格, 次の判定まで, demo EA | partly | small |
| 5 | 研究: the next run in one line | open | medium |
| 6 | 研究: PC での作業待ち | open | medium |
| 7 | バックテスト: one heading per day | open | small |

## 1. 昇格の質問: facts, fold, buttons, 見送る

**Now.** Done by batch 1: the version in the title and P.promote_question (ops/gold_panel.py:492-497), which is also true in a rehearsal. Open: the rest. views.todo() (ops/gold_app/views.py:161-169) gives a candidate title「…（版 xxxx）を本番に昇格しますか？」, text "", options []. server._posted (server.py:304-311) then puts the whole post in as `text`. The post is built in ops/gold_watch.py:286-294: why + trial + _evidence_text (79) + _by_side_text (496) + _old_years_text (518) + _live_fit_text (459) + _same_trades_text (530). web/act.js:200-203 question(t) shows title, md(t.text), reply(t, close), link「この戦略を見る」: no table, no fold. It is opened from 本番 (live.js:74-76). お知らせ shows the same post + reply(x.question) (inbox.js:72-85). The strategy page has no buttons (strategy.js:70-87); demoCard (strategy.js:119) only says「本番候補の条件を満たして、昇格するかどうかの答えを待っています。」. 見送る asks (actions.py:186-191)「…を見送ります。デモのフォワードからも外れます。」and does not say that it is final.

**To do.** 1) Facts: api(t.ref) = /api/module/<name@version> (views.module, views.py:323-357) already has demo.{net,r,trades,dd_r,gate_dd_r,t,need_t,closes,need_closes,days} and tier_ja. Missing: 1 回のリスク and 本番の枠. Add to views.module, only for status candidate, e.g. ask: {risk_pct, largest_pct, above, live, max}. Risk = L.live_fit(trades of the magic, balance, limits) (fx/gold/live.py:787), with balance and limits taken as gold_watch.py:459-494 does (live_status balance, else tester.deposit). Slots = number of reg.slots() whose reg.status(*nv) is in L.LIVE_STATUSES (live.py:70: approved, live), out of g["live"]["max_modules"]. Overlap: F.same_as(reg, g, name, version, ("candidate","approved","live")) (fx/gold/forward.py:676).
2) act.js question(): facts table first (`table` of ui.js or `dl.facts` of app.css:261), then「昇格すると、本番の EA に自動で入ります（リハーサル中は、リハーサルが終わったあと）。」, then fold("why:…", "くわしい根拠", () => md(t.text)), then reply. Same table on the お知らせ post (inbox.js post1).
3) Strategy page: put question: self.question(f"module/{name}@{version}") into the module answer for a candidate, and draw a card with reply(d.question).
4) actions.py:190 →「…を見送ります。デモのフォワードからも外れ、この版はもう候補に戻りません。迷うときは、答えずに閉じておけます。」
The Discord post stays unchanged (decided).

**Tests.** tests/test_fx_gold_app_actions.py:252-277 and 329-331 (promote / skip questions, skip without PIN), about 87-95 (exact set of op names in the pages: keep the names promote / skip). tests/test_fx_gold_app_views.py:169-175 (todo), 178-189 (question), 283-297 (module of gold_sample_pool). tests/test_fx_gold_app_pages.py, test_a_double_tap_on_a_question_in_お知らせ_does_not_answer_it. Post text (should not change): tests/test_fx_gold_forward_rules.py:187-191, tests/test_fx_gold_live_control.py:590-594, tests/test_fx_gold_old_years.py:396. Sample post: tests/gold_app_sample.py:452-456.

**Traps.**
- 'Final' is true in code: registry.status (fx/gold/registry.py:344-374) returns declined (or removed) before it looks at the alarm.
- The sheet is built synchronously: load the facts before it opens, else the table moves the buttons under the finger. If the facts fail, show the text unfolded and keep the buttons.
- Do not put the facts into todo(): 本番 polls it, net.js gives it only 8 s (QUICK), and host_trades reads CSV files.
- For the slots use the real registry GoldRegistry(root=…), as P.decide does (gold_panel.py:519). L.registry is a copy during a rehearsal, and L.live_status is then the second demo account.
- demo figures are of this morning, the figures in the post are of the alarm day: they differ. Label the table 今朝の集計.
- demo.trades = all closes; demo.closes = only those that live could take.
- Demo yen are of the 3,000,000 JPY demo account at 0.3 % risk, not of the real account.
- act.js must not import live.js / strategy.js (circular).

## 2. 戦略・昇格の質問: 独立レビュー and 2018〜2023

**Now.** Nothing in ops/gold_app reads the reviews or fx/gold/old_years; views.module (views.py:323-357) has neither. The plan's text is partly outdated: the sentence on 2018 to 2023 IS already in the promotion question (_old_years_text, gold_watch.py:291 and 518). It is only missing on the strategy page. The review is nowhere in the app.
Data: agent/review.latest_review(name, domain, log_path) (review.py:102) = last record of state/reviews.jsonl with name "<module>@<version>" and domain "gold": {verdict: ok|concern|reject|error, summary (Japanese), issues: [{severity: high|medium|low, title, evidence}], started, minutes, file, warnings}. old_years.of(reg, name, version) (old_years.py:119) and text_ja(fig) (:199); fig = {seen:{n,avg_r,t,years:{y:[n,avg]}}, hidden:{…}, cost}. The ops service (LocalSystem) can read both on the PC. state/reviews.jsonl is in git; the registry is not.

**To do.** views.module: add review = {verdict, verdict_ja (ok 指摘なし / concern 懸念あり / reject 却下 / error 読み取れず), summary, ts, issues} from latest_review(f"{name}@{version}", "gold", self.base/"state"/"reviews.jsonl"), or null; add old_years = O.text_ja(O.of(reg, name, version)).strip(), only when the gate was passed. strategy.js: a card「独立レビュー」(verdict chip, summary, titles of the high issues; evidence and the other issues in a fold) and a line for 2018 to 2023. In the promotion question one line in the facts table:「独立レビュー: 懸念あり（重い指摘 2 件）」. Sample (tests/gold_app_sample.py): write root/state/reviews.jsonl and reg.forward_event(name, v, "old_years", fig) for gold_sample_pool.

**Tests.** None asserts the absence. tests/test_fx_gold_app_views.py:283-297 should keep passing (`steps` ignores the event old_years: not in EVENT_JA).

**Traps.**
- latest_review without log_path reads the real project file, also in tests. It has no guard for a broken line: json.loads raises, and the whole page would fail.
- text_ja starts with a line break, and for None says「まだ終わっていません」: wrong for a version that failed or never had its gate.
- No review yet is normal: say so in a neutral way.
- All 14 GOLD reviews in reports/reviews/ have the verdict concern: 懸念あり must not look like an alarm.
- Evidence is text of an AI: only through md / inline of md.js, never as HTML.
- Add no holdout figures of our own beside the review. The hidden years (2021 to 2023) belong only on the human's screens, never in reports/ or wiki/.

## 3. 自動修正の質問: a title instead of a number

**Now.** views.py:170-173: title「自動修正 `<id>` をマージしますか？」, text = file list, replaced by the post's text when there is one. That text already has「・直した: **title** — summary」(ops/autofix_watch.py:296-299). The pin has no title (autofix_watch.py:322: sha, base, files, domain, status, posted_at). The questions for Merge / Discard (actions.py:192-199) use the number too.
Data: fixer.recent_proposals(n=10) (agent/fixer.py:279) = {id, domain, status, items: [titles of kind bug]} from state/autofix/proposals.jsonl + outcomes.jsonl. Item format: agents/prompts/fixer.md, part Output (kind, title, summary, fixed, files). ops reads this file already (AutofixWatch.check). Not in git.

**To do.** A helper in views.py, e.g. _fix_title(fid): 「12/16 の自動修正: 〈title〉」+「ほか n 件」, fallback「12/16 の自動修正」. Read self.base/"state"/"autofix"/"proposals.jsonl", as decisions() (views.py:177) builds its path. Send the id as a small extra field (e.g. note) and show it small in act.js question(). Use the same words in actions.py:196 and 198. Sample: write a proposals.jsonl for gold-20261216-040012. Do it together with the row on Merge / Discard in section G, which changes the same lines.

**Tests.** tests/test_fx_gold_app_views.py:174 (title). tests/test_fx_gold_app_actions.py, test_a_fix_is_merged_with_the_pin_and_discarded_after_a_question (asserts「本番のコードが変わります」). tests/test_domain_rules.py:41 replaces recent_proposals by a lambda without arguments: it breaks if callers pass new arguments.

**Traps.**
- recent_proposals(10) counts all domains: an older fix that still waits falls out. Look up by id instead.
- items also has bugs with fixed false (the post calls them 未対応): take only fixed ones for the title.
- The time in the id (<domain>-%Y%m%d-%H%M%S) is UTC: the 01:00 run carries the day before. Take the day from pin["posted_at"] in Japan time (agent.report.JST).
- isolated() of the sample does not patch fixer.PROPOSALS: reading the module constant would read the real file.
- live.js:76 only strips backticks from the title: no Markdown in it.

## 4. フォワード: 強い合格, 次の判定まで, demo EA

**Now.** Demo EA done by batch 1: views.forward gives host (views.py:286, from ops/gold_faults.py:57 lanes) and lane.js:18 shows a notice, only for NG (不明 and OK are not shown here). Open: lane.js:38-45 onDemo draws bars 営業日 (days / due_days), 決済, 強さ t. No tier, no words for the next look, no word on the order of the list.

**To do.** No API change: each item already has tier, tier_ja, slow (views.py:226) and demo.days, due_days, first (205-215). In onDemo (lane.js:38-45) add one line: PASSED[m.tier] (+「取引が少ない戦略」when slow) and「次の判定まで あと n 営業日」with n = due_days - days (「最初の判定まで…」when first). Above the list one small line: ordered by the strength of the pass, then R (_best_first, views.py:270), and the goals depend on the strength. Optional: also show host.word 不明. Use the same words at strategy.js:126 (now「N 営業日目の朝です。」).
Rules, config/fx.yaml:358-406: strong 10 days / 20 closes, standard 20 / 30, weak 40 / 60; slow ones 20/8, 40/12, 60/18; look_every_days 10; min_unseen_t 1.5. Take them from the answer, not as constants in JS.

**Tests.** tests/test_fx_gold_app_views.py:244-262 (data, should stay). tests/test_fx_gold_app_pages.py:1054-1061 test_the_forward_page_says_when_the_demo_does_not_trade. Discord's wording is asserted in tests/test_fx_gold_forward_rules.py:71-83 and 139: do not change that text.

**Traps.**
- n can be 0 or less when the look is due but not judged yet (forward.py:301-310): promise no number then. Discord says「次の判定は明朝」(forward.py:1147).
- n counts from the last evaluation (d.evaluated), not from now; mind weekends.
- Two names for one tier: PASSED.standard is「標準合格」, F.TIER_JA is「標準」.
- lane.js:16 returns early when there are no groups: the host notice is then hidden too.
- Show goals only for status forward, not for a candidate.

## 5. 研究: the next run in one line

**Now.** views.reports (views.py:457-465) returns only {reports, comments}; research.js:79-93 shows nothing about the schedule.
Data: running = research_lock_held(root) (fx/gold/gate.py:90; state/fx/gold/research.lock, its mtime = start, stale after 6 h). Next start: only Windows knows it, task botterter-agent-gold: Get-ScheduledTask gives .State, Get-ScheduledTaskInfo gives .NextRunTime. Checked read-only on the PC on 2026-12-26 (as the normal user): State Ready, NextRunTime filled; the task file gives SYSTEM read access, and ops already queries other tasks (ops/post_merge.py:248, 271). Skipped runs: state/gold_agent_skips.jsonl {scheduled, skipped, reason}, in Japanese by skipped_ja (ops/gold_watch_ja.py:227). Usual length: minutes of the last runs (views._runs()). None of these is in git.

**To do.** New small module, e.g. ops/gold_app/schedule.py: next_run() uses post_merge._ps (post_merge.py:217, returns (ok, text)) to print state and NextRunTime as epoch seconds. Cache it and refresh it in the background about every 10 min, never inside a request. Off Windows return None (sys.platform check, as ops/pc_state.py). Test hook: Views(root, settings, autofix, clock) is already injectable; add next_run=callable, so that tests and the sample give a made-up time and state. The one thing the cloud cannot check is the PowerShell line itself: keep it in one function and parse its output in another one that has a test. views.reports(): add e.g. next: {running_since, at, waiting, skipped}. research.js: one small line on top:「研究中です（19:00 から）」/「次の研究は 19:00 から（30〜60 分）」/ the last run was left out, with the reason.

**Tests.** tests/test_fx_gold_app_views.py:447 asserts d["r"] == {"reports": [], "comments": []} exactly: change it. 365-375 stay.

**Traps.**
- A run first waits up to 120 min while Claude Code is used on the PC (settings.yaml agent.busy_wait_minutes): the task is Running but there is no lock. Say 待っています, not 研究中.
- A run that finds state/agent.lock of another domain ends without a record.
- The research lock goes away before the fixer ends.
- NextRunTime is empty for a disabled task.
- Write no fixed times into the code: today the task has 6 starts a day; three of them (05:00, 09:00, 16:00) end by themselves on 2027-01-04 00:00, then 01:00, 13:00, 19:00 remain.
- Only 本番 is refreshed by a timer: show clock times, not「あと n 分」.

## 6. 研究: PC での作業待ち

**Now.** No list and no record of what was carried out. It is only said once: in the answer to a decision (ops/autofix_watch.py:203-206「…PC での作業が要るものは、まだ行われていません。」) and in the post of a proposal (299「・提案だけ（自動では直さないコード）」).
Data: answers = Views.decisions() (views.py:177; state/autofix/decisions.json: status resolved / dismissed, answer, closed_at, domains). reports/decisions.md (in git) is only its rendering, 30 days. Proposals = state/autofix/proposals.jsonl, items with kind protected {title, summary, concern}. reports/autofix/<id>.md (some in git) exist only for part of the runs. ops can read all of them on the PC; state/autofix/ is not in git.

**To do.** 1) A record of what is finished. Suggestion: append to outcomes.jsonl {type: "done", key: "decision/<key>" or "<proposal id>:<n>"}; the readers filter by type (agent/fixer.py:276, 280), so a new type does not disturb them. Plus a small CLI command for the session on the PC, named in agents/rules/dev.md.
2) views.reports(): pc: [{kind, key, title, text, ts}] = resolved gold decisions with an answer + protected items of domain gold, both without a done record.
3) research.js: list「PC での作業待ち n 件」, hidden when empty.
4) Sample: add an answered decision and a protected proposal.
How an entry is closed is a suggestion, not decided: ask the human first (section 5 of the main page).

**Tests.** The same exact equality, tests/test_fx_gold_app_views.py:447. New tests needed for the done record.

**Traps.**
- An answer like「今のまま」needs no work, and the code cannot tell: somebody has to close it.
- Old entries (several answers of 12/20 to 12/24, protected items of gold-20261220-120515, gold-20261220-160108, gold-20261221-040109) would all show at the first start, some perhaps finished: use a start date or mark them first, on the PC.
- decisions.json is shared by all domains: filter gold. Leave out dismissed ones.
- The same protected defect can come in several runs.
- Not checked: whether the guard on append-only records (agent runs) covers outcomes.jsonl.

## 7. バックテスト: one heading per day

**Now.** lane.js:66-79 tests(d): a block = tests of one module in a row, and every block is a section.group with its own h2 = the day of its first test. Two modules on one day give the same heading twice.

**To do.** In tests(d) work out each block's day beforehand and draw the h2 only when it differs from the block before; or group the blocks into one section per day, as inbox.js:33-34 does. In the second case app.css needs a gap between two .card.list in one section. Only JS / CSS, no API change.

**Tests.** None on the heading. tests/test_fx_gold_app_pages.py test_every_page_opens opens the page; tests/test_fx_gold_app_views.py:265-279 (data) is not touched. Add one page test: no heading twice in a row.

**Traps.**
- The order is by id; ts can be null (「日時の記録なし」) or not in order: compare with the neighbour, do not sort.
- more("blocks", blocks, 12, …) draws slices starting at 0 again: the heading must depend on the block's data, not on a variable that lives across draws.
- A block can span midnight: the day of its newest test counts, as today.
- The tab ゲート has the date in each row: no change there.

## For all of them

What the cloud has: of state/ only agent_runs.jsonl and reviews.jsonl are in git, plus reports/ (decisions.md, autofix/, reviews/). decisions.json, proposals.jsonl, outcomes.jsonl, the locks, the skip list and the registry exist there only as made-up data of tests/gold_app_sample.py. Extend the sample for every new field. `python tests/gold_app_sample.py <port> now` with PYTHONPATH=src serves the made-up app.

For all items:
- Paths in Views must go through self.base / self.root, never module constants (they point to the real project).
- Pages with buttons: ui.js uncover / SETTLE_MS (450 ms) guards against a double tap. New buttons and tables that appear late must not come under the finger.
- Section D touches the same functions as other sections: actions.py:186-199 (words of G), views.module and strategy.js (E). Plan the order of the commits with that in mind.
- Texts to adapt with the changes: HELP in web/settings.js (フォワード, バックテスト, 研究, 操作の決まり) and section 10 of wiki/markets/gold_live_runbook.md.

To check on the PC after the merge: the next-run line against the real scheduled task (as the service, LocalSystem; I read the task only as the normal user), and PC での作業待ち with the real files.

Not checked: whether the made-up settings of the tests contain live.max_modules, and how a new CLI command for 'done' fits into cli.py.

Order I suggest: フォワード and バックテスト (pages only), then 自動修正, then 独立レビュー, then 昇格の質問 (uses the review line), then the two 研究 rows. The first real promotion question is expected about 2027-01-23, earliest 01-06.
