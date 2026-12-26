"""One queue of events in ops, two readers (2026-12-25): the Discord bot and the GOLD app.

Every loop of ops puts its events on one queue. Discord gets each of them first and unchanged; then the GOLD ones go to
the app. What goes wrong in the app is logged and ends there: it never holds back or loses an alert on Discord."""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

from .text import in_app

log = logging.getLogger(__name__)

# the kinds of a GOLD event (ops/gold_watch.py, ops/autofix_watch.py) -> what a device is notified of (store.CATEGORIES)
CATEGORY = {"gold_live": "live", "gold_candidate": "todo", "decision": "todo", "autofix": "todo",
            "gold_result": "result", "daily": "research", "gate": "gate", "alert": "fault", "backtest": "test",
            "forward": "forward", "strategy": "modules"}
OURS = ("strategy", "gold_result")               # posts without a word of an AI
PLACE = {"gold_candidate": "module", "gold_live": "module", "decision": "decision", "autofix": "fix"}


def describe(ev: dict) -> dict:
    """What the inbox keeps of an event: category, text, ref (what it is about: module/<name@version>, report/<run>,
    test/<id>, decision/<key>, fix/<id>, page/<a page of the app>) and the attached file. category: said by the event
    itself, where its kind, which chooses the channel on Discord, does not say it."""
    kind, about = ev["kind"], ev.get("strategy")
    category, ref = ev.get("category") or CATEGORY.get(kind, "fault"), ev.get("ref")
    if category == "todo" and not about:
        category = "research"                       # "pushed", "ops restarts" after a merge: nothing to answer
    if ref is None and about and kind in PLACE and ev.get("view") != "halt":
        ref = f"{PLACE[kind]}/{about}"
    if ref is None and ev.get("run_id"):
        ref = f"report/{ev['run_id']}"
    text = in_app(str(ev["text"]).strip(), ours=kind in OURS)
    return {"category": category, "text": text, "ref": ref, "file": ev.get("file")}


async def fan(events: asyncio.Queue, bot_events: asyncio.Queue, take: Callable[[dict], Awaitable[None]]) -> None:
    while True:
        ev = await events.get()
        await bot_events.put(ev)
        if ev.get("domain") != "gold":
            continue
        try:
            await take(ev)
        except Exception:       # noqa: BLE001 - Discord has it already
            log.exception("gold app: an event was not taken: %s", str(ev.get("text"))[:200])
