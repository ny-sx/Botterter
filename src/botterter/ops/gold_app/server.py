"""The HTTP side of the GOLD app (human decision 2026-12-25). It listens on 127.0.0.1; `tailscale serve` on this PC
gives it an https address for the human's own devices. It is not meant for the internet: a request that came through
Tailscale's Funnel is refused.

Who gets in: a device that was registered with the 8-digit code of Discord's /gold_app (10 minutes, once, 5 tries). It
then sends a cookie no script can read, and only from the app's own pages. Everyone else gets the empty pages and
nothing more; that includes the research agent, which runs on this PC and must not see gate holdouts or forward P&L.

What a registered device may do is in actions.py. Every text goes out without emoji (text.py)."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import numbers
import re
import secrets
import sqlite3
import time
from collections.abc import Awaitable, Callable
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit

from aiohttp import web

from ..alerts import clean_text, explain
from .actions import MAX_IMAGES, Actions, Refused, checked_pin, digits
from .notify import Notifier
from .push import valid_subscription
from .store import CATEGORIES, FIRST
from .text import Exact, in_app, level, words
from .views import Views

log = logging.getLogger(__name__)
WEB = Path(__file__).parent / "web"
PORT = 8788
COOKIE = "gold_app"
COOKIE_S = 400 * 86400              # the longest a browser keeps one; renewed whenever the device is seen
SEEN_S = 600
CODE_S = 600
CODE_TRIES = 5
MAX_BODY = 64 * 1024
MAX_FILE = 2 * 1024 * 1024
MAX_IMAGE = 8 * 1024 * 1024         # as on Discord (fx/gold/comments.py)
LIST_TEXT = 400                     # characters of a post in the list
# (2026-12-25) `/gold_app` without its option only gives a new code and throws nobody out
THROW_OUT = ("覚えがなければ、アプリの設定の「登録した端末」で解除するか、Discord で `/gold_app` を `remove_all: True` で実行して"
             "ください。")
HOST_OK = re.compile(r"(?:[a-z0-9-]+\.)+ts\.net|localhost|127\.0\.0\.1", re.I)
OPEN_PATHS = ("/api/register",)
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src "
                               "'self'; manifest-src 'self'; worker-src 'self'; form-action 'none'; base-uri 'none'; "
                               "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin"}
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".png": "image/png",
         ".webmanifest": "application/manifest+json"}
Handler = Callable[[web.Request], Awaitable[web.StreamResponse]]
DEVICE = web.RequestKey("device", dict)             # the registered device behind a request (_admit)


def clean(x: object) -> object:
    """JSON has neither NaN nor numpy's numbers, and the app no emoji."""
    if isinstance(x, str):
        return x if isinstance(x, Exact) else words(x)
    if x is None or isinstance(x, bool):
        return x
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, numbers.Integral):
        return int(x)
    if isinstance(x, numbers.Real):
        return float(x) if math.isfinite(x) else None
    return x.item() if hasattr(x, "item") else str(x)


def reply(data: object, status: int = 200) -> web.Response:
    return web.json_response(clean(data), status=status, headers={"Cache-Control": "no-store"},
                             dumps=partial(json.dumps, ensure_ascii=False, allow_nan=False))


def device_name(text: object) -> str:
    return re.sub(r"[^\w .()（）・ー-]+", "", str(text or "")).strip()[:30] or "名前のない端末"


def broken(method: str, e: Exception) -> str:
    """What the page says after an error in here. To a press, 全停止 above all, never that the human should wait."""
    said = "PC の中でエラーが起きました。1 分ほど待って、もう一度開いてください。" if method == "GET" else \
        "PC の中でエラーが起きたので、効いていません。もう一度押してください。"
    return f"{said}詳細: {clean_text(explain(e), 100)}"


class GoldApp:
    def __init__(self, port: int, say: asyncio.Queue, views: Views | None = None, path: Path | None = None,
                 clock: Callable[[], float] = time.time):
        """say: the Discord bot's queue; views and path (the store) are given by tests and the preview only."""
        self.port, self.views, self.clock = port, views or Views(), clock
        self.notifier = Notifier(say, path, clock)
        self.actions = Actions(self.views, self.notifier, clock)
        self._code: tuple[str, float] | None = None         # (code, valid until)
        self._tries = 0
        # the pages as they are now: an open page that was loaded from others loads itself again (X-Version, app.js)
        files = {p: p.read_bytes() for p in sorted(WEB.rglob("*")) if p.suffix in TYPES}
        self.version = hashlib.sha256(b"".join(files.values())).hexdigest()[:12]
        self._files = {p: b.replace(b"{{version}}", self.version.encode()) for p, b in files.items()}

    async def run(self) -> None:
        runner = web.AppRunner(self.web_app(), access_log=None)
        await runner.setup()
        try:
            await web.TCPSite(runner, "127.0.0.1", self.port).start()
            log.info("gold app on 127.0.0.1:%d", self.port)
            await asyncio.Event().wait()
        finally:
            await runner.cleanup()

    def web_app(self) -> web.Application:
        app, v = web.Application(middlewares=[self._guard], client_max_size=MAX_BODY), self.views
        app.router.add_get("/", self._page(WEB / "index.html"))
        for p in self._files:
            app.router.add_get(f"/{p.relative_to(WEB).as_posix()}", self._page(p))
        app.add_routes([
            web.post("/api/register", self._register), web.get("/api/me", self._me),
            web.get("/api/live", self._view(v.live)), web.get("/api/todo", self._todo),
            web.post("/api/act", self._act), web.get("/api/act/{id}", self._outcome), web.post("/api/pin", self._pin),
            web.get("/api/strategies", self._view(v.strategies)), web.get("/api/forward", self._view(v.forward)),
            web.get("/api/backtests", self._view(v.backtests)),
            web.get("/api/module/{key}", self._view(v.module, "key")),
            web.get(r"/api/test/{id:\d+}", self._view(lambda x: v.test(int(x)), "id")),
            web.get("/api/reports", self._view(v.reports)), web.get("/api/report/{id}", self._view(v.report, "id")),
            web.post("/api/comment", self._comment),
            web.get("/api/results", self._view(v.results)), web.get("/api/terms", self._view(v.terms)),
            web.get("/api/inbox", self._inbox), web.get(r"/api/inbox/{id:\d+}", self._item),
            web.post("/api/read", self._read),
            web.get("/api/devices", self._devices), web.post("/api/device", self._change),
            web.post("/api/device/remove", self._remove), web.post("/api/device/test", self._test_push)])
        return app

    # ---- who gets in
    @web.middleware
    async def _guard(self, request: web.Request, handler: Handler) -> web.StreamResponse:
        try:
            device = self._admit(request)
            res = await handler(request)
            if device is not None:
                self._add_news(res, device, request.cookies[COOKIE])
        except Refused as e:
            res = reply({"error": e.text}, e.status)
        except web.HTTPException as e:
            res = reply({"error": f"見つからないか、受け付けられません（HTTP {e.status}）"}, e.status)
        except Exception as e:                  # noqa: BLE001 - the page says what is wrong, ops goes on
            log.exception("gold app: %s %s", request.method, request.path)
            res = reply({"error": broken(request.method, e)}, 500)
        res.headers.update(HEADERS)
        return res

    def _add_news(self, res: web.StreamResponse, device: dict, token: str) -> None:
        """What a device hears with every answer. A press that worked stays one when this fails."""
        try:
            res.headers["X-Version"] = self.version
            res.headers["X-Unread"] = str(self.notifier.store.unread(device))
            if self.clock() - device["seen"] > SEEN_S:
                self.notifier.store.seen(device["id"], self.clock())
                self._set_cookie(res, token)
        except sqlite3.Error:
            log.exception("gold app: an answer went out without the number of unread posts")

    def _admit(self, request: web.Request) -> dict | None:
        """The registered device behind a request for data (None: a request that anybody may make)."""
        host = request.headers.get("X-Forwarded-Host") or request.host
        if not HOST_OK.fullmatch(host.rsplit(":", 1)[0]) or "Tailscale-Funnel-Request" in request.headers:
            raise Refused(403, "このアドレスからは使えません")
        if request.method != "GET" and urlsplit(request.headers.get("Origin", "")).netloc.lower() != host.lower():
            raise Refused(403, "アプリの画面からの操作ではありません")
        if not request.path.startswith("/api/") or request.path in OPEN_PATHS:
            return None
        token = request.cookies.get(COOKIE)
        device = self.notifier.store.device(token) if token else None
        if device is None:
            raise Refused(401, "この端末は登録されていません")
        request[DEVICE] = device
        return device

    @staticmethod
    def _set_cookie(res: web.StreamResponse, token: str) -> None:
        res.set_cookie(COOKIE, token, max_age=COOKIE_S, path="/", secure=True, httponly=True, samesite="Strict")

    def address(self) -> str | None:
        """Where the human's devices open the app, for a new one (Discord's /gold_app). It is never logged."""
        return next((d["origin"] for d in self.notifier.store.devices() if (d["origin"] or "").startswith("https://")),
                    None)

    def new_code(self) -> str:
        """The code for one device (Discord's /gold_app, admins only); an older one stops working."""
        self._code, self._tries = (f"{secrets.randbelow(10 ** 8):08d}", self.clock() + CODE_S), 0
        return self._code[0]

    async def _use_code(self, typed: object) -> None:
        """Only the human can have the code of /gold_app. It is gone after this."""
        if self._code is None or self.clock() > self._code[1]:
            raise Refused(403, "使えるコードがありません。Discord で /gold_app を実行して、新しいコードを出してください")
        if not secrets.compare_digest(digits(typed), self._code[0]):
            self._tries += 1
            if self._tries >= CODE_TRIES:
                self._code = None
                await self.notifier.tell(f"⚠ GOLD アプリの登録コードが {CODE_TRIES} 回間違えられたので、コードを無効にしました。"
                                         "自分でなければ、誰かがアプリに入ろうとしています。")
            raise Refused(403, "コードが違います")
        self._code = None

    async def _register(self, request: web.Request) -> web.Response:
        d = await self._body(request)
        await self._use_code(d.get("code"))
        name = device_name(d.get("name"))
        token = self.notifier.store.add_device(name, bool(d.get("phone")), self.clock(), request.headers["Origin"])
        await self.notifier.tell(f"📱 GOLD アプリに端末「{name}」を登録しました。{THROW_OUT}")
        res = reply({"ok": True})
        self._set_cookie(res, token)
        return res

    def _just_registered(self, device: dict) -> bool:
        """Its code still counts for the first PIN; every other one needs a new code."""
        return self.clock() - device["created"] < CODE_S and not self.actions.has_pin()

    async def _pin(self, request: web.Request) -> web.Response:
        d, me = await self._body(request), request[DEVICE]
        pin = checked_pin(d.get("pin"))
        if not self._just_registered(me):
            await self._use_code(d.get("code"))
        await asyncio.to_thread(self.actions.set_pin, pin)
        await self.notifier.tell(f"🔑 GOLD アプリの暗証番号を、端末「{me['name']}」で決めました。{THROW_OUT}")
        return reply({"ok": True})

    @staticmethod
    async def _body(request: web.Request) -> dict:
        try:
            d = await request.json()
        except ValueError:
            d = None
        if not isinstance(d, dict):
            raise Refused(400, "読めない内容です")
        return d

    # ---- the screens
    def _page(self, path: Path) -> Handler:
        """A file of web/, read once: after a merge the pages and the code behind them change together, at the
        restart."""
        body, kind = self._files[path], TYPES[path.suffix]
        tag = hashlib.sha256(body).hexdigest()[:16]

        async def handler(request: web.Request) -> web.Response:
            headers = {"Cache-Control": "no-cache", "ETag": f'"{tag}"'}         # asked each time, 304 when unchanged
            if tag in request.headers.get("If-None-Match", ""):
                return web.Response(status=304, headers=headers)
            return web.Response(body=body, content_type=kind, charset=None if kind == "image/png" else "utf-8",
                                headers=headers)
        return handler

    @staticmethod
    def _view(show: Callable, *names: str) -> Handler:
        async def handler(request: web.Request) -> web.Response:
            d = await asyncio.to_thread(show, *(request.match_info[n] for n in names))
            if d is None:
                raise Refused(404, "記録が見つかりません")
            return reply(d)
        return handler

    # ---- what the human does
    async def _act(self, request: web.Request) -> web.Response:
        return reply(await self.actions.press(request[DEVICE], await self._body(request)))

    async def _outcome(self, request: web.Request) -> web.Response:
        return reply(self.actions.outcome(request.match_info["id"]))

    async def _comment(self, request: web.Request) -> web.Response:
        """A form: text, run (the 日報 it is about) and up to MAX_IMAGES images."""
        if request.content_type != "multipart/form-data":
            raise Refused(400, "読めない内容です")
        fields, images = {}, []
        async for part in await request.multipart():
            image = part.name == "image"
            data, most = bytearray(), MAX_IMAGE if image else MAX_BODY
            while chunk := await part.read_chunk(MAX_BODY):
                data += chunk
                if len(data) > most or len(images) >= MAX_IMAGES:
                    raise Refused(413, f"送れるのは、1 枚 {MAX_IMAGE // 2 ** 20} MB までの画像 {MAX_IMAGES} 枚までです")
            if image:
                images.append(bytes(data))
            else:
                fields[part.name] = data.decode("utf-8", "replace")
        await asyncio.to_thread(self.actions.comment, request[DEVICE], fields.get("text", ""), fields.get("run", ""),
                                images)
        return reply({"ok": True})

    async def _todo(self, request: web.Request) -> web.Response:
        await asyncio.to_thread(self._read_what_is_closed)
        return reply([self._posted(i) for i in await asyncio.to_thread(self.views.todo)])

    def _read_what_is_closed(self) -> None:
        """A question that was answered on Discord or at the PC does not count as unread here either."""
        store = self.notifier.store
        try:
            for ref in store.unread_questions():
                if self.views.closed(ref):
                    store.answered(ref)
        except Exception:                       # noqa: BLE001 - the questions themselves must still come
            log.exception("gold app: which questions are closed")

    def _open_posts(self) -> set[int]:
        """The newest post of each question that waits for its answer."""
        try:
            posts = [self.notifier.store.last_post(t["ref"]) for t in self.views.todo()]
        except Exception:                       # noqa: BLE001 - the list comes without the mark
            log.exception("gold app: which questions are open")
            return set()
        return {p["id"] for p in posts if p}

    def _posted(self, question: dict) -> dict:
        """The question with its evidence: that of the post which asked it, but a decision brings its own (its post
        repeats the options, which are the buttons here). post: where the page finds it with its file."""
        post = self.notifier.store.last_post(question["ref"])
        if post is None:
            return question
        text = question["text"] if question["kind"] == "decision" else post["text"]
        if question["kind"] == "fix":
            text = in_app(text)                 # posted before the app had its own words for the buttons
        return {**question, "text": text, "post": post["id"]}

    async def _me(self, request: web.Request) -> web.Response:
        d = request[DEVICE]
        return reply({"id": d["id"], "name": d["name"], "phone": bool(d["phone"]), "push": d["push"] is not None,
                      "push_error": d["push_error"], "prefs": d["prefs"], "key": Exact(self.notifier.vapid.public),
                      "pin": self.actions.has_pin(), "pin_needs_code": not self._just_registered(d),
                      "address": self.address(),
                      "counted": self.notifier.store.counted(d),
                      "categories": [{"key": k, "name": n} for k, n, _ in CATEGORIES]})

    async def _inbox(self, request: web.Request) -> web.Response:
        """category: one kind, or "main": what this device is notified of (with everything off: a phone's first
        choices). Without one: everything."""
        before, category = request.query.get("before", ""), request.query.get("category")
        store = self.notifier.store
        kinds = store.counted(request[DEVICE]) or FIRST if category == "main" else [category] if category else ()

        def rows() -> list[dict]:
            self._read_what_is_closed()
            asked = self._open_posts()
            return [{**x, "text": x["text"][:LIST_TEXT], "file": bool(x["file"]) and Path(x["file"]).exists(),
                     "open": x["id"] in asked, "level": level(x["text"])}
                    for x in store.inbox(int(before) if before.isdecimal() else None, kinds)]
        return reply(await asyncio.to_thread(rows))

    async def _item(self, request: web.Request) -> web.Response:
        item = self.notifier.store.item(int(request.match_info["id"]))
        if item is None:
            raise Refused(404, "このお知らせは、もうありません")
        self.notifier.store.mark_read(item["id"])
        question = await asyncio.to_thread(self.views.question, item["ref"]) if item["category"] == "todo" else None
        file = self._attached(item["file"])
        if file and item["category"] == "result":           # the tables of our own weekly and monthly report
            file = in_app(file, ours=True)
        return reply({**item, "file": file, "question": question})

    @staticmethod
    def _attached(file: str | None) -> str | None:
        """The text file of a post (a diff, instructions); its path comes from ops, never from a request."""
        p = Path(file) if file else None
        try:
            if p is None or p.suffix not in (".md", ".diff") or p.stat().st_size > MAX_FILE:
                return None
            text = p.read_text(encoding="utf-8")
            return Exact(text) if p.suffix == ".diff" else text
        except (OSError, UnicodeDecodeError):
            return None

    async def _read(self, request: web.Request) -> web.Response:
        up_to = (await self._body(request)).get("up_to")
        if not isinstance(up_to, int):
            raise Refused(400, "読めない内容です")
        self.notifier.store.mark_read(up_to, all_before=True)
        return reply({"ok": True})

    # ---- the devices
    async def _devices(self, request: web.Request) -> web.Response:
        return reply([{"id": d["id"], "name": d["name"], "created": d["created"], "seen": d["seen"],
                       "push": bool(d["push"]), "push_error": d["push_error"], "me": d["id"] == request[DEVICE]["id"]}
                      for d in self.notifier.store.devices()])

    async def _change(self, request: web.Request) -> web.Response:
        """This device's own name, what it is notified of, and where."""
        d, me, store = await self._body(request), request[DEVICE], self.notifier.store
        if "name" in d:
            store.rename(me["id"], device_name(d["name"]))
        if isinstance(d.get("prefs"), dict):
            store.set_prefs(me["id"], {k: bool(d["prefs"].get(k, me["prefs"].get(k))) for k, _, _ in CATEGORIES})
        if "push" in d:
            sub = valid_subscription(d["push"]) if d["push"] is not None else None
            if d["push"] is not None and sub is None:
                raise Refused(400, "このブラウザの通知には対応していません")
            store.set_push(me["id"], sub, request.headers["Origin"])
        return reply({"ok": True})

    async def _remove(self, request: web.Request) -> web.Response:
        wanted = (await self._body(request)).get("id")
        device = next((d for d in self.notifier.store.devices() if d["id"] == wanted), None)
        if device is None:
            raise Refused(404, "この端末は、もう登録されていません")
        self.notifier.store.remove_device(device["id"])
        await self.notifier.tell(f"📴 GOLD アプリの端末「{device['name']}」の登録を解除しました"
                                 f"（「{request[DEVICE]['name']}」からの操作）。")
        return reply({"ok": True})

    async def _test_push(self, request: web.Request) -> web.Response:
        if request[DEVICE]["push"] is None:
            raise Refused(400, "この端末は、通知がオフです")
        self.notifier.send_test(request[DEVICE])
        return reply({"ok": True})
