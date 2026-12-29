"""Posts of the Nikkei lane (2026-12-27): its research runs and its stop. They go where GOLD's research posts go, the GOLD
channel and the human's app, and always say that they are about the Nikkei; the lane has no channel of its own."""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from ..agent.report import daily_report_path, warnings_ja
from ..config import PROJECT_ROOT
from ..fsutil import write_json
from .equity_watch import _lines, post_agent_skips
from .gold_watch_ja import skipped_ja

log = logging.getLogger(__name__)
DOMAIN = "gold"
EVERY_S = 120
TO_JA = {"test failed": "不合格", "test passed": "研究期間に合格", "seal passed": "封印期間にも合格",
         "seal failed": "封印期間で不合格"}


class Jp225Watch:
    lane = "jp225"              # the major currencies lane posts the same way (majors_watch.py)
    title = "日経225の研究"

    def __init__(self, events: asyncio.Queue, root: Path = PROJECT_ROOT):
        self.events, self.root = events, root
        self.runs, self.skips = (root / "state" / f"{self.lane}_agent_{k}.jsonl" for k in ("runs", "skips"))
        self.state_path = root / "state" / f"{self.lane}_watch.json"
        try:
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            self.state = {"runs_seen": len(_lines(self.runs)), "skips_seen": len(_lines(self.skips))}

    async def emit(self, text: str, file: str | None = None, ref: str | None = None) -> None:
        """ref: the 日報 in the GOLD app (gold_app/lanes.py). It is no `run_id`: a reply to that goes to GOLD's run."""
        await self.events.put({"kind": "daily", "text": text, "domain": DOMAIN, **({"file": file} if file else {}),
                               **({"ref": ref} if ref else {})})

    async def check_runs(self) -> None:
        lines = _lines(self.runs)
        for line in lines[self.state["runs_seen"]:]:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            report = daily_report_path(r["started"], self.root / "reports" / self.lane / "daily")
            n = r.get("candidates_touched") or {}
            out = [f"📓 {self.title} 完了（{(r['finished'] - r['started']) / 60:.0f}分）",
                   f"この回に試した案 {n.get(self.lane + '_tests', 0)} 件、これまでの合計 {n.get(self.lane + '_total', 0)} 件"]
            out += [f"・{s['name']}: {TO_JA.get(s['to'], s['to'])}" for s in r.get("strategies") or []]
            if r.get("warnings"):
                out += ["", f"⚠ 警告（{len(r['warnings'])} 件）", *warnings_ja(r["warnings"])]
            await self.emit("\n".join(out), file=str(report) if report.exists() else None,
                            ref=f"report/{self.lane}-{r['run_id']}")
        self.state["runs_seen"] = len(lines)

    async def tick(self) -> None:
        for fn in (self.check_runs, lambda: post_agent_skips(self, self.skips, self.title, skipped_ja)):
            try:
                await fn()
            except Exception:  # noqa: BLE001 - one unreadable line must not end the watch
                log.exception("%s watch", self.lane)
        write_json(self.state_path, self.state)

    async def run(self) -> None:
        while True:
            await self.tick()
            await asyncio.sleep(EVERY_S)
