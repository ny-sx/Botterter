# GOLD app, batch 2: words (section G)

Part of the hand-over [../handoff_gold_app.md](../handoff_gold_app.md), for the app project only. Read from the code of
`main` 48284e2 (batch 1 = c3bbe98) on 2026-12-26, not run: line numbers are of that commit, check a claim before you build
on it. `web/` = `src/botterter/ops/gold_app/web/`; other names without a folder are in `src/botterter/ops/gold_app/` or
`src/botterter/ops/`. Size: small = a few lines, medium = one function and its tests, large = many places.

| # | Item | State | Size |
|---|---|---|---|
| 1 | 名前: 答えが要るもの | partly | small |
| 2 | 名前: 戦略（モジュール） | open | medium |
| 3 | 名前: 設定（パラメータ） | open | small |
| 4 | 名前: 最終確認期間（ホールドアウト） | open | small |
| 5 | 名前: アプリの本体（ops） | open | medium |
| 6 | 名前: アドレス（住所） | done | nothing to do |
| 7 | 名前: 時間切れ | open | small |
| 8 | 取り込む / 取り込まない | open | medium |
| 9 | ことばの意味 in 使い方 | open | medium |
| 10 | 今日 begins at 7 (summer 6) | open | small |
| 11 | 確認の画面の題名 = ボタン | partly | small |
| 12 | あとで、お知らせから変えられます | open | small |
| 13 | この端末を解除 | open | small |
| 14 | 再起動の説明 (長いと 20 分) | partly | small |
| 15 | 日付・時刻・空白の書き方 | open | large |

## 1. 名前: 答えが要るもの

**Now.** Batch 1 uses the name only in the new error line, web/live.js:63 「答えが要るものを、いま読めません。」. The category had it already: gold_app/store.py:31 (filter in お知らせ, switch in 設定, title of the notification via notify.TITLE).
Other names for the whole that still stand: web/live.js:74 `要対応 ${todo.length} 件`; web/settings.js:171 「答えを待っている質問」; web/settings.js:179 「判断待ちへの回答」. web/act.js:193 KIND.decision 「判断待ち」 is the title of the sheet, for the third kind only.
Python texts that the app shows and that ALSO go to Discord:
- ops/autofix_watch.py:277 「❓ 人間の判断待ち `key` [GOLD]」: HL, equity, FX and GOLD channels; in the app it is the subject line of the post in お知らせ.
- ops/autofix_watch.py:189, 200, 216 「判断項目 …」, a sixth name: the answer to every pressed option, app bar + Discord, all domains.
- ops/autofix_watch.py:337 「自動修正と判断待ちの処理」: HL and GOLD.
Only outside the app: ops/gold_manual.py:57, 71 (Discord manual); agent/fixer.py:235 (reports/decisions.md, all domains); wiki/markets/gold_live_runbook.md:211, 223.
Not this thing, leave: 「本番候補（答えを待っています）」 views.py:40, 44 and strategy.js:119 (the state of a strategy).

**To do.** App only: live.js:74 -> `答えが要るもの ${todo.length} 件`; settings.js:171 -> 「答えが要るもの」; settings.js:179 -> 「質問への回答」 or keep 判断待ち as the name of the third kind.
Decided: leave autofix_watch.py:277 alone and show the question itself in the app. Possible place: server._inbox (server.py:320 ff.), or web/inbox.js entry() line 16-20 for category "todo": subject = the title of the question, not the first line of the post. `Views.question(ref)` (views.py:187) gives the title, but it reads all questions each time: build one map from `Views.todo()` per request.
If autofix_watch.py:200 changes, the text must keep its first sign ☑.
Runbook 211 and 223 follow.

**Tests.** tests/test_fx_gold_app_pages.py:389 asserts 「答えが要るものを、いま読めません」 (stays true). No test asserts 要対応, 判断項目 or 人間の判断待ち; tests/gold_app_sample.py:465 holds a copy of the post's text.

**Traps.** The answers of autofix_watch count as done only when they begin with a sign of actions.WORKED (actions.py:47). On Discord key and [GOLD] are needed, because one function posts for all domains.

## 2. 名前: 戦略（モジュール）

**Now.** The pages themselves always say 戦略. The only モジュール in web/ is settings.js:173, last sentence: 「Discord やお知らせでは「モジュール」と書かれることがあります。」
モジュール reaches the app through posts and answers made in Python. All of these also go to Discord (GOLD only, never HL / equity):
- agent/strategy_status.py:313, 339: post 戦略の現状, app category 戦略の一覧.
- ops/gold_live_report.py:213, 300, 346, 362-363, 375-378, 416 (chart title), 47 (SKIP_JA 「モジュールの 1 日の損失上限」): daily / weekly / monthly report of 本番. removal_ja (194-206), which the app shows, has no モジュール.
- fx/gold/rehearse.py:101, 151 (command line).
Not shown in the app: ops/gold_panel.py:335, 634 (Discord panel and its select), ops/discord_bot.py:257 (button このモジュールを外す), ops/gold_manual.py (about 20 places), agent/report.py:197 (facts for the 日報), fx/gold/forward.py:996-997, 1002 (reports/fx_gold/forward.md, read by research runs).

**To do.** Two ways.
(1) Small, app only: replace the name when the app takes the event, in `fan.describe` (fan.py:20-31), on `text` only, never on `file` or `ref`. Section F asks for a name table at the same place (Discord button names -> app button names): make ONE table in gold_app/text.py and use it for both. Then drop the last sentence of settings.js:173 and the runbook sentence at line 230 「Discord とお知らせで「モジュール」と呼ぶものを…」.
(2) Rename at the source: many Discord texts, the manual and tests.
Decided: (1). It gives the plan's result without touching Discord.

**Tests.** For (2): tests/test_fx_gold_live_report.py:145, 248; test_fx_gold_panel.py:485, 549; test_fx_gold_rehearse.py:93, 116, 210, 259; test_fx_gold_manual.py:45-58 (every label of a Discord button must stand in the manual). For (1): none, a new test in test_fx_gold_app_push.py.

**Traps.** Posts that are stored already keep the old word (KEEP_DAYS 365) unless the replacement is done when they are read. The 日報 pages (views.report) do not pass fan.describe: text of an AI, leave it. The answer of an operation goes through notify.done, not describe.

## 3. 名前: 設定（パラメータ）

**Now.** The pages say 設定 (strategy.js:97, 99, 149, 152-153; lane.js:99). パラメータ stands in Python, all GOLD only:
- ops/gold_report.py:83 (test post), 203 (gate post), 401, 402, 407, 414 (chart images), 446, 457, 461, 466, 467 (attached tables): Discord channels バックテスト and ゲート AND お知らせ of the app (categories test, gate; the .md file is the 添付).
- ops/gold_watch.py:297 (post 「本番ホスト EA に組み込みました … パラメータ {json}」): Discord and app.
The 日報, HL and equity are not touched.
Wrong in the code today: lane.js:85 and 99 have `t.params || "既定の設定"`, but `GR.params_text` (gold_report.py:57-59) returns 「なし」 for empty parameters, so 「既定の設定」 never appears; the app shows 「なし」.

**To do.** Decided: replace パラメータ by 設定 and 採用パラメータ by 選んだ設定 at the source (gold_report.py, gold_watch.py:297). This also changes the Discord posts of the GOLD lane: name it in the report.
For 「なし」: in views._test_row (views.py:378) give "" when params_json is empty, so that 既定の設定 appears; leave params_text for Discord.
The same word 設定 also names the page behind the gear: write 「戦略の設定」 where both could be meant.

**Tests.** None assert パラメータ or 既定の設定.

**Traps.** gold_report.py draws the charts in a child process (render_child): old images stay as they are. params_text is also used in views._gate, where an empty dict already gives "".

## 4. 名前: 最終確認期間（ホールドアウト）

**Now.** The gate page and the gate post say 最終確認期間 already (strategy.js:147, 150; gold_report.py:43, 151, 199, 405, 456-457). ホールドアウト still stands in:
- fx/gold/forward.py:974, 976 (`rules_ja`): app フォワード, fold 「本番候補になる条件…」 (lane.js:26); Discord forward post (forward.py:1168); reports/fx_gold/forward.md (998).
- fx/gold/forward.py:999: only forward.md.
- ops/gold_watch.py:83 (`_evidence_text`): post of the promotion question, Discord approvals channel and app.
Two more words for one thing: strategy.js:141 「ゲート（本番前の最終検定）」 (the 日報 is told to write the same, agents/prompts/research_gold.md:80); 最終確認 without 期間 in lane.js:63, 103, strategy.js:58 (short labels, fine).
Same kind of fault: 「コストがテスターの {x} 倍」 forward.py:977, 1044 against 「取引コストはバックテストの … 倍」 forward.py:821.

**To do.** Replace ゲートのホールドアウト by ゲートの最終確認期間 in forward.py:974, 976, 999 and gold_watch.py:83; optional テスター -> バックテスト in forward.py:977, 1044. Follow in tests/gold_app_sample.py:455. Reaches Discord (GOLD) and forward.md, not HL / equity, not the daily report of 本番.

**Tests.** None assert these words; tests/gold_app_sample.py:455 holds a copy.

**Traps.** Do not change the regular expressions in forward._WHY (forward.py:815-836): the first element of each pair matches recorded English texts. Never add a figure of the period; only the name changes. The promotion question is also reworked in section D: do it together.

## 5. 名前: アプリの本体（ops）

**Now.** 「アプリの本体」 stands nowhere yet. ops is named in:
App only: gold_app/actions.py:183 「PC の ops を再起動して、main に入っている新しいコードに切り替えます。」; web/settings.js:166 「PC の ops を再起動」; settings.js:180 「ops の再起動」; settings.js:185 「PC の ops サービスが止まっているか」.
App AND Discord:
- ops/post_merge.py:79 (OPS_AGAIN), 80 (LABEL), 176, 183, 207, 353, 398, 400, 522, 523: the answer and the posts about a restart. For a merged fix they go to the channel of the fix's domain, so HL / equity / FX too; for a restart from the app the domain is gold.
- ops/app.py:652 「ops の処理 `name` …」 (all domains, copied to GOLD for GOLD_NEEDS), 621 (HL).
- ops/gold_manual.py:234.
Runbook section 10: lines 224, 257 ff., 265.
net.js:6 already says 「アプリが動いていません」 without ops.

**To do.** App texts: settings.js:166 「アプリの本体（PC の ops）を再起動」; settings.js:180 「アプリの本体の再起動」; settings.js:185 「PC で動くアプリの本体が止まっているか、再起動中です」; actions.py:183 「アプリの本体（PC の ops）を再起動して、新しい版に切り替えます。…」 (keep the last sentences).
post_merge.py: keep 「ops」 for the other domains. Where the text answers the app (ask_ops_restart line 207, and _ops_back / _restart_ops when `r.get("asked")`), write 「アプリの本体（ops）」. OPS_AGAIN names the button in 設定: adapt it to the new label.
Runbook 224 and 265 follow.

**Tests.** tests/test_fx_gold_app_actions.py:398 (「EA と建玉には影響しません」), 404 (「アプリ（iPhone）から: 🔄 ops の再起動」); tests/test_post_merge.py:187, 197, 204, 215-216, 379, 466, 470.

**Traps.** The answer must keep its first sign (🔄, ✅): actions.WORKED decides by it. `nssm restart botterter-ops` is a real command: never translate it. LABEL is also used in lists with collector / signals.

## 6. 名前: アドレス（住所）

**Now.** Batch 1 replaced all: no 住所 in src/, tests/, wiki/markets/ or agents/. アドレス: server.py:178, settings.js:66, 160, 162, discord_bot.py:487, gold_manual.py:127, runbook section 10.

**Tests.** tests/test_fx_gold_app_pages.py:970, 976 assert the present sentence of the card 登録した端末.

**Traps.** The plan's text still lists it as open.

## 7. 名前: 時間切れ

**Now.** Two meanings:
- web/results.js:8 `SHORT = {"保有時間の上限": "時間切れ"}`: a trade that reached its holding limit, in the lists of 成績 and of a strategy's demo trades (app only). The full word 保有時間の上限 (gold_report.py:33 REASON_JA) stands in the table 「決済の理由」 (lane.js:117) and in the reports.
- ops/gold_report.py:31 STATUS_JA["timeout"]: a test without a result, in the app (views.py:379, 432; lane.js:85, 93) and in the Discord post of the test (gold_report.py:86).
Not GOLD only: agent/fixer.py:400 「修正エージェントが時間切れで止まりました」, a warning in the auto-fix post of every domain; leave it.

**To do.** results.js:8 -> 「時間で決済」 (must stay short beside the times on a phone). gold_report.py:31 -> 「時間内に終わらず」 (also changes the GOLD backtest post on Discord).

**Tests.** None. tests/test_fx_gold_review_1225b.py:309 asserts the form 「**結果なし: 中断（aborted）** …」 of the same table.

**Traps.** SHORT is keyed by the Japanese word before 「（」: if REASON_JA changes, the key must change with it. SHORT["保有時間の上限"] is the only entry.

## 8. 取り込む / 取り込まない

**Now.** Nothing was done in batch 1.
App only: web/act.js:184 buttons 「Discard」 「Merge」; act.js:14 WAITING.merge 「マージしています」; settings.js:133, 180, 181; actions.py:196-197 「自動修正 `{key}` を main にマージします。本番のコードが変わります。」 / 「Merge」; actions.py:198-199 「…を破棄します。同じ修正は、もう作られません。」 / 「Discard」; views.py:172 title 「自動修正 `{fid}` をマージしますか？」.
App AND Discord (all domains): autofix_watch.py:127-128, 147, 150, 156, 168, 180 (answers of a press), 304, 315, 327, 329 (post 「内容を確認して Merge / Discard を押してください」), 337; post_merge.py:76 (NOT_PUSHED); app.py:629.
Discord buttons: discord_bot.py:221 (AutofixView, all domains). Runbook 174, 223-225, 265; gold_manual.py:77-78.

**To do.** Change the app only: act.js:14 「取り込んでいます」; act.js:184 「取り込まない」 / 「取り込む」; actions.py:196-199: 「この自動修正を取り込みます。PC で動くプログラムが変わります。」 with button 「取り込む」, 「この自動修正を取り込みません。同じ修正は、もう作られません。」 with button 「取り込まない」; settings.js:133, 180, 181, and there once 「取り込む（Discord では Merge）・取り込まない（Discard）」; views.py:172 with a new title.
Title: section D wants 「12/16 の自動修正: 〈直した点〉」. Settle the title once, there (look the fix up by its id); keep something that tells two fixes apart.
Answers of af.merge / af.discard: either leave them (shared with Discord) or word them so that both fit: 「自動修正 `id` を取り込みました（main にマージ、`head`）」. That changes HL / equity / FX posts too.

**Tests.** tests/test_fx_gold_app_actions.py:366 asserts 「本番のコードが変わります」. If the shared answers change: tests/test_autofix.py:196 (「既にマージ済みです」), 217 (「マージ後に再起動: ops（自動）」), 236 (「マージできませんでした」); tests/test_ops.py:88 (app.py:629); tests/gold_app_sample.py:490-491 (copies). If the Discord buttons change: test_fx_gold_manual.py:45-58.

**Traps.** The op names "merge" / "discard" stay: only the words change. The id of a fix (gold-20261216-040012) is a UTC time: take the day from pin["posted_at"] in Japan time, not from the id. The question text is sent back by the page as `read` and compared exactly (actions.press:129): build it from the same data in both calls. 取り込む is also used for 手動テスト (strategy_status.py:336).

## 9. ことばの意味 in 使い方

**Now.** HELP (web/settings.js:170-188) is a constant of the module; it explains only 「R とは」 (183). PF is explained in results.js:72. The rules for leaving 本番 are shown with their numbers (`LR.removal_ja`, live.js:290), those of フォワード too (`F.rules_ja`, lane.js:26). There is no API answer with the numbers for 設定: `settings()` gets `me` and `api("devices")` only.
Where the numbers are: `Views.settings()[1]` -> g["forward"]["min_unseen_t"]; `F.tier_needs(tier, F.rules_for(False, g["forward"]))` (days, closes per tier); `RH.limits(root)[0]` -> live_trial_trades, live_trial_loss_pct; the band 想定の範囲内 = 8 of 10 cases (fx/gold/live.py:603 Z80, no setting).

**To do.** New `Views.terms()` with a route `web.get("/api/terms", self._view(v.terms))` in server.web_app; answer: min_unseen_t, tiers {strong, standard, weak: [days, closes]}, trial_trades, trial_loss_pct. In settings.js replace 「R とは」 by a fold 「ことばの意味」 made from that answer, entries in the plan's order. Texts:
「**強さ t**: 利益が偶然でない確かさの目安です。{t} 以上が本番候補の条件です。」
「**強い・標準・弱い合格**: ゲートの結果の確かさです。弱いほど、デモで長く確かめます。」
「**最終確認期間**: 研究 AI に見せずに取っておいた、いちばん新しい期間です。」
「**想定の範囲内**: ゲートの成績どおりなら、10 回に 8 回はこの幅に入ります。」
「**外す基準**: 通算の最高点からの下落がここまで来たら、自動で本番から外れます。」
「**試用**: 本番に入って最初の {n} 回です。損失が残高の {p}% に達したら、自動で外れます。」
「**PF**: 利益の合計 ÷ 損失の合計です。1 を超えるとプラスです。」
and the text of 「R とは」.
The same card can say once: Discord では「モジュール」「Merge / Discard」.

**Tests.** None assert HELP. tests/test_fx_gold_app_server.py:67-78 (all /api routes need a device) covers the new route by itself; its FakeViews answers any name. The page test at test_fx_gold_app_pages.py:182-192 opens 設定.

**Traps.** Do NOT put the numbers into /api/me: every page, also 本番 with 全停止, loads `me` first (app.js:139), and a broken settings file would then block it. In settings.js catch a failure of /api/terms and show the texts without numbers. A slow pass has other day counts (forward.slow): say so or leave the days out. Emoji are forbidden in web/ (test_the_pages_have_no_emoji). 「標準合格」 (lane.js:9) and 「標準」 (F.TIER_JA) are two names for one tier: choose one.

## 10. 今日 begins at 7 (summer 6)

**Now.** Said only in the last line of 成績 (results.js:72: 「1 日の区切りは、日本時間の 7 時（夏は 6 時）です。」). 本番 shows 今日 in the tiles (live.js:131-136 `balance`) and in 損失の上限まで (live.js:253-258) without it; フォワード and the strategy page show 「今日」 too (lane.js:21, strategy.js:118).
The boundary: `server_date(now, "eet")` (config/fx.yaml:251), midnight of the server = 7:00 in Japan, 6:00 in European summer time.

**To do.** One small line under the tiles in live.js `balance()`: 「「今日」は、朝 7 時（夏は 6 時）からです。」. Only there; leave 成績 as it is. No new data needed.

**Tests.** None.

**Traps.** Do not derive the hour from `d.next_day` in the kept page: it may be from another day. The EA's own day (loss limit 今日) turns with gold's first tick after the opening, about 8:05 / 7:05, not at 7:00 (control.gold_day; gold_panel.snapshot:155-157 corrects the room for it): do not write that the limit resets at 7. At the weekend 今日 is the Saturday / Sunday of the server and shows 0.

## 11. 確認の画面の題名 = ボタン

**Now.** The title of the sheet is already the text of its own confirm button: act.js:126 `sheet(q.button, …)`; that was so before batch 1. What is open: this text differs from the button that was pressed, and two different things have the same title. Pressed -> title (actions.py):
- 再開 (live.js:127) -> 再開する (151)
- 新規を再開 (live.js:147) -> 再開する, or 解除する while something else holds (158)
- 休みを終える (live.js:150), or a row of 休み・予定を取り消す -> 取り消す (172)
- a row of 戦略を外す -> 外す (174)
- MT5 を再起動 -> 再起動する (179); ops 再起動 (settings.js:167) -> 再起動する (185)
- 本番に昇格, 見送る, Merge, Discard: equal already (191, 197, 199).
Sheets outside act.ask: 設定 「登録を解除」 with button 「解除する」 (settings.js:137, 147); 「休む」 (live.js:149) opens 「決済して休む」 (175); 「変える」/「決める」 opens 「暗証番号を変える / 決める」 (settings.js:103).

**To do.** Change the button strings in actions.plan; the title follows. Words that name the thing: 151 「取引を再開する」; 158 「新規を再開する」 / 「新規の停止を解除する」; 172 「休みを終える」 when `on`, else 「予定を取り消す」; 174 `f"{P.from_where(root)[0]}から外す"`; 179 「MT5 を再起動する」; 185 「アプリの本体を再起動する」. settings.js: see the item この端末を解除. live.js:149: 「休む」 -> 「決済して休む」 would be right too (long under a round button at 320 px).

**Tests.** tests/test_fx_gold_app_actions.py:113 (「再開する」), 223 (「解除する」). tests/test_fx_gold_app_pages.py:422, 728, 942, 955 use made-up questions with 「再起動する」 / 「再開する」: they do not break.

**Traps.** The Discord texts are separate and stay: gold_panel.py:699 「再開する」, named in gold_manual.py and in test_fx_gold_manual.py:47. In a rehearsal 「本番から外す」 is untrue: use from_where. The button is not part of the `read` comparison, only the question text is.

## 12. あとで、お知らせから変えられます

**Now.** The sentence stands nowhere. The function exists for 判断待ち only: `Views.question()` (views.py:187-194) gives an answered decision with `answer`, the post's page draws it (inbox.js:80), and `reply()` (act.js:195-197) shows 「いまの答え: …」 and the fold 「答えを変える」. A press on an option in the sheet works at once, without a question (actions.py:200-201). After it the bar shows the text of autofix_watch.close_decision (200-207).

**To do.** In act.js `question` (200-203), for `t.kind === "decision" && t.post`: a small line under the buttons: 「押すと、すぐに決まります。あとで、お知らせから変えられます。」 Not in `reply()`: that one is drawn in お知らせ too.

**Tests.** None assert it. tests/test_fx_gold_app_actions.py:345-351 covers the later change; test_fx_gold_app_pages.py:857-875 covers an own answer.

**Traps.** True only for decisions: 見送る, 本番に昇格, Merge and Discard cannot be changed afterwards (views.question returns null when nothing is open). Without a post in the inbox (`t.post` missing: older than the app, or over a year old) there is no way back in the app: then do not say it. A research run between the two answers has followed the first one.

## 13. この端末を解除

**Now.** Batch 1 added the hint 「覚えのない端末があれば、「解除」を押してください。」 (settings.js:163). The button is 「解除」 on every row, also on this device's own, which has only the chip 「この端末」 (settings.js:154-157). The sheet: title 「登録を解除」, text 「…その端末では、もうアプリを見られなくなります。」, button 「解除する」 (136-148), the same for both cases. 解除 is also used in HELP settings.js:187, server.py:50, actions.py:283, runbook 262.

**To do.** settings.js:157: `d.me ? "この端末を解除" : "解除"`. removeDevice: one label for title and button (「この端末を解除する」 / 「登録を解除する」); for `d.me` add that this device then needs a new code of Discord's /gold_app to come back.

**Tests.** None in the pages. tests/test_fx_gold_app_server.py:115, 219 and test_fx_gold_app_actions.py:453 assert the Discord texts, which stay.

**Traps.** The longer pill stands in a `.row.middle` beside the name: look at 320 px. The hint in line 163 means the other rows and stays true.

## 14. 再起動の説明 (長いと 20 分)

**Now.** The plan is outdated here. Since batch 1 the answer no longer says 20 minutes: post_merge._begins (186-193) names the time: 「1〜2 分で始めます」 or 「ほかの処理を避けて、HH:MM ごろに始めます」, up to 6 hours ahead, else 「ほかの処理が終わってから始めます」; the order windows of the US stocks can hold it for about an hour. Before the press the app still promises one minute: settings.js:168 「1 分ほどで戻ります。」; actions.py:183-184 「1 分ほど、アプリと Discord の操作が使えません。」 (true once it has begun). Runbook 265 says it right: 「ふつうは 20 分まで、米国株の注文の時間の前後は 1 時間あまり待つ」.

**To do.** settings.js:168: 「アプリを直したあと、新しい画面に切り替えるときに使います。始まるまで、ふつうは 20 分まで待ちます（時刻は、押したあとに出ます）。始まれば 1 分ほどで戻ります。EA の取引は止まりません。」 actions.py:183: add 「始まってから」 before 「1 分ほど」. Better: put `_begins` into the question. It would then have to be the same text in both calls, so leave it in the answer.

**Tests.** tests/test_fx_gold_app_actions.py:398 (「EA と建玉には影響しません」), 400 (「受け付けました」); test_post_merge.py for _begins stays.

**Traps.** A changing time inside `question` breaks the comparison with `read` (actions.py:129): the human would be asked again with 「状況が変わりました」. net.js:6 「再起動中なら、1 分ほどで戻ります。」 is right (it is off then).

## 15. 日付・時刻・空白の書き方

**Now.** Forms in the app today:
- ui.js: `day` 「12/25（金）」, `stamp` 「12/25 18:01」, `serverDay`, `isoDay` 「2026/12/5」. `when` (live.js:162) 「12/25（金） 18:01」 with a space; Python `C.jst_day_text` (control.py:140-143) 「12/28（月）08:05」 without one: both stand in the same box of 本番. `C.jst_text` 「12/28 08:05」.
- charts.js:169 tooltip `replaceAll("-","/")` -> 「2026/12/05」, everywhere else isoDay.
- results.js:12 `→${clock(t.closed)}` without the day when a trade closed on another day (also in section E).
- ui.js:102 `ago`: hours up to 48 (「33 時間前」).
- lane.js:115-116: the table 時刻 is in the server's clock and does not say that it is the entry.
- research.js:109 「実行 ID …」, a UTC time.
- 「%m/%d」 with leading zeros: forward.py:1074, strategy_status.py:356 (heads of posts); ISO days 「2024-01-15 〜 …」: gold_report.py:82, 199.
R without a space: gold_panel.py:254, 257, 347; gold_watch.py:85, 512, 678; forward.py:453, 1042, 1125, 1137; live.py:635, 639; gold_live_report.py:201; old_years.py:207. With a space: ui.js pnl, expected_text, module_text, forward.py:821. 「46.0分」: gold_watch.py:216. いま / 今: mixed (「今の状態を読めません」 live.js:95 against 「いまは建玉がありません」 267). Links 「この戦略を見る」 (act.js:202, lane.js:102) against 「この戦略を開く」 (inbox.js:82). 「取引 13 件」 (strategy.js:129) against 「13 回」.

**To do.** In the app: charts.js:169 -> isoDay; ui.js:102 -> hours only below 24; results.js:12 -> `stamp(t.closed)` when day(opened) !== day(closed); lane.js:116 -> split(…, "入った時刻") and keep the note; research.js:109 -> drop the ID; strategy.js:129 -> 回; one of 見る / 開く; one form for `when` and jst_day_text: drop the space in live.js:162.
Python: one way 「{x:+.1f} R」 and 「46 分」 in the list above. All these go to Discord (GOLD only: panel, posts, forward status); gold_live_report.py is the daily report. The reasons in live.py:635, 639 and forward.py:453 are also written into the records: old ones keep the old form.

**Tests.** R without a space: test_fx_gold_app_views.py:59-60; test_fx_gold_by_side.py:106, 114; test_fx_gold_live.py:215; test_fx_gold_live_control.py:427, 443, 534; test_fx_gold_panel.py:520, 1106; test_fx_gold_rehearse.py:128; test_fx_gold_watch_words.py:268 (input text). Dates: test_fx_gold_app_pages.py:210, 360 (「12/16 22:50」), 329, 647 (regular expression `\d+/\d+（.） \d\d:\d\d まで`: needs the space). Link: test_fx_gold_app_pages.py:885 taps 「この戦略を開く」.

**Traps.** Minus sign: change it in one place for all texts of the app (num() and text.words together) or not at all. The table by hour: keep the server's clock, +7 is wrong for summer trades in a table that mixes both seasons. resume() and the panel cut texts with `[-5:]` on jst_text: do not change its form. window_text (gold_holds.py:178-180) stands in confirmation questions and in `held` / `still_held`, which compare by that text.

## For all of them

Which texts reach further than the app:
- App only: everything in web/, gold_app/actions.py (questions and buttons), gold_app/views.py (titles, stages), gold_app/store.py (categories, also the titles of notifications).
- App + Discord, GOLD only: gold_watch.py, gold_panel.py (answers), gold_holds.py (states), gold_report.py, gold_live_report.py (daily / weekly / monthly report of 本番), fx/gold/forward.py, strategy_status.gold_lines. forward.rules_ja also goes into reports/fx_gold/forward.md, which research runs read.
- App + Discord of ALL domains (HL, equity, FX): autofix_watch.py, post_merge.py, app.py supervise(), fixer.py. Change these only on purpose and say so in the report. The plan says: the posts of HL and equity are not changed.

Rules that hold for every text:
- An answer of an operation must keep its first sign (actions.WORKED, actions.py:47); the app removes the emoji itself (text.words). No emoji in web/ (a test checks it).
- A question's text is compared exactly with what the page sends back (`read`): nothing that changes from second to second may stand in it.
- Every label of a Discord button must stand in ops/gold_manual.py (test_fx_gold_manual.py:45-58); each manual page must fit into one Discord message.
- Module names in backticks become links (md.js `code`): keep the backticks.

Order: do `fan.describe` with the name table once for G (モジュール) and F (Discord button names); do the title of a fix once for G and D; do the promotion question once for D and G (ホールドアウト); the closing day of a trade is in both E and G.

Documents to follow: wiki/markets/gold_live_runbook.md section 10 (lines 211, 221-230, 262-265), HELP in web/settings.js, ops/gold_manual.py only if a Discord text changes. I ran no test; the list of tests is from searching the strings, so run the test_fx_gold_* files, test_autofix.py, test_post_merge.py and test_ops.py after a change.
