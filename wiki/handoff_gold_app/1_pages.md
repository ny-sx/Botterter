# GOLD app, batch 2: figures, order of 本番 / 成績 / フォワード / 戦略 (sections E and D)

Part of the hand-over [../handoff_gold_app.md](../handoff_gold_app.md), for the app project only. Read from the code of
`main` 48284e2 (batch 1 = c3bbe98) on 2026-12-26, not run: line numbers are of that commit, check a claim before you build
on it. `web/` = `src/botterter/ops/gold_app/web/`; other names without a folder are in `src/botterter/ops/gold_app/` or
`src/botterter/ops/`. Size: small = a few lines, medium = one function and its tests, large = many places.

| # | Item | State | Size |
|---|---|---|---|
| 1 | 本番: next stop in the first line | open | small |
| 2 | 本番: order 建玉, 損失の上限, 予定, 戦略, MT5 | open | small |
| 3 | 本番: five strategies and 「ほか n 本」, most urgent first | open | small |
| 4 | 本番: the bar only when half or less is left | open | small |
| 5 | 本番: 「今日は新規なし」 for a strategy at its own daily limit | open | medium |
| 6 | 本番: 「想定より悪い」 without alarm colour | done | nothing to do |
| 7 | 本番・成績: press the whole row, the running version | partly | small |
| 8 | 成績: today / this week per strategy, sorted, 外した戦略 | open | medium |
| 9 | 本番以外: 「更新できません」 under the title | partly | small |
| 10 | フォワード totals and curve: leave out the excluded trades | open | small |
| 11 | ゲート: 「選んだ設定・全期間」 and apart from the figures of the verdict | open | small |
| 12 | 終わった戦略: right group, with its end | open | medium |
| 13 | 今朝の集計, and R first with the account's size | open | medium |
| 14 | 取引: dates on closes, unknown risk, 300 newest | open | small |

## 1. 本番: next stop in the first line

**Now.** Paths: web/ = src/botterter/ops/gold_app/web/, views.py = src/botterter/ops/gold_app/views.py. state() web/live.js:109-129 says 「稼働中」 plus 「新規エントリーあり」 (or 「市場は閉まっています…」) and nothing about the next stop. It stands only in the list 「予定」 (agenda(), live.js:293-300), the second-last card. The data is already in /api/live: `agenda` [{kind, ts, from, to, name}] (7 days, releases.ahead) and `rests` [{key, from, to, name, on}], all in UTC seconds.

**To do.** JS only, web/live.js. Add a helper next(d): write chainEnd(windows, t), the JS twin of control.chain_end (src/botterter/fx/gold/control.py:357). From d.rests and from d.agenda, each list by itself as gold_holds.states() does (:162, :168), leave out what belongs to the stop that is on now: every window with from <= (chainEnd(list, d.now) ?? d.now). Put what is left together, sort by from, take the first; its end is chainEnd(all of these, its from). Text: 「次の停止 22:15〜22:45（小売売上高）」; put the day in front with the existing when()/day() when from is not today in Japan. Skip it when d.stopped, when nothing is ahead, and in the kept copy (stale() draws that one). Add it in state() as a DIRECT child small(...) of section.state, in both returns (line 119 and line 128), like where(d). Then 「新規エントリーあり」 can go or stay.

**Tests.** tests/test_fx_gold_app_pages.py:411-419 asserts 「新規エントリーあり」 (present when open, absent when closed). :470-500 全停止 must stay on the first screen on the 320 px phone in every state. No test for the next stop.

**Traps.** Width: beside the 全停止 pill about 193 px are free on the iPhone and 120 px on the small one (measured); the text needs about 245, so it gets its own line in the box. A direct child `.small` of `.state.calm` spans the whole width (app.css:184), a child of the inner div does not. FRB 政策金利 and FOMC 記者会見 overlap: without merging, the end is wrong. When d.calendar is false (calendar not read) say nothing; do not suggest there is no stop. While a window is on, states() already says so, to the end of all windows that touch it. from > d.now alone is not enough: it would name the second of two overlapping windows (FOMC 記者会見 while the window of FRB 政策金利 is on) as the next stop. On low screens (max-height 620px, app.css:188-191) `.state > p:not(.light)` moves below 全停止.

## 2. 本番: order 建玉, 損失の上限, 予定, 戦略, MT5

**Now.** page() web/live.js:66-68: left column room, positions; right column modules, agenda, health. A phone stacks them: 損失の上限 → 建玉 → 戦略 → 予定 → PC と MT5 の状態.

**To do.** live.js:66-68: left div positions(d, at), room(d.account, at), agenda(d); right div modules(d), health(d). `.cols` is flex column on a phone and a 2-column grid on a PC (app.css:135, 486), so this order gives the wanted one on both. positions and room stay behind `d.account &&`.

**Tests.** None asserts the order. Texts used there: pages test :487 「建玉 n 件」, :994 「リハーサルの戦略 2 本」, :1028-1038. Also change the description of 本番: settings.js:171 (HELP) and wiki/markets/gold_live_runbook.md:211.

**Traps.** The card title today is 「PC と MT5 の状態」 (batch 1 added フォワードの EA and 自動処理), not 「MT5 の状態」 as the plan writes.

## 3. 本番: five strategies and 「ほか n 本」, most urgent first

**Now.** modules() live.js:281-291 draws all of d.modules, unsorted (slot order from live.judge_live). A row is item(null, …), so only the name is a link.

**To do.** In modules(): sort a copy: m.why first, then by the least share left = min(m.left_r / m.limit_r, m.trial_limit ? m.trial_left / m.trial_limit : 1). Draw with more('live-modules', sorted, 5, (xs) => h('div', {}, xs.map(row))) from ui.js:184. more() writes 「ほか n 件を表示」: add an optional unit parameter (default 件) for 「ほか 9 本を表示」. Make the row a link like in 成績 (see 本番・成績).

**Tests.** No test on order or number. The sample has 2 live modules: for >5, lay `modules` over /api/live with s.views.over (pattern at pages test :1046).

**Traps.** Sort by the trial money too: in a trial that is usually the nearer end. A strategy with `why` can have much left and would fall behind 「ほか n 本」 if sorted by what is left only. The real account has at most 3 (config/fx.yaml live.max_modules: 3), the rehearsal 11+. more() keeps its open state by id.

## 4. 本番: the bar only when half or less is left

**Now.** toGo(m) live.js:274-279 always draws one bar (試用の損失の枠, or 外す基準まで), and a second one (R) when that is nearer and under half. Used in the list (live.js:287) and on the strategy page (liveCard, strategy.js:109). meter() is in ui.js:209.

**To do.** Give toGo a flag for the list. There: share left > .5 → a small line with the same words, 「試用の損失の枠 あと 32,310 円」 / 「外す基準まで あと 11.9 R」; share <= .5 → meter as now. Keep the rule that chooses which of the two is shown. Leave the strategy page as it is (always the bar).

**Tests.** tests/test_fx_gold_app_pages.py:1009-1021 reads only `.meter` elements and asserts bars at 51 %, 50.7 % and 83 % left: it must change. :1028-1029 wants 「試用の損失の枠」, 「外す基準まで」, 「あと 32,310 円」, 「試用 12 / 30 回」 anywhere on the page: keep these exact words in the small lines and it passes.

**Traps.** left_r counts from the present fall (dd_now) since batch 1, so it can be right that a strategy at its best has the full limit left. trial_left can exceed trial_limit (sample: 32,310 of 30,000). trial_left / trial_limit are null outside a trial and while the EA does not know the balance yet.

## 5. 本番: 「今日は新規なし」 for a strategy at its own daily limit

**Now.** Missing everywhere. The EA stops one module for the day when its closed trades today + its open trade < -day_start_balance x module_daily_loss_pct (2 %) (mql5/Include/Botterter/Gold/Framework.mqh:1609-1617). The status file has only the account's day_halted, nothing per module (Framework.mqh:1052). The EA writes a skip with reason `module_loss` for each signal it then refuses (Framework.mqh:1553-1557), in skips_<login>.csv.

**To do.** Python: NOT in live.judge_live: the automatic removal from the real account runs through it. Write a helper in ops/gold_panel.py that never raises, e.g. day_full(row, s, trades, skips, lim, today), and call it at both places in views.py that make a live row: live() (its snapshot has status, trades and limits) and _on_live(). Read the skip file once per answer. It is true when (net of this magic's trades closed on the server day `today`) + (profit of its open_positions, as in _trial_left :678-685) < -float(s['day_start_balance']) * lim['module_daily_loss_pct'] / 100, OR host_skips(g, RH.prefix(root)) has a `module_loss` row of today for the magic. Limits: RH.limits(root)[0]. False without a status, without day_start_balance, or when the status is stale. Give the value to Views._live_module (views.py:146) as one more argument; it is not a key of the row. JS: chip or small 「今日は新規なし」 in the row of modules(), live.js.

**Tests.** tests/gold_app_sample.py write_status (~line 184) has no day_start_balance: add it. tests/test_fx_gold_app_views.py:209 and :312 want the live figures of /api/live, strategies and module to be equal: one helper for both places keeps that. New tests: one with a loss over the limit, one with a skip only.

**Traps.** The closed trades alone are not enough: the EA latches the halt on the floating loss, and it stays after the price comes back; the skip row is then the only sign, and only once a signal came. So the word can be missing although the module is halted; never write the opposite (「新規あり」) from this. The forward demo has another limit (forward_module_daily_loss_pct 1.2): do not use this for demo figures. Do not change the EA for it. The day is the server's day, not Japan's. In a closed market the new day has not begun for the EA (C.gold_day): show it only while the market is open, or use that day. After a restart of the EA within the day its latch is gone: it rebuilds only the closed trades of the day (Framework.mqh:449-469) and may trade again, while the skip row from before is still there, so the word can also stand too long; the status file has nothing to tell this, accept it. Treat day_start_balance = 0 like a missing one: the EA writes 0 until it knows the balance.

## 6. 本番: 「想定より悪い」 without alarm colour

**Now.** live.js:286 `m.expected && line(m.expected, null, "small")`: small grey ink, no notice; the same in results.js:57 and strategy.js:107. Text from gold_live_report.expected_text (src/botterter/ops/gold_live_report.py:170-176): 「想定より悪い（-3.1〜+4.2 R）」, 「想定の範囲内（…）」, 「想定より良い（…）」, 「想定は計算できません」.

**Tests.** none

**Traps.** The present state is what the plan wants; keep it when the rows are rebuilt. Optional, not in the plan: leave 「想定の範囲内」 out of the lists of 本番 and 成績 (it stays on the strategy page) and write 「想定より悪い」 in normal ink. expected_text also feeds the Discord posts: do not change its words for this.

## 7. 本番・成績: press the whole row, the running version

**Now.** Done by batch 1: the name links to the RUNNING version, named(m) web/md.js:10 builds name@version, and /api/live + /api/results send version and tag. Open: the row is item(null, …) in modules() live.js:284 and in `module` results.js:56, so only the underlined name can be pressed. Trades in 成績 use code(t.name) (results.js:15), and _trades (views.py:365-371) sends no version, so that link opens the newest version. lane.js:74 (head of a block of tests) also links by the name alone.

**To do.** Rows: item(`#/module/${m.name}@${m.version}`, line([h('b', {}, m.name), m.tag && h('small', {}, ` 版 ${m.tag}`)], …)) in results.js:56 and live.js:284; best a second helper beside named() in md.js that gives the name without a link. Trades: add `"version": x.version` in Views._trades (the host log has the column) and make the whole row of a trade a link too, in trade() (results.js:11-17): item(named ? `#/module/${t.name}@${t.version}` : null, line(named ? h('b', {}, t.name) : time, …), …). Do not call named(t) there: trade() has a parameter `named` that hides the function named() of md.js, so it would be true(t), a TypeError, and 成績 would say 「表示できません」. lane.js:74: add @${ts[0].version}. Positions (live.js:262) can do the same; they have the version already.

**Tests.** tests/test_fx_gold_app_pages.py:1041-1051 wants 「版 0441」 exactly twice on 本番. No test on links. test_every_page_opens (:176) catches slips and sideways scrolling.

**Traps.** named() returns an <a>: inside a row that is itself an <a> that is a link in a link; the inner one must be plain text. fold() / buttons must not go inside a link row either. The plan's sentence 「いちばん新しい版が開く」 is outdated for the names in 本番 and 成績, still true for the trades. views.module() without a version opens the newest GATED version, else the newest tested one (views.py:331-332): that is right already.

## 8. 成績: today / this week per strategy, sorted, 外した戦略

**Now.** Views.results views.py:485-507: `modules` come from L.judge_live, which skips every version with a live_retired event (live.py:704); order = slot number. The days, charts and trades come from all trades of the host, so after a removal 「戦略ごと」 no longer adds up to 「通算の損益」. results.js:56-57 and :69 draw name, net, trades, R, expected.

**To do.** views.py results(): per row add e.g. `spans`: {"今日": {net, r, trades}, "今週": {…}} from the row's own trades, mine = L._own(t, r['magic'], date.fromisoformat(r['since'])) (live.py:658; during a rehearsal t also holds the trades of an earlier rehearsal with the same magic), using mine for t in LR.between(t, a, b), LR.money, LR.r_sum with a = today, and today - timedelta(days=today.weekday()). Add `gone`: every trade that no row counts (its magic is not in the rows, or it closed before that row's `since`), grouped by (magic, module, version); same fields + `ended` = ts of the live_retired event and its why from L.registry(self.root).forward_events(name, version), null when there is none. In a rehearsal such trades without an event come from an earlier rehearsal: call them 「前のリハーサル」, not 「外した戦略」. Guard with len(t): without any log the frame has no columns. Give both one set of tags: P.tagged(rows, others) (gold_panel.py:133) or P.tags. Sort both by net, largest first. results.js: a line 「今日 … 円　今週 … 円」 where trades > 0, and a second list 「外した戦略」 under 「戦略ごと」, only when it is not empty. Model for the words: gone_modules gold_live_report.py:209-214.

**Tests.** tests/test_fx_gold_app_views.py:399-409 (day sums, module names, 今週 from 2026-12-14) and :420-430 (tags in results) stay valid. :448 the empty lane. New: a live_retired event in the sample's registry → the version is in `gone`, and modules + gone = the sum of days.

**Traps.** L.registry(root), not GoldRegistry(root): in a rehearsal the books are a copy (RH.books), and the removal is only there. gone_modules returns finished text for Discord and groups by name only: take the idea, not the function. A version that is stopped but not yet recorded still has a row with `why`: that is no 外した. Do not compute this in JS from d.trades: that list is cut at 300. The EA's log also holds trades that a kill closed; on the live account they count (runbook :89), so do NOT apply excluded.without here. The strategy page of a removed version has live = null (views.py:353); a fallback there is optional.

## 9. 本番以外: 「更新できません」 under the title

**Now.** Done by batch 1 in app.js show(): a page older than 60 s (FRESH_MS :23) whose refresh fails stays, and a bar above the tabs says 「PC につながりません。これは 12/26 17:58 の内容です。」 or 「PC の中でエラーが起きています。これは … の内容です。」 (:161-166). It is tried once more after 2.5 s (:143-148) and then every 15 s while the message stands (`aged`, :228-231); it goes away by itself (:176-177). Open: it is a bar at the bottom and not under the title; when the human asked for the refresh (tab pressed again, asked = true) the whole page is replaced by 「つながりません」/「表示できません」 (:160-168) and what could be read is gone.

**To do.** Decided for this hand-over: the bar stays, because it says the same and tries again by itself (say so in the report). Open is one thing: at app.js:160-168, when quiet && asked (the human pressed the tab again) and the page on the screen is the right one, keep it and show the same message instead of problem(e), so that what could be read does not vanish. Not when a problem(e) page itself is what stands there: mark it (e.g. page.fault = true) and replace it as today. And only while mine === turn, as in :162.

**Tests.** tests/test_fx_gold_app_pages.py:315-335 (text 「PC につながりません。これは … の内容です」 in #bars, exactly one bar, silent for a short absence), :338-350 (no word on the next page), :393-399 (a page opened new says 「つながりません」 and has 「本番を止めるとき」), :365.

**Traps.** The plan's 「読み直しに失敗しても黙っている」 is no longer true. #top is sticky and in a grid on the PC (app.css:474): a second line changes its height. The page of a first load has nothing to keep: there problem(e) with 全停止 must stay. Leave 本番 out: it has lastLive()/stale().

## 10. フォワード totals and curve: leave out the excluded trades

**Now.** F.host_trades(g) is used unfiltered in views.py:199 (_demo_today), :282 (forward: net, r, trades, today, curve) and :360 (_demo_trades: curve and list of the strategy page). The rows of the list come from forward_state.json, where evaluate_versions leaves them out (src/botterter/fx/gold/forward.py:755-756), and so does the Discord post (:1090-1091). EVENT_JA (views.py:54) has no `excluded`, so 「これまで」 is silent about it.

**To do.** One helper in Views, e.g. _demo_log(g): with GoldRegistry(root=self.root) as reg: return without(F.host_trades(g), excluded_positions(reg)) (from ...fx.gold.excluded; live.by_side, live.py:804, already does exactly this). Use it in the three places. Add to EVENT_JA: "excluded": "取引をフォワードの集計から外した"; the event's detail has `why` in Japanese and steps shows it. Show on the demo card what was left out as Discord does (「ほかに強制決済 1 回（集計外、… 円）」): the count per version is in the morning row (`excluded`, forward.py:805), sum the net from excluded_positions(reg).

**Tests.** tests/test_fx_gold_app_views.py:257-259 (d.trades = sum of the rows, r = sum of r) and :294-295 (demo_trades = demo.trades) hold already, because the sample has no excluded trade: add one (reg.forward_event(name, version, "excluded", {"position": id, "net": …, "r": …, "why": …}) for a trade that is in host_111.csv and NOT in the row). tests/test_fx_gold_excluded.py shows how.

**Traps.** The live log (results(), judge_live) must NOT be filtered: on the live account a kill counts. Open the registry once per page (it is a file). host_trades returns an empty frame without columns when there is no log: without() handles that. Even after this the total and the rows differ by the trades since the morning: see 今朝の集計.

## 11. ゲート: 「選んだ設定・全期間」 and apart from the figures of the verdict

**Now.** _gate views.py:383-411 makes curve and stats from every run of the chosen grid point over the whole window. gate() strategy.js:148-151 titles the chart 「累計の損益（ゲート）」 with the note 「選んだ設定: …」, and the tiles PF / 勝率 / 最大の下落 (stats(), lane.js:107) follow without a heading. Discord does say it: 「累積損益（円、採用パラメータで全期間）」 (src/botterter/ops/gold_report.py:402).

**To do.** strategy.js gate(): title 「累計の損益（選んだ設定・全期間）」; an h3 with the same words over stats(); a short note: 「設定は、色の付いた最終確認期間より前のデータで選びました。合否は、上の項目で決まります。」. Optional, not in the plan (it asks only for the heading and for a clear distance to the figures of the verdict): the total with the setting chosen anew for each window; for that add "walk": s.get("oos_net") in _gate's `out` (summary key oos_net, gate.py:431) and write it into the chart's note: 「区間ごとに直前までのデータで選び直した合計は … 円」. No change in Python is needed without that line.

**Tests.** none asserts the title. tests/test_fx_gold_app_views.py:289-293 only curve = stats.net.

**Traps.** stats() is shared with the page of one test (lane.js:97), where the words would be wrong: put the heading into gate(), not into stats(). Do not put oos_net beside the verdict: by the human's decision of 2026-12-21 it is shown but does not decide, and there it would look like a failed condition. oos_net does not contain the final period (holdout), the curve does. Old gate results may lack keys: use .get.

## 12. 終わった戦略: right group, with its end

**Now.** Views.strategies views.py:256 takes the version with the smallest stage index; `test` (index 4) stands before `out` (5) in STAGES (:43-48). So a strategy whose gated version ended but that also has an ungated version stands under 「探索テストだけ」. FIGURES.out strategy.js:57-58 shows the date of the GATE and 「ゲートの最終確認 +x R」, also for a version that left the demo or the live account.

**To do.** views.py:256: TEST = 4 (index of "test"); of = {v: stage.get(reg.status(name, v), len(STAGES) - 1) for v in at}; version = min(at, key=lambda v: (min(of[v], TEST), -at[v], v)); k = of[version]. Then the version that was sent or tested last wins between the two groups. For group out add to the item `end`: {ts, text, r, net}: a version with a `live_retired` event, whatever its status says → its live result, see `live_retired` below (registry.status, registry.py:361-364, says `removed` when both events are there, and a live version that the demo throws out gets both); else status removed → event `removed` (ts, why/reason through F.reason_ja) and the figures of item.demo (rows of versions that left stay in forward_state.json, frozen at the end); `live_retired` (status retired or removed) → the ts and why of that event, and the live trades of the magic from the REAL account's log, F.host_trades(g, "live-"), summed with LR.r_sum and LR.money. Not RH.prefix(self.root) as in results(): during a rehearsal that is `rehearse-`, another account with the same magics; declined → approval ts + demo; gate failed → gate ts and holdout_r as now; tainted → no figure. strategy.js FIGURES.out: date(m.end.ts), then 「デモの結果 +x R」 / 「本番の結果 …」 / 「ゲートの最終確認 …」. Sort the group out by end.ts, the newest first (today it falls back to -ts, the time last sent or tested, views.py:262-266). Every item of the group needs an `end`, else FIGURES.out throws and the whole page 戦略 says 「表示できません」: without an event (tainted, a status nobody knows) use {ts: at[version], text: null, r: null, net: null}; a version that was removed before it had a morning row (rejected by the reviewer while waiting, agent/review.py:99, or removed on the day it entered) has item.demo = null: show its date and reason, and no figure.

**Tests.** tests/test_fx_gold_app_views.py:214-235: two tested versions → the newer; the older one queued → `next` with that one; unknown statuses → `out`. The rule above keeps all three. :193-211 places the sample's removed and failed modules in `out`. New: a removed version + an older ungated one → out.

**Traps.** The plan says 「ゲートまで進んだ版を先に選ぶ」. Taken literally, a new version that is being tested after a failed gate would be hidden under 終了. The rule above is the decided one: name it in the report. The `removed` event has no `r` in its detail (forward.py:949-951), and three writers use only `why` or `reason` (:407, :451, :924, agent/review.py:99): take R from the row. live_retired has r only from live.py:770, not from :541, :594 or registry.retire. `at[v]` is the last time sent OR tested.

## 13. 今朝の集計, and R first with the account's size

**Now.** Per-strategy figures (r, net, 決済, days, t, 下落) come from the morning's evaluation (F.last_rows, views.py:206-215); the total, the curve, 今日 and the trade list come from the log now. lane.js:19-21 leads with yen: 「デモの損益（確認中の戦略の合計）」 heroPnl(d.net), R small below; :25 says only 「進み具合は 12/26 7:02 の集計」. The strategy page (demoCard strategy.js:112-131) leads with R already but names neither the time nor the size. The list rows (lane.js:40) and 戦略 (strategy.js:51) lead with R already.

**To do.** lane.js:19-21: heroPnl(d.r, 'R') first, then 「…円　決済 n 回　今日 …」, then small 「デモ口座 300 万円、1 回のリスク 0.3 %」; over the groups 「今朝の集計（12/26 7:02）」 with stamp(d.evaluated). demoCard: the same line 「今朝の集計 …」 under the figures, and the account line. Python: forward() and module() give `evaluated` (forward has it, module does not) and `demo_account`: {balance: g['forward']['start_balance'], risk_pct: load_gold_limits(self.root)['forward_risk_per_trade_pct']} (3,000,000 and 0.3 today, config/fx.yaml:359, config/fx_gold_risk_limits.yaml:34). short() in ui.js:81 gives 「300万」. The gate's yen are those of a fixed 0.01 lot, whatever the account (tester.fixed_lots, config/fx.yaml:268; the deposit only sets the % and the loss limits, 300,000 円 since 2026-12-23, 100,000 before, :261). Optional, not in the plan: 「円は、いつも 0.01 ロットで取引したときの額です」 on that card. Do not write 「30 万円で計算」.

**Tests.** tests/test_fx_gold_app_pages.py:1056 waits for 「デモの損益」 on フォワード: keep the words or change it. views test :255-262 (evaluated = NOW - 9 h). HELP texts settings.js:174.

**Traps.** The curve is drawn in yen (points [day, JPY, R], charts.js:118-180, the figure at its end is yen): with R as the headline say 「円」 in its title or add a unit option; its table has both. Do not write 今朝の集計 over the total: that one is live. A version that entered the demo today has no morning row, so it is in no total (`on`, views.py:281). `evaluated` can be null (no evaluation yet) or older than today (a research run holds it back): show the date, not only 「今朝」. The alternative (take r, net, trades per strategy from the log too) also works, but look_day, days, t and dd_r must stay the morning's. A small() put straight into a column of `.cols` gets margin -12px 4px 24px (app.css:134, made for a note under a group): 「今朝の集計（…）」 over the groups needs a margin of its own. When item 6 of 4_looks.md moves the candidates under the chart on the left, the line must cover both columns.

## 14. 取引: dates on closes, unknown risk, 300 newest

**Now.** trade() results.js:11-17: 「12/15 23:10→2:40」, the close without its day; pnl(t.r, 'R') always. _trades views.py:365-371 sends r as it is in the log: a position adopted without a known risk has risk_money 0 and r 0 (Framework.mqh:1322), so the page shows 「0.0 R」. head(MAX_TRADES) = 300 (views.py:51) cuts without a word; the fold on the strategy page says 「取引 n 件」 with the cut number (strategy.js:129).

**To do.** views.py _trades: "r": x.r if x.risk_money > 0 else None (NaN > 0 is False, which is right). results.js trade(): right side t.r === null ? null : pnl(t.r, 'R'); time = stamp(opened)→(same Japan day ? clock(closed) : stamp(closed)), compare day(opened) === day(closed). Count: results() already gives it (sum of days' trades = `trades` in results()); below the list, when d.trades.length < trades: small('新しいほうから 300 件です。') like lane.js:78. For the demo add `count`: len(t) in _demo_trades (views.py:362) and use it in the fold's title.

**Tests.** tests/test_fx_gold_app_views.py:403 (sum of days = len(trades)), :295-296 (demo trades). The pages have no test on a trade row; add one with a trade over midnight and one with risk_money 0. `_every_page_opens` checks that nothing scrolls sideways on the small iPhone.

**Traps.** pnl(null, 'R') draws 「—」, not nothing: leave the element out. line() drops a falsy right side, so null is fine. Sums must keep using LR.r_sum / L.known_risk (they skip these trades already): do not sum the list. The second line is long on 320 px: 「12/15 23:10→12/16 2:40　買い 0.01　時間切れ」 with R at the right; look at it there. The comparison is Japan's day, the days of 成績 are the server's.

## For all of them

Common facts
- All of sections D (my rows) and E are open except: 想定より悪い (done), the links to the running version (done), 更新できません (mostly done in another form). Batch 1 also already did, near these items: 入出金 without late closes, Japanese reasons (forward.reason_ja), the true left_r (dd_now), the trial money (trial_left / trial_limit), tags for two versions of one name, リハーサル instead of 本番 in the words.
- /api/live is asked every 15 s: keep new work there cheap. The live page is redrawn only when its JSON changes (`same`, live.js:53), so a text that depends on the clock alone does not refresh; compute from d.now and fields that change.
- The last live answer is kept in localStorage under KEPT = "gold.live.3" (live.js:9) and drawn by the new code after an update: new fields can be missing in it. Read them defensively, or raise the number and add the old key to the list in line 10.
- Files under web/ are read once at the server's start (server.py _page): restart the sample server after a change. No build step, no inline script (CSP), no emoji in the app, every text in Japanese.
- Sample: tests/gold_app_sample.py; `PYTHONPATH=src python tests/gold_app_sample.py <port> [now]`, code 1234 5678. It has 2 live, 1 candidate, 3 forward (all have passed their gate: tests/gold_app_sample.py:308 asserts it), 1 queued, 1 failed, 1 removed module; no excluded trade, no live_retired version, no trade with risk 0, no day_start_balance in the status. These four have to be added for the tests of section E. Changing the shared world changes counts in test_fx_gold_app_views.py: build an own world in the new test (build(tmp_path)), as several tests there do.

Order that saves work: (1) the helper for the filtered demo log + 今朝の集計 + trades (views.py), (2) results(): per strategy + gone, (3) strategies(): groups and end, (4) day_full (gold_panel.py, views.py), (5) live.js order / rows / next stop, (6) texts of settings.js HELP and gold_live_runbook.md section 10 (lines 211-214).

Conflicts with other rows of the plan: the フォワード row (「次の判定まで あと n 営業日」, state of the demo's EA) edits the same lines lane.js:18-45; section H (bars grey, tiles, line breaks) edits meter(), goal() and app.css:275-284; the strategy page's 独立レビュー card edits strategy.js:81-83.

Do not change for these items: gates, limits, EA, decide / decide_live, and the texts that Discord shares (LR.expected_text, gone_modules, P.room keys 「最高値から」「開始時から」).
