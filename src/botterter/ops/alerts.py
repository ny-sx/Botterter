"""How ops turns failures into Discord notifications (2026-12-24, human request: the alerts channel was flooded).

On 2026-12-24 the HL testnet API answered 502 for 80 minutes and the 30 s guard loop posted its raw HTML 159 times;
the collector and signal worker, stopped on purpose, were reported as broken every 30-60 minutes. Rules since then:
- one message when a fault starts mattering, one when it is over (Incident); never one per retry
- a short network fault (5xx, 429, timeout, DNS) is only logged; a bug or a refused request is posted at once
- the text says in Japanese what failed, what it affects and what to do; no HTML, no traceback (they are in the log)
- a service switched to manual start is paused on purpose, not broken (service_paused)
- last line of defence: the same alert text is posted at most once per window (Throttle, in the Discord pump). A sender
  that already tells each fault once marks its events `once=True`: the throttle would drop the second fault while the
  sender counts it as told
"""
from __future__ import annotations

import logging
import re
import sys
import time
from typing import Awaitable, Callable

log = logging.getLogger(__name__)

NETWORK_ERRORS = {"ConnectionError", "TimeoutError", "Timeout", "gaierror", "ClientConnectionError", "TransportError",
                  "NetworkError", "ServerError", "ChunkedEncodingError", "ClientPayloadError"}


def _status(e: BaseException) -> int | None:
    for a in ("status_code", "status"):
        v = getattr(e, a, None)
        if isinstance(v, int) and 100 <= v < 600:
            return v
    return None


def is_transient(e: BaseException) -> bool:
    """The other side or the network, and likely to pass by itself: 5xx, 429, timeouts, refused connections, DNS."""
    st = _status(e)
    if st is not None:
        return st >= 500 or st in (408, 429)
    return any(c.__name__ in NETWORK_ERRORS for c in type(e).__mro__)


def clean_text(s, limit: int = 300) -> str:
    """One readable line: an HTML error page becomes its title, line breaks and long tails go."""
    s = str(s).replace("\\r", " ").replace("\\n", " ")
    if re.search(r"<(!doctype|html|head|body)\b", s, re.I):
        m = re.search(r"<title>(.*?)</title>", s, re.I | re.S)
        page = m.group(1) if m else re.sub(r"<[^>]+>", " ", s)
        s = re.sub(r"<(?:!doctype|html|head|body)\b.*", "", s, flags=re.I | re.S).rstrip("'\"( ,") + " " + page
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= limit else s[:limit - 1] + "…"


def explain(e: BaseException) -> str:
    """The error in words a human can act on."""
    st = _status(e)
    names = {c.__name__ for c in type(e).__mro__}
    if st == 429:
        return "接続先のアクセス制限（HTTP 429）"
    if st is not None and st >= 500:
        return f"接続先のサーバー障害（HTTP {st}）"
    if "NameResolutionError" in str(e) or "gaierror" in names or "getaddrinfo" in str(e):
        return "接続先の名前解決に失敗（この PC のネットワークか DNS）"
    if names & {"Timeout", "TimeoutError"}:
        return "接続先の応答なし（タイムアウト）"
    if is_transient(e):
        return f"接続先に接続できない（{type(e).__name__}）"
    detail = clean_text(e)
    return type(e).__name__ + (f": {detail}" if detail else "")


def duration(seconds: float) -> str:
    m = max(0, seconds) / 60
    return "1分未満" if m < 1 else f"{m:.0f}分" if m < 120 else f"{m / 60:.1f}時間"


class Incident:
    """One ongoing fault of one job. fail() on every failure, ok() on every success.

    Posted: a transient fault once it has lasted grace_s, any other error at once (hard_grace_s), then a reminder every
    remind_s, and the recovery (only when the fault was posted). A success closes the incident only settle_s after the
    last failure, so an API that flaps is one incident."""

    def __init__(self, emit: Callable[[str], Awaitable[None]], what: str, impact: str = "", *, grace_s: float = 600,
                 hard_grace_s: float = 0, settle_s: float = 300, remind_s: float = 6 * 3600,
                 clock: Callable[[], float] = time.time):
        self.emit, self.what, self.impact = emit, what, impact
        self.grace_s, self.hard_grace_s, self.settle_s, self.remind_s = grace_s, hard_grace_s, settle_s, remind_s
        self.clock = clock
        self._reset()

    def _reset(self) -> None:
        self.start: float | None = None
        self.last = 0.0
        self.count = 0
        self.posted_at: float | None = None
        self.posted_impact: str | None = None
        self.posted: set[str] = set()       # the errors already told
        self.logged: set[str] = set()       # the errors whose traceback is in the log

    async def fail(self, e: BaseException, *, grace_s: float | None = None, impact: str | None = None) -> bool:
        """Record a failure; True when it was posted. grace_s (transient faults) / impact: for
        this moment, e.g. while positions are open."""
        now, why, transient = self.clock(), explain(e), is_transient(e)
        if self.start is None:
            self.start = now
        self.last = now
        self.count += 1
        sig = same_text_key(why)
        first = sig not in self.logged
        self.logged.add(sig)
        log.error("%s: %s (failure %d)", self.what, why, self.count, exc_info=e if first else None)
        grace = self.hard_grace_s if not transient else self.grace_s if grace_s is None else grace_s
        impact = self.impact if impact is None else impact
        if self.posted_at is None:
            due = now - self.start >= grace
        else:                               # again: a reminder, a new kind of error, or it now means something else
            due = (now - self.posted_at >= self.remind_s or (not transient and sig not in self.posted)
                   or (impact != self.posted_impact and now - self.start >= grace))
        if not due:
            return False
        self.posted_at = now
        self.posted.add(sig)
        self.posted_impact = impact
        lasted = f"{duration(now - self.start)}前から {self.count} 回失敗。" if self.count > 1 else ""
        await self.emit(f"⚠ **{self.what}に失敗しています**: {why}" + (f"\n影響: {impact}" if impact else "")
                        + f"\n{lasted}自動で再試行を続け、復旧したらお知らせします。")
        return True

    async def ok(self) -> None:
        if self.start is None or self.clock() - self.last < self.settle_s:
            return
        start, last, count, posted = self.start, self.last, self.count, self.posted_at is not None
        self._reset()
        log.info("%s: recovered after %d failures", self.what, count)
        if posted:
            await self.emit(f"✅ **{self.what}が復旧しました**（障害は{duration(last - start)}、失敗 {count} 回）")


class Incidents:
    """An Incident per key, for a loop that runs several checks."""

    def __init__(self, emit: Callable[[str], Awaitable[None]], **kw):
        self.emit, self.kw, self.by_key = emit, kw, {}

    async def fail(self, key: str, what: str, e: BaseException, impact: str = "", **kw) -> bool:
        inc = self.by_key.get(key)
        if inc is None:
            inc = self.by_key[key] = Incident(self.emit, what, impact, **{**self.kw, **kw})
        return await inc.fail(e)

    async def ok(self, key: str) -> None:
        if key in self.by_key:
            await self.by_key[key].ok()


# ---- the same alert again and again --------------------------------------------------------------------------
# numbers that stand alone (counts, prices, times); digits inside a name (p6_short_3d, 15m, v2) stay
_NUMBER = re.compile(r"(?<![A-Za-z_\d.])[+-]?\d[\d,.:]*(?![A-Za-z_\d])")


def same_text_key(text: str) -> str:
    return re.sub(r"\s+", " ", _NUMBER.sub("#", text)).strip()


class Throttle:
    """Posts of kind "alert" with the same text up to numbers, in the same domain: once per window_s, the number left
    out is added to the next one. Never for a stop or a loss limit (🛑), never for a post with buttons, and never for an
    event marked `once` (Incident, the watchers' _once / alert_once, service_state). Found 2026-12-24: a fault, its
    recovery and the same fault again within the window left the second one untold for 6 to 24 hours."""

    def __init__(self, window_s: float = 55 * 60, clock: Callable[[], float] = time.time):
        self.window_s, self.clock = window_s, clock
        self.seen: dict[tuple, list] = {}           # key -> [last posted, left out since]

    def text(self, ev: dict) -> str | None:
        """The text to post, or None when it is a repeat."""
        text = ev["text"]
        if ev.get("kind") != "alert" or ev.get("strategy") or ev.get("view") or ev.get("once") or "🛑" in text:
            return text
        now, key = self.clock(), (ev.get("domain"), same_text_key(text))
        last = self.seen.get(key)
        if last is not None and now - last[0] < self.window_s:
            last[1] += 1
            return None
        self.seen = {k: v for k, v in self.seen.items() if now - v[0] < 86400}
        self.seen[key] = [now, 0]
        return text + (f"\n（同じ内容の通知を {last[1]} 件省略しました）" if last and last[1] else "")


# ---- services stopped on purpose -----------------------------------------------------------------------------
def service_paused(name: str) -> bool:
    """The Windows service is set to manual start or disabled: the human paused it (a broken one stays automatic).
    Read from the registry: no subprocess, no rights needed, no localised output. Unknown = not paused."""
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf"SYSTEM\CurrentControlSet\Services\{name}") as k:
            return int(winreg.QueryValueEx(k, "Start")[0]) in (3, 4)
    except (OSError, ValueError):
        return False
