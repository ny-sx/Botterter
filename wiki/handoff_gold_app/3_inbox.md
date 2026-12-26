# GOLD app, batch 2: お知らせ (section F)

Part of the hand-over [../handoff_gold_app.md](../handoff_gold_app.md), for the app project only. Read from the code of
`main` 48284e2 (batch 1 = c3bbe98) on 2026-12-26, not run: line numbers are of that commit, check a claim before you build
on it. `web/` = `src/botterter/ops/gold_app/web/`; other names without a folder are in `src/botterter/ops/gold_app/` or
`src/botterter/ops/`. Size: small = a few lines, medium = one function and its tests, large = many places.

| # | Item | State | Size |
|---|---|---|---|
| 1 | お知らせ: 大事なもの first, chip 未回答 | open | medium |
| 2 | お知らせ: the filter when it is opened from the bell | open | small |
| 3 | buttons on alerts; names that exist only on Discord | partly | medium |
| 4 | right categories | open | small |
| 5 | failures of a merge or a restart ring, success is quiet | partly | small |
| 6 | the gate's verdict in the first line | open | small |
| 7 | attachments kept for a year | open | small |
| 8 | questions answered on Discord become read; すべて既読 | open | medium |

## 1. お知らせ: 大事なもの first, chip 未回答

**Now.** web/inbox.js:7 `let category = ""` = すべて is what opens first. Chips (inbox.js:58-60) = すべて + me.categories, in the order of store.CATEGORIES. The list comes from `inbox?category=<one key>`; server.py:322 `_inbox` passes that one key to store.py:141 `Store.inbox`, which filters `category = ?`; an empty key = all. The bell counts the kinds in `me.counted` (server.py:319 -> store.py:173 `Store.counted`: the switches that are on; for a PC with all off, a phone's first choices). Nothing in a row says that a question is still open: only the unread dot (inbox.js:15), and that goes away when the post is opened (server.py:331 mark_read), answered or not. The page of one post does know it: server.py:332 asks `views.question(ref)`.

**To do.** 1) Server: let `_inbox` take a pseudo key, e.g. `category=main` -> the list store.counted(device); let Store.inbox take several categories (`category in (?, ?, ..)`, as in `unread`, store.py:178-185). Keep the paging by `before` in SQL, do not filter in the page.
2) `_inbox` gives per row `open: bool` = category is todo and ref is in {t['ref'] for t in await asyncio.to_thread(self.views.todo)}; catch an error there (open = false), the list must still come.
3) inbox.js: chips [{key:'main', name:'大事なもの'}, {key:'', name:'すべて'}, ...me.categories], default 'main'; in `entry()` add chip('未回答') (ui.js:117) in the meta line when x.open.
4) Section H needs it, do it here: `level` per row in `_inbox` from text.sign(x['text']) on the RAW text, before clean(): 🛑 ⛔ -> stop, ⚠ 🚫 📵 -> fault, else none; draw dot(level) beside the kind, with a hidden word (class sr, such as 「警報 」) because a dot is not read out; the clay dot stays for unread. This is item 3 of 4_looks.md (there only ⚠ is fault: the list here counts): mark it as done there.
5) Help text settings.js:177 (お知らせ) one sentence more.

**Tests.** tests/test_fx_gold_app_server.py:184-199 (test_the_inbox_and_what_was_read: list, category=live, before, file, X-Unread; extend it). tests/test_fx_gold_app_pages.py:702-713 and :883-891 go to #/inbox and wait for the word 「すべて」 and for a link to one post: the word stays, and todo is in 大事なもの, so they should hold. test_every_page_opens (:176) covers the page. No test asserts the default filter.

**Traps.**
- A phone with every switch off has counted = [] (store.py:176): 大事なもの would be empty for ever. Fall back to the kinds with first=True for the list, but leave the bell's number at 0 (test_fx_gold_app_push.py:363 asserts [0, 1]).
- On a phone's first settings 大事なもの is six of the nine kinds (all but test, forward, modules): it hides the test posts, but 日報 and ゲート stay between the questions. That is decided (the kinds that the bell counts): do not narrow it.
- The same question can have several posts with one ref; mark all of them or only the newest (store.last_post, store.py:156), decide once.
- The empty text 「まだ、お知らせはありません」 (inbox.js:63) is wrong for an empty filter.
- `items.length === k * PAGE` and `xs.length % PAGE` (inbox.js:28, 37) need full pages from the server.
- `me.counted` gets old: a switch in 設定 changes only me.prefs (settings.js:85), while 大事なもの comes from the server with the new switches. Set me.counted there too, or read /api/me again, or the list and its unread dots do not fit each other.

## 2. お知らせ: the filter when it is opened from the bell

**Now.** web/inbox.js:7-8: `category` and `pages` are module variables, so they live until the app is loaded again; nothing resets them. A chip calls again() (inbox.js:47-51) -> app.js:140 show({quiet, asked}) -> the whole page is built anew, so the chip row starts at scrollLeft 0 and the chosen chip can be out of sight on a phone (app.css:236 .filters scrolls sideways; on the PC it wraps, app.css:491). app.js already knows the way in: `ahead` (app.js:40) is true after a tap on a link or a notification and false after 戻る; it is set to false at the end of show() (app.js:185).

**To do.** app.js:140: pass it to the screen, `screen({args, me, quiet, opened: ahead, again})`. inbox.js `inbox({me, again, opened})`: `if (opened) { category = 'main'; pages = 1; }` before the first load. This also covers a second tap on the bell while お知らせ is open (app.js:202-210 sets ahead = true and refreshes), 戻る from a post (ahead false: the filter stays) and a tap on a chip (again(): ahead is false by then). Chosen chip in view: only after the page is in the document, i.e. in app.js right after `main.replaceChildren(page)` (line 181): for `main.querySelector('.filters')` set scrollLeft so that the button with aria-pressed=true is visible.

**Tests.** none for the filter. tests/test_fx_gold_app_pages.py:876-891 (戻る from strategy to post to list) must stay green. Write a new one in that file: choose a chip, open a post, 戻る -> chip kept; bell -> 大事なもの; chosen chip inside the window at device 'small'.

**Traps.**
- Do not use scrollIntoView for the chip: it also scrolls the page, and app.js:184 has its own scroll place.
- Setting scrollLeft inside inbox() does nothing: the element is not in the document yet. requestAnimationFrame is not safe either, show() may wait for a finger (app.js:172). strategy.js:25-31 keeps scrollLeft only because it redraws inside a box that is already shown.
- In show() `ahead` stays true at every early return: app.js:150, 166, 173 and 178 (178: a second tap on 本番 with nothing new). A 401 is none of them, it goes on to :185. After :178 a 戻る to お知らせ would count as opened and lose the chosen chip: set `ahead = false` there, too.
- The plan also names lane.js for this row. lane.js has no filter row; it has only `tabs('backtests', ...)` (lane.js:54), whose choice stays through the Map `opened` in ui.js `tabs()`, and the chosen one is always visible there. The stage filter of 戦略 (strategy.js:16) stays in the same way. Leave these two as they are.

## 3. buttons on alerts; names that exist only on Discord

**Now.** Buttons: inbox.js:67-70 `target(ref)` knows only module / test / report; post1 (inbox.js:72) shows one link 「この…を開く」. Alerts have ref null: fan.py:27 gives a ref only with a `strategy` key and not for view 'halt'; GoldWatch._tell / _once / _over (gold_watch.py:139-155) pass no ref. So a post about 本番 or フォワード leads nowhere. Names: batch 1 rewrote the faults with both names (gold_watch_ja.py:22 RESTART 「MT5 を再起動」（アプリか操作パネル）, :50, gold_watch.py:742, gold_holds.py:253, gold_panel.py:423 and :485). Still Discord only in posts that the app shows: autofix_watch.py:283-284 「下のボタンで選んでください（どれでもなければ「その他」で答えを書けます）」 / 「下のボタンで閉じてください（答えを残すときは「その他」）」 (the app's buttons are 「ほかの答えを書く」, 「解決済みにする」, 「対応しない」, act.js:187-190); gold_watch.py:217 「この投稿に返信すると、その内容は次の GOLD 研究が読んで答えます。」 (in the app: the comment form on the 日報 page). autofix_watch.py:329 「Merge / Discard を押してください」 is right today, because the app's buttons have the same names (act.js:184); section G renames them. gold_panel.py:797-799 「⚠ GOLD 本番の操作パネルを更新できていません。…」 (kind gold_live): only Discord's panel is old then, but in the app it rings as 「本番の警報」; say 「Discord の操作パネル」 in the app's text.

**To do.** 1) web/inbox.js: a fallback by kind when target(ref) gives nothing: live -> `#/live` 「本番を開く」, result -> `#/results` 「成績を開く」, forward -> `#/forward` 「フォワードを開く」, modules -> `#/strategies` 「戦略を開く」. This needs no new data and also works for old posts. No fallback for fault: posts about devices and the app, the worker, the forward demo, the settings file, the backup and secret access are all kind fault with ref null, the page cannot tell them apart. Let Notifier.tell (notify.py:71-74) store ref='page/settings' for the posts about devices and the app -> 「設定を開く」; old ones stay without a button. A fault about the forward demo or the worker is kind fault as well: give it a ref where it is sent, e.g. `_tell` in gold_watch.py knows its key: fwd_* -> ref 'page/forward'; worker, and the failed steps of the worker (gold_watch.py:401, sent with emit, not with _tell) -> ref 'page/live': only 本番 shows how the worker is (card 「PC と MT5 の状態」), フォワード shows only the demo's EA. Add the prefix 'page' to target() with an address of its own, `#/` + what follows 'page/': today it builds `#/${ref}`, and app.js has no route `/page/..`. The names there are 「本番」 / 「フォワード」 / 「設定」, because post1 adds 「を開く」. `ref` is free text for store and server.
2) fan.describe (fan.py:20): replace the Discord-only phrases in the text before it is kept, with the one table of (pattern, text) in gold_app/text.py that section G uses as well (5_words.md, item 2: モジュール -> 戦略): 「下のボタンで選んでください（…「その他」…）」 -> 「下のボタンで選んでください（どれでもなければ「ほかの答えを書く」）」, the one without options -> 「「解決済みにする」で閉じてください…」, 「この投稿に返信すると、」 -> 「日報の画面でコメントを書くと、」; with section G also Merge / Discard. Discord must get its event unchanged.
3) Posts about a version without a ref: gold_watch.py:300 (trial_passed), :306 (live_retired), :677 (removal rule): add ref=f'module/{key}'.

**Tests.** tests/test_fx_gold_app_push.py:155-164 (Discord gets every event unchanged), :178-192 (category, ref, text of describe; line 192 asserts the text 'x'). Add a case for each replaced phrase, and one that takes the real texts of autofix_watch / gold_watch, so that a changed wording is noticed. tests/test_fx_gold_watch_words.py asserts the texts of the watch: do not change those texts for the app.

**Traps.**
- Do not give an alert `strategy=` or `view=` to get a link: these make buttons on Discord (discord_bot.py:640-643). Use `ref=`.
- The ref of a todo post must stay decision/.., fix/.., module/..: views.question, store.last_post and store.answered look it up by that.
- Texts are replaced only when a post arrives: posts already stored keep the old words.
- Answers to a press on Discord never come to the app (gold_watch.py:582-584, the panel answers on Discord), so names like 「本番を全停止」 in those answers need no change.
- The Discord hints in notify.py:149-153, actions.py:271-284 and server.py:50 (/gold_app) are meant to name Discord.

## 4. right categories

**Now.** store.py:31-34 CATEGORIES (key, name, rings on a phone at first): live 本番の警報・動き yes; todo 答えが要るもの yes; result 本番の成績 yes; research 研究の日報 yes; gate ゲートの結果 yes; fault 故障・警告 yes; test バックテスト no; forward フォワードの状況 no; modules 戦略の一覧 no. A PC starts with all off. Batch 1 changed only the name of live. fan.py:14-16 maps the event kind to the key; an unknown kind -> fault; todo without `strategy` -> research (fan.py:25). Misfiled today: gold_watch.py:283 (entered the demo) and :311 (removed from it) are sent with the default kind 'daily' -> research; server.py:222 (device registered), :237 (PIN set), :380 (device removed), :212 (wrong code), actions.py:282 (PIN locked) and notify.py:149 (push faults of a device) go through Notifier.tell -> fault (notify.py:71-74: in the inbox, no notification, but counted by the bell); outcomes of presses not about the account -> research (notify.py:100, notify.done); 'pushed' / 'restarted' after a merge -> research.

**To do.** Rename in store.CATEGORIES: research -> 「研究の知らせ」, fault -> 「アプリ・故障」 (plan, section F). The registration, PIN and device posts are then under the right name with no other change. Entered / removed stay in research (see Traps). Outcomes of merge / discard / restart_ops in notify.done: category 'fault' in place of 'research' (see F5); the outcome of an answer (op answer) can stay in research. TITLE in notify.py:26 follows the names by itself. Adapt the help (settings.js:177) and the first comment of store.py:29.

**Tests.** tests/test_fx_gold_app_push.py:174-175 (every kind has a place; the set of fan's keys == the keys of CATEGORIES), :178-192 (table of kind -> key), :265-273 (titles 「故障・警告」 and 「お知らせ」, category fault), :276-277 (name of live), :311 (a dead device -> fault), :352 (a phone's first choices, the whole list in order), :357-363. tests/test_fx_gold_app_actions.py:345, 370, 404 (kind 'autofix' on Discord). tests/test_post_merge.py:267-268 (alert -> fault, autofix -> research). tests/test_fx_gold_app_server.py:205-209, :410.

**Traps.**
- Do not move a post by changing its event `kind`: discord_bot.route (discord_bot.py:289-304) chooses the Discord channel by kind; kind 'forward' would move entered / removed from the GOLD channel to the forward channel. The Discord side must stay as it is.
- forward is off at first and not counted by the bell: entered / removed posts would stop to ring and leave 大事なもの. Today they do ring (research is on). Decided for this hand-over: they stay in research, which is called 「研究の知らせ」 then, so that they ring as today (say so in the report).
- 「アプリ・故障」 is one renamed kind, not a new key: a new key needs a change of the stored data, see the end of this page.
- Rows already stored keep their old category.
- `tell()` has category 'fault' written into it (notify.py:74).

## 5. failures of a merge or a restart ring, success is quiet

**Now.** Done by batch 1: what goes wrong after a merge. autofix_watch.py:250-254 `_emit_post`: for gold a text that begins with ⚠ goes out as kind 'alert' -> fault: rings, urgent (notify.URGENT), title 故障・警告. All failure texts of post_merge.py begin with ⚠ (400, 428, 436, 439, 499, 504, 522). The check itself failing is told as a gold alert too (autofix_watch.py:336). Open: (a) a press in the app that did NOT work: actions._work -> notify.done (notify.py:95-106 in the file, function `done`) stores it as 'research' and sends no notification when account=False. So 「マージできませんでした…」 (autofix_watch.py:156), 「研究エージェントの実行中です…」 (:143), 「再起動しません…」 (post_merge.py:202) and ⚠ of gold_panel.attempt are silent if the page is closed by then. (b) Success is not quiet: ✅ / ♻ / ⬆ of post_merge go out as kind 'autofix' without key -> research, which is on for phones: they ring with the title 研究の日報.

**To do.** (a) Give done() the outcome: `await self.notifier.done(text, device, plan.account, shown, ok)` in actions._work (actions.py:244, `ok` is there at :236). In done(), which does not know the op today: hand it plan.ref as well. Category: 'live' if account; else 'research' for an answer that worked (ok and the ref begins with 'decision/', see F4); else 'fault' (merge / discard / restart_ops, and whatever did not work). When not account and not ok, put it on the outbox like an account outcome, with `but` = the device that showed it. Title: a text without a sign would be titled with the kind's name, fine for a failure. (b) Quiet success: let _emit_post add e.g. quiet=True (and category='fault': it then stands under アプリ・故障 like the answer to the press, F4; `fan.describe` ignores such a key today, fan.py:24, so let it take ev.get('category') first; tests/test_post_merge.py:268 changes then), and let Notifier.take store the post but not put it on the outbox when ev.get('quiet'). Extend notify.title (notify.py:31-35) with ♻ ⬆ 🔄 🗑 -> 「お知らせ」, if such posts are in fault and can ring at all.

**Tests.** tests/test_post_merge.py:258-269 (test_what_failed_after_a_merge_is_a_fault_in_the_gold_app: failure alert/fault/once, success autofix/research, hl unchanged). tests/test_fx_gold_app_push.py:188 (autofix without key -> research), :265-273. tests/test_fx_gold_app_actions.py:419-436 (rings only where it is not on the screen), :359-373, :392-404 (_said: exactly one Discord post of kind 'autofix').

**Traps.**
- `ok` is False for every answer that does not begin with a sign in WORKED (actions.py:47), also for 「自動修正 `x` は既にマージ済みです。」 and 「研究エージェントの実行中です。」: these would ring as faults on the other devices. With the page open the pressing device is left out (`but`), the others are not.
- A merge pressed on Discord is answered only there (discord_bot.py:785-803): nothing arrives in the app.
- Keep kind 'autofix' for Discord on success and keep `once=True` on failures (alerts.Throttle would drop a second equal one).
- ops exits a few seconds after 「♻ ops を再起動します」: PostMerge waits for notifier.idle() (app.py:718), so do not add slow work to the outbox there.
- ops, domain hl: must not change.

## 6. the gate's verdict in the first line

**Now.** gold_report.py:185-206 `gate_text`: line 1 「🚦 **GOLD ゲート** `name`」, line 2 what the module does (summary_line), line 3 「✅ **合格（強い合格）** → フォワード用ホスト EA…」 or 「❌ **不合格**」. In a notification line 2 wraps, so the verdict is on the 4th-5th line. The notification's title is 「ゲートの結果」 (store.CATEGORIES).

**To do.** gate_text: put the verdict into line 1 and keep the name at its end: passed: f"✅ **GOLD ゲート 合格{f'（{tier}）' if tier else ''}** `{name}`", failed: f"❌ **GOLD ゲート 不合格** `{name}`"; then the summary line; then, for a pass only, 「フォワード用ホスト EA（KIWAMI デモ）に組み込みます」. `tier` comes from _tier() (gold_report.py:169) = forward.TIER_JA (強い合格 / 標準 / 弱い合格) and can be '' (then without the brackets, as gold_report.py:188 does it today; tests/test_fx_gold_report.py:210-217). This one text goes to Discord and the app: the Discord post changes too, which is fine (gold_manual.py says only 「✅ なら…❌ なら」).

**Tests.** tests/test_fx_gold_lane.py:430-434 (「GOLD ゲート」 in the text of kind gate; and `"✅ **合格**" in texts`: this one breaks, change it). The same line is asserted in tests/test_fx_gold_lane.py:454 and :457 and in tests/test_fx_gold_report.py:205, :207 and :217 (`**合格（{tier}）**`, `❌ **不合格**`, `✅ **合格** →`): these break as well. tests/test_fx_gold_report.py:145-146 (「`gold_a`\n📝 …」: the name must stay at the end of line 1 and the summary must be line 2), :78-79. tests/test_fx_gold_old_years.py:249-277 use gate_text for other lines. tests/gold_app_sample.py `posts()` has a gate post in the old form: change it for the pictures. tests/test_fx_gold_app_push.py:89 already uses the new form.

**Traps.**
- text.words() drops the sign a text begins with (text.py:33), so 合格 / 不合格 must stand there as a word, not only ✅ / ❌. Batch 1 keeps ✓ / ✗ in the later lines: do not touch the lines of the conditions.
- The gate post of a manual job (gold_watch.py:263, 🙏) is also kind gate and has no verdict.
- Do not add 🔔 or ⚠ to a failed gate: text.sign decides about alarm titles and the later colour mark.
- Posts already stored keep the old order.

## 7. attachments kept for a year

**Now.** gold_report.py:28 KEEP_DAYS = 14 and :488 `prune(folder)` delete every file in state/fx/gold/charts/ by its age, .png and .md alike; called from gold_report.render (:502) and gold_live_report.render (gold_live_report.py:434). The inbox keeps only the path for a year (store.KEEP_DAYS = 365, column file). After 14 days server._attached (server.py:336) returns None: the page shows no 添付 card, but the list still shows the mark, because `_inbox` sends bool(x['file']) (server.py:324).

**To do.** gold_report.prune: keep .md 365 days and the rest 14 days, e.g. KEEP_DAYS = 14 for pictures and KEEP_TEXT_DAYS = 365 by f.suffix; change the module's docstring line 6. In `_inbox` send file = path exists (Path.exists in a thread or per row, 40 rows), so that the mark does not lie for posts whose file is gone already. The deleted files cannot be brought back.

**Tests.** none for prune. Add one in tests/test_fx_gold_report.py: an .md of 100 days stays, a .png of 15 days goes, an .md of 366 days goes (os.utime). tests/test_fx_gold_app_server.py:191 asserts file True for a stored path that exists in tmp_path: it holds only if that file exists there (app.sqlite and a.diff do).

**Traps.**
- The plan says 「添付の表と画像」. The app never gets the picture: fan.describe keeps only `file`, and _attached serves only .md and .diff. The .png is for Discord, where it stays. So only the documents matter; whether the app should show pictures is not in the plan.
- prune uses the file's mtime; a gate rendered again writes the same name.
- prune runs in a child process: do not import store.py's KEEP_DAYS from gold_app there.
- Other attachments are not affected: the 日報 (reports/), the full gate report (state/fx/gold/gate_reports/) and the diffs of fixes (autofix_watch.py:319, secrets/runtime/autofix_diffs/) are never pruned.
- state/ is not in git and the daily backup copies no .md of charts/.

## 8. questions answered on Discord become read; すべて既読

**Now.** store.answered(ref) (store.py:163) marks the posts of a question as read, but only actions._work calls it (actions.py:240), for answers given in the app. On Discord: discord_bot.py:203-211 (その他), :785-803 (Merge, Discard, options, 不要), gold_panel.handle -> decide (gold_panel.py:688) never tell the app. A question closed by a session at the PC or a candidate that is removed by a rule stays unread as well. The question itself does vanish from 本番 (views.todo reads the records). すべて既読: the button is shown only without a filter and only when an unread post of a counted kind is among the loaded items (inbox.js:56, 61-62): with 40 newer posts of quiet kinds it is not there although the bell shows a number.

**To do.** 1) Mark as read what the records say is answered, whoever answered. Best place: server `_todo` (called every 15 s by 本番, live.js:16) and `_inbox`, before the answer goes out: X-Unread is counted after the handler (server.py:150-152), so the bell is right at once. New store method: the refs of unread todo posts; new Views method `closed(ref)` that gives True only on proof: decision item with status resolved / dismissed, fix pin with status merged / discarded, version whose status is not 'candidate'; then store.answered(ref). Do the marking in a thread, and catch and log what goes wrong in it: `_todo` must still answer, or 本番 shows 「答えが要るものを、いま読めません」 in place of the questions. In `_inbox` mark first and read the rows afterwards. For a version use a positive list (approved, live, retired, declined, removed, tainted), not 'anything but candidate': `status()` says 'not gated' when it finds no gate result.
2) Button: show it when the bell's number is > 0: net.js keeps the last X-Unread (export let unread, set beside `newer`), or `_inbox` / `me` gives it; in 大事なもの and すべて. up_to = the newest id of the list as it was loaded onto the screen (as today), never the newest id at the moment of the press: an alarm that came in between would be marked as read unseen. In 大事なもの its own newest id is enough, because the bell counts only these kinds.

**Tests.** tests/test_fx_gold_app_actions.py:266 (the post of a promotion is read after the answer), :336-352 (a decision answered and changed). tests/test_fx_gold_app_push.py:359-365 (unread, mark_read). tests/test_fx_gold_app_server.py:198 (read up_to 3 -> 0). New: answer through af.close_decision / P.decide with a discord id, then GET /api/todo -> X-Unread one less. No test for the button.

**Traps.**
- Do not conclude 'answered' from 'not in views.todo()': fixer.load_decisions (fixer.py:119) and AutofixStore.load (autofix_watch.py:103) return an EMPTY queue when the file is just being written; all open questions would be marked read.
- Opening a post marks it read although it is not answered (server.py:331): the bell then says 0 with an open question; this is why the chip 未回答 (F1) is needed. すべて既読 does the same to open questions.
- Calling bot.gold_app.notifier.store.answered in the Discord handlers alone (bot.gold_app is set, app.py:743) misses the answers given at the PC.
- allRead with an empty list sends Math.max() = -Infinity -> null -> 400 (inbox.js:53, server.py:349).
- The number on the phone's icon is written by a notification (store.unread, notify.py:133) and while the app is open. A question answered on Discord still counts in the next notification, because only `_todo` and `_inbox` mark it; the number is right once the app was opened.

## For all of them

Where each event gets its category today (key <- source):
- live <- kind gold_live: gold_watch.py `_tell/_once/_over` for live_* and heartbeat, halts (590), kill / resume seen by the watch (599), day limit (629), removals (677), positions still open (714), calendars (740), live_entered (296), trial_passed (300), live_retired (306), rehearsal (325), worker NOTICE about the live terminal (380); notify.done for operations on the account; gold_panel.py:798 (panel not updated).
- todo <- gold_candidate (gold_watch.py:287), decision (autofix_watch.py:285), autofix WITH a key (autofix_watch.py:330, a tested branch).
- result <- gold_result (gold_watch.py:763). gate <- kind gate (245 result, 263 manual job). test <- backtest (350). forward <- kind forward (233, the table after a 日報). modules <- strategy (226).
- research <- kind daily, the default of GoldWatch.emit: 日報 (216), warnings of a run (220, ⚠), skipped runs (equity_watch.post_agent_skips), entered / removed (283, 311), branches of the fixer without a merge candidate (autofix_watch.py:307, 316); autofix without a key; notify.done for merge / discard / answer / restart_ops.
- fault <- kind alert: worker, fwd_*, settings, taints (340), autofix_watch failures, app.py (supervise 660, backup 549, secret access 608, Discord intent 752, app not started 678), gold_manual.py:231; every unknown kind; Notifier.tell (no notification).

What rings: Notifier.run (notify.py) sends an item to a device when it has a push address and prefs[key] is true. URGENT = live, todo, fault only sets the push header 'Urgency: high'; the other kinds that are on ring too. Title: notify.title().

Change of a key and the settings already stored: each device has prefs_json = {key: bool} for all keys of the day it was registered (store.py:75). There is no migration code; the schema is only 'create if not exists'.
- A new NAME for a key: nothing to do. Pages, titles and settings take it from /api/me and TITLE.
- A NEW key: devices registered before have no entry. prefs.get(key) is None: no notification, the switch looks off, `counted` leaves it out, so it is neither in the bell nor in 大事なもの. The owner's iPhone would silently not get that kind. It needs a one-time step in Store.__init__: for each device without the key set it to phone and first (or to the value of the kind it was split from), and leave keys alone that are there.
- A REMOVED or renamed key: the old entry stays in prefs_json until the next set_prefs (server.py:366 writes only the keys of CATEGORIES) and `counted` still returns it; inbox rows with the old key have no name in the list and no chip. It needs `update inbox set category = ...` and the same for prefs.
- So the cheapest way for F4 is new names for the present keys. An alarm kind must never get lost on a registered phone: whatever is done, test it with a Store that was made with the old keys.
- A switch in 設定 sends only its own key (settings.js:84, batch 1), and the server fills the others from the stored ones.

Not in the plan's text but true today: plan row 5 is mostly done by batch 1 (all failures after a merge); plan row 7 speaks of pictures, which the app never shows; plan row 2 names lane.js, which has no filter. 
Files that belong together in F: src/botterter/ops/gold_app/{store,fan,notify,server,actions,views}.py, web/{inbox,app,net,settings}.js, src/botterter/ops/{gold_watch,gold_report,autofix_watch}.py; pictures and page tests need tests/gold_app_sample.py `posts()`. Documents to adapt: help in web/settings.js:170-188, wiki/markets/gold_live_runbook.md:217 (table of the screens, line お知らせ) and :231. Any change under web/ or ops/ needs a restart of ops on the PC to be seen (server.py:108-111 reads the pages once at its start).

Line numbers of notify.py: the file begins with its docstring, so CATEGORY-related places are TITLE :26, ALARM :27, URGENT :28, title() :31, take() :62, tell() :71, done() :95, run() :108, deliver() :128; where an item above gives another number for notify.py, the function name counts.
