"""Hyperliquid WebSocket: all public trades (with buyer/seller addresses) + sampled L2 books."""
from __future__ import annotations

import asyncio
import json
import logging
import time

import aiohttp

from ..adapters.hyperliquid import WS_URL
from ..data.store import ParquetSink
from .status import Status
from .universe import Universe

log = logging.getLogger(__name__)

PING_SECONDS = 30
STALE_SECONDS = 90


class HLStream:
    def __init__(self, sink: ParquetSink, universe: Universe, status: Status,
                 trades: bool = True, l2_sample_seconds: float = 5, l2_depth: int = 20,
                 l2_extra_depth: int | None = None):
        self.sink = sink
        self.universe = universe
        self.status = status
        self.trades = trades
        self.l2_sample_ms = int(l2_sample_seconds * 1000)
        self.l2_depth = l2_depth
        # levels kept for universe.l2_lite coins (2026-12-17: the quote simulator reads levels 0-1 only)
        self.l2_extra_depth = l2_depth if l2_extra_depth is None else int(l2_extra_depth)
        self._last_l2: dict[str, int] = {}
        self.name = "stream/hyperliquid"
        self.reconnects = 0

    # ---- message handlers -----------------------------------------------------
    def on_trades(self, data: list[dict]) -> int:
        rows = []
        for t in data:
            users = t.get("users") or [None, None]
            rows.append({
                "ts": int(t["time"]), "symbol": t["coin"], "side": t["side"],
                "px": float(t["px"]), "sz": float(t["sz"]), "tid": int(t["tid"]),
                "hash": t.get("hash"), "buyer": users[0], "seller": users[1],
            })
        self.sink.add("trades", "hyperliquid", rows)
        return len(rows)

    def on_l2(self, data: dict) -> int:
        coin, ts = data["coin"], int(data["time"])
        if ts - self._last_l2.get(coin, 0) < self.l2_sample_ms:
            return 0
        self._last_l2[coin] = ts
        depth = self.l2_extra_depth if coin in self.universe.l2_lite else self.l2_depth
        rows = []
        for side, levels in zip(("bid", "ask"), data["levels"]):
            for i, lv in enumerate(levels[:depth]):
                rows.append({"ts": ts, "symbol": coin, "side": side, "level": i,
                             "px": float(lv["px"]), "sz": float(lv["sz"]), "n": int(lv["n"])})
        self.sink.add("l2", "hyperliquid", rows)
        return len(rows)

    # ---- connection loop --------------------------------------------------------
    async def _session(self, ws: aiohttp.ClientWebSocketResponse, version: int) -> None:
        subs = []
        if self.trades:
            subs += [{"type": "trades", "coin": c} for c in self.universe.coins]
        subs += [{"type": "l2Book", "coin": c} for c in self.universe.l2_coins]
        for s in subs:
            await ws.send_json({"method": "subscribe", "subscription": s})
        log.info("%s: subscribed %d channels (universe v%d)", self.name, len(subs), version)

        last_msg = time.monotonic()
        last_ping = time.monotonic()
        counts = {"trades": 0, "l2": 0}
        last_report = time.monotonic()
        while True:
            if self.universe.version != version:
                log.info("%s: universe changed -> resubscribe", self.name)
                return
            try:
                msg = await ws.receive(timeout=5)
            except asyncio.TimeoutError:
                msg = None
            now = time.monotonic()
            if now - last_ping > PING_SECONDS:
                await ws.send_json({"method": "ping"})
                last_ping = now
            if msg is None:
                if now - last_msg > STALE_SECONDS:
                    raise ConnectionError("websocket stale")
                continue
            if msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.CLOSING, aiohttp.WSMsgType.ERROR):
                raise ConnectionError(f"websocket closed: {msg.type}")
            if msg.type != aiohttp.WSMsgType.TEXT:
                continue
            last_msg = now
            payload = json.loads(msg.data)
            ch = payload.get("channel")
            if ch == "trades":
                counts["trades"] += self.on_trades(payload["data"])
            elif ch == "l2Book":
                counts["l2"] += self.on_l2(payload["data"])
            elif ch == "error":
                log.warning("%s error message: %s", self.name, payload.get("data"))
            if now - last_report > 60:
                self.status.ok(self.name, rows=counts["trades"] + counts["l2"],
                               trades_per_min=counts["trades"], l2_rows_per_min=counts["l2"],
                               reconnects=self.reconnects)
                counts = {"trades": 0, "l2": 0}
                last_report = now
                await self.sink.maybe_flush()

    async def run(self) -> None:
        delay = 1.0
        while True:
            if not self.universe.coins:
                await asyncio.sleep(2)
                continue
            try:
                async with aiohttp.ClientSession() as s:
                    async with s.ws_connect(WS_URL, heartbeat=None, max_msg_size=0) as ws:
                        delay = 1.0
                        await self._session(ws, self.universe.version)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.reconnects += 1
                self.status.error(self.name, e)
                log.warning("%s disconnected (%s); reconnect in %.0fs", self.name, e, delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 60)
