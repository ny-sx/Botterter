"""A GOLD event becomes an entry in the app's inbox and a notification on the devices that want its kind.

A notification that does not get through is tried again for some minutes; then the human is told once on Discord, and
once more when it works again. That a device takes no more notifications at all (the app was deleted, the permission
withdrawn) is told the same way. Discord keeps every alert of the real account, so nothing hangs on one device."""
from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Coroutine
from pathlib import Path

import aiohttp

from ..alerts import Throttle, clean_text, explain
from ..protected import RUNTIME_DIR
from .fan import describe
from .push import GONE, Vapid, payload, send
from .store import CATEGORIES, Store
from .text import in_app, sign

log = logging.getLogger(__name__)
RETRY_S = (5, 30, 120)                      # waits after a failed attempt
TEST_S = 10                                 # a test notification comes so much later: time to lock the phone
TITLE = {key: name for key, name, _ in CATEGORIES}
ALARM = ("⚠", "🛑", "⛔", "🔔")              # what a post about a fault or a stop begins with
GOOD = ("✅", "ℹ", "♻", "⬆", "🔄", "🗑")     # its end, or the answer to a press
URGENT = ("live", "todo", "fault")          # these wake a phone that saves power


def title(category: str, text: str) -> str:
    """(2026-12-25) the end of a fault and the answer to a press do not ring as an alarm."""
    if category == "live":
        return "本番の警報" if sign(text) in ALARM else "本番のお知らせ"
    return "お知らせ" if category == "fault" and sign(text) in GOOD else TITLE[category]


class Notifier:
    def __init__(self, say: asyncio.Queue, path: Path | None = None, clock: Callable[[], float] = time.time):
        """say: the Discord bot's queue. The store is opened at its first use: whatever is wrong with the file, ops
        starts and Discord gets its events."""
        self.say, self.path, self.clock = say, path or RUNTIME_DIR / "gold_app.sqlite", clock
        self.throttle = Throttle(clock=clock)
        self.outbox: asyncio.Queue = asyncio.Queue()
        self.sending: set[asyncio.Task] = set()
        self._store: Store | None = None
        self._vapid: Vapid | None = None

    @property
    def store(self) -> Store:
        if self._store is None:
            self._store = Store(self.path)
        return self._store

    @property
    def vapid(self) -> Vapid:
        if self._vapid is None:
            self._vapid = Vapid(self.store.meta("vapid"))
            self.store.set_meta("vapid", self._vapid.pem())
        return self._vapid

    async def take(self, ev: dict) -> None:
        """One event of ops (fan.py)."""
        text = self.throttle.text(ev)
        if text is None:
            return
        d = describe({**ev, "text": text})
        item = self.store.add(**d, now_s=self.clock())
        if not ev.get("quiet"):                     # what went as it should only stands in the inbox
            self.outbox.put_nowait({"id": item, "category": d["category"], "text": d["text"]})

    async def tell(self, text: str) -> None:
        """About the app itself: on Discord, and in the inbox without a notification."""
        await self.say.put({"kind": "gold_live", "domain": "gold", "text": text})
        self.store.add("fault", text, "page/settings", now_s=self.clock())

    def idle(self) -> bool:
        """Every notification was sent or given up (ops restarts after a merge only then)."""
        return self.outbox.empty() and not self.sending

    def spawn(self, work: Coroutine) -> None:
        """Something ops must not be restarted in the middle of (`idle`)."""
        self.sending.add(task := asyncio.create_task(work))
        task.add_done_callback(self.sending.discard)

    def send_test(self, device: dict) -> None:
        """A test notification in TEST_S seconds: until then the phone can be locked, or its Tailscale switched off."""
        async def go() -> None:
            await asyncio.sleep(TEST_S)
            async with aiohttp.ClientSession() as http:
                await self._deliver_safely(http, device, {
                    "id": 0, "category": "live",
                    "text": "テスト通知です。これが見えれば、本番の警報もこの端末に届きます。"}, ())
        self.spawn(go())

    async def done(self, text: str, device: dict, account: bool, shown: bool, ok: bool = True,
                   ref: str | None = None) -> None:
        """The outcome of an operation from the app: on Discord and in the inbox. About the account, or when it did not
        work (2026-12-26: a merge that failed was silent), on the devices too, but not on the one whose page has it
        already (shown). ref: what was answered."""
        await self.say.put({"kind": "gold_live" if account else "autofix", "domain": "gold",
                            "text": f"アプリ（{device['name']}）から: {text}"})
        answer = ok and (ref or "").startswith("decision/")
        category = "live" if account else "research" if answer else "fault"
        text = in_app(text, ours=True)
        item = self.store.add(category, text, now_s=self.clock())
        if shown:
            self.store.mark_read(item)
        if account or not ok:
            self.outbox.put_nowait({"id": item, "category": category, "text": text,
                                    "but": device["id"] if shown else None})

    async def run(self) -> None:
        """Send what is taken, each notification on its own: one that has to wait does not hold up the next."""
        async with aiohttp.ClientSession() as http:
            try:
                while True:
                    item = await self.outbox.get()
                    for d in self.store.devices():
                        if d["push"] and d["prefs"].get(item["category"]) and d["id"] != item.get("but"):
                            self.spawn(self._deliver_safely(http, d, item))
            finally:
                for task in self.sending:
                    task.cancel()

    async def _deliver_safely(self, http: aiohttp.ClientSession, device: dict, item: dict,
                              retry_s: tuple[int, ...] = RETRY_S) -> None:
        try:
            await self.deliver(http, device, item, retry_s)
        except Exception:           # noqa: BLE001 - a task of its own: nobody else would see it
            log.exception("gold app: a notification was not sent")

    async def deliver(self, http: aiohttp.ClientSession, device: dict, item: dict,
                      retry_s: tuple[int, ...] = RETRY_S) -> str | None:
        """One notification to one device: None when its push service took it, else why not."""
        page = f"inbox/{item['id']}" if item["id"] else "settings"
        message = payload(title(item["category"], item["text"]), item["text"], f"{device['origin']}/#/{page}",
                          self.store.unread(device))
        for wait in (*retry_s, None):
            gone = False
            try:
                status, said = await send(http, device["push"], message, self.vapid, item["category"] in URGENT)
                why = f"HTTP {status} {clean_text(said, 120)}".strip() if status >= 300 else None
                gone, again = status in GONE, status == 429 or status >= 500
            except (aiohttp.ClientError, TimeoutError, OSError) as e:
                why, again = explain(e), True
            if why is None or not again or wait is None:
                break
            await asyncio.sleep(wait)
        changed = self.store.pushed(device["id"], device["push"], why, self.clock(), gone)
        if why:
            log.warning("gold app: no notification on device %s: %s", device["id"], why)
        if changed:
            await self.tell(
                f"📵 GOLD アプリの端末「{device['name']}」に通知が届かなくなりました（通知の許可が切れたか、アプリが消されています）。"
                "続けるときは、その端末のアプリの設定で通知をオンにし直してください。" if gone else
                f"⚠ GOLD アプリの端末「{device['name']}」に通知を送れません: {why}\n"
                "本番の警報は Discord にも届いています。直ったらお知らせします。" if why else
                f"✅ GOLD アプリの端末「{device['name']}」に、また通知を送れるようになりました。")
        return why
