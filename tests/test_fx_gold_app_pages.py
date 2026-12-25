"""The pages of the GOLD app in a real browser (ops/gold_app/web/, review of 2026-12-25): what they show is the state of
now or says that it is not, 全停止 is always in reach, and a finger does what was meant and nothing else. On the made-up
lane of gold_app_sample.py; what an operation does on the PC is tested in test_fx_gold_app_actions.py.

Skipped where there is neither Chrome nor Edge. In a tab with fast=True the page's clocks run ten times faster."""
from __future__ import annotations

import asyncio
import contextlib
import re
import shutil
import time
from types import SimpleNamespace

import chrome
import pytest
from aiohttp import web
from gold_app_sample import NOW, build, posts

from botterter.ops.gold_app import server as S
from botterter.ops.gold_app.server import GoldApp
from botterter.ops.gold_app.views import Views

pytestmark = pytest.mark.skipif(chrome.find() is None, reason="neither Chrome nor Edge on this PC")
READY = "!document.getElementById('main').hasAttribute('aria-busy')"
TEXT = "document.getElementById('main').innerText"
STATE = "document.querySelector('.state').innerText"
BARS = "document.getElementById('bars').innerText"
SHEET = "[...document.querySelectorAll('dialog[open]')].at(-1)"
PIN = "482915"
STOPPED = {"states": [{"level": "stop", "text": "**全停止中**です。"}], "stopped": True, "held": True}
QUIET_EA = {"states": [{"level": "fault", "text": "**EA の応答がありません**（最後は 14 分前）"}], "age_min": 14.0,
            "why": "MT5 が落ちているか、EA がチャートから外れています。", "restart": True}


def button(text: str) -> str:
    """The last button or link in sight with that text, as JavaScript."""
    return ("[...document.querySelectorAll('button, a')].filter((e) => e.checkVisibility())"
            f".findLast((e) => e.textContent.trim().includes({text!r}))")


class Shown(Views):
    """The made-up lane; over: what a test lays over 本番, name: over another screen."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.over: dict = {}
        self.rehearsal, self.host = False, None

    def live(self) -> dict:
        return {**super().live(), **self.over}

    def strategies(self) -> dict:
        return {**super().strategies(), "rehearsal": self.rehearsal}

    def forward(self) -> dict:
        d = super().forward()
        return {**d, "host": self.host or d["host"]}


@pytest.fixture(scope="module")
def browser(tmp_path_factory):
    proc, address = chrome.start(tmp_path_factory.mktemp("chrome"))
    yield address
    proc.kill()
    proc.wait(10)


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    return build(tmp_path_factory.mktemp("gold_pages"))


@pytest.fixture
async def site(world, browser, tmp_path):
    """The app at s.url, with one registered iPhone. Its faults: paths in s.broken answer with an error, those in
    s.silent not before s.go is set, s.down = as Tailscale answers while ops is off, s.files = other contents of a
    file. s.sent: the presses; each is answered with s.question[op], or with a receipt whose outcome is s.outcome."""
    s = SimpleNamespace(world=world, broken=set(), silent=set(), down=False, files={}, sent=[], question={},
                        go=asyncio.Event(), outcome={"done": True, "ok": True, "text": "済みました。"},
                        views=Shown(**world.views))

    @web.middleware
    async def faults(request, handler):
        path, api = request.path, request.path.startswith("/api/")
        if path in s.files:
            return web.Response(text=s.files[path], content_type="text/javascript")
        if api and s.down:
            return web.Response(text="<html>502</html>", status=502, content_type="text/html")
        if path in s.silent or (api and "*" in s.silent):
            await s.go.wait()
        if path in s.broken:
            return web.json_response({"error": S.broken(request.method, KeyError("見本の故障"))}, status=500)
        return await handler(request)

    async def press(device, d):
        s.sent.append(d)
        return s.question[d["op"]] if d["op"] in s.question and "read" not in d else {"id": str(len(s.sent))}

    async def begin(port=0):
        s.app = GoldApp(port, asyncio.Queue(), s.views, tmp_path / "app.sqlite", lambda: NOW)
        s.app.actions.press, s.app.actions.outcome = press, lambda job: s.outcome
        inside = s.app.web_app()
        inside.middlewares.insert(0, faults)
        s.runner = web.AppRunner(inside, access_log=None, shutdown_timeout=0.1)
        await s.runner.setup()
        await web.TCPSite(s.runner, "127.0.0.1", port).start()
        s.port = s.runner.addresses[0][1]
        s.url = f"http://localhost:{s.port}"

    async def restart():
        """ops after a merge: other files behind the same address."""
        await s.runner.cleanup()
        await begin(s.port)

    @contextlib.asynccontextmanager
    async def tab(path="", device="iphone", fast=False, known=True):
        async with chrome.Tab(browser, device, fast) as t:
            if known:
                await t.cookie(s.url, "gold_app", s.token)
            await t.open(f"{s.url}/{path}")
            yield t
    s.tab, s.restart = tab, restart
    await begin()
    s.app.actions.set_pin(PIN)
    s.token = s.app.notifier.store.add_device("iPhone", False, NOW)
    yield s
    s.go.set()
    await s.runner.cleanup()


async def tap(t: chrome.Tab, text: str) -> None:
    """A finger on a button, wherever on the page it is. A sheet takes nothing in its first half second."""
    at = button(text)
    await t.until(f"Boolean({at})")
    await t.js(f"{at}.scrollIntoView({{block: 'center'}})")
    await asyncio.sleep(0.5 if await t.js(f"Boolean({at}.closest('dialog'))") else 0.05)
    await t.tap(*await t.place(at))


async def says(t: chrome.Tab, *words: str, where: str = TEXT) -> str:
    """Wait until all of the words stand there; the text."""
    await t.until(" && ".join(f"{where}.includes({w!r})" for w in words))
    return await t.js(where)


async def now(t: chrome.Tab, s: SimpleNamespace, **over) -> None:
    """Something else holds for the account, and the human asks for it (or the refresh of every 15 seconds does)."""
    s.views.over = over
    await t.js("document.getElementById('asof').click()")


def ops(s) -> list[str]:
    return [d["op"] for d in s.sent]


# ---------------------------------------------------------------- every page
@pytest.mark.parametrize("device", ["iphone", "small", "pc"])
async def test_every_page_opens(site, device):
    """A slip in the pages' code would pass every other test, and the check before a restart."""
    s, w, n = site, site.world, site.app.notifier
    for ts, ev in posts(w):
        n.clock = n.throttle.clock = lambda ts=ts: ts
        await n.take(ev)
    pages = ["live", "results", "strategies", "forward", "backtests", "reports", "inbox", "settings", "inbox/1",
             "test/1", f"report/{w.runs[-1]}", *(f"module/{name}@{v}" for name, v in w.versions.items())]
    async with s.tab("#/inbox/2", device) as t:
        await says(t, "GOLD ワーカー")
        for page in pages:
            await t.js(f"window.was = document.getElementById('main').firstChild; location.hash = '#/{page}'")
            await t.until(f"{READY} && window.was !== document.getElementById('main').firstChild")
            said = await t.js(TEXT)
            assert len(said) > 30 and not re.search(r"表示できません|undefined|NaN|\[object", said), (page, said[:300])
            assert await t.js("document.documentElement.scrollWidth - innerWidth") <= 0, page
        assert t.errors == []


# ---------------------------------------------------------------- the state on the screen is the one of now
async def test_two_refreshes_that_overtake_each_other_show_the_new_state(site):
    async with site.tab() as t:
        await says(t, "稼働中", where=STATE)
        site.views.over = STOPPED
        await t.js("document.getElementById('asof').click(); document.getElementById('asof').click()")
        assert "稼働中" not in await says(t, "全停止中", where=STATE)


async def test_an_error_in_the_pc_leaves_the_last_state_and_every_way_to_stop(site):
    async with site.tab(fast=True) as t:
        await says(t, "稼働中", where=STATE)
        site.broken = {"/api/live"}
        said = await says(t, "今の状態を読めません", "とは違うことがあります", where=STATE)
        assert "稼働中" not in said and "全停止" in said
        assert "新規を止める" in await t.js(TEXT) and "残高（12/16 22:50）" in await t.js(TEXT)
        await tap(t, "全停止")
        await says(t, "済みました", where=BARS)
        site.broken = set()
        await says(t, "稼働中", where=STATE)                             # and by itself, once it can be read again
    assert ops(site) == ["kill"]


async def test_one_failed_answer_is_not_worth_a_word(site):
    """An iPhone that wakes up has no line for a moment."""
    async with site.tab(fast=True) as t:
        await says(t, "稼働中", where=STATE)
        await t.js("window.seen = []; new MutationObserver(() => window.seen.push(document.querySelector('.state')"
                   ".innerText)).observe(document.getElementById('main'), {childList: true})")
        site.broken = {"/api/live"}
        await t.until("performance.getEntriesByName(location.origin + '/api/live').at(-1).responseStatus === 500")
        site.broken = set()
        site.views.over = {"closed": True}
        await says(t, "市場は閉まっています", where=STATE)
        assert not any("読めません" in x for x in await t.js("window.seen"))


async def test_a_first_start_into_an_error_has_全停止_too(site):
    site.broken = {"/api/live"}
    async with site.tab(fast=True) as t:
        await says(t, "今の状態を読めません", "全停止", "もう一度つなぐ")


async def test_questions_that_cannot_be_read_do_not_hide_the_state(site):
    site.broken = {"/api/todo"}
    async with site.tab() as t:
        assert "稼働中" in await says(t, "答えが要るものを、いま読めません", "損失の上限まで")


async def test_a_pc_that_went_silent_says_so_on_every_page(site):
    """The refresh of 本番 began the way to another page again and again; what was typed at the registration was gone."""
    async with site.tab(fast=True) as t:
        await says(t, "稼働中", where=STATE)
        site.silent = {"*"}
        await t.js("location.hash = '#/results'")
        assert "全停止" in await says(t, "つながりません", "本番を止めるとき")
    site.silent = set()
    async with site.tab(device="pc", fast=True, known=False) as t:
        await says(t, "端末の登録", "本番を止めるとき")
        await t.js("document.getElementById('code').value = '1234'")
        await asyncio.sleep(2)                                          # one refresh of 本番 is due in it
        assert await t.js("document.getElementById('code').value") == "1234"


async def test_the_state_says_what_holds_and_what_helps(site):
    s = site
    async with s.tab() as t:
        await says(t, "稼働中", "新規エントリーあり", where=STATE)
        await now(t, s, closed=True, rehearsal=True)
        said = await says(t, "稼働中", "開くと、自動で取引を続けます", "本物のお金は動いていません", where=STATE)
        assert "新規エントリーあり" not in said
        await now(t, s, closed=True, states=[{"level": "info", "text": "カレンダーは、市場が開いたときに"}])      # a new build
        await says(t, "稼働中", "開くと、自動で取引を続けます", "カレンダーは、市場が開いたときに", where=STATE)
        await now(t, s, **QUIET_EA)
        await says(t, "EA の応答がありません", "EA がチャートから外れています", where=STATE)
        s.question = {"restart": {"question": "閉じて、起動し直します。", "button": "再起動する", "pin": False,
                                  "ends": False, "has_pin": True}}
        await tap(t, "MT5 を再起動")
        await says(t, "起動し直します", where=f"{SHEET}.innerText")
        await t.js(f"{SHEET}.close()")
        await now(t, s, **STOPPED, paused=True)
        said = await says(t, "全停止中", "再開", where=STATE)
        assert await t.js("document.querySelector('.halt')") is None and "新規" not in await t.js(
            "document.querySelector('.operations').innerText")          # one way on, not three
        await now(t, s, paused=True, states=[{"level": "hold", "text": "**新規だけ停止中**です"}])
        await says(t, "新規を再開", "休む", where="document.querySelector('.operations').innerText")
        assert "全停止" in await t.js(STATE)
    assert ops(s) == ["restart"]


# ---------------------------------------------------------------- 全停止
@pytest.mark.parametrize("device", ["iphone", "small", "pc"])
async def test_全停止_is_on_the_first_screen_whatever_holds(site, device):
    """It stood below the state, the notices and the questions, half under the tabs on the days it is needed."""
    s = site
    account = Shown(**s.world.views).live()["account"]
    near = {**account, "room": [{**r, "left": 0.05 * r["whole"]} for r in account["room"]]}
    async with s.tab(device=device) as t:
        await says(t, "稼働中")
        for over in ({}, {"closed": True, "rehearsal": True}, QUIET_EA, {"account": near, "rehearsal": True},
                     {**QUIET_EA, "account": near, "rehearsal": True}):
            await now(t, s, **over, position_count=len(over) + 1)
            await says(t, f"建玉 {len(over) + 1} 件")
            top, bottom, low = await t.js(
                "(() => { const [a, b] = ['.halt', '#tabs'].map((x) => document.querySelector(x)"
                ".getBoundingClientRect()); return [a.top, a.bottom, b.top]; })()")
            assert 0 < top and (device == "pc" or bottom < low - 12), over
            assert await t.js(f"document.elementFromPoint(...{list(await t.place('document.querySelector(`.halt`)'))})"
                              ".closest('.halt') !== null")
            if over.get("restart"):                                     # not beside another large button
                assert await t.js(
                    "(() => { const [a, b] = ['.state .big', '.halt'].map((x) => document.querySelector(x)"
                    ".getBoundingClientRect()); return b.top - a.bottom; })()") >= 24


async def test_nothing_lies_under_the_edge_of_the_tabs(site):
    async with site.tab() as t:
        await says(t, "稼働中")
        for at in (".quicks", ".halt"):
            await t.js(f"(() => {{ const r = document.querySelector('{at}').getBoundingClientRect(), "
                       "t = document.getElementById('tabs').getBoundingClientRect(); "
                       "scrollBy(0, r.top - t.top - t.height / 2); })()")
            under = await t.js(
                "(() => { const r = document.getElementById('tabs').getBoundingClientRect(), all = new Set(); "
                "for (let y = r.top - 8; y < innerHeight; y += 4) for (let x = 2; x < innerWidth; x += 24) "
                "all.add(document.elementFromPoint(x, y)?.closest('#tabs') !== null); return [...all]; })()")
            assert under == [True], at


async def test_全停止_says_at_once_that_it_is_on_its_way_and_what_else_stops(site):
    s = site
    async with s.tab(fast=True) as t:
        await says(t, "稼働中")
        s.silent, s.views.over = {"/api/act"}, STOPPED
        await tap(t, "全停止")
        assert "送っています" in await t.js(BARS)
        said = await says(t, "まだ返事がありません", "/gold_stop", "MT5 アプリ", "ときどき見て", where=f"{SHEET}.innerText")
        assert "もう一度、全停止を送る" in said
        s.outcome = {"done": False, "ok": None, "text": ""}
        s.go.set()                                                      # the answer comes after all: the press counted
        await t.until("!document.querySelector('dialog[open]')")
        await says(t, "停止の指示を出しました", where=BARS)
        await says(t, "全停止中", where=STATE)                            # before the EA has said anything
        s.outcome = {"done": True, "ok": True, "text": "GOLD 本番を全停止しました"}
        await says(t, "GOLD 本番を全停止しました", where=BARS)
    assert ops(s) == ["kill"]


async def test_a_全停止_that_failed_never_looks_like_one_that_worked(site):
    s = site
    async with s.tab(fast=True) as t:
        await says(t, "稼働中")
        s.broken = {"/api/act"}
        await tap(t, "全停止")
        await says(t, "見本の故障", "/gold_stop", where=f"{SHEET}.innerText")
        s.broken, s.down = set(), True
        await tap(t, "もう一度、全停止を送る")                              # ops is off, and the bot of Discord with it
        said = await says(t, "返事をしません", "EA は取引を続けます", "スマホの MT5 アプリ", where=f"{SHEET}.innerText")
        assert "/gold_stop" not in said and "リハーサル中は 2 つ目のデモ口座" in said
        s.down = False
        await tap(t, "もう一度、全停止を送る")
        await says(t, "済みました", where=BARS)
        assert not await t.js("document.querySelector('dialog[open]')")
    assert ops(s) == ["kill"]


# ---------------------------------------------------------------- a finger does what was meant
async def test_a_double_tap_on_休む_chooses_nothing(site):
    """The sheet came under the second tap: 4 時間 was chosen, which closes every position without a question."""
    async with site.tab() as t:
        await says(t, "稼働中")
        await tap(t, "休む")
        said = await says(t, "すぐに建玉を全部閉じます", "4 時間", where=f"{SHEET}.innerText")
        assert re.search(r"4 時間\s+\d+/\d+（.） \d\d:\d\d まで", said)
        await asyncio.sleep(0.4)                                        # it has come up
        _, under = await t.place(button("4 時間"))
        await t.js(f"{SHEET}.close(); scrollTo(0, 0)")
        _, y = await t.place(button("休む"))                             # it is moved to where that row comes up
        await t.js(f"document.querySelector('.operations').style.marginTop = '{under - y}px'")
        x, y = await t.place(button("休む"))
        await t.tap(x, y)
        await asyncio.sleep(0.16)
        assert "4 時間" in await t.js(f"document.elementFromPoint({x}, {y}).closest('button')?.innerText ?? ''")
        await t.tap(x, y)
        await asyncio.sleep(0.3)
        assert await t.js("document.querySelectorAll('dialog[open]').length") == 1 and site.sent == []
        await tap(t, "4 時間")                                           # once it was read, it does
        await says(t, "済みました", where=BARS)
    assert site.sent == [{"op": "rest", "key": "4h"}]


async def test_a_rest_that_ends_before_the_market_opens_cannot_be_chosen(site):
    site.views.over = {"closed": True, "opens": time.time() + 2 * 3600, "next_day": time.time() + 9 * 3600}
    async with site.tab() as t:
        await tap(t, "休む")
        assert "「新規を止める」か「全停止」" in await says(t, "市場は閉まっています", "市場が開く前に終わります", where=f"{SHEET}.innerText")
        assert await t.js(f"[...{SHEET}.querySelectorAll('.choice')].map((e) => e.disabled)") == [True, False, False]


async def test_the_return_key_registers_no_event_and_the_button_says_what_it_does(site):
    async with site.tab() as t:
        await tap(t, "その他")
        await tap(t, "イベントを登録")
        await t.until("Boolean(document.getElementById('event-name'))")
        await t.js("document.getElementById('event-name').focus()")
        await t.type("講演")
        await t.enter()
        await asyncio.sleep(0.6)
        assert site.sent == [] and await t.js("document.getElementById('event-when').value") == ""

        async def at(hours):
            """In Japan's time, whatever the clock of this PC is."""
            iso = time.strftime("%Y-%m-%dT%H:%M", time.gmtime(time.time() + (9 + hours) * 3600))
            await t.js(f"(() => {{ const e = document.getElementById('event-when'); e.value = {iso!r}; "
                       "e.dispatchEvent(new Event('input')); })()")
            return iso
        await at(-3)
        await says(t, "もう過ぎています", where=f"{SHEET}.innerText")
        assert await t.js(f"{button('登録する')}.disabled")
        await at(0.25)
        await says(t, "登録すると、すぐに建玉を全部閉じます", where=f"{SHEET}.innerText")
        iso = await at(30)
        assert "すぐに" not in await says(t, "は、建玉なし・新規なしになります", where=f"{SHEET}.innerText")
        await tap(t, "登録する")
        await says(t, "済みました", where=BARS)
    assert site.sent == [{"op": "event", "when": iso, "before": "30", "after": "60", "name": "講演"}]


async def test_what_was_typed_is_still_there_after_a_detour(site):
    draft = "document.querySelector('dialog textarea')?.value"
    async with site.tab() as t:
        await tap(t, "金曜の夜の新規")
        await tap(t, "ほかの答えを書く")
        await t.js("document.querySelector('dialog textarea').focus()")
        await t.type("21 時まで")
        await asyncio.sleep(0.5)
        await t.tap(150, 80)                                            # beside the sheet
        await asyncio.sleep(0.2)
        assert await t.js(draft) == "21 時まで"
        await t.js("document.querySelectorAll('dialog').forEach((d) => d.close())")
        await tap(t, "金曜の夜の新規")
        await tap(t, "ほかの答えを書く")
        assert await t.js(draft) == "21 時まで"
        await tap(t, "この答えで決める")
        await t.until("!document.querySelector('dialog[open]')")
        assert await t.js("Object.keys(localStorage).filter((k) => k.startsWith('gold.answer')).length") == 0
    assert site.sent == [{"op": "answer", "key": "gold-sample-question", "text": "21 時まで"}]


async def test_the_way_back_from_a_notification_ends_at_the_list(site):
    s, n = site, site.app.notifier
    for ts, ev in posts(s.world):
        n.clock = n.throttle.clock = lambda ts=ts: ts
        await n.take(ev)
    asked = next(x["id"] for x in n.store.inbox() if "gold_sample_pool" in (x["ref"] or ""))
    async with s.tab(f"#/inbox/{asked}") as t:
        await tap(t, "この戦略を開く")
        await says(t, "ねらい")
        back = "document.getElementById('back')"
        for hash_ in (f"#/inbox/{asked}", "#/inbox"):
            await t.tap(*await t.place(back))
            await t.until(f"location.hash === '{hash_}' && {READY}")
        await says(t, "すべて")


async def test_the_answer_to_an_operation_can_be_read(site):
    """The words were a large black box, and a good answer went away behind a sheet."""
    s = site
    s.outcome = {"done": False, "ok": None, "text": ""}
    async with s.tab() as t:
        await tap(t, "新規を止める")
        await says(t, "EA の返事を待っています", where=BARS)
        height, spin = await t.js("[document.querySelector('.bar').offsetHeight, "
                                  "document.querySelector('.bar .spin').getBoundingClientRect().width]")
        assert height < 70 and 14 <= spin <= 26
    async with s.tab(fast=True) as t:
        await tap(t, "新規を止める")
        await says(t, "EA の返事を待っています", where=BARS)
        await tap(t, "その他")
        s.outcome = {"done": True, "ok": True, "text": "新規を止めました"}
        await says(t, "新規を止めました", where=BARS)
        await asyncio.sleep(1.6)                                        # 16 seconds of the page
        assert "新規を止めました" in await t.js(BARS)
        await t.js(f"{SHEET}.close()")
        await t.until(f"{BARS} === ''")


# ---------------------------------------------------------------- the settings, the words of a rehearsal
async def test_a_switch_of_the_notifications_stays_as_it_was_set(site):
    """After another page it looked unset, and the next one that was changed sent the old ones again."""
    store = site.app.notifier.store
    before = store.device(site.token)["prefs"]
    store.set_push(store.device(site.token)["id"], {"endpoint": "https://web.push.apple.com/made-up", "keys": {}})
    first, second, *_ = before
    boxes = "[...document.querySelectorAll('input[role=switch]')]"
    async with site.tab("#/settings") as t:
        await says(t, "Tailscale をオンにして", site.url)                  # how another device gets in
        await t.js(f"{boxes}[0].click()")
        await says(t, "保存しました")
        await t.js("location.hash = '#/strategies'")
        await says(t, "すべて")
        await t.js("location.hash = '#/settings'")
        await t.until(f"{boxes}.length === {len(before)}")
        assert await t.js(f"{boxes}[0].checked") is not before[first]
        await t.js(f"{boxes}[1].click()")
        await says(t, "保存しました")
    assert store.device(site.token)["prefs"] == {**before, first: not before[first], second: not before[second]}


async def test_a_rehearsal_is_never_called_the_real_account(site):
    s = site
    s.views.rehearsal, s.views.over = True, {"rehearsal": True}
    async with s.tab() as t:
        await says(t, "リハーサルの戦略 2 本", "本物のお金は動いていません")
        await t.js("location.hash = '#/strategies'")
        said = await says(t, "リハーサル中は、2 つ目のデモ口座でも")
        assert re.search(r"リハーサル \d+ 回（\d+ 勝）", said) and not re.search(r"本番 \d+ 回", said)


async def test_the_live_page_shows_what_the_pc_says_of_the_parts_and_of_the_removal(site):
    """The figures come out of the made-up lane itself: a slip in a field's name shows an empty bar and no error."""
    s = site
    async with s.tab() as t:
        said = await says(t, "試用の損失の枠", "外す基準まで", "デモの EA OK", "自動処理 OK")
        assert "あと 32,310 円" in said and "試用 12 / 30 回" in said
        await t.js("[...document.querySelectorAll('summary')].find((e) => e.innerText.includes('外れる決まり')).click()")
        await says(t, *(x.split("。")[0] for x in s.views.live()["removal"]))
        await now(t, s, lanes=[{"name": "デモの EA", "word": "NG", "text": "応答がありません。"},
                               {"name": "自動処理", "word": "不明", "text": "見張りの記録を読めません。"}])
        await says(t, "デモの EA NG", "自動処理 不明", "デモの EA: 応答がありません。", "自動処理: 見張りの記録を読めません。")


async def test_two_versions_of_a_name_can_be_told_apart(site):
    s = site
    d = Shown(**s.world.views).live()
    one = d["modules"][0]
    p = d["positions"][0]
    s.views.over = {"modules": [{**one, "tag": "0441"}, {**one, "version": "beef" * 3, "tag": "beef"}],
                    "positions": [{**p, "tag": "0441"}], "waiting": [{"name": "gold_sample_new", "version": "cafe" * 3,
                                                                      "tag": "cafe"}]}
    async with s.tab() as t:
        said = await says(t, "版 0441", "版 beef", "版 cafe")
        assert said.count("版 0441") == 2


async def test_the_forward_page_says_when_the_demo_does_not_trade(site):
    async with site.tab("#/forward") as t:
        assert "デモの EA" not in await says(t, "デモの損益")
        site.views.host = {"name": "デモの EA", "word": "NG", "text": "応答がありません。デモでの取引が止まっています。"}
        await t.js("location.hash = '#/live'")
        await says(t, "稼働中")
        await t.js("location.hash = '#/forward'")
        await says(t, "デモの EA: ", "デモでの取引が止まっています")


# ---------------------------------------------------------------- the pages change with a merge
async def test_an_open_page_becomes_the_new_one_whole_and_not_under_a_sheet(site, tmp_path, monkeypatch):
    s = site
    version = "document.querySelector('meta[name=version]').content"
    async with s.tab(fast=True) as t:
        await says(t, "稼働中")
        await t.until("navigator.serviceWorker.ready.then(() => Boolean(navigator.serviceWorker.controller))")
        await t.open(f"{s.url}/")                                       # from now on out of the kept set
        await says(t, "稼働中")
        old = await t.js(version)
        shutil.copytree(S.WEB, tmp_path / "web")
        md = tmp_path / "web" / "md.js"
        md.write_text(md.read_text(encoding="utf-8") + "\nexport const NEW = 1;\n", encoding="utf-8")
        monkeypatch.setattr(S, "WEB", tmp_path / "web")
        await tap(t, "その他")
        await s.restart()
        await t.until("caches.keys().then((k) => k.length === 1 && k[0])")
        await asyncio.sleep(3)
        assert await t.js(version) == old and await t.js("document.querySelectorAll('dialog[open]').length") == 1
        await t.js(f"{SHEET}.close()")
        await t.until(f"{version} !== {old!r}", 15)
        await says(t, "稼働中")
        assert await t.js("import('/md.js').then((m) => m.NEW)") == 1


async def test_a_page_that_does_not_load_says_how_to_stop(site):
    """A part that does not fit the others left the screen empty."""
    site.files = {"/charts.js": "export const curve = ;"}
    async with site.tab(fast=True) as t:
        await says(t, "画面を読み込めません", "/gold_stop", "MT5 アプリ")
