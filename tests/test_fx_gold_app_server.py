"""Who gets into the GOLD app and what its pages may do (ops/gold_app/server.py, web/, 2026-12-25), and its place in
ops: the /gold_app command, the queue behind the fan, the protection of its files."""
from __future__ import annotations

import asyncio
import json
import re
import sqlite3
from types import SimpleNamespace

import aiohttp
import pytest
from aiohttp.test_utils import TestClient, TestServer

from botterter.ops.gold_app import server as S
from botterter.ops.gold_app.server import GoldApp
from botterter.ops.gold_app.text import words

NOW = 1_800_000_000.0
PUSH = {"endpoint": "https://web.push.apple.com/made-up", "keys": {
    "p256dh": "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
    "auth": "BTBZMqHH6r4Tts7J_aSIgg"}}


class FakeViews:
    """Every screen answers with its own name and arguments."""

    def __getattr__(self, name):
        return lambda *a: {"view": name, "args": list(a), "nan": float("nan")}

    def closed(self, ref):
        return False

    def report(self, run_id):
        return None

    def results(self):
        raise RuntimeError("the log is locked")

    def todo(self):
        return [{"kind": k, "key": "k", "title": "t", "text": "short", "options": [], "ref": f"{k}/k"}
                for k in ("fix", "decision")]


@pytest.fixture
async def site(tmp_path):
    """The app behind a real port: s.call(method, path, body, token) and one registered iPhone (s.token)."""
    s = SimpleNamespace(now=NOW, say=asyncio.Queue())
    s.app = GoldApp(0, s.say, FakeViews(), tmp_path / "app.sqlite", lambda: s.now)
    s.store = s.app.notifier.store
    s.token = s.store.add_device("iPhone", True, NOW)
    async with TestClient(TestServer(s.app.web_app()), cookie_jar=aiohttp.DummyCookieJar()) as client:
        s.origin = f"http://{client.host}:{client.port}"

        async def call(method, path, body=None, token=None, **headers):
            h = {"Origin": s.origin} if method == "POST" else {}
            if token:
                h["Cookie"] = f"gold_app={token}"
            h |= {k.replace("_", "-"): v for k, v in headers.items()}
            async with client.request(method, path, json=body, headers={k: v for k, v in h.items() if v}) as r:
                text = "" if r.content_type == "image/png" else await r.text()
                return SimpleNamespace(status=r.status, headers=r.headers, text=text, cookies=r.cookies,
                                       json=json.loads(text) if r.content_type == "application/json" else None)
        s.call = call
        yield s


def _said(s) -> list[str]:
    return [s.say.get_nowait()["text"] for _ in range(s.say.qsize())]


# ---------------------------------------------------------------- who gets in
async def test_without_a_registered_device_there_is_no_data(site):
    """Also the research agent's case: it runs on this PC, reaches the port, and may not see holdouts and forward
    P&L."""
    api = {(r.method, r.resource.canonical) for r in site.app.web_app().router.routes()
           if r.resource.canonical.startswith("/api/") and r.method != "HEAD"} - {("POST", "/api/register")}
    assert len(api) >= 16
    for method, path in sorted(api):
        for token in (None, "x" * 43):
            r = await site.call(method, re.sub(r"{\w+}", "1", path), {} if method == "POST" else None, token)
            assert r.status == 401 and set(r.json) == {"error"} and "X-Unread" not in r.headers, path
    assert len(site.store.devices()) == 1 and not _said(site)


async def test_requests_from_other_addresses_and_pages_are_refused(site):
    for headers in ({"Host": "evil.example"}, {"X_Forwarded_Host": "evil.example"},
                    {"X_Forwarded_Host": "a.ts.net.evil.example"}, {"Tailscale_Funnel_Request": "?1"}):
        assert (await site.call("GET", "/api/live", token=site.token, **headers)).status == 403, headers
        assert (await site.call("GET", "/", **headers)).status == 403, headers
    for origin in ("", "https://evil.example", "null", "http://localhost:1"):
        assert (await site.call("POST", "/api/read", {"up_to": 1}, site.token, Origin=origin)).status == 403, origin
    behind = {"X_Forwarded_Host": "pc.tail0000.ts.net", "Origin": "https://pc.tail0000.ts.net"}     # tailscale serve
    assert (await site.call("GET", "/api/live", token=site.token, X_Forwarded_Host="pc.tail0000.ts.net")).status == 200
    assert (await site.call("POST", "/api/read", {"up_to": 1}, site.token, **behind)).status == 200


async def test_a_device_is_registered_with_one_code_of_discord(site):
    body = {"code": "12345678", "name": "x", "phone": True}
    assert "/gold_app" in (await site.call("POST", "/api/register", body)).json["error"]        # no code was asked for
    old, code = site.app.new_code(), site.app.new_code()
    assert re.fullmatch(r"\d{8}", code)
    if old != code:
        assert (await site.call("POST", "/api/register", {**body, "code": old})).status == 403
    r = await site.call("POST", "/api/register", {"code": f" {code[:4]} {code[4:]}", "name": "私の <b>iPhone</b>",
                                                  "phone": True})
    c = r.cookies["gold_app"]
    assert r.status == 200 and c["httponly"] and c["secure"] and c["samesite"] == "Strict"
    assert int(c["max-age"]) > 300 * 86400
    me = (await site.call("GET", "/api/me", token=c.value)).json
    assert me["name"] == "私の biPhoneb" and me["phone"] and me["prefs"]["live"] and not me["push"]
    assert len(me["key"]) == 87 and "live" in me["counted"] and "test" not in me["counted"]
    said = _said(site)
    assert len(said) == 1 and "端末「私の biPhoneb」を登録しました" in said[0] and code not in said[0]
    # `/gold_app` alone only gives a new code: the text names what really throws a stranger out
    assert (await site.call("POST", "/api/pin", {"pin": "194728"}, c.value)).status == 200
    for text in (said[0], *_said(site)):
        assert "「登録した端末」で解除するか" in text and "`/gold_app` を `remove_all: True` で実行" in text
    assert site.app.address() is me["address"] is None                   # opened on this PC: no address for a phone
    assert (await site.call("POST", "/api/register", {**body, "code": code})).status == 403              # once
    code = site.app.new_code()
    site.now += S.CODE_S + 1
    assert (await site.call("POST", "/api/register", {**body, "code": code})).status == 403              # 10 minutes
    wide = site.app.new_code().translate({ord("0") + i: ord("０") + i for i in range(10)})      # a Japanese keyboard
    assert (await site.call("POST", "/api/register", {**body, "code": wide})).status == 200


async def test_the_key_of_the_notifications_is_no_text_and_stays_as_it_is(site, monkeypatch):
    """2026-12-29: 「3R-」 inside the key became 「3 R-」, like a result in a post, and no phone could register with it."""
    key = "BGozFjCjhdWt0R-Gqh-WOcCpvsQbTwinrMFCs3W0mEo2dcRW7QihXyMovv_BjNvO5bCQOolnCNbbOWrpwOEFGBc"
    monkeypatch.setattr(site.app.notifier.vapid, "public", key)
    r = await site.call("POST", "/api/register", {"code": site.app.new_code(), "name": "x", "phone": True})
    assert (await site.call("GET", "/api/me", token=r.cookies["gold_app"].value)).json["key"] == key


async def test_a_code_is_void_after_five_wrong_ones_and_discord_is_told(site):
    code = site.app.new_code()
    wrong = f"{(int(code) + 1) % 10 ** 8:08d}"
    for i in range(S.CODE_TRIES):
        assert not _said(site), i
        assert (await site.call("POST", "/api/register", {"code": wrong})).status == 403
    assert "5 回間違えられた" in _said(site)[0]
    assert (await site.call("POST", "/api/register", {"code": code})).status == 403
    assert len(site.store.devices()) == 1


# ---------------------------------------------------------------- what a device gets
async def test_the_screens_reach_a_registered_device(site):
    for path, view, args in (("live", "live", []), ("strategies", "strategies", []), ("forward", "forward", []),
                             ("backtests", "backtests", []), ("module/gold_a@v1", "module", ["gold_a@v1"]),
                             ("test/12", "test", [12]), ("reports", "reports", [])):
        r = await site.call("GET", f"/api/{path}", token=site.token)
        assert r.status == 200 and r.json == {"view": view, "args": args, "nan": None}, path
        assert r.headers["Cache-Control"] == "no-store" and r.headers["X-Unread"] == "0"
    r = await site.call("GET", "/api/report/x", token=site.token)
    assert r.status == 404 and "見つかりません" in r.json["error"]
    r = await site.call("GET", "/api/results", token=site.token)
    assert r.status == 500 and r.json["error"].startswith("PC の中でエラーが起きました") and "Traceback" not in r.text
    assert (await site.call("GET", "/api/nothing", token=site.token)).status == 404
    assert (await site.call("POST", "/api/read", ["x"], site.token)).status == 400


async def test_a_press_that_failed_is_not_answered_with_wait_a_minute(site, monkeypatch):
    """全停止 above all: it did not work, and pressing again helps. What the PC says about it comes last, and short."""
    def broken():
        raise ValueError("config/fx.yaml: " + "mapping values are not allowed here " * 20)
    monkeypatch.setattr(site.app.actions, "to_stop", broken)
    r = await site.call("POST", "/api/act", {"op": "kill"}, site.token)
    said, _, detail = r.json["error"].partition("詳細: ")
    assert r.status == 500 and said == "PC の中でエラーが起きたので、効いていません。もう一度押してください。"
    assert detail.startswith("ValueError: config/fx.yaml") and len(detail) <= 100
    r = await site.call("GET", "/api/results", token=site.token)
    assert r.json["error"] == ("PC の中でエラーが起きました。1 分ほど待って、もう一度開いてください。"
                               "詳細: RuntimeError: the log is locked")


async def test_a_press_that_worked_is_not_reported_as_failed(site, monkeypatch):
    """The number of unread posts goes with each answer. Without it (the file is locked) the answer still arrives."""
    def locked(device):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(site.store, "unread", locked)
    r = await site.call("POST", "/api/device", {"name": "新しい"}, site.token)
    assert (r.status, r.json) == (200, {"ok": True}) and "X-Unread" not in r.headers


async def test_a_question_comes_with_the_evidence_of_its_post(site):
    assert ["post" in t for t in (await site.call("GET", "/api/todo", token=site.token)).json] == [False, False]
    ids = [site.store.add("todo", f"✅ the whole question {k}", f"{k}/k", now_s=NOW) for k in ("fix", "decision")]
    fix, decision = (await site.call("GET", "/api/todo", token=site.token)).json
    assert (fix["text"], fix["post"]) == ("the whole question fix", ids[0])
    # the post of a decision repeats the options, which are the buttons under it
    assert (decision["text"], decision["post"]) == ("short", ids[1])


async def test_the_inbox_and_what_was_read(site, tmp_path):
    diff = tmp_path / "a.diff"
    diff.write_text("+ x = 1\n", encoding="utf-8")
    a = site.store.add("live", "あ" * 900, now_s=NOW)
    b = site.store.add("todo", "fix", "fix/1", str(diff), NOW)
    site.store.add("test", "t", file=str(tmp_path / "app.sqlite"), now_s=NOW)
    r = await site.call("GET", "/api/inbox", token=site.token)
    assert [(x["id"], len(x["text"]), x["file"]) for x in r.json] == [(3, 1, True), (b, 3, True), (a, 400, False)]
    assert [(x["open"], x["level"]) for x in r.json] == [(False, None)] * 3
    assert r.headers["X-Unread"] == "2"                                                # a test is not notified at first
    assert [x["id"] for x in (await site.call("GET", "/api/inbox?category=live", token=site.token)).json] == [a]
    main = (await site.call("GET", "/api/inbox?category=main", token=site.token)).json
    assert [x["id"] for x in main] == [b, a]                                           # what the bell counts
    assert [x["id"] for x in (await site.call("GET", f"/api/inbox?before={b}", token=site.token)).json] == [a]
    r = await site.call("GET", f"/api/inbox/{b}", token=site.token)
    assert r.json["file"] == "+ x = 1\n" and r.headers["X-Unread"] == "1"
    assert (await site.call("GET", "/api/inbox/3", token=site.token)).json["file"] is None          # texts only
    assert (await site.call("POST", "/api/read", {"up_to": 3}, site.token)).headers["X-Unread"] == "0"
    assert (await site.call("GET", "/api/inbox/99", token=site.token)).status == 404


async def test_the_main_posts_of_a_device_without_notifications_and_a_file_that_is_gone(site, tmp_path):
    gone = site.store.add("gate", "✅ 合格", file=str(tmp_path / "gone.md"), now_s=NOW)
    site.store.add("test", "t", now_s=NOW)
    bad = site.store.add("fault", "⚠ x", now_s=NOW)
    stop = site.store.add("live", "🧪 リハーサル: ⛔ x", now_s=NOW)
    site.store.set_prefs(site.store.devices()[0]["id"], dict.fromkeys(site.store.devices()[0]["prefs"], False))
    r = await site.call("GET", "/api/inbox?category=main", token=site.token)
    assert [(x["id"], x["level"], x["file"]) for x in r.json] == [
        (stop, "stop", False), (bad, "fault", False), (gone, None, False)]
    assert r.headers["X-Unread"] == "0"                                                # it is told of nothing


async def test_a_device_chooses_its_notifications_and_can_be_removed(site):
    evil = {**PUSH, "endpoint": "https://evil.example/x"}
    assert (await site.call("POST", "/api/device", {"push": evil}, site.token)).status == 400
    r = await site.call("POST", "/api/device", {"push": PUSH, "prefs": {"test": True, "live": False, "x": True},
                                                "name": "新しい"}, site.token)
    d, = site.store.devices()
    assert r.status == 200 and d["push"] == PUSH and d["origin"] == site.origin and d["name"] == "新しい"
    assert d["prefs"]["test"] and not d["prefs"]["live"] and d["prefs"]["gate"] and "x" not in d["prefs"]
    assert (await site.call("GET", "/api/me", token=site.token)).json["push"] is True
    await site.call("POST", "/api/device", {"push": None}, site.token)
    assert site.store.devices()[0]["push"] is None
    assert (await site.call("POST", "/api/device/test", {}, site.token)).status == 400          # off: nothing to test
    other = site.store.add_device("PC", False, NOW)
    r = await site.call("GET", "/api/devices", token=other)
    assert [(x["name"], x["me"]) for x in r.json] == [("新しい", False), ("PC", True)] and "endpoint" not in r.text
    assert (await site.call("POST", "/api/device/remove", {"id": d["id"]}, other)).status == 200
    assert (await site.call("GET", "/api/live", token=site.token)).status == 401
    assert "「新しい」の登録を解除しました（「PC」からの操作）" in _said(site)[-1]
    assert (await site.call("POST", "/api/device/remove", {"id": d["id"]}, other)).status == 404


async def test_the_cookie_is_renewed_while_a_device_is_used(site):
    assert "gold_app" not in (await site.call("GET", "/api/live", token=site.token)).cookies
    site.now += S.SEEN_S + 1
    r = await site.call("GET", "/api/live", token=site.token)
    assert r.cookies["gold_app"].value == site.token and site.store.devices()[0]["seen"] == site.now


# ---------------------------------------------------------------- the pages
def _web() -> dict[str, str]:
    return {p.relative_to(S.WEB).as_posix(): p.read_text(encoding="utf-8")
            for p in S.WEB.rglob("*") if p.suffix in (".html", ".css", ".js", ".webmanifest")}


async def test_the_pages_load_nothing_from_elsewhere_and_run_only_their_own_scripts(site):
    r = await site.call("GET", "/")
    csp = r.headers["Content-Security-Policy"]
    assert r.status == 200 and "default-src 'none'" in csp and "unsafe" not in csp and "http" not in csp
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    again = await site.call("GET", "/", If_None_Match=r.headers["ETag"])
    assert again.status == 304 and again.text == ""
    html = _web()["index.html"]
    assert not re.search(r"<style|\sstyle=|\son\w+=|<script(?![^>]*\ssrc=)", html)       # the CSP would block them
    for path in re.findall(r'(?:href|src)="([^"#]+)"', html):
        assert path.startswith("/") and (await site.call("GET", path)).status == 200, path


def test_texts_written_by_an_agent_can_only_be_text():
    """日報 and reviews are written by an AI that also read web pages: nothing in the pages turns a string into HTML or
    code, and no address outside the app is in them."""
    for name, text in _web().items():
        code = re.sub(r"(?m)^\s*(?://|\*|/\*).*$", "", text)
        bad = re.findall(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(|new Function|srcdoc|"
                         r"createContextualFragment|DOMParser|javascript:", code)
        assert not bad, (name, bad)
        links = set(re.findall(r"https?://[^\s\"'`)<]*", code)) - {"http://www.w3.org/2000/svg"}
        assert not links, (name, links)


def test_the_pages_have_no_emoji():
    """The human's wish of 2026-12-25: words and line icons."""
    for name, text in _web().items():
        assert words(text) == text, (name, [a for a, b in zip(text.splitlines(), words(text).splitlines()) if a != b])


async def test_an_open_page_learns_that_ops_has_other_pages(site):
    """An app on the Home Screen stays open for weeks: with each answer it hears which pages ops has now."""
    page = await site.call("GET", "/")
    loaded = re.search(r'<meta name="version" content="([0-9a-f]{12})">', page.text)[1]
    r = await site.call("GET", "/api/live", token=site.token)
    assert r.headers["X-Version"] == loaded == site.app.version
    assert "X-Version" not in (await site.call("GET", "/api/live")).headers


async def test_the_service_worker_keeps_the_pages_that_exist(site):
    web = _web()
    shell = re.search(r"const SHELL = \[(.*?)\]", web["sw.js"], re.S)[1]
    kept = re.findall(r'"([^"]+)"', shell)
    assert "/" in kept and {f"/{n}" for n in web if n.endswith((".js", ".css")) and n != "sw.js"} <= set(kept)
    for path in kept:
        assert (await site.call("GET", path)).status == 200, path
    m = json.loads(web["manifest.webmanifest"])
    assert m["display"] == "standalone" and m["start_url"] == "/"
    assert {i["sizes"] for i in m["icons"]} >= {"192x192", "512x512"}
    for i in m["icons"]:
        r = await site.call("GET", i["src"])
        assert r.status == 200 and r.headers["Content-Type"] == "image/png"


# ---------------------------------------------------------------- its place in ops
async def test_it_listens_on_this_pc_only(tmp_path, unused_tcp_port, monkeypatch):
    asked, up, real = [], asyncio.Event(), S.web.TCPSite

    class Site(real):
        async def start(self):
            asked.append((self._host, self._port))
            await super().start()
            up.set()
    monkeypatch.setattr(S.web, "TCPSite", Site)
    task = asyncio.create_task(GoldApp(unused_tcp_port, asyncio.Queue(), FakeViews(), tmp_path / "a.sqlite").run())
    await asyncio.wait_for(up.wait(), 5)
    async with aiohttp.ClientSession() as http, http.get(f"http://127.0.0.1:{unused_tcp_port}/api/live") as r:
        assert r.status == 401
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert asked == [("127.0.0.1", unused_tcp_port)]


def test_the_command_gives_a_code_to_admins_only(tmp_path, caplog):
    from botterter.ops.discord_bot import OpsBot

    secrets = {"DISCORD_GUILD_ID": "1", "DISCORD_CHANNEL_ALERTS": "2", "DISCORD_CHANNEL_APPROVALS": "3",
               "DISCORD_CHANNEL_DAILY": "4", "DISCORD_ADMIN_USER_IDS": "42", "DISCORD_CHANNEL_GOLD": "5"}

    async def go():
        bot, log = OpsBot(secrets, asyncio.Queue()), []

        class Response:
            async def send_message(self, text, ephemeral=False):
                log.append((text, ephemeral))

        def by(uid):
            return SimpleNamespace(user=SimpleNamespace(id=uid), response=Response())
        try:
            command = next(c for c in bot.tree.get_commands(guild=bot.guild) if c.name == "gold_app")
            await command.callback(by(42))
            app = bot.gold_app = GoldApp(0, asyncio.Queue(), FakeViews(), tmp_path / "a.sqlite")
            await command.callback(by(7))
            code_before = app._code
            await command.callback(by(42))
            app.notifier.store.add_device("PC", False, origin="http://127.0.0.1:8788")
            app.notifier.store.add_device("iPhone", True, origin="https://pc.example.ts.net")
            await command.callback(by(42))
            await command.callback(by(42), remove_all=True)
            return log, code_before, app._code[0], app.notifier.store.devices()
        finally:
            await bot.close()
    log, before, code, devices = asyncio.run(go())
    assert all(private for _, private in log) and "オフです" in log[0][0]
    # a new device needs the app's address, and Discord is all that a human away from the PC has; it is never logged
    assert ["https://pc.example.ts.net" in text for text, _ in log] == [False, False, False, True, True]
    assert not any("127.0.0.1" in text for text, _ in log) and "ts.net" not in caplog.text
    assert log[1][0] == "権限がありません" and before is None
    assert f"**{code[:4]} {code[4:]}**" in log[3][0] and "10 分間" in log[2][0]
    assert "2 台をすべて解除しました" in log[4][0] and devices == []


@pytest.mark.parametrize("enabled", [True, False])
def test_ops_runs_with_and_without_the_app(tmp_path, monkeypatch, enabled):
    """The whole of run_ops with every runtime replaced: an event of the GOLD lane comes out at the Discord side, and
    with the app on also in its inbox."""
    from botterter.ops import app, gold_app, gold_panel

    class Runtime:
        def __init__(self, *a, **kw):
            self.hl, self._book, self.kill, self.busy = SimpleNamespace(limiter=None), None, None, object()
            self.events = next((x for x in a if isinstance(x, asyncio.Queue)), None)
            made.append((type(self).__name__, self.events, kw))

        async def run(self):
            await asyncio.Event().wait()
        guard = run

    class Gold(Runtime):
        async def run(self):
            await self.events.put({"kind": "gold_live", "domain": "gold", "text": "⛔ 見本の警報"})
            await self.events.put({"kind": "alert", "text": "HL の警報"})
            await asyncio.Event().wait()

    made, logged, apps = [], [], []
    for module, name in (("app", "PaperRuntime"), ("app", "Monitor"), ("live", "LiveRuntime"),
                         ("live_monitor", "LiveMonitor"), ("venue_watch", "VenueWatch"), ("events", "EventPaper"),
                         ("fastlane", "FastLane"), ("eq_runtime", "EqRuntime"), ("equity_watch", "EquityWatch"),
                         ("fx_watch", "FxWatch"), ("autofix_watch", "AutofixWatch")):
        monkeypatch.setattr(f"botterter.ops.{module}.{name}", type(name, (Runtime,), {}))
    monkeypatch.setattr("botterter.ops.gold_watch.GoldWatch", Gold)
    monkeypatch.setattr(app, "PaperLedger", lambda: None)
    monkeypatch.setattr(app, "KillSwitch", lambda: None)
    monkeypatch.setattr(app, "load_secrets", lambda: {})                                 # no token: events are logged
    monkeypatch.setattr(app.log, "info", lambda text, *a: logged.append(text % a))

    def make(port, say):
        apps.append(GoldApp(0, say, FakeViews(), tmp_path / "a.sqlite"))
        assert port == 8788
        return apps[0]
    monkeypatch.setattr(gold_app, "GoldApp", make)
    settings = SimpleNamespace(get=lambda key, default=None: {"gold_app.enabled": enabled}.get(key, default))

    async def go():
        task = asyncio.create_task(app.run_ops(settings))
        for _ in range(200):
            await asyncio.sleep(0.01)
            if len([x for x in logged if "警報" in x]) == 2 and (not enabled or apps[0].notifier.store.inbox()):
                break
        assert next(kw["busy"] for name, _, kw in made if name == "AutofixWatch") is gold_panel.busy
        eq_busy = next(kw["eq_busy"] for name, _, kw in made if name == "AutofixWatch")
        assert eq_busy and (not enabled or apps[0].actions.eq_busy is eq_busy)           # its answer names the time
        drained = next(kw["drained"] for name, _, kw in made if name == "AutofixWatch")
        assert drained() is True
        next(events for name, events, _ in made if name == "Gold").put_nowait({"kind": "x", "text": "waits"})
        assert drained() is False
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    asyncio.run(go())
    assert [x for x in logged if "警報" in x] == ["[gold:gold_live] ⛔ 見本の警報", "[alert] HL の警報"]
    assert len(apps) == enabled
    if enabled:
        assert [(x["category"], x["text"]) for x in apps[0].notifier.store.inbox()] == [("live", "⛔ 見本の警報")]


def test_ops_runs_on_when_the_app_cannot_start(monkeypatch):
    """Discord gets every event as without the app, and is told."""
    from botterter.ops import app

    seen = []

    class Paper:
        def __init__(self, settings, events, *a):
            seen.append(events)
            raise InterruptedError                                                       # far enough

    monkeypatch.setattr(app, "PaperLedger", lambda: None)
    monkeypatch.setattr(app, "KillSwitch", lambda: None)
    monkeypatch.setattr(app, "PaperRuntime", Paper)
    settings = SimpleNamespace(get=lambda key, default=None: {"gold_app.enabled": True, "gold_app.port": "x"}[key])
    with pytest.raises(InterruptedError):
        asyncio.run(app.run_ops(settings))
    ev = seen[0].get_nowait()
    assert ev["domain"] == "gold" and "GOLD アプリを起動できません" in ev["text"]


def test_only_the_human_changes_the_app():
    """The pages decide what the human is shown: no research run and no fixer edits them, and a change restarts ops."""
    from botterter.agent.fixer import FIX_DENY, path_allowed
    from botterter.agent.integrity import PROTECTED_GLOBS
    from botterter.config import PROJECT_ROOT, load_settings
    from botterter.ops.post_merge import restart_hints

    assert "src/botterter/ops/gold_app/web/**/*" in PROTECTED_GLOBS
    assert any(p.startswith("src/botterter/ops/gold_app") for p in FIX_DENY)
    rules = json.loads((PROJECT_ROOT / "agents" / "fixer_settings.json").read_text(encoding="utf-8"))
    assert any("ops/gold_app" in x for x in rules["permissions"]["deny"])
    for f in ("app.py", "post_merge.py", "secret_access.py"):       # what starts it, and what keeps its codes
        assert not path_allowed(f"src/botterter/ops/{f}") and f"Edit(**/ops/{f})" in rules["permissions"]["deny"], f
    for f in ("web/app.js", "web/index.html", "server.py"):
        assert "ops" in restart_hints([f"src/botterter/ops/gold_app/{f}"], {"botterter.ops.gold_app.server"}), f
    assert load_settings().get("gold_app.port") == 8788
