# GOLD app, batch 2: looks (section H)

Part of the hand-over [../handoff_gold_app.md](../handoff_gold_app.md), for the app project only. Read from the code of
`main` 48284e2 (batch 1 = c3bbe98) on 2026-12-26, not run: line numbers are of that commit, check a claim before you build
on it. `web/` = `src/botterter/ops/gold_app/web/`; other names without a folder are in `src/botterter/ops/gold_app/` or
`src/botterter/ops/`. Size: small = a few lines, medium = one function and its tests, large = many places.

| # | Item | State | Size |
|---|---|---|---|
| 1 | 色: planned stops blue-grey, ochre only for faults | open | small |
| 2 | 色: progress bars grey, green when reached | open | small |
| 3 | 色: お知らせ, a mark only for alarms and stops | done | small |
| 4 | 色: state chip of a strategy, demo results in one unit | open | small |
| 5 | PC: left edges of title and content | open | small |
| 6 | PC: column lengths | open | small |
| 7 | PC: widths of buttons and boxes | partly | small |
| 8 | Leftover: state box on the PC narrower than the content | open | small |
| 9 | グラフ: titles clear | open | small |
| 10 | グラフ: the end figure does not lie on the line | open | small |
| 11 | グラフ: no empty step for a tiny dip below 0 | open | small |
| 12 | 読みやすさ: time beside old figures when there is no connection | done | nothing to do |
| 13 | 読みやすさ: gate conditions in two lines | open | small |
| 14 | 読みやすさ: 日報, sizes of headings and the table that goes on | open | small |
| 15 | 読みやすさ: no break inside a word on a small iPhone | open | medium |
| 16 | 読みやすさ: dark, the chosen segment | open | small |
| 17 | 押しやすさ: small buttons to 44 px | open | small |
| 18 | 押しやすさ: no menu on a long press | open | small |
| 19 | 押しやすさ: 更新 turns while it asks | open | small |
| 20 | reduced motion | open | small |
| 21 | 読み上げ: time, verdicts, the refresh button | open | small |
| 22 | hole above the button in forms without a PIN | open | small |
| 23 | Leftover: a lone 「す。」 at a line end | open | small |
| 24 | Leftover: English error text under 「表示できません」 | open | small |

Not in the approved text of H (appendix of the main page): the dots of これまで in item 2, and items 4, 20, 22, 23 and 24. They come from the review. Build them last, name each one in the report, and drop what the human does not want.

## 1. 色: planned stops blue-grey, ochre only for faults

**Now.** app.css:170 `.dot.fault, .dot.hold { background: var(--fault) }`, :180 `.state.fault, .state.hold` (17 % --fault in --page), :202 `.notice.fault, .notice.hold` (15 % --fault in --card). --rest exists already: :171 `.dot.rest`, :181 `.state.rest` (17 %). There is NO `.notice.rest` rule, so notice("rest", ...) in live.js:234,237 has the plain --fill. Colours: light :12 --fault #c98a1b, --rest #7487a0, --stop #c43c3c; dark :22 #e0ad4f, #93a5bd, #ec6d6d. Which state is what: views.py:50 LEVEL maps the sign of gold_holds.states(): ⏸ and ⏳ = hold, 💤 = rest, ⚠ = fault, 🛑 ⛔ = stop. Signs: gold_holds.py:156 the day's loss limit ⏸, :166 「新規だけ停止中」 ⏸, :169 release window ⏳, :163 rest 💤. Batch 1 did not touch the colours of hold.

**To do.** 1) app.css: take .hold out of lines 170, 180, 202 and put it with .rest at 171 and 181; add `.notice.rest, .notice.hold { background: color-mix(in srgb, var(--rest) 15%, var(--card)); }`.
2) gold_holds.py:156: sign ⏸ -> ⚠, so that the day's loss limit stays ochre (decided).
3) live.js state(): the box takes only holds[0].level (line 121). With a pause and a near limit it becomes a blue-grey box with an ochre line inside: use "fault" when near.length > 0 and the first level is hold or rest. Say in the report: the day's loss limit and a near loss limit stay ochre although the plan says 「黄土色は故障だけ」, and the sign of the day's loss limit becomes ⚠ on the Discord panel and in the daily report.

**Tests.** None asserts these colours or the sign of the day's loss line. tests/test_fx_gold_app_views.py:152 levels [stop, fault, fault, hold] (the hold is the pause: stays); :156 every sign used in states() must be in LEVEL. tests/test_fx_gold_panel.py:489 and :846 ⏸ is the pause: stays. Add one test: day_halted=1 gives level fault.

**Traps.** The sign is also the first character of the Discord panel (gold_panel.py panel_text, st[0][0]): it becomes ⚠ on such a day, which is wanted. gold_live_report.py:314 copies lines with 🛑⛔⚠💤⏸ into the daily report: both signs are in it, so the line stays in; it begins with ⚠ then, also in the daily report on Discord. Do not change LEVEL (⏸ -> rest) instead: the level name hold is asserted. Contrast after the change: on .state.rest ink 14.7 / 10.6 (light / dark), ink2 5.2 / 6.1: fine.

## 2. 色: progress bars grey, green when reached

**Now.** app.css:277 `.goal .track i { background: var(--clay) }` and :283 `.goals .track i { background: var(--clay) }`. Reached: :278 `.done .track i` and :284 `.goals .done .track i` = --good. Neutral bar: :267-268 ink 46 % in --card. Made by ui.js:219 progress() (class `meter goal [done]`, strategy.js:108,123-125) and lane.js:30 goal() (class `done`, in `.goals`). Clay #b5532f against loss red #b83a32 is 1.15:1 (dark 1.31:1). 「これまで」: :289-290 `.steps li::before` every dot clay.

**To do.** Delete lines 277 and 283. Keep 278 and 284. Then `.steps li::before { background: var(--ink3) }` and only `.steps li:last-child::before` clay (confirmed by the reviewer, not in the plan's text).

**Tests.** None on the colour. tests/test_fx_gold_app_pages.py:1014 reads the innerText of every `.meter` (試用の / 外す): keep the class.

**Traps.** Do not touch `.meter` (269) itself. Grey against its track is 2.8:1 (dark 3.1:1); a pale green was rejected (1.6:1). .meter.low / .critical (275-276) are limits, not progress: leave them.

## 3. 色: お知らせ, a mark only for alarms and stops

**Now.** inbox.js:14-22 entry(): only the clay dot("new") for unread, the kind's name and a file icon. server.py:322 _inbox returns the stored row with `text` cut to LIST_TEXT and no level. The stored text still has its emoji; reply() takes them out, so the page cannot know the sign.

**To do.** server._inbox: add `level` from text.sign(x["text"]) (gold_app/text.py:22, knows the prefix 「🧪 リハーサル: 」): 🛑 ⛔ -> "stop", ⚠ 🚫 📵 -> "fault" (the same list as in 3_inbox.md, item 1), else None; take it before reply(). inbox.js entry(): x.level && dot(x.level) beside the kind (dot(null) would draw a grey dot on every post), plus a hidden word (class sr) such as 「警報 」. The clay dot stays for unread. Same work as section F: do it once there.

**Tests.** tests/test_fx_gold_app_server.py:191-194 read single keys of the list: an extra key breaks nothing. Add a test for the level with and without the rehearsal prefix.

**Traps.** Do not colour by the kind `live`: good news goes out with it, too (「…またつながりました」). Clay means unread and equals the bell's number: never use it for an alarm.

## 4. 色: state chip of a strategy, demo results in one unit

**Now.** strategy.js:78 chip(d.status_ja) without a kind, so 「ゲート不合格」 and 「本番稼働中」 are grey (app.css:157); only the tier has a colour (TIER, strategy.js:11; .chip.good :159, .chip.low :160). List: strategy.js:47-61 FIGURES, stage live writes the demo in R (:50), stage forward in yen under a bold R (:51-52).

**To do.** app.css: `.chip.bad { background: color-mix(in srgb, var(--minus) 17%, transparent); color: var(--ink); }`. strategy.js:78: kind by d.status: "live" -> good, "gate failed" -> bad (keys: agent/report.py:167 GOLD_STATUS_JA). FIGURES: the demo in R in both stages (its yen are those of the 3,000,000 JPY demo account, section E): stage forward has the R in bold already, so its second line goes without the yen. The chip d.timeframe (:79) can go: every summary begins with 「M15：」 (confirmed by the reviewer, not in the plan's text).

**Tests.** none

**Traps.** Not `low` for ゲート不合格: ochre means 弱い合格 there. Text in --ink, not --minus: red on the red tint has 4.4 / 4.1:1, ink 14.3 / 9.3:1.

## 5. PC: left edges of title and content

**Now.** app.css:73 main `max-width: 1120px; margin: 0 auto`; :477 (900 px block) `width: 100%; padding: 8px 36px 64px`, no margin. :474 #top `padding: 22px 36px 12px`. :350 `.read { max-width: 720px; margin: 0 auto }`. Side bar 232 px (:472). Computed at 1440 px: title x 268, cards 312, `.read` pages (バックテスト, お知らせ, 日報, a test) 476. At 1920 px: 268 / 552 / 716.

**To do.** In the 900 px block add `margin: 0` to main and `.read { margin: 0; }`. Then title and cards both begin at 268 (text of .group.top at 272).

**Tests.** test_every_page_opens (tests/test_fx_gold_app_pages.py:176) on pc: no sideways scrolling. Nothing asserts x positions: add one check that #title and the first card have the same left (within a few px) on live and backtests.

**Traps.** The registration page (body.out, :473, side bar 0) uses .read, too: with margin 0 it stands at the far left at 36 px, under its title. If that looks odd, keep today's place with both `.out main { margin: 0 auto; }` and `.out .read { margin: 0 auto; }` (with the second one alone the box stands 160 px left of the middle at 1440 px). The two round buttons stay at the far right of the window on a wide screen: accepted.

## 6. PC: column lengths

**Now.** Columns by app.css:486-487. live.js:66-68 left room, positions; right modules, agenda, health. results.js:66-72 left two charts, right 戦略ごと + 取引 + note. lane.js:22-27 left chart card, right all groups. strategy.js:81-86 left live, demo, gate; right これまで, 探索テスト. On a phone the columns stand one below the other in DOM order.

**To do.** live: left positions, room, agenda; right modules, health. This gives exactly the decided phone order 建玉 -> 損失の上限 -> 予定 -> 戦略 -> MT5 (section D). results: 戦略ごと under the charts on the left, 取引 and its note on the right. lane forward(): group `candidate` under the chart on the left, the others right. strategy: on the PC live, demo, これまで, 探索テスト left and gate right, but a phone must keep today's order live, demo, gate, これまで, 探索テスト. So three divs in .cols: [live, demo], [gate, and the review card of 2_questions.md item 2], [これまで, 探索テスト]; in the 900 px block the second one gets `grid-column: 2; grid-row: 1 / span 2;` and this .cols (own class) `grid-template-rows: auto 1fr;`.

**Tests.** No test asserts the columns. test_the_first_answer_does_not_move_what_is_being_read (:288) needs the live page to be more than 600 px longer than the screen on iphone: scrollTo 700, scrollY > 600.

**Traps.** Do it together with section D (sorting, 5 shown), else the lengths are balanced twice. `.group.top` and `.operations` must stay direct children of the page element: app.css:75 and the fade test (:218) depend on it.

## 7. PC: widths of buttons and boxes

**Now.** Done by batch 1: app.css:489 `.state { max-width: 720px; }`, :490 `.state .big { width: auto; padding-inline: 28px; }`, :488 three round buttons of 96 px. Open: the card of 今日 / 今週 / 今月 is as wide as the content (live.js:135, `.group.top > .card` app.css:131), about 1048 px at 1440. Top-level .notice and .asks have no limit either. `a.big` in inbox.js:82 is as wide as .read (720).

**To do.** Give the balance section its own class, e.g. live.js:133 `group top money`, and in the 900 px block `.money > .card { max-width: 640px; }` (decided value). Stretched buttons: in the 900 px block `.read > a.big, .read .card > .big { max-width: 360px; }` (inbox.js:82, lane.js:102 and the two buttons of the error page, app.js:65-67). Not the answers (.big.option): they hold long texts.

**Tests.** none

**Traps.** Not `.group.top > .card`: it also hits ねらい on a strategy's page (strategy.js:77,95) and the tiles of 成績 (results.js:60-62). If the box .state gets the full width again (own item), .state .big must stay `width: auto`.

## 8. Leftover: state box on the PC narrower than the content

**Now.** app.css:489 `.state { max-width: 720px; }`, added by batch 1. The content is about 1048 px at 1440 px, .notice, .asks and the columns under it use all of it. In the calm state the red 全停止 stands at the right end of the 720 px.

**To do.** Try it without line 489 (keep 490) and let the human choose between the two by a picture (section 5 of the main page). Then bring the rest in line: with 720 px .notice and .asks get 720 px, too; with the full width they stay as wide as the content. The balance card gets its 640 px (item 7) either way.

**Tests.** pc cases of test_全停止_is_on_the_first_screen (:470) and test_a_button_can_be_read_under_the_mouse (:452) go through this box; both hold with any width. test_a_double_tap_that_closes_something (:662) moves .halt itself.

**Traps.** With full width 全停止 goes to the far right of the window's content, far from the words 「稼働中」. If that looks bad, the other consistent way is to keep 720 px for .state and give .notice and .asks the same (the balance card keeps its 640 px, item 7).

## 9. グラフ: titles clear

**Now.** app.css:322 `.chart figcaption { color: var(--ink2); font-size: 13px }` (weight 400), :323 its small 12 px --ink3, :324 `.chart .fold > summary { min-height: 36px; font-size: 13px }` with weight 500 from :299: 「表で見る」 is bolder than the title. h3 in the same cards is 14 px / 600 (:86).

**To do.** `.chart figcaption { color: var(--ink); font-size: 14px; font-weight: 600; }`, `.chart figcaption small { font-weight: 400; }`, `.chart .fold > summary { color: var(--ink3); font-weight: 400; }`.

**Tests.** none

**Traps.** --ink3 on a card is 4.8:1 light and 4.7:1 dark: do not go paler. Raise the 36 px of the summary to 44 at the same time (item sizes).

## 10. グラフ: the end figure does not lie on the line

**Now.** charts.js:145-158 in curve(): `falls` looks only at data points within 90 px of the right edge that are more than 14 px above the end; else the figure stands at end - 10. A lower peak, or a line between two far points, is covered (stroke of card colour, app.css:337-338). TOP = 26 (:7), the figure is anchored at `right`.

**To do.** Compute near = smallest y of the line for x >= right - 90, including the interpolated point at right - 90. Compute deep = the largest y there, too. If near < end - 40, deep <= end + 6 and end + 22 < height - AXIS: put it below (end + 20). Else y = near - 10. The line never goes above TOP, so y >= 16 stays inside the picture.

**Tests.** None on charts. Add a page test on the sample: the box of `.end` holds no point of path.line (getPointAtLength).

**Traps.** The band's name (:135-136) is placed away from the end by end < height / 2: check it again with the new place. The figure is hidden while a value is read (.reading .end, :339).

## 11. グラフ: no empty step for a tiny dip below 0

**Now.** charts.js:11-20 ticks() goes down to a full step under any lo < 0; frame() :84-94 takes y0 = marks[0]. A curve from -0.2万 gets an axis to -2万. Used by curve() (:125) and columns() (:200).

**To do.** In frame(): const step = marks[1] - marks[0]; if lo < 0 and -lo < 0.15 * step, drop marks[0] and use y0 = lo. Do the same at the top for a loss curve with a tiny profit (hi > 0 and hi < 0.15 * step; not in the plan, same defect).

**Tests.** none

**Traps.** y0 must be lo, not 0, else the dip is drawn over the dates. Take `left` (the width of the labels) from the marks that remain. columns() passes hi = 1 when all values are 0: keep that case. The fade uses y(lo) (:149): still right.

## 12. 読みやすさ: time beside old figures when there is no connection

**Now.** live.js:59 `at = （12/25 18:01）`, used in 残高 (:133), 損失の上限まで (:254) and 建玉 (:266) whenever the page is not of now. After an error the page stands in full ink: app.js:174 removes aria-busy. Other pages: message 「PC につながりません。これは … の内容です。」 (app.js:163). While connecting at the start the figures are at .5 (app.css:75), with the time beside them.

**Tests.** tests/test_fx_gold_app_pages.py:210 「残高（12/16 22:50）」, :329 message of an old page, :218-226 opacity exactly "0.5" on .group.top and "1" on .state and .operations.

**Traps.** The plan's example 「12/25 18:01」 is what stamp() gives. 戦略, 予定 and PC と MT5 の状態 have no time: they are not needed for closing by hand.

## 13. 読みやすさ: gate conditions in two lines

**Now.** strategy.js:133-134 check(c): icon + inline(c.text) in one span. The text comes from gold_report.py:115 check_text(): `name: value`. CSS app.css:294-296 .checks. Also used for 参考の項目 (:145).

**To do.** check(): split at the FIRST ": ". First line the name in ink, second line the rest as `h("p", {class: "small"}, inline(rest))` with `word-break: keep-all`. No ": " = one line. Put the spoken 合格 / 不合格 in here, too (item VoiceOver).

**Tests.** No page test reads them. The strings themselves are the server's (Discord uses them, too): do not change check_text.

**Traps.** No `white-space: nowrap` for the figures: for strategies with few trades a whole sentence follows (「。取引が少ない戦略なので、…もプラスが条件: …」), which also holds a second ": ". The value can be a raw tester message (message_ja).

## 14. 読みやすさ: 日報, sizes of headings and the table that goes on

**Now.** Page title .title 23 px serif (app.css:92, research.js:108); sections 「## …」 become h3 (md.js:84) at 22 px in the same serif (`.paper h2, .paper h3`, :358). Tables: ui.js:175 table() in `.scroll` (:313-315), cut at the text's edge without a sign; first column min-width 6.5em.

**To do.** `.paper h2, .paper h3 { font-size: 19px; }`. `.paper .scroll td:first-child { min-width: 8.5em; }`. Below 900 px `.paper .scroll { margin-right: -20px; }` plus a shade at the right edge that goes away at the end (four backgrounds with background-attachment local / scroll, in --page).

**Tests.** test_every_page_opens opens a 日報 on 320, 393 and 1440 px: documentElement.scrollWidth - innerWidth must be <= 0.

**Traps.** -20 px is exactly main's 16 + .paper's 4 px (:357); more makes the page scroll sideways. Only below 900 px: on the PC .paper ends inside the page. `.tall th` (:317) has the card's background; the 日報 stands on --page.

## 15. 読みやすさ: no break inside a word on a small iPhone

**Now.** body has `overflow-wrap: anywhere` (app.css:30); no word-break, text-wrap or <wbr> anywhere in web/. `.line` :147. `.tiles` :254-259: dd 17 px, padding `0 6px 0 14px`. `.goals` :279-282 three columns: 「2.9 / 1.5」 breaks after the slash at 320 px. Only the label 「新規を止める」 is solved, by the three columns of batch 1 (:226).

**To do.** `.line { word-break: keep-all; }`. `.tiles > div { padding: 0 4px 0 clamp(9px, 3.4vw, 14px); }` (keep :256 for the first column) and `.tiles dd { font-size: clamp(14px, 4.3vw, 17px); white-space: nowrap; }`. `.goals span + span { white-space: nowrap; }`, and below 360 px `.goals > div { grid-template-columns: 1fr; }` with the value left. A <wbr> after each `_` of a strategy's name: one helper in md.js for code() (:7) and named() (:10), also for the plain names h("b", {}, m.name) in strategy.js:64, lane.js:40,60,74. The <wbr> also for the titles h("h2", {class: "title"}, d.name) in strategy.js:77 and lane.js:92 and the rows of 戦略を外す (live.js:196).

**Tests.** The device "small" (320 x 568) in test_every_page_opens (no sideways scrolling, no 「undefined」). test_two_versions_of_a_name (:1041) reads 「版 0441」 from the innerText.

**Traps.** `.tiles .sub` (:259, 12.5 px) is a dd, too, but has the higher specificity (two classes against class + element), so it keeps its 12.5 px wherever the new rule stands; only the nowrap reaches it. keep-all is safe only because overflow-wrap: anywhere stays. The <wbr> must be an element from h(), never a string.

## 16. 読みやすさ: dark, the chosen segment

**Now.** app.css:235 `.seg button[aria-pressed="true"] { background: var(--card) }` on the track --fill (:232). In the dark the track inside a card is about #403f3d and the chosen one #30302e: it looks like a hole. Other chosen items are right: .filters (:241) and .round[aria-current] (:57) ink, #tabs (:70) --fill on the darker bar.

**To do.** In a dark block after line 235 (e.g. the one at :443): `.seg button[aria-pressed="true"] { background: color-mix(in srgb, var(--ink) 16%, var(--card)); }` (about #50504e, text 7.7:1).

**Tests.** none

**Traps.** The first dark block (:16) stands before the rule and has only :root: a rule there would lose.

## 17. 押しやすさ: small buttons to 44 px

**Now.** Computed from app.css: × of a message `.bar .off` :438-439 = 17 + 2*3 = 23 px. 前の日報 / 次の日報 `.turn a` :387 one line of text, about 22 px. 更新 `.asof` :196 min-height 32. Also under 44: 「続きを読む」 `.bar .whole` :440 about 30, .pill 36 (:222), .seg 36 (:233), .filters 36 (:237), .text 40 (:225), .round 40 (:55), chart summary 36 (:324). At 44 or more: .halt (:192), .fold (:298), .big 50.

**To do.** `.bar .off { padding: 14px; margin: -11px; }` (45 px; icon and text stay where they are). `.turn a { min-height: 44px; }` and take the padding of .turn (:386) down. `.asof { min-height: 44px; }`, and behind :185 `.state.calm .asof { margin-block: -6px; }` (:185 sets margin: 0 with the same selector, so a weaker rule or an earlier place loses), so that the box does not grow and the words stay where they are.

**Tests.** No test asks for 44 px: add one that measures these three on iphone. test_the_answer_to_an_operation (:894): the waiting .bar must be < 70 px high and .spin 14 to 26 px. test_a_long_message_leaves_全停止_free (:917): .halt free at 4 px from its top and bottom. test_a_double_tap_that_closes (:662) taps the middle of `.bar .off`.

**Traps.** The tight case is 320 x 568 with a silent EA + near limit + rehearsal: .halt must end 12 px above the tabs (:470-500). There .asof stands in .state-foot beside the 44 px .halt, so 44 px costs nothing. Making .round 44 px makes #top 4 px higher and pushes .halt down: not in the plan, test at 320 first.

## 18. 押しやすさ: no menu on a long press

**Now.** No touch-callout and no user-select in app.css. The tabs are links (app.js:46), so iOS can open its link menu. The charts have only `touch-action: pan-y` (app.css:327).

**To do.** `#tabs a, .plot { -webkit-touch-callout: none; -webkit-user-select: none; user-select: none; }`. The approved text has no such limit, and every link opens the same menu (bell and gear, index.html:24-25; the rows a.item; the names a.mod): add `a { -webkit-touch-callout: none; }`. No link leads out of the app, and other text can still be selected.

**Tests.** none; Chrome does not know -webkit-touch-callout, only an iPhone can show it

**Traps.** Not on the whole page: the human may want to copy the text of a 日報 or an error.

## 19. 押しやすさ: 更新 turns while it asks

**Now.** live.js:110: button #asof, `onclick: again`, with no sign that it works. page() :54-57: when nothing changed, only the children of #asof are replaced. `again` is app.js:140, a promise that ends after the refresh. 「もう一度つなぐ」 (live.js:100) uses press() and becomes pale only.

**To do.** onclick: set a mark on the button (class `asking`), await again(), take it away in finally; CSS `.asof.asking .icon { animation: spin .8s linear infinite; }` (@keyframes spin exists, :449). The replaced children bring a new icon; the mark sits on the button, so it goes on turning. Keep the mark for at least about 0.4 s: a quick answer would take it away before anybody sees the icon turn.

**Tests.** The helper now() in tests/test_fx_gold_app_pages.py:164 and test_two_refreshes_that_overtake (:196-201: two clicks in one go) click #asof. Add a test with site.silent = {"/api/live"}: the mark is there, and gone after the answer.

**Traps.** Do NOT use press() or `disabled` here: a second click would be ignored. test_two_refreshes would still pass without testing anything, and now() could lose its click while a refresh is on its way. Reduced motion: next item.

## 20. reduced motion

**Now.** app.css:497 `* { animation-duration: .01ms !important; transition: none !important; }`. Endless animations (.spin :447, .dot.wait :173, .blank i :79) then flicker, because the count stays infinite; ::before, ::after and ::backdrop are not covered. app.js:209 scrolls smoothly whatever is set.

**To do.** `*, ::before, ::after, ::backdrop { animation-duration: .01ms !important; animation-iteration-count: 1 !important; transition: none !important; }`. app.js:209: behavior "auto" when matchMedia("(prefers-reduced-motion: reduce)").matches. In the same block `.asof.asking .icon { opacity: .4; }`, so that the refresh button of item 19 shows without turning that it asks.

**Tests.** none; can be tested with Emulation.setEmulatedMedia as in :455

**Traps.** A ring that stands still must still be seen as a sign of waiting: its open side stays (border-right-color transparent).

## 21. 読み上げ: time, verdicts, the refresh button

**Now.** live.js:110 `aria-label: "新しくする"` replaces the visible 「22:50 現在・EA の応答は …」, so the time is never read. strategy.js:133 check(): the icon is aria-hidden (ui.js:51-52), so passed or failed is not read. lane.js:30 goal(): the bar has no role (its words and figures are read). Fine already: verdict() has words (lane.js:10), meter and progress have role and value (ui.js:201), unread has class sr (inbox.js:18), dots are hidden beside words.

**To do.** #asof: label = the text of asOf(d) + 「。押すと新しくします」, made in one helper and set in BOTH places, :110 and :55 (there only the children are replaced, the label would keep the old time). check(): h("span", {class: "sr"}, c.ok ? "合格 " : "不合格 ") before the name.

**Tests.** No test looks for 新しくする. .sr text is part of innerText: a text test on the gate list would see 「合格 」.

**Traps.** Not aria-live on the state box: it is redrawn every 15 s. .sr is at app.css:43.

## 22. hole above the button in forms without a PIN

**Now.** app.css:106 `form > .wrong { min-height: 1.6em; }` keeps an empty line in every form: ask() (act.js:128,157), choosePin (settings.js:125), registration (:224).

**To do.** Add `form:not(:has(.pin)) > .wrong:empty { min-height: .4em; }`. Not in the plan's text of H, the same kind of fault.

**Tests.** none

**Traps.** With a PIN the line must stay, else the button jumps under the finger when the PIN was wrong. #code is not .pin: the registration is hit as well, which is fine.

## 23. Leftover: a lone 「す。」 at a line end

**Now.** No text-wrap in app.css. Seen in the notes under the lists (strategy.js:41-42), in messages (.bar .words :434) and on error pages.

**To do.** `p:not(.clamp, .subject), li, .notice, .bar .words { text-wrap: pretty; }`. If it does not help Japanese text on the iPhone, try `text-wrap: balance` for short notes only (.small under a list, .state .small).

**Tests.** none; test_a_long_message (:917) measures .bar .words, run it again

**Traps.** Not proven: nobody has tried what `pretty` does to Japanese text on an iPhone, and Chrome with other fonts says nothing about it. Leave .clamp and .subject (line-clamp) out of it. Do not shorten or change sentences for one font.

## 24. Leftover: English error text under 「表示できません」

**Now.** app.js:62-68 problem(e): heading 「つながりません」 or 「表示できません」, text h("p", {}, e.message). For an error of the page's own code (a TypeError, no Unreachable, no Refused) that is English. Same cause elsewhere: live.js:99 「PC からの答え: …」 and :96 「PC の中でエラーが起きています」 are untrue for such an error; app.js:163 likewise; press() in ui.js:126-139 shows err.message. A 500 comes as Refused with a Japanese sentence and 「詳細: 」 + the raw error behind it (server.py:92-96).

**To do.** One helper, e.g. in net.js: for Unreachable, Refused and plain Error the message, for others a sentence such as 「この画面を作れませんでした。アプリの不具合です。「もう一度」で直らなければ、PC での作業が要ります。」. problem(): this sentence, the raw text below in small(); for a 500 split at 「詳細: 」 the same way. stale(): own words for such an error, not 「PC からの答え」, but still with 「「全停止」は使えます。」. press() and act.js:87, 115, 152-153: the helper with a second sentence, made for a press: 「アプリの不具合で、最後までできませんでした。操作が効いたかどうかは、「本番」のいちばん上の状態と「お知らせ」で確かめてください。」. settings.js:55, 89, 122, 218 and research.js:73: only its first half. The sentence with 「この画面」 and 「もう一度」 is for pages only.

**Tests.** test_every_page_opens (:190) forbids 「表示できません」. test_an_answer_that_cannot_be_shown (:353) makes a TypeError on 本番 (rests=None) and wants 「今の状態を読めません」 and 「下は 12/16 22:50 の状態です」: keep both. test_an_error_in_the_pc (:204) wants 「「全停止」は使えます。ほかの操作は、効かないことがあります」. New test: an answer of /api/results that lacks `days`.

**Traps.** Some plain `new Error(...)` carry good Japanese sentences (settings.js:65-66, research.js:21): test for `e.constructor === Error`, not for `instanceof Error`. net.js imports nothing, so ui.js may import it. Keep console.error (app.js:151): the page tests read it.

## For all of them

LINE NUMBERS are those of main 48284e2 (app.css has 497 lines). The figures in px and the contrasts were computed from the CSS or taken from pictures of the review.

COLOURS TODAY (app.css:6-24), light / dark: page #faf9f5 / #262624, card #ffffff / #30302e, sunk #f3f1ea / #1f1e1d, ink #141413 / #faf9f5, ink2 #5e5d59 / #c2c0b6, ink3 #73726c / #9c9a92, accent #a84c2b / #e39072, clay #b5532f / #d97757, danger #b53333 / #a33b3b (on it #ffffff in both), plus #2166b0 / #7ab0ee, minus #b83a32 / #f28b80, good #4c8a45 / #79b26f, fault #c98a1b / #e0ad4f, stop #c43c3c / #ec6d6d, rest #7487a0 / #93a5bd, ok #3f7a3a / #86c06c, fill rgba(31,30,29,.055) / rgba(222,220,209,.09). The dark values come only from prefers-color-scheme; there is a second dark block at :443 for .bar icons.

WHAT BATCH 1 ADDED IN app.css:
- :72 `#tabs::after`, inset -12px -16px -60px, z-index -1: the dead zone around the tabs; off on the PC (:485).
- :75 only the figures fade while asking, not `.state` and `.operations`.
- :78-79 `.blank` (was `.wait`).
- :97 `.whole`.
- :174-191 the state box: `.light` line, `.state-foot`, `.state-foot.apart` 24 px, `.state.calm` as a grid. Under `max-height: 620px` the box is a flex column and `.state > p:not(.light)` gets order 1: the reason stands below 全停止.
- :192-195 `.halt`: 44 px high, --danger, white, radius 99.
- :196 `.asof` may wrap.
- :226 three round buttons; :407; :434 message cut to 3 lines (10 on the PC, :495); :438-440 `.off` and `.whole` of a message; :469 hover of `.state .big`; :488-490 the PC widths.
A new `<p>` as a direct child of `.state` goes below 全停止 on a low screen. If it must stay above, give it the class `light`.

PAGE TESTS THAT MEASURE (tests/test_fx_gold_app_pages.py; devices in tests/chrome.py:19: iphone 393x852 with safe area 59/34, small 320x568 with 20/0, pc 1440x900):
1. :176 every page on all three devices: scrollWidth - innerWidth <= 0, no 「表示できません」, undefined, NaN or [object, no console error.
2. :218 computed opacity: '.group.top' exactly 0.5, '.state' and '.operations' exactly 1 while the PC is asked.
3. :437-465 CONTRAST (pc, light and dark, mouse on the button): 「MT5 を再起動」, 「全停止」, 「再開」 must be > 4.5. It paints the button's own background-color and color on an empty canvas, so a transparent or half transparent background gives a wrong figure: keep these three opaque.
4. :470-500 first screen, 3 devices x 5 states with the PC's real words: .halt top > 0; on phones its bottom < top of #tabs - 12; its middle is really .halt; with a restart button at least 24 px between '.state .big' and '.halt'. The tight case is small + silent EA + near limit + rehearsal: every extra line, padding or larger font in #top or .state counts.
5. :503 dead zone, iphone: from 8 px above #tabs to the lower edge, over the whole width, each point must belong to #tabs.
6. :641, :662, :696, :720 double taps. They use fixed points beside a sheet: (200,160) on iphone, (380,160) on pc; :865 taps (150,80). A sheet that becomes higher or wider than that breaks them.
7. :745 the number of svg per .choice: exactly 1 in 休む, exactly 2 in その他.
8. :894 waiting message < 70 px high, .spin 14 to 26 px wide.
9. :917 .halt free under a long message; the end of the text hidden before 「続きを読む」.
10. :1009 innerText of .meter; :1036 className of the .lights dots exactly "dot fault" and "dot rest".
No test measures 44 px, colours of states, bars, charts or left edges today.

IN test_fx_gold_app_server.py: no inline style or script (the CSP), no http address in web/ files, no emoji in them (also not in comments), every new .js or .css file must be in SHELL of sw.js.

OVERLAPS: the dots in お知らせ = section F; the order of the columns on 本番 = section D. Changes in gold_holds.py also reach Discord and the daily report.

SMALL THINGS that are true but not in the plan (take them only if wanted): options in a sheet have a double gap (`.sheet .big` margin 10 px, :406, on top of the grid gap 8 px, :221) and look disabled; `.card > .meter:last-child { margin-bottom: 0; }`; the switch that is off is hard to see (:458 --shade; --ink3 is better); the grey area in the gate chart has no name on a phone when it is narrower than 80 px (charts.js:136), the note in strategy.js:149 could say 「灰色は最終確認期間」.

DOCUMENTS: the runbook wiki/markets/gold_live_runbook.md names only the red 「全停止」 at the top (lines 13 and 211), no other colour. The help in settings.js:171 says the order of 本番: change it together with section D.
