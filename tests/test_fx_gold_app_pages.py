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
from pathlib import Path
from types import SimpleNamespace

import chrome
import pytest
from aiohttp import web
from gold_app_sample import NOW, build, posts, write_status

from botterter.fx.gold.registry import GoldRegistry
from botterter.ops.gold_app import server as S
from botterter.ops.gold_app.server import GoldApp
from botterter.ops.gold_app.views import Views

pytestmark = pytest.mark.skipif(chrome.find() is None, reason="neither Chrome nor Edge on this PC")
READY = "!document.getElementById('main').hasAttribute('aria-busy')"
TEXT = "document.getElementById('main').innerText"
STATE = "document.querySelector('.state').innerText"
BARS = "document.getElementById('bars').innerText"
SHEET = "[...document.querySelectorAll('dialog[open]')].at(-1)"
OPEN = "Boolean(document.querySelector('dialog[open]'))"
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
        self.laid: dict = {}                                            # the same over 成績
        self.tested: list[dict] = []                                    # instead of the tests of バックテスト
        self.no_questions = False
        self.rehearsal, self.host, self.why = False, None, None         # why: a version has to leave the account

    def live(self) -> dict:
        return {**super().live(), **self.over}

    def todo(self) -> list[dict]:
        return [] if self.no_questions else super().todo()

    def strategies(self) -> dict:
        return {**super().strategies(), "rehearsal": self.rehearsal}

    def results(self) -> dict:
        return {**super().results(), "rehearsal": self.rehearsal, **self.laid}

    def module(self, key: str) -> dict | None:
        d = super().module(key)
        return {**d, "rehearsal": self.rehearsal, "live": d["live"] and {**d["live"], "why": self.why}}

    def backtests(self) -> dict:
        d = super().backtests()
        return {**d, "tests": self.tested or d["tests"]}

    def forward(self) -> dict:
        d = super().forward()
        return {**d, "host": self.host or d["host"]}


@pytest.fixture(scope="module")
def browser(tmp_path_factory):
    proc, address = chrome.start(tmp_path_factory.mktemp("chrome"))
    yield address
    proc.kill()
    proc.wait(60)                                           # a busy PC: Chrome took more than 10 s to go


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    return build(tmp_path_factory.mktemp("gold_pages"))


@pytest.fixture
async def site(world, browser, tmp_path):
    """The app at s.url, with one registered iPhone. Its faults: paths in s.broken answer with an error, those in
    s.silent not before s.go is set, those in s.down as Tailscale does while ops is off, those in s.cut with half of
    their answer ("*": all of them); s.files = other contents of a file. s.sent: the presses; each is answered with
    s.question[op], or with a receipt whose outcome is s.outcome."""
    s = SimpleNamespace(world=world, broken=set(), silent=set(), down=set(), cut=set(), files={}, sent=[], question={},
                        go=asyncio.Event(), outcome={"done": True, "ok": True, "text": "済みました。"},
                        views=Shown(**world.views))

    @web.middleware
    async def faults(request, handler):
        path, api = request.path, request.path.startswith("/api/")
        if path in s.files:
            return web.Response(text=s.files[path], content_type="text/javascript")
        if path in s.down or (api and "*" in s.down):
            return web.Response(text="<html>502</html>", status=502, content_type="text/html")
        if path in s.silent or (api and "*" in s.silent):
            await s.go.wait()
        if path in s.broken:
            return web.json_response({"error": S.broken(request.method, KeyError("見本の故障"))}, status=500)
        answer = await handler(request)
        return web.Response(text=answer.text[:-3], content_type="application/json") if path in s.cut else answer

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


async def shut(t: chrome.Tab) -> None:
    """The sheets are closed. The page takes no second tap at the same place for the next half second."""
    await t.js("document.querySelectorAll('dialog').forEach((d) => d.close())")
    await asyncio.sleep(0.5)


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
        assert "稼働中" not in said and "「全停止」は使えます。ほかの操作は、効かないことがあります" in said
        assert "新規を止める" in await t.js(TEXT) and "残高（12/16 22:50）" in await t.js(TEXT)
        await tap(t, "全停止")
        await says(t, "済みました", where=BARS)
        site.broken = set()
        await says(t, "稼働中", where=STATE)                             # and by itself, once it can be read again
    assert ops(site) == ["kill"]


async def test_only_the_figures_fade_while_the_pc_is_asked(site):
    async with site.tab() as t:
        await says(t, "稼働中", where=STATE)
        site.silent = {"/api/me"}
        await t.open(f"{site.url}/")
        await says(t, "つないでいます", where=STATE)
        seen = "(x) => getComputedStyle(document.querySelector(x)).opacity"
        await t.until(f"({seen})('.group.top') === '0.5'")
        assert await t.js(f"['.state', '.operations'].map({seen})") == ["1", "1"]


async def test_nothing_is_replaced_under_a_finger(site):
    """A refresh between a finger's down and up took the button away, and what came in its place was pressed."""
    asked = "performance.getEntriesByName(location.origin + '/api/live').length"
    async with site.tab() as t:
        await says(t, "稼働中", where=STATE)
        site.views.over = {"closed": True}
        n = await t.js("(() => { const n = Date.now; Date.now = () => n() + 6e3; "           # it asks again when seen
                       "window.was = document.querySelector('.quick.all'); dispatchEvent(new PointerEvent('pointerdown')); "
                       f"document.dispatchEvent(new Event('visibilitychange')); return {asked}; }})()")
        await t.until(f"{asked} > {n}")
        await asyncio.sleep(0.15)
        assert await t.js("window.was.isConnected")
        await t.js("dispatchEvent(new PointerEvent('pointerup'))")
        await says(t, "市場は閉まっています", where=STATE)
        assert not await t.js("window.was.isConnected")


@pytest.mark.parametrize("device", ["iphone", "pc"])
async def test_the_first_answer_waits_for_the_finger(site, device):
    """The page of the last time stands there at the start. The press on its 全停止 was lost when the answer came."""
    s = site
    async with s.tab(device=device) as t:
        await says(t, "稼働中", where=STATE)
        s.silent, s.go = {"/api/me"}, asyncio.Event()
        await t.open(f"{s.url}/")
        await says(t, "つないでいます", where=STATE)
        x, y = await t.place(button("全停止"))
        await t.press(x, y, True)
        s.views.over = QUIET_EA                                         # by now 全停止 stands further down
        s.silent = set()
        s.go.set()
        await asyncio.sleep(0.6)
        assert "つないでいます" in await t.js(STATE)
        await t.press(x, y, False)
        await says(t, "EA の応答がありません", where=STATE)
        await says(t, "済みました", where=BARS)
    assert ops(s) == ["kill"]


async def test_the_click_may_come_a_moment_after_the_finger_has_left(site):
    """As iOS sends it. The answer of the PC in between took the button away."""
    s = site
    async with s.tab() as t:
        await says(t, "稼働中", where=STATE)
        s.silent, s.go = {"/api/me"}, asyncio.Event()
        await t.open(f"{s.url}/")
        await says(t, "つないでいます", where=STATE)
        await t.js("(() => { const e = window.pressed = document.querySelector('.quick.all'); const touch = (kind) => "
                   "e.dispatchEvent(new PointerEvent(kind, {bubbles: true})); touch('pointerdown'); "
                   "setTimeout(() => { touch('pointerup'); setTimeout(() => { window.there = e.isConnected; e.click(); "
                   "}, 250); }, 600); })()")
        s.silent = set()
        s.go.set()
        await says(t, "済みました", where=BARS)
        assert await t.js("window.there")
        await says(t, "稼働中", where=STATE)
    assert ops(s) == ["kill"]


async def test_the_first_answer_does_not_move_what_is_being_read(site):
    """The positions of the last time are read while the PC is asked: the page jumped back to its top."""
    s = site
    async with s.tab() as t:
        await says(t, "稼働中", where=STATE)
        s.silent, s.go = {"/api/me"}, asyncio.Event()
        await t.open(f"{s.url}/")
        await says(t, "つないでいます", where=STATE)
        await t.js("scrollTo(0, 700)")
        s.silent = set()
        s.go.set()
        await says(t, "稼働中", where=STATE)
        assert await t.js("scrollY") > 600


async def test_what_was_left_on_the_screen_hours_ago_is_not_the_state_of_now(site):
    """A phone takes the app up again as it was left: 稼働中 stood there for 8 seconds while a dead PC was asked."""
    async with site.tab(fast=True) as t:
        await says(t, "稼働中", where=STATE)
        site.silent = {"*"}
        said = await t.js("(() => { const n = Date.now; Date.now = () => n() + 3 * 3600e3; "
                          f"document.dispatchEvent(new Event('visibilitychange')); return {STATE}; }})()")
        assert "つないでいます" in said and "今とは違うことがあります" in said and "稼働中" not in said
        assert "全停止" in await t.js("document.querySelector('.operations').innerText")
        await says(t, "つながりません", where=STATE)


@pytest.mark.parametrize("page", ["results", "report"])
async def test_what_is_old_stays_to_be_read_and_says_so(site, page):
    """成績 of yesterday, taken up again while the PC is dead, went on saying 今日 and not a word more. But a 日報 that is
    being read where the line is bad must not be taken away either."""
    s = site
    path, words = ("#/results", "通算の損益") if page == "results" else (f"#/report/{s.world.runs[-1]}", "コメント")
    back = ("(() => { const n = Date.now; Date.now = () => n() + %d * 1000; "
            "document.dispatchEvent(new Event('visibilitychange')); })()")
    async with s.tab(path, fast=True) as t:
        text = await says(t, words)
        s.silent, s.go = {"*"}, asyncio.Event()
        await t.js(back % 20)                                           # a short look elsewhere is not worth a word
        await asyncio.sleep(1.6)
        assert await t.js(BARS) == "" and await t.js(TEXT) == text
        await t.js(back % (26 * 3600))
        assert re.search(r"PC につながりません。これは \d+/\d+ \d\d:\d\d の内容です", await says(t, "の内容です", where=BARS))
        await asyncio.sleep(3.5)                                        # it is tried again: one message, not three
        assert await t.js("document.getElementById('bars').childElementCount") == 1 and await t.js(TEXT) == text
        s.silent = set()
        s.go.set()
        await t.until(f"{BARS} === ''")                                 # by itself, as soon as the PC is back
        assert await t.js(TEXT) == text


async def test_an_old_page_that_was_left_does_not_speak_on_the_next_one(site):
    """Its question ran into the time limit when another page stood there: that one was called old."""
    s = site
    async with s.tab("#/results", fast=True) as t:
        await says(t, "通算の損益")
        s.silent, s.go = {"/api/results"}, asyncio.Event()
        await t.js("(() => { const n = Date.now; Date.now = () => n() + 3600e3; "
                   "document.dispatchEvent(new Event('visibilitychange')); window.said = ''; "
                   "new MutationObserver(() => { window.said += document.getElementById('bars').innerText; })"
                   ".observe(document.getElementById('bars'), {childList: true}); location.hash = '#/strategies'; })()")
        await says(t, "本番で稼働中")
        await asyncio.sleep(2.6)                                        # 26 seconds of the page; its limit is 20
        assert await t.js("window.said") == ""


async def test_an_answer_that_cannot_be_shown_does_not_take_the_place_of_the_last_state(site):
    """As between two versions of the app: what was seen last was gone, and 新規を止める with it."""
    s = site
    async with s.tab() as t:
        await says(t, "稼働中", where=STATE)
        await now(t, s, rests=None)
        for _ in range(2):
            await says(t, "今の状態を読めません", "下は 12/16 22:50 の状態です", where=STATE)
            assert await t.js(f"Boolean({button('新規を止める')})")
            await t.open(f"{s.url}/")                                   # after a new start, too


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


@pytest.mark.parametrize("fault", ["broken", "silent"])
async def test_questions_that_do_not_come_do_not_hide_the_state(site, fault):
    setattr(site, fault, {"/api/todo"})
    async with site.tab() as t:
        await t.until(f"{TEXT}.includes('答えが要るものを、いま読めません')", 7)      # sooner than the page gives up
        assert "稼働中" in await says(t, "損失の上限まで")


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
        await t.js("document.querySelector('summary').click()")         # a device that was lost: the app comes first
        said = await says(t, "登録した端末のアプリで", "赤い「全停止」を押します", "/gold_stop")
        assert said.index("赤い「全停止」") < said.index("/gold_stop")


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
        assert await t.js("document.querySelector('.halt, .quick.all')") is None and "新規" not in await t.js(
            "document.querySelector('.operations').innerText")          # one way on, not three
        await now(t, s, paused=True, states=[{"level": "hold", "text": "**新規だけ停止中**です"}])
        await says(t, "新規を再開", "休む", where="document.querySelector('.operations').innerText")
        assert "全停止" in await t.js("document.querySelector('.operations').innerText")
    assert ops(s) == ["restart"]


CONTRAST = """(e) => {
  const c = Object.assign(document.createElement("canvas"), {width: 1, height: 1}).getContext("2d");
  const light = (...colours) => {
    for (const colour of colours) { c.fillStyle = colour; c.fillRect(0, 0, 1, 1); }
    const [r, g, b] = [...c.getImageData(0, 0, 1, 1).data].map((v) => v / 255)
      .map((v) => (v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4));
    return .2126 * r + .7152 * g + .0722 * b;
  };
  const {color, backgroundColor} = getComputedStyle(e);
  const [a, b] = [light(backgroundColor), light(backgroundColor, color)].sort((x, y) => y - x);
  return (a + .05) / (b + .05);
}"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
async def test_a_button_can_be_read_under_the_mouse(site, scheme):
    """「再開」 and 「MT5 を再起動」 became pale on pale as soon as the mouse of the PC was on them."""
    async with site.tab(device="pc") as t:
        await t.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": scheme}])
        await says(t, "稼働中", where=STATE)
        def button(name: str) -> str:                                   # those of the box at the top
            return f"[...document.querySelectorAll('.state button')].find((e) => e.textContent.trim() === {name!r})"
        for over, words, names in ((QUIET_EA, "EA の応答がありません", ("MT5 を再起動", "全停止")),
                                   (STOPPED, "全停止中", ("再開",))):
            await now(t, site, **over)
            await says(t, words, where=STATE)
            for name in names:
                await t.over(*await t.place(button(name)))
                await asyncio.sleep(0.3)
                assert await t.js(f"({button(name)}).matches(':hover')")
                assert await t.js(f"({CONTRAST})({button(name)})") > 4.5, name
            if "全停止" in names:                                        # the red one of the operations: its symbol
                await t.over(*await t.place("document.querySelector('.quick.all')"))
                await asyncio.sleep(0.3)
                assert await t.js(f"({CONTRAST})(document.querySelector('.quick.all:hover span'))") > 4.5


# ---------------------------------------------------------------- 全停止
@pytest.mark.parametrize("device", ["iphone", "small", "pc"])
async def test_全停止_is_the_first_of_the_operations_and_there_without_scrolling(site, device):
    """(human decisions 2026-12-26) Left of 新規を止める, and on a phone nowhere else; on the PC in the box at the top as well
    where something pushes the operations down. On the smallest screen it takes a short scroll."""
    s = site
    s.views.no_questions = True
    seen = ("[...document.querySelectorAll('#main .halt, #main .quick.all')].filter((e) => e.checkVisibility())"
            ".map((e) => {const r = e.getBoundingClientRect(); return [e.className.trim(), r.top, r.bottom]; })")
    info = [{"level": "info", "text": "指標カレンダーは、市場が開いたときに EA が読みます"}]
    async with s.tab(device=device) as t:
        await says(t, "稼働中")
        for n, over in enumerate(({}, {"closed": True, "rehearsal": True, "states": info})):
            await now(t, s, **over, position_count=n + 7)
            await says(t, f"建玉 {n + 7} 件")
            at = await t.js(seen)
            low = 900 if device == "pc" else await t.js("document.querySelector('#tabs').getBoundingClientRect().top")
            assert [x[0] for x in at] == ["quick all"], at
            assert device == "small" or (0 < at[0][1] and at[0][2] < low), at
        row = await t.js("[...document.querySelectorAll('.quick')].map((e) => e.innerText.trim())")
        assert row == ["全停止", "新規を止める", "休む", "その他"]
        await t.js("document.querySelector('.quick.all').scrollIntoView({block: 'center'})")
        await t.tap(*await t.place("document.querySelector('.quick.all')"))
        await says(t, "済みました", where=BARS)                            # one press, no question
        await now(t, s, **STOPPED)
        await says(t, "再開", where=STATE)
        assert await t.js(seen) == []
        await now(t, s, **QUIET_EA)
        await says(t, "EA の応答がありません", where=STATE)
        assert [x[0] for x in await t.js(seen)] == (["halt twin", "quick all"] if device == "pc" else ["quick all"])
    assert ops(s) == ["kill"]


@pytest.mark.parametrize("device", ["iphone", "pc"])
async def test_全停止_is_on_the_first_screen_whatever_holds(site, device, monkeypatch):
    """It stood below the state, the notices and the questions, half under the tabs on the days it is needed. The words
    are those of the PC: made-up ones were shorter."""
    s, w = site, site.world
    monkeypatch.setattr("botterter.ops.gold_watch_ja.logged_off", lambda last, now: ("", True))
    write_status(w.g, w.now, *w.account, w.positions, ts_utc=int(NOW - 14 * 60))
    d = Shown(**w.views).live()
    silent = {k: d[k] for k in ("states", "age_min", "why", "restart")}
    write_status(w.g, w.now, *w.account, w.positions)
    assert "14 分応答がありません" in silent["states"][0]["text"] and silent["restart"]
    account = Shown(**w.views).live()["account"]
    near = {**account, "room": [{**r, "left": 0.05 * r["whole"]} for r in account["room"]]}
    red = ".halt" if device == "pc" else ".quick.all span"              # a phone has only that of the operations
    async with s.tab(device=device) as t:
        await says(t, "稼働中")
        for over in ({}, {"closed": True, "rehearsal": True}, silent, {"account": near, "rehearsal": True},
                     {**silent, "account": near, "rehearsal": True}):
            await now(t, s, **over, position_count=len(over) + 1)
            await says(t, f"建玉 {len(over) + 1} 件")
            top, bottom, low = await t.js(
                f"(() => {{ const [a, b] = ['{red}', '#tabs'].map((x) => document.querySelector(x)"
                ".getBoundingClientRect()); return [a.top, a.bottom, b.top]; })()")
            assert 0 < top and (device == "pc" or bottom < low), (over, bottom, low)
            if "states" not in over:                                    # a near limit does not hold the account
                assert "稼働中" in await t.js(STATE) and ("account" in over) == (
                    "損失の上限が近づいています" in await t.js(STATE)), over
            assert await t.js(f"document.elementFromPoint(...{list(await t.place(f'document.querySelector(`{red}`)'))})"
                              f".closest('{red.split()[0]}') !== null")
            if over.get("restart") and device == "pc":                                     # not beside another large button
                assert await t.js(
                    "(() => { const [a, b] = ['.state .big', '.halt'].map((x) => document.querySelector(x)"
                    ".getBoundingClientRect()); return b.top - a.bottom; })()") >= 24


async def test_without_the_pc_a_phone_has_its_全停止_at_the_top(site):
    """There are no operations then: it would be nowhere."""
    async with site.tab(fast=True) as t:
        await says(t, "稼働中", where=STATE)
        site.silent = {"*"}
        await t.js("document.getElementById('asof').click()")
        await says(t, "つながりません", "全停止", where=STATE)
        assert await t.js("document.querySelector('.halt').checkVisibility() && !document.querySelector('.quick.all')")


async def test_the_questions_do_not_push_the_operations_down_on_a_phone(site):
    order = ("(() => { const [a, b] = ['.asks', '.operations'].map((x) => document.querySelector(x)"
             ".getBoundingClientRect().top); return a > b; })()")
    for device, after in (("iphone", True), ("pc", False)):
        async with site.tab(device=device) as t:
            await says(t, "稼働中", "答えが要るもの")
            assert await t.js(order) == after


async def test_nothing_lies_under_the_edge_of_the_tabs(site):
    async with site.tab() as t:
        await says(t, "稼働中")
        for at in (".quicks", ".quick.all"):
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
        s.silent = {"/api/act"}
        await tap(t, "全停止")
        s.views.over = STOPPED
        await t.until(f"{BARS}.includes('送っています')", 2)               # it said nothing for 20 seconds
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
        s.broken, s.down = set(), {"*"}
        await tap(t, "もう一度、全停止を送る")                              # ops is off, and mostly Discord's bot with it
        said = await says(t, "EA は取引を続けます", "スマホの MT5 アプリ", "も 1 回試します", where=f"{SHEET}.innerText")
        assert said.index("スマホの MT5 アプリ") < said.index("/gold_stop") and "リハーサル中は 2 つ目のデモ口座" in said
        s.down = set()
        await tap(t, "もう一度、全停止を送る")
        await says(t, "済みました", where=BARS)
        assert not await t.js(OPEN)
    assert ops(s) == ["kill"]


async def test_a_全停止_whose_outcome_nobody_knows_names_the_other_ways(site):
    """It arrived at the PC, but was everything closed? The sheet comes when the answer cannot be read, and when there
    is none for a minute and a half."""
    s = site
    async with s.tab(fast=True) as t:
        await says(t, "稼働中")
        s.broken, s.down = {"/api/act/1"}, {"/api/act/2"}
        await tap(t, "全停止")
        await says(t, "停止の指示は PC に届いています", "見本の故障", "/gold_stop", "MT5 アプリ", where=f"{SHEET}.innerText")
        await tap(t, "もう一度、全停止を送る")
        await t.until("!document.querySelector('dialog[open]')")
        await t.until(f"{SHEET}?.innerText.includes('停止の指示は PC に届いています')", 20)        # other answers: 36 s
    assert ops(s) == ["kill", "kill"]


async def test_the_other_ways_to_stop_stay_while_another_page_is_on_its_way(site):
    """The refresh after 全停止 opened that page anew, and closed the sheet as soon as it was there."""
    s = site
    s.broken, s.silent = {"/api/act/1"}, {"/api/results"}
    async with s.tab() as t:
        await says(t, "稼働中")
        await tap(t, "全停止")
        await t.until("performance.getEntriesByType('resource').some((e) => e.name.endsWith('/api/act'))")
        await t.js("location.hash = '#/results'")
        await t.until(f"{SHEET}?.innerText.includes('停止の指示は PC に届いています')")
        await asyncio.sleep(0.5)
        assert "/gold_stop" in await t.js(f"{SHEET}?.innerText ?? ''")


async def test_a_second_全停止_that_fails_does_not_undo_the_first(site):
    s = site
    gates = [asyncio.Event(), asyncio.Event()]

    async def press(device, d):
        s.sent.append(d)
        n = len(s.sent)
        await gates[n - 1].wait()
        if n == 2:
            raise KeyError("見本の故障")
        return {"id": "1"}
    async with s.tab() as t:
        await says(t, "稼働中")
        s.app.actions.press = press
        await tap(t, "全停止")
        await says(t, "まだ返事がありません", where=f"{SHEET}.innerText")
        await tap(t, "もう一度、全停止を送る")
        await says(t, "もう一度、送っています", where=f"{SHEET}.innerText")
        gates[0].set()
        await says(t, "済みました", where=BARS)
        gates[1].set()
        await t.until("!document.querySelector('.bar.wait')")
        assert "分かりません" not in await t.js(BARS) and not await t.js(OPEN)
    assert ops(s) == ["kill", "kill"]


async def test_an_answer_that_was_cut_off_is_no_app_that_stands_still(site):
    """A mobile line: half of an answer came. It said that the app does not run, and named Discord last."""
    site.cut = {"/api/act"}
    async with site.tab() as t:
        await says(t, "稼働中")
        await tap(t, "全停止")
        said = await says(t, "PC につながりません", where=f"{SHEET}.innerText")
        assert "アプリが動いていません" not in said and said.index("/gold_stop") < said.index("スマホの MT5 アプリ")
    assert ops(site) == ["kill"]


# ---------------------------------------------------------------- a finger does what was meant
async def _twice(t: chrome.Tab, x: float, y: float, page: bool = False) -> str:
    """A double tap: a finger, and the page's own clock for the second tap, 160 ms later (the way to the browser takes
    its time on a busy PC); page: as soon as the first one has changed the page, whose clock stands still meanwhile (a
    slow PC is no slow hand). What the second one hit."""
    second = (f"() => {{ const e = document.elementFromPoint({x}, {y}); "
              "window.hit = e?.closest('button')?.innerText ?? ''; e?.dispatchEvent(new MouseEvent('click', "
              f"{{bubbles: true, cancelable: true, detail: 2, clientX: {x}, clientY: {y}}})); }}")
    await t.js("delete window.hit; " + (
        "window.mono = performance.now; performance.now = ((ms) => () => ms)(performance.now()); "
        f"new MutationObserver((_, o) => {{ o.disconnect(); setTimeout({second}, 40); }})"
        ".observe(document.getElementById('main'), {childList: true})" if page else
        f"addEventListener('click', () => setTimeout({second}, 160), {{once: true, capture: true}})"))
    await t.tap(x, y)
    await t.until("window.hit !== undefined")
    await asyncio.sleep(0.2)
    await t.js("performance.now = window.mono ?? performance.now")
    return await t.js("window.hit")


async def test_a_double_tap_on_休む_chooses_nothing(site):
    """The sheet came under the second tap: 4 時間 was chosen, which closes every position without a question."""
    async with site.tab() as t:
        await says(t, "稼働中")
        await tap(t, "休む")
        said = await says(t, "すぐに建玉を全部閉じます", "4 時間", where=f"{SHEET}.innerText")
        assert re.search(r"4 時間\s+\d+/\d+（.）\d\d:\d\d まで", said)
        await asyncio.sleep(0.4)                                        # it has come up
        _, under = await t.place(button("4 時間"))
        await shut(t)
        await t.js("scrollTo(0, 0)")
        _, y = await t.place(button("休む"))                             # it is moved to where that row comes up
        await t.js(f"document.querySelector('.operations').style.marginTop = '{under - y}px'")
        assert "4 時間" in await _twice(t, *await t.place(button("休む")))
        assert await t.js("document.querySelectorAll('dialog[open]').length") == 1 and site.sent == []
        await tap(t, "4 時間")                                           # once it was read, it does
        await says(t, "済みました", where=BARS)
    assert site.sent == [{"op": "rest", "key": "4h"}]


@pytest.mark.parametrize("device", ["iphone", "pc"])
async def test_a_double_tap_that_closes_something_presses_nothing_under_it(site, device):
    """Since 2026-12-26 全停止 stands at the top: the cross of a long question lay over it, and so did the one of a
    message. Beside a sheet it can be seen through the shade, too."""
    s = site
    s.outcome = {"done": True, "ok": False, "text": "見本の失敗です。"}
    cross = f"{SHEET}?.querySelector('header button')"
    async with s.tab(device=device) as t:
        await says(t, "稼働中")
        await tap(t, "新規を止める")
        await says(t, "見本の失敗です", where=BARS)

        async def close(what: str) -> None:
            x, y = await t.place(what)
            await t.js("(() => { const e = document.querySelector('.quick.all'); e.style.cssText = 'position: fixed; "
                       f"margin: 0; left: {x - 40}px; top: {y - 20}px'; }})()")
            assert "全停止" in await _twice(t, x, y)
            assert not await t.js(f"Boolean({what})") and ops(s) == ["pause"]
        await close("document.querySelector('.bar .off')")
        await tap(t, "休む")
        await asyncio.sleep(0.6)                                        # it has come up
        await close(cross)
        await tap(t, "休む")
        await asyncio.sleep(0.6)
        x, y = (200, 160) if device == "iphone" else (380, 160)         # beside it
        await t.js("document.querySelector('.quick.all').style.cssText = 'position: fixed; margin: 0; "
                   f"left: {x - 40}px; top: {y - 20}px'")
        assert "全停止" in await _twice(t, x, y)
        assert not await t.js(OPEN) and ops(s) == ["pause"]
        await asyncio.sleep(0.5)
        await t.tap(x, y)                                               # meant for it: it stops
        await t.until("Boolean(document.querySelector('.bar'))")
    assert ops(s) == ["pause", "kill"]


async def test_a_double_tap_on_a_question_in_お知らせ_does_not_answer_it(site):
    """「対応しない」 of its page came up where the post had stood: the question was closed."""
    s, n = site, site.app.notifier
    for ts, ev in posts(s.world):
        n.clock = n.throttle.clock = lambda ts=ts: ts
        await n.take(ev)
    asked = next(x["id"] for x in n.store.inbox() if "gold-sample-question" in (x["ref"] or ""))
    async with s.tab(f"#/inbox/{asked}") as t:
        await says(t, "対応しない")
        await asyncio.sleep(0.4)                                        # it has come up
        x, y = await t.place(button("対応しない"))
        await t.js("location.hash = '#/inbox'")
        await says(t, "すべて")
        await asyncio.sleep(0.4)
        await t.js(f"document.querySelector('#main a[href=\"#/inbox/{asked}\"]').style.cssText = "
                   f"'position: fixed; z-index: 1; left: 0; right: 0; top: {y - 20}px; height: 40px'")
        assert "対応しない" in await _twice(t, x, y, page=True)
        assert s.sent == [] and await t.js("location.hash") == f"#/inbox/{asked}"
        await asyncio.sleep(0.5)
        await t.tap(x, y)                                               # meant for it
        await says(t, "済みました", where=BARS)
    assert s.sent == [{"op": "answer", "key": "gold-sample-question", "option": "drop"}]


async def test_a_double_tap_on_全停止_asks_for_nothing(site):
    """The page said 全停止中 at once, and 「再開する」 opened: 再開 had come in its place."""
    s, press = site, site.app.actions.press

    async def stop(device, d):
        s.views.over = STOPPED
        return await press(device, d)
    s.app.actions.press = stop
    s.question = {"resume": {"question": "取引を再開します。", "button": "再開する", "pin": True, "ends": False, "has_pin": True}}
    async with s.tab() as t:
        await says(t, "稼働中", where=STATE)
        await now(t, s, **STOPPED)
        await says(t, "全停止中", where=STATE)
        x, y = await t.place(button("再開"))
        await now(t, s)
        await says(t, "稼働中", where=STATE)
        await t.js("document.querySelector('.quick.all').style.cssText = 'position: fixed; margin: 0; "
                   f"left: {x - 40}px; top: {y - 20}px'")
        assert "再開" in await _twice(t, x, y, page=True)
        assert not await t.js(OPEN) and ops(s) == ["kill"]
        await asyncio.sleep(0.5)
        await t.tap(x, y)                                               # meant for it
        await t.until(OPEN)


async def test_only_a_row_that_leads_on_has_an_arrow(site):
    """「›」 stood behind the rows that close every position at once."""
    icons = f"[...{SHEET}.querySelectorAll('.choice')].map((e) => e.querySelectorAll('svg').length)"
    async with site.tab() as t:
        await tap(t, "休む")
        await says(t, "4 時間", where=f"{SHEET}.innerText")
        assert await t.js(icons) == [1, 1, 1]
        await t.js(f"{SHEET}.close()")
        await tap(t, "その他")
        await says(t, "MT5 を再起動", where=f"{SHEET}.innerText")
        assert set(await t.js(icons)) == {2}


async def test_a_rest_that_ends_before_the_market_opens_cannot_be_chosen(site):
    """In a closed market; opens None: a holiday, nobody knows when it opens."""
    other = "「新規を止める」か「全停止」"
    async with site.tab() as t:
        await says(t, "稼働中")
        for opens, paused, off, words, never in (
                (2, False, [True, False, False], ("に開きます", "開いたらすぐに建玉を全部閉じ", "自動で再開", other), "選べません"),
                (30, False, [True] * 3, ("に開きます", "どの休みも、開く前に終わるので、いまは選べません", other), "自動で再開"),
                (None, True, [False] * 3, ("までに開いたら、すぐに建玉を全部閉じ", "休みのあとも「新規を再開」を押すまで"), "に開きます")):
            at = time.time()
            await now(t, site, closed=True, paused=paused, next_day=at + 9 * 3600, opens=opens and at + opens * 3600,
                      position_count=(opens or 0) + 2)
            await says(t, f"建玉 {(opens or 0) + 2} 件")
            await tap(t, "休む")
            said = await says(t, "市場は閉まっています", *words, where=f"{SHEET}.innerText")
            assert never not in said, said
            assert await t.js(f"[...{SHEET}.querySelectorAll('.choice')].map((e) => e.disabled)") == off
            await shut(t)


async def test_a_rest_on_the_page_of_days_ago_does_not_say_what_held_then(site):
    """Started on a Monday, the page of the Saturday before said that the market is closed, and「翌営業日」was over."""
    s, at = site, time.time()
    async with s.tab() as t:
        s.views.over = {"closed": True, "opens": at - 4 * 3600, "next_day": at - 5 * 3600}
        await t.open(f"{s.url}/")
        await says(t, "市場は閉まっています", where=STATE)
        s.silent = {"/api/live"}
        await t.open(f"{s.url}/")
        await says(t, "つないでいます", where=STATE)
        await tap(t, "休む")
        said = await says(t, "すぐに建玉を全部閉じます（市場が閉まっていれば、開いてからです）", where=f"{SHEET}.innerText")
        assert "市場は閉まっています" not in said
        rows = await t.js(f"[...{SHEET}.querySelectorAll('.choice')].map((e) => [e.innerText.trim(), e.disabled])")
        assert rows[2] == ["翌営業日まで", False] and " まで" in rows[0][0]


async def test_the_rest_does_not_promise_a_start_that_the_loss_limit_of_the_day_forbids(site):
    async with site.tab() as t:
        await says(t, "稼働中")
        await tap(t, "休む")
        await says(t, "そのあとは、自動で再開します", where=f"{SHEET}.innerText")
        await shut(t)
        await now(t, site, day_until=time.time() + 5 * 3600, position_count=3)
        await says(t, "建玉 3 件")
        await tap(t, "休む")
        said = await says(t, "1 日の損失の上限で止まっているので、休みが先に終わっても、", " までは取引しません", where=f"{SHEET}.innerText")
        assert "自動で再開" not in said


async def _event_at(t, hours: float) -> str:
    """The time of an event, so many hours from now: in Japan's time, whatever the clock of this PC is."""
    iso = time.strftime("%Y-%m-%dT%H:%M", time.gmtime(time.time() + (9 + hours) * 3600))
    await t.js(f"(() => {{ const e = document.getElementById('event-when'); e.value = {iso!r}; "
               "e.dispatchEvent(new Event('input')); })()")
    return iso


async def test_an_event_in_a_closed_market_closes_nothing_before_it_opens(site):
    """「登録すると、すぐに建玉を全部閉じます」 stood there on a Saturday (2026-12-26)."""
    async with site.tab() as t:
        await says(t, "稼働中")
        for opens, cases in ((3, ((1, "は、市場が閉まっています。建玉はそのまま残ります"), (3, "市場が開いたら、すぐに建玉を全部閉じます"),
                                  (0.25, "は、市場が閉まっています。建玉はそのまま残ります"), (8, "は、建玉なし・新規なしになります"))),
                             (None, ((0.25, "この間に市場が開いたら、すぐに建玉を全部閉じます"), (8, "は、建玉なし・新規なしになります")))):
            await now(t, site, closed=True, opens=opens and time.time() + opens * 3600, position_count=(opens or 0) + 2)
            await says(t, f"建玉 {(opens or 0) + 2} 件")
            await tap(t, "その他")
            await tap(t, "イベントを登録")
            await t.until("Boolean(document.getElementById('event-when'))")
            for hours, words in cases:
                await _event_at(t, hours)
                assert "登録すると" not in await says(t, words, where=f"{SHEET}.innerText"), hours
            await shut(t)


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

        await _event_at(t, -3)
        await says(t, "もう過ぎています", where=f"{SHEET}.innerText")
        assert await t.js(f"{button('登録する')}.disabled")
        await _event_at(t, 0.25)
        await says(t, "登録すると、すぐに建玉を全部閉じます", where=f"{SHEET}.innerText")
        iso = await _event_at(t, 30)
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
        await t.until(f"{draft} === '21 時まで'")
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
async def test_a_long_message_leaves_全停止_free(site):
    """Two failed restarts of MT5 lay over it, on the day when it is needed. The whole text is one tap away."""
    s = site
    text = "MT5 を再起動できませんでした。" + "もう一度押してください。それでもだめなら、PC での作業が要ります。" * 9 + "ここまで。"
    s.outcome = {"done": True, "ok": False, "text": text}
    free = ("(() => { const r = document.querySelector('.quick.all').getBoundingClientRect(); return [4, r.height - 4]"
            ".every((y) => document.elementFromPoint(r.x + r.width / 2, r.y + y)?.closest('.quick.all')); })()")
    near = {"room": [{"name": "今日", "left": 900.0, "whole": 12500.0}, {"name": "今週", "left": 900.0, "whole": 20000.0}]}
    async with s.tab() as t:
        await says(t, "稼働中")
        await now(t, s, **QUIET_EA, account={**Shown(**s.world.views).live()["account"], **near})
        await says(t, "EA の応答がありません", "損失の上限が近づいています", where=STATE)
        for n in (1, 2):
            await tap(t, "MT5 を再起動")
            await t.until(f"document.querySelectorAll('.bar.fault').length === 1 && {len(s.sent)} >= {n - 1}")
            await asyncio.sleep(0.4)
            assert await t.js("document.querySelectorAll('.bar').length") == 1 and await t.js(free), n
        assert "ここまで。" not in await t.js(f"document.querySelector('.bar .words').innerText.slice(0, {len(text) - 9})")
        await tap(t, "続きを読む")
        await says(t, "ここまで。", where=f"{SHEET}.innerText")
        assert await t.js("document.querySelectorAll('.bar').length") == 0


async def test_a_refusal_is_told_although_its_sheet_was_closed(site):
    s = site
    s.question = {"resume": {"question": "再開します。", "button": "再開する", "pin": True, "ends": False, "has_pin": True}}
    s.views.over = STOPPED
    async with s.tab() as t:
        await tap(t, "再開")
        await says(t, "再開します", where=f"{SHEET}.innerText")
        answer, wait = s.app.actions.press, asyncio.Event()

        async def refused(device, d):
            await wait.wait()
            raise S.Refused(403, "暗証番号が違います（あと 4 回で、15 分間使えなくなります）")
        s.app.actions.press = refused
        await t.js("document.querySelector('.pin').focus()")
        await t.type("000000")
        await tap(t, "再開する")
        await shut(t)
        wait.set()
        await says(t, "暗証番号が違います", where=BARS)
        s.app.actions.press = answer


async def test_a_switch_of_the_notifications_stays_as_it_was_set(site):
    """After another page it looked unset, and the next one that was changed sent the old ones again."""
    store = site.app.notifier.store
    before = store.device(site.token)["prefs"]
    store.set_push(store.device(site.token)["id"], {"endpoint": "https://web.push.apple.com/made-up", "keys": {}})
    first, second, *_ = before
    boxes = "[...document.querySelectorAll('input[role=switch]')]"
    async with site.tab("#/settings") as t:
        said = await says(t, "ブラウザでこのアプリのアドレスを開き", "tailscale serve status")      # on the PC: not the phone's address
        assert site.url not in said
        site.app.address = lambda: "https://pc.made-up.ts.net"
        await t.js("location.hash = '#/strategies'")
        await says(t, "すべて")
        await t.js("location.hash = '#/settings'")
        assert "tailscale serve" not in await says(t, "ブラウザで https://pc.made-up.ts.net を開き")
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
    s.views.rehearsal, s.views.over, s.views.why = True, {"rehearsal": True}, "見本の理由"
    key = f"gold_sample_trend@{s.world.versions['gold_sample_trend']}"
    async with s.tab() as t:
        await says(t, "リハーサルの戦略 2 本", "本物のお金は動いていません")
        await tap(t, "その他")
        await says(t, "選んだ戦略だけ、リハーサルから外します", where=f"{SHEET}.innerText")
        await t.js(f"{SHEET}.close()")
        for page, words in (("results", ("2 つ目のデモ口座の成績です",)), ("strategies", ("リハーサル中は、2 つ目のデモ口座でも",)),
                            (f"module/{key}", ("リハーサルの成績", "リハーサルから外れます: 見本の理由"))):
            await t.js(f"location.hash = '#/{page}'")
            said = await says(t, *words)
            assert not re.search(r"本番 \d+ 回|本番の成績|本番から外れます", said), page
            assert page != "strategies" or re.search(r"リハーサル \d+ 回（\d+ 勝）", said)
        s.broken = {"/api/live"}
        await t.js("location.hash = '#/live'")
        await says(t, "今の状態を読めません", "リハーサル中（2 つ目のデモ口座）", where=STATE)


async def test_the_trial_shows_the_fall_in_r_when_that_is_nearer(site):
    """(2026-12-26) Half of the money of the trial was left, and one more loss would have taken the version out."""
    s = site
    one = Shown(**s.world.views).live()["modules"][0]
    trial = {**one, "trial": [7, 30], "trial_limit": 30000.0, "limit_r": 7.5, "why": None}
    meters = "[...document.querySelectorAll('.item')].map((e) => e.innerText).filter((x) => /試用の損失/.test(x)).join()"
    bars = "document.querySelectorAll('.item .meter').length"
    async with s.tab() as t:
        await says(t, "稼働中")
        for left_r, left, shown in ((0.5, 15300.0, True), (4.0, 15200.0, False), (4.0, 25000.0, False),
                                    (0.5, 900.0, False)):
            await now(t, s, modules=[{**trial, "left_r": left_r, "trial_left": left}])
            said = await says(t, f"あと {left:,.0f} 円", where=meters)
            assert ("外す基準まで" in said, "あと 0.5 R" in said) == (shown, shown), said
            # in the list a bar stands only where half or less is left (2026-12-26)
            assert await t.js(bars) == (left <= 15000) + shown, left


async def test_the_live_page_shows_what_the_pc_says_of_the_parts_and_of_the_removal(site):
    """The figures come out of the made-up lane itself: a slip in a field's name shows an empty bar and no error."""
    s = site
    async with s.tab() as t:
        said = await says(t, "試用の損失の枠", "外す基準まで", "フォワードの EA OK", "自動処理 OK")
        assert "あと 32,310 円" in said and "試用 12 / 30 回" in said
        await t.js("[...document.querySelectorAll('summary')].find((e) => e.innerText.includes('外れる決まり')).click()")
        await says(t, *(x.split("。")[0] for x in s.views.live()["removal"]))
        await now(t, s, lanes=[{"name": "フォワードの EA", "word": "NG", "text": "応答がありません。"},
                               {"name": "自動処理", "word": "不明", "text": "見張りの記録を読めません。"}])
        await says(t, "フォワードの EA NG", "自動処理 不明", "フォワードの EA: 応答がありません。",
                   "自動処理: 見張りの記録を読めません。")
        dots = await t.js("[...document.querySelectorAll('.lights span')].slice(-2).map((e) => "
                          "e.querySelector('.dot').className)")
        assert dots == ["dot fault", "dot rest"]                        # not known is neither good nor a fault


async def test_the_first_lines_say_when_trading_stops_next(site):
    s, h = site, 3600
    base = NOW - NOW % 60
    def stop(a, b, name, **kw):
        return {"kind": "release", "ts": base + a * h, "from": base + a * h, "to": base + b * h, "name": name, **kw}
    async with s.tab() as t:
        await says(t, "次の停止", where=STATE)
        for over, words in (
                ({"agenda": [stop(1, 2, "小売売上高")], "rests": []}, "次の停止 23:50〜12/17（木）00:50（小売売上高）"),
                ({"agenda": [stop(12, 13, "PCE"), stop(12.5, 14, "FOMC")], "rests": []},
                 "次の停止 12/17（木）10:50〜12:50（PCE ほか）"),
                # what goes on from the one that is on now is not the next one
                ({"agenda": [stop(-.5, .5, "A"), stop(.4, 1, "B"), stop(20, 21, "C")], "rests": []},
                 "次の停止 12/17（木）18:50〜19:50（C）"),
                # a rest is on, a release goes on from it: the box says the end of the rest only, so the release is next
                ({"agenda": [stop(1, 2, "C")], "rests": [stop(-1, 1, "", on=True, planned=False)]},
                 "次の停止 23:50〜12/17（木）00:50（C）")):
            await now(t, s, **over)
            await says(t, words, where=STATE)
        for over in ({"calendar": False}, {"agenda": [], "rests": []}, STOPPED):
            await now(t, s, **over)
            await t.until(f"!{STATE}.includes('次の停止')")


async def test_the_live_page_has_what_is_nearest_to_its_end_first(site):
    """Fourteen strategies had the same weight, and the one that was about to go had to be looked for."""
    s = site
    d = Shown(**s.world.views).live()
    one = {**d["modules"][0], "trial": None, "trial_limit": None, "trial_left": None, "why": None, "limit_r": 10.0}
    many = [{**one, "name": f"gold_m{i}", "version": f"{i}" * 12, "left_r": float(i + 1)} for i in range(9)][::-1]
    many.append({**one, "name": "gold_goes", "left_r": 10.0, "why": "見本の理由", "day_full": True})
    heads = "[...document.querySelectorAll('h2')].map((e) => e.innerText)"
    async with s.tab() as t:
        await says(t, "稼働中")
        await now(t, s, modules=many)
        said = await says(t, "ほか 5 本を表示", "今日は新規なし")
        assert [x for x in said.splitlines() if re.fullmatch(r"gold_(m\d|goes)", x)] == [
            "gold_goes", "gold_m0", "gold_m1", "gold_m2", "gold_m3"]
        order = [next(i for i, x in enumerate(await t.js(heads)) if x.startswith(w)) for w in (
            "建玉", "損失の上限", "予定", "本番の戦略", "PC と MT5")]
        assert order == sorted(order)
        await tap(t, "ほか 5 本を表示")
        await says(t, "gold_m8")
        await t.js("[...document.querySelectorAll('a.item')].find((e) => e.innerText.includes('gold_m0')).click()")
        await t.until("location.hash === '#/module/gold_m0@000000000000'")    # the version that runs, all of the row


async def test_a_trade_over_midnight_has_both_days_and_no_made_up_r(site):
    s = site
    real = s.views.results()
    t0 = {**real["trades"][0], "opened": NOW, "closed": NOW + 4 * 3600, "r": None}
    gone = {**real["modules"][0], "name": "gold_gone", "ended": NOW - 86400, "why": "見本の理由"}
    s.views.laid = {"trades": [t0], "gone": [gone]}
    async with s.tab("#/results", "small") as t:
        said = await says(t, "12/16 22:50→12/17 02:50", "新しいほうから 1 件です", "外した戦略", "12/15 に外した", "今週")
        row = said[said.index("12/16 22:50→"):].split("新しい")[0]
        assert " R" not in row and "—" not in row


async def test_a_page_that_was_read_stays_when_it_cannot_be_asked_for_again(site):
    """The tab was pressed once more without a line, and what could be read was gone."""
    s = site
    async with s.tab("#/results") as t:
        await says(t, "通算の損益")
        s.broken = {"/api/results"}
        for _ in range(2):
            await t.js("document.querySelector('#tabs a[aria-current]').click()")
            await says(t, "これは", "の内容です", where=BARS)
            assert "通算の損益" in await t.js(TEXT)
            await t.js("document.querySelector('.bar .off').click()")
        await t.js("location.hash = '#/forward'")
        await says(t, "デモの損益")
        await t.js("location.hash = '#/results'")
        await says(t, "表示できません")                                     # nothing to keep here
        await t.js("document.querySelector('#tabs a[aria-current]').click()")
        await asyncio.sleep(0.5)
        assert "これは" not in await t.js(BARS) and "表示できません" in await t.js(TEXT)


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


async def test_a_promotion_is_weighed_by_a_table_before_its_buttons(site):
    """The figures that decide stood in one long sentence, and the strategy's page had no buttons at all."""
    s = site
    s.app.notifier.store.add("todo", "本番口座に昇格しますか？\n長い根拠の文", s.views.todo()[0]["ref"])
    facts = ("デモの損益", "1 回のリスク", "本番の枠", "いま 2 本", "懸念あり", "重い指摘 1 件", "2018 年 7 月〜2023 年", "見送る", "本番に昇格")
    async with s.tab() as t:
        await tap(t, "gold_sample_pool")
        said = await says(t, *facts, "くわしい根拠", where="document.querySelector('dialog[open]').innerText")
        assert "長い根拠の文" not in said and said.index("デモの損益") < said.rindex("本番に昇格")
        await asyncio.sleep(0.6)                                            # a sheet takes nothing at first
        await t.js("document.querySelector('dialog[open] summary').click()")
        await says(t, "長い根拠の文", where="document.querySelector('dialog[open]').innerText")
        await tap(t, "見送る")
        await says(t, "済みました", where=BARS)
        await t.js("location.hash = '#/' + " + repr(s.views.todo()[0]["ref"]))
        said = await says(t, *facts, "独立レビュー", "指摘の中身 2 件")
        assert "上位 3 か月" not in said
        s.broken.add("/api/" + s.views.todo()[0]["ref"])                    # the figures fail: the question stays
        await t.js("location.hash = '#/live'")
        await tap(t, "gold_sample_pool")
        said = await says(t, "長い根拠の文", "本番に昇格", where="document.querySelector('dialog[open]').innerText")
        assert "本番の枠" not in said
    assert ops(s) == ["skip"]


@pytest.mark.parametrize("device", ["iphone", "small"])
async def test_the_inbox_opens_with_what_matters_and_keeps_a_choice_on_the_way_back(site, device):
    s = site
    store = s.app.notifier.store
    chosen = "document.querySelector('.filters [aria-pressed=true]').innerText"
    store.add("live", "⛔ 止まりました")
    store.add("modules", "一覧です")
    store.add("todo", "昇格しますか？", s.views.todo()[0]["ref"])
    async with s.tab("#/inbox", device=device) as t:
        said = await says(t, "止まりました", "未回答", "すべて既読にする")
        assert "一覧です" not in said and await t.js(chosen) == "大事なもの"
        assert await t.js("document.querySelectorAll('#main .dot.stop').length") == 1
        await tap(t, "戦略の一覧")
        await says(t, "一覧です")
        inside = ("(() => { const r = document.querySelector('.filters [aria-pressed=true]').getBoundingClientRect();"
                  " return r.left >= 0 && r.right <= innerWidth; })()")
        await t.until(inside)                                                    # the last one of a long row
        await tap(t, "一覧です")
        await t.until("/inbox\\/\\d/.test(location.hash)")
        assert "戦略を開く" in await says(t, "戦略を開く")
        await t.js("document.getElementById('back').click()")
        await t.until(chosen + " === '戦略の一覧'")
        await t.js("document.getElementById('bell').click()")
        await t.until(chosen + " === '大事なもの'")
        await tap(t, "すべて既読にする")
        await t.until("document.querySelector('.badge').hidden")


async def test_a_fault_of_the_pages_own_code_is_told_in_japanese(site):
    site.views.laid = {"days": None}
    async with site.tab("#/results") as t:
        said = await says(t, "表示できません", "この画面を作れませんでした。アプリの不具合です", "もう一度")
        assert said.index("アプリの不具合です") < said.index("null")           # what the PC's Claude needs stands below


async def test_the_refresh_button_shows_that_it_asks_and_says_the_time(site):
    s = site
    async with s.tab() as t:
        await says(t, "稼働中", where=STATE)
        label = await t.js("document.getElementById('asof').getAttribute('aria-label')")
        assert "現在" in label and label.endswith("押すと新しくします")
        s.silent = {"/api/live"}
        await t.js("document.getElementById('asof').click()")
        await asyncio.sleep(0.6)
        assert await t.js("document.getElementById('asof').className") == "asof asking"
        s.silent = set()
        s.go.set()
        await t.until("document.getElementById('asof').className === 'asof'")


async def test_small_buttons_are_large_enough_for_a_finger(site):
    high = ("(x) => { const r = document.querySelector(x).getBoundingClientRect();"
            " return Math.round(Math.min(r.width, r.height)); }")
    async with site.tab() as t:
        await says(t, "稼働中", where=STATE)
        assert await t.js(f"({high})('#asof')") >= 44
        await tap(t, "新規を止める")
        await says(t, "済みました", where=BARS)
        assert await t.js(f"({high})('.bar .off')") >= 44
        await t.js("location.hash = '#/reports'")
        await t.until("Boolean(document.querySelector('a.item[href^=\"#/report/\"]'))")
        await t.js("document.querySelector('a.item[href^=\"#/report/\"]').click()")
        await t.until("Boolean(document.querySelector('.turn a'))")
        assert await t.js("document.querySelector('.turn a').getBoundingClientRect().height") >= 44


@pytest.mark.parametrize("page", ["live", "backtests", "inbox", "forward"])
async def test_title_and_content_begin_at_one_edge_on_the_pc(site, page):
    async with site.tab(f"#/{page}", device="pc") as t:
        await t.until("Boolean(document.querySelector('#main .card'))")
        left = "(x) => document.querySelector(x).getBoundingClientRect().left"
        assert abs(await t.js(f"({left})('#main .card')") - await t.js("document.getElementById('back').hidden ? "
                   f"({left})('#title') : ({left})('#back')")) <= 6


async def test_the_figure_at_the_end_of_a_curve_does_not_lie_on_it(site):
    covered = """[...document.querySelectorAll('.plot svg')].filter((v) => v.querySelector('.end')).map((v) => {
      const box = v.querySelector('.end').getBBox(), line = v.querySelector('path.line'), n = line.getTotalLength();
      return Array.from({length: 400}, (_, i) => line.getPointAtLength(n * i / 399)).filter((p) =>
        p.x > box.x && p.x < box.x + box.width && p.y > box.y + 3 && p.y < box.y + box.height - 3).length; })"""
    for page in ("results", "forward", *(t["ref"] for t in site.views.todo() if t["kind"] == "candidate")):
        async with site.tab(f"#/{page}") as t:
            await t.until("Boolean(document.querySelector('.plot svg .end'))")
            found = await t.js(covered)
            assert found and not any(found), (page, found)


async def test_the_tests_of_one_day_have_one_heading(site):
    real = site.views.backtests()
    day = {t["name"]: NOW - (i // 2) * 86400 for i, t in enumerate(real["tests"])}           # two strategies on one day
    site.views.tested = [{**t, "ts": day[t["name"]]} for t in real["tests"]]
    async with site.tab("#/backtests") as t:
        await says(t, "探索テスト")
        heads = await t.js("[...document.querySelectorAll('#main h2')].map((e) => e.innerText)")
        assert len(heads) > 1 and all(a != b for a, b in zip(heads, heads[1:])), heads
        assert await t.js("[...document.querySelectorAll('#main section')]"
                          ".some((e) => e.querySelectorAll('.card').length > 1)")


async def test_the_research_page_says_when_the_next_run_is_and_what_waits_at_the_pc(site, monkeypatch):
    monkeypatch.setattr("botterter.ops.gold_app.asks.WORK_FROM", 0.0)
    async with site.tab("#/reports") as t:
        said = await says(t, "次の研究は 12/17（木）01:00 から", "PC での作業待ち 2 件", "gold_sample_level に入れ替える")
        assert said.index("次の研究は") < said.index("日報", said.index("次の研究は"))


async def test_the_research_page_has_the_nikkei_and_the_currencies(site):
    async with site.tab("#/reports") as t:
        await says(t, "日報", "研究へのコメント")
        await tap(t, "日経225")
        await says(t, "試した案 9 / 60 件", "最終確認 0 / 5 回", "合格はありません")
        await tap(t, "主要通貨")
        said = await says(t, "研究は止まっています", "最終確認 4 / 4 回")
        assert "研究へのコメント" not in said
        await t.js(f"location.hash = '#/report/{site.world.lane_runs['majors'][1]}'")
        said = await says(t, "主要通貨の研究", "（2 回目）", "前の日報")
        assert "コメント" not in said
        await t.js("history.back()")
        await says(t, "研究は止まっています")                              # the choice is kept on the way back


async def test_the_forward_page_says_when_the_demo_does_not_trade(site):
    async with site.tab("#/forward") as t:
        said = await says(t, "デモの損益", "フォワードの EA: OK", "強い合格", "の判定まで あと 2 営業日", "合格の強い順")
        assert said.count("営業日\n") >= 3 and "あと 0" not in said
        site.views.host = {"name": "フォワードの EA", "word": "NG", "text": "応答がありません。フォワードの取引が止まっています。"}
        await t.js("location.hash = '#/live'")
        await says(t, "稼働中")
        await t.js("location.hash = '#/forward'")
        await says(t, "フォワードの EA: ", "フォワードの取引が止まっています")


# ---------------------------------------------------------------- the pages change with a merge
VERSION = "document.querySelector('meta[name=version]').content"


async def _kept(t, s) -> str:
    """The page out of the set that the service worker keeps; its version."""
    await says(t, "稼働中")
    await t.until("navigator.serviceWorker.ready.then(() => Boolean(navigator.serviceWorker.controller))")
    await t.open(f"{s.url}/")
    await says(t, "稼働中")
    return await t.js(VERSION)


def _changed(folder: Path, monkeypatch) -> None:
    """Other pages from the next start of ops on."""
    shutil.copytree(S.WEB, folder)
    md = folder / "md.js"
    md.write_text(md.read_text(encoding="utf-8") + "\nexport const NEW = 1;\n", encoding="utf-8")
    monkeypatch.setattr(S, "WEB", folder)


async def test_an_open_page_becomes_the_new_one_whole_and_not_under_a_sheet(site, tmp_path, monkeypatch):
    s = site
    async with s.tab(fast=True) as t:
        old = await _kept(t, s)
        _changed(tmp_path / "web", monkeypatch)
        s.outcome = {"done": False, "ok": None, "text": ""}
        await tap(t, "新規を止める")
        await says(t, "EA の返事を待っています", where=BARS)
        await tap(t, "その他")
        await s.restart()
        await t.until(f"caches.keys().then((k) => k.length === 1 && !k[0].endsWith({old!r}))")     # it is on the phone
        await asyncio.sleep(2)
        assert await t.js(VERSION) == old and await t.js("document.querySelectorAll('dialog[open]').length") == 1
        await t.js(f"{SHEET}.close()")
        await asyncio.sleep(2)
        assert await t.js(VERSION) == old                               # nor while an answer is awaited
        s.outcome = {"done": True, "ok": True, "text": "済みました。"}
        await t.until(f"{VERSION} !== {old!r}", 15)
        await says(t, "稼働中")
        assert await t.js("import('/md.js').then((m) => m.NEW)") == 1


async def test_an_update_in_the_first_session_comes_whole_too(site, tmp_path, monkeypatch):
    """The page was loaded before the service worker, which then kept answering with the old files: one new start for
    each version was all that was allowed, and it was used up."""
    s = site
    async with s.tab(fast=True) as t:
        await says(t, "稼働中")
        await t.until("navigator.serviceWorker.ready.then(() => Boolean(navigator.serviceWorker.controller))")
        old = await t.js(VERSION)
        _changed(tmp_path / "web", monkeypatch)
        await s.restart()
        await t.until(f"{VERSION} !== {old!r}", 15)
        assert await t.js("import('/md.js').then((m) => m.NEW)") == 1


async def test_a_new_version_waits_for_the_end_of_a_comment(site, tmp_path, monkeypatch):
    s = site
    text = "document.querySelector('form textarea')"
    async with s.tab() as t:
        old = await _kept(t, s)
        _changed(tmp_path / "web", monkeypatch)
        await t.js("location.hash = '#/reports'")
        await t.until(f"Boolean({text})")
        await t.js(f"{text}.focus()")
        await t.type("見本の")
        await s.restart()
        await t.js("navigator.serviceWorker.getRegistration().then((r) => r.update()).then(() => 1)")
        await t.until(f"caches.keys().then((k) => k.length === 1 && !k[0].endsWith({old!r}))")
        await asyncio.sleep(0.5)
        assert await t.js(VERSION) == old and await t.js(f"{text}.value") == "見本の"
        await t.js(f"{text}.value = ''; {text}.dispatchEvent(new Event('input')); location.hash = '#/live'")
        await t.until(f"{VERSION} !== {old!r}")
        await says(t, "稼働中")


async def test_a_comment_that_was_begun_is_not_interrupted_by_a_refresh(site):
    """The app is taken up again, asks the PC, and the human types: the answer took the keyboard away."""
    s = site
    text = "document.querySelector('form textarea')"
    async with s.tab(path="#/reports") as t:
        await t.until(f"Boolean({text})")
        await t.js(f"window.first = {text}")
        s.silent, s.go = {"/api/reports"}, asyncio.Event()
        await t.js("(() => { const n = Date.now; Date.now = () => n() + 60e3; "
                   "document.dispatchEvent(new Event('visibilitychange')); })()")
        await t.js(f"{text}.focus()")
        await t.type("見本の")
        s.silent = set()
        s.go.set()
        await asyncio.sleep(0.8)
        await t.type("質問")
        assert await t.js(f"window.first === {text} && document.activeElement === {text} && {text}.value") == "見本の質問"


async def test_a_page_that_does_not_load_says_how_to_stop(site):
    """A part that does not fit the others left the screen empty."""
    site.files = {"/charts.js": "export const curve = ;"}
    async with site.tab(fast=True) as t:
        await says(t, "画面を読み込めません", "/gold_stop", "MT5 アプリ", "2 つ目のデモ口座", "新しい建玉が出たら")


async def test_a_version_on_the_bench_is_put_back_with_one_button(site, tmp_path):
    """The renewal (2026-12-29): the bench has its own group, its question only 本番に戻す, and a live version says when it
    is looked at next."""
    s, name = site, "gold_sample_level"
    w = build(tmp_path)
    with GoldRegistry(root=w.root) as reg:
        for event in ("live_benched", "bench_ready"):
            reg.forward_event(name, w.versions[name], event,
                              {"why": "デモの直近 13 週が +2.0R（決済 20 回）", "look": "2026-12-14"})
    s.views.__dict__.update(Shown(**w.views).__dict__)
    async with s.tab("#/live") as t:
        said = await says(t, "控えから本番に戻しますか？", "次の点検", "デモの直近")
        assert "本番の戦略 1 本" in said
        await tap(t, "控えから本番に戻しますか？")
        sheet = await says(t, "本番に戻す", where=f"{SHEET}.innerText")
        assert "見送る" not in sheet and "デモの損益" in sheet
        await tap(t, "本番に戻す")
        await t.until(f"!{OPEN}")
        assert s.sent == [{"op": "promote", "key": f"{name}@{w.versions[name]}"}]
        await t.js("location.hash = '#/strategies'")
        await says(t, "本番の控え（デモで点検中） 1 本", "復帰の質問中")
        await t.js(f"location.hash = '#/module/{name}@{w.versions[name]}'")
        assert "undefined" not in await says(t, "控えから本番に戻しますか？", "控えでデモを続けています", "本番から外して控えに回した")
        assert t.errors == []


async def test_the_short_lane_stands_on_the_forward_page_without_the_result_of_all(site, tmp_path):
    """(2026-12-29) Modules for the market of now: why now, what ends them, and the day on which all are judged."""
    s, w = site, build(tmp_path)
    words = {"passed": True, "why_now": "発表が続き、欧州の朝に動く日が増えているため", "ends_when": "朝の値幅が戻ったら終わり",
             "ends_on": None, "run_id": "x"}
    with GoldRegistry(root=w.root) as reg:
        for k, name in enumerate(("gold_short_morning", "gold_short_gap", "gold_short_new")):
            reg.forward_event(name, "0123456789ab", "short_checked", words)
            if k < 2:
                magic = reg.slot(name, "0123456789ab")
                reg.forward_event(name, "0123456789ab", "short_entered", {"magic": magic, "build": "fwd-x"})
        reg.forward_event("gold_short_gap", "0123456789ab", "short_ended", {"why": "朝の値幅が戻ったため"})
    s.views.__dict__.update(Shown(**w.views).__dict__)
    async with s.tab("#/forward") as t:
        said = await says(t, "短期枠（今の相場向け、デモだけ） 2 / 5 本", "gold_short_morning", "今だけの理由: 発表が続き",
                          "終わる条件: 朝の値幅", "組み込み待ち", "まとめて 1 回だけ判定します", "本番には出ません", "終わったもの 1 本")
        assert "undefined" not in said and "NaN" not in said
        await t.js("[...document.querySelectorAll('summary')].at(-1).click()")
        await says(t, "終わった理由: 朝の値幅が戻ったため")
        assert await t.js("document.documentElement.scrollWidth - innerWidth") <= 0 and t.errors == []
