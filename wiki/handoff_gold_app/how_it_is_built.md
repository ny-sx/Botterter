# GOLD app, batch 2: how the app is built

Part of the hand-over [../handoff_gold_app.md](../handoff_gold_app.md), for the app project only. State: `main` c3bbe98.

- `server.py` runs inside the ops service: it hands out the pages of `web/` (read once at its start, the version is their hash)
  and `/api/...`. `views.py` (`Views`) makes what each page shows, `actions.py` what an operation asks and does, `store.py`
  devices and inbox, `fan.py` which kind an event of ops is, `notify.py` + `push.py` the notifications, `text.py` strips emoji
  and Discord's signs. The functions behind the operations are Discord's own: `ops/gold_panel.py`, `gold_holds.py`,
  `gold_watch.py`, `gold_live_report.py`.
- `web/`: plain ES modules, no build step, no library, no `node` needed. `app.js` frame, tabs, refresh; `ui.js` elements,
  numbers and times, sheets, messages; `act.js` operations and questions; then the pages: `live.js` 本番, `results.js` 成績, `strategy.js` 戦略 (the list and one strategy), `lane.js` フォワード, バックテスト and one test, `research.js` 研究 and 日報, `inbox.js` お知らせ, `settings.js` 設定, 使い方 and the registration. **Text never becomes HTML**
  (`h()` makes elements, `md.js` reads the little Markdown there is). The CSP allows files of the app only: no inline script, no
  `style="..."` attribute, no font file at all (also none of its own), no picture from elsewhere or as `data:`; `TYPES` in `server.py` serves only .html, .css, .js, .png and .webmanifest.
- A new file in `web/` must be named in `SHELL` of `sw.js`, or it is missing without the PC.
- A field that a page needs: add it in `views.py`, in `tests/gold_app_sample.py` if it comes from records, and in the page. The
  phone may hold the pages and the last state of an earlier version for a while: a page must stand a field that is not there
  (`localStorage` key `KEPT` in `live.js`: raise its number when the shape changes).
- Restart the sample after every change of a page.

## What batch 1 put in on purpose: do not take it out while tidying

| Where | What | Why |
|---|---|---|
| `live.js` `page()` | `all.same`: a refresh with the same data returns null and leaves the page alone | two refreshes can overtake each other; whatever the page draws from must be in that signature |
| `app.js` `touched()` / `held` | nothing is replaced under a finger or before its click has come | the press was lost, or hit another button |
| `ui.js` `uncover()` (`app.js` calls it after drawing a page) and `SETTLE_MS` | the second tap of a double tap presses nothing that came in its place; sheets take no press for 0.45 s | a double tap on 休む closed all positions (sample) |
| `ui.js` `sheet()` | a tap beside a sheet with a field only closes the keyboard | what was typed was lost |
| `live.js` `event()` | the time starts empty, no submit button | the return key registered an event |
| `live.js` `stale()`, `app.js` `problem()` | on 本番 全停止 and the other ways to stop are there on every fault, on the other pages when the PC does not answer (an error inside the PC shows only 「表示できません」 with 「もう一度」 there) | they disappeared when they were needed |
| `app.css` `#tabs::after` | a dead zone round the tabs | a touch there pressed 全停止 |
| `app.css` `@media (max-height: 620px)` | the reason stands below 全停止 on low screens | else the tabs hid 全停止 on 320 x 568 |
| `app.js` `renew()`, `sw.js` one versioned cache | a new version comes whole, and not under a sheet or while something is typed | old and new parts together gave an empty page |
| `late.js` | after 15 s without the app it says how to stop | needs none of the other files on purpose |

## Page tests

(`tests/test_fx_gold_app_pages.py` on `tests/chrome.py`, headless Chrome, the made-up lane of
`tests/gold_app_sample.py`). A new behaviour of a page gets its test there. What they offer:
- `async with site.tab("#/results", device="iphone" | "small" | "pc", fast=False, known=True) as t`; `fast`: the clocks of the page
  run ten times faster; `known=False`: a device that is not registered.
- `await tap(t, "words")`, `await says(t, "words", where=TEXT | STATE | BARS | f"{SHEET}.innerText")` (waits for them; `SHEET` is the element, not its text), `await now(t, s, **over)`
  (other data for 本番, then a refresh: it presses `#asof`, which only 本番 has; for another page add a field to the class `Shown`, as `host` for フォワード), `t.js(...)`, `t.until(...)`. Faults: `s.broken`, `s.silent`, `s.go`, `s.down`, `s.cut`,
  `s.views.over`, `await s.restart()`.
- An element that `t.js` returns arrives as `{}`, which is false in Python: ask for `Boolean(...)`.
- Read after a press only through `says` / `until`, never at once.
- Whether the market is open is asked of the clock. A test that does not fix the answer fails at the weekend or in the two
  minutes after 08:05 (happened four times): `open_market` in `test_fx_gold_live.py` and the fixtures of `test_fx_gold_panel.py`
  and `test_fx_gold_watch_words.py` show how.
