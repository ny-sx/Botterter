"""Tells the human when the AI trader on paper stands still (2026-12-29), and when it works again. It counts slots only:
how its trades went is not shown before a look (fx/aitrader/judge.py)."""
from __future__ import annotations

import asyncio
import logging
import time
from pathlib import Path

import yaml

from ..config import PROJECT_ROOT
from ..fsutil import read_json, write_json
from ..fx.aitrader import book
from ..fx.aitrader.settings import OVER, load, paths

log = logging.getLogger(__name__)
EVERY_S = 300


class AiTraderWatch:
    def __init__(self, events: asyncio.Queue, root: Path = PROJECT_ROOT):
        self.events, self.root = events, root
        self.state_path = root / "state" / "aitrader" / "watch.json"

    async def tick(self, now_ms: int | None = None) -> None:
        try:
            c = load(self.root)
            p = paths(c, False, self.root)
            if book.read_looks(p.looks).get("verdict") in OVER:
                return
            why = book.health(book.read(p.events), now_ms or int(time.time() * 1000), c)
        except (OSError, ValueError, yaml.YAMLError) as e:
            log.exception("AI trader watch")
            why = f"{type(e).__name__}: {e}"
        told = bool(read_json(self.state_path).get("told"))
        if bool(why) == told:
            return
        text = (f"⚠ AIトレーダー（注文なしの記録）が3回続けて動いていません\n理由（英語）: {why[:300]}\n実際の注文には影響しません。PCとClaudeの利用枠を確認してください。"
                if why else "✅ AIトレーダー（注文なしの記録）が、また動き始めました")
        await self.events.put({"kind": "alert", "text": text, "domain": "gold", "once": True})
        write_json(self.state_path, {"told": bool(why)})

    async def run(self) -> None:
        while True:
            await self.tick()
            await asyncio.sleep(EVERY_S)
