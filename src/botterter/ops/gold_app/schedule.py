"""When the next research run of a lane starts, and what it does now. Only Windows knows the times (the scheduled task
botterter-agent-<lane>; how many starts a day it has changes), so it is asked from time to time, never while a page
waits."""
from __future__ import annotations

import logging
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path

from ...fx.gold.gate import research_lock_held
from ...fx.gold.settings import paths
from .. import post_merge
from ..gold_watch_ja import skipped_ja

log = logging.getLogger(__name__)
TASK = "botterter-agent-{}"
SCRIPT = ("$ErrorActionPreference='Stop'; function At($d) { if ($d) { [DateTimeOffset]::new($d).ToUnixTimeSeconds() } "
          "else { 0 } }; $t = Get-ScheduledTask -TaskName 'TASK'; $i = $t | Get-ScheduledTaskInfo; "
          "\"$($t.State)|$(At $i.NextRunTime)|$(At $i.LastRunTime)\"")
KEEP_S, SOON_S = 600.0, 60.0
RUNS = 5                        # the last ones say how long a run takes


def read(text: str) -> dict | None:
    """What SCRIPT printed: {running, next, last} (epoch s; None: no such time)."""
    parts = (text.splitlines() or [""])[-1].strip().split("|")
    if len(parts) != 3 or not all(p.lstrip("-").isdigit() for p in parts[1:]):
        return None
    after, last = (int(p) if int(p) > 0 else None for p in parts[1:])
    return {"running": parts[0] == "Running", "next": after, "last": last}


class Schedule:
    """The task as it was a moment ago; None until it was read once, and where there is none."""

    def __init__(self, clock: Callable[[], float] = time.time, lane: str = "gold"):
        self.task = TASK.format(lane)
        self.clock, self.known, self.at, self._asking = clock, None, 0.0, threading.Lock()
        self()

    def __call__(self) -> dict | None:
        now, k = self.clock(), self.known
        # a run that goes on, or that should have begun, ends or begins within minutes
        keep = SOON_S if k and (k["running"] or (k["next"] or now) <= now) else KEEP_S
        if sys.platform == "win32" and now - self.at >= keep and self._asking.acquire(blocking=False):
            threading.Thread(target=self._ask, daemon=True, name="gold-app-schedule").start()
        return k

    def _ask(self) -> None:
        try:
            ok, text = post_merge._ps(SCRIPT.replace("TASK", self.task), timeout=60)
            self.known, self.at = read(text) if ok else None, self.clock()
            if self.known is None:
                log.warning("gold app: the task %s was not read: %s", self.task, text[:300])
        finally:
            self._asking.release()


def research(root: Path | None, task: dict | None, runs: list[dict], skips: list[dict],
             lane: bool = False) -> dict | None:
    """What the page 研究 says about the runs: {state: running | waiting | after | None, since, at, minutes, skipped}.
    runs, skips: state/gold_agent_runs.jsonl and gold_agent_skips.jsonl. lane: one without
    a lock of its own; while its task runs, the lock that all research shares is its. None: nothing is known."""
    last = runs[-1] if runs else None
    state = since = None
    if not lane and research_lock_held(root):
        state, since = "running", paths(root).research_lock.stat().st_mtime
    elif task and task["running"]:
        shared = paths(root).root / "state" / "agent.lock"
        # its line is written before the fixer starts: with it the run is over, without it, it waits for a quiet PC
        over = last is not None and last["finished"] >= (task["last"] or 0)
        state, since = ("after", None) if over else (
            "running" if lane and shared.exists() else "waiting", task["last"])
    took = sorted((r["finished"] - r["started"]) / 60 for r in runs[-RUNS:])
    skip = skips[-1] if skips and skips[-1]["skipped"] > (last["finished"] if last else 0) else None
    out = {"state": state, "since": since, "at": task["next"] if task else None,
           "minutes": [took[0], took[-1]] if took else None,
           "skipped": skip and {"ts": skip["scheduled"], "why": skipped_ja(skip["reason"])}}
    return out if state or out["at"] or skip else None
