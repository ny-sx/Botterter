"""Polling collectors: incremental 1m candles and market context (funding / OI) snapshots."""
from __future__ import annotations

import asyncio
import logging

from ..adapters.base import TF_MS, MarketAdapter, last_closed_bar_open, now_ms
from ..data.store import ParquetSink
from .status import Status
from .universe import Universe

log = logging.getLogger(__name__)


def candle_dataset(timeframe: str) -> str:
    return "candles" if timeframe == "1m" else f"candles_{timeframe}"


def coins_for(adapter: MarketAdapter, universe: Universe) -> list[str]:
    """Universe coins this adapter can serve (reference venues only have mapped coins)."""
    symbol_map = getattr(adapter, "symbol_map", None)
    return [c for c in universe.coins if symbol_map is None or c in symbol_map]


async def _gather_coins(name: str, status: Status, coins: list[str], fn) -> int:
    results = await asyncio.gather(*(fn(c) for c in coins), return_exceptions=True)
    n = 0
    for coin, r in zip(coins, results):
        if isinstance(r, BaseException):
            status.error(name, r)
            log.warning("%s %s failed: %s", name, coin, r)
        else:
            n += r
    return n


class L2SnapshotCollector:
    """Periodic REST book snapshots for universe coins NOT covered by the WebSocket L2 stream,
    so every coin gets a measured spread for backtest slippage."""

    def __init__(self, adapter, sink: ParquetSink, universe: Universe, status: Status,
                 interval_seconds: float, depth: int = 5, concurrency: int = 4):
        self.adapter = adapter
        self.sink = sink
        self.universe = universe
        self.status = status
        self.interval = interval_seconds
        self.depth = depth
        self.sem = asyncio.Semaphore(concurrency)
        self.name = "l2_rest/hyperliquid"

    async def _one(self, coin: str) -> int:
        async with self.sem:
            rows = await self.adapter.fetch_l2(coin, self.depth)
        self.sink.add("l2", self.adapter.name, rows)
        return len(rows)

    async def run(self) -> None:
        while True:
            t0 = asyncio.get_running_loop().time()
            try:
                ws = set(self.universe.l2_coins)
                coins = [c for c in self.universe.coins if c not in ws]
                n = await _gather_coins(self.name, self.status, coins, self._one)
                self.status.ok(self.name, rows=n, coins=len(coins))
            except Exception as e:
                self.status.error(self.name, e)
                log.exception("%s cycle failed", self.name)
            elapsed = asyncio.get_running_loop().time() - t0
            await asyncio.sleep(max(5.0, self.interval - elapsed))


class FundingCollector:
    """Incremental settled-funding history (hourly on HL; 4h or 8h per symbol on CEXs)."""

    def __init__(self, adapter: MarketAdapter, sink: ParquetSink, universe: Universe, status: Status,
                 poll_seconds: float, backfill_days: float, last_ts: dict[str, int] | None = None,
                 concurrency: int = 4):
        self.adapter = adapter
        self.sink = sink
        self.universe = universe
        self.status = status
        self.poll_seconds = poll_seconds
        self.backfill_ms = int(backfill_days * 86_400_000)
        self.last_ts: dict[str, int] = dict(last_ts or {})
        self.sem = asyncio.Semaphore(concurrency)
        self.name = f"funding/{adapter.name}"

    async def _one(self, coin: str) -> int:
        since = max(self.last_ts.get(coin, 0) + 1, now_ms() - self.backfill_ms)
        async with self.sem:
            rows = await self.adapter.fetch_funding_history(coin, since)
        if rows:
            self.sink.add("funding", self.adapter.name, rows)
            self.last_ts[coin] = max(r["ts"] for r in rows)
        return len(rows)

    async def cycle(self) -> int:
        coins = coins_for(self.adapter, self.universe)
        n = await _gather_coins(self.name, self.status, coins, self._one)
        self.status.ok(self.name, rows=n, coins=len(coins))
        await self.sink.maybe_flush()
        return n

    async def run(self) -> None:
        while True:
            t0 = asyncio.get_running_loop().time()
            try:
                n = await self.cycle()
                log.info("%s: +%d rows", self.name, n)
            except Exception as e:
                self.status.error(self.name, e)
                log.exception("%s cycle failed", self.name)
            elapsed = asyncio.get_running_loop().time() - t0
            await asyncio.sleep(max(5.0, self.poll_seconds - elapsed))


class CandleCollector:
    """Each cycle fetches every closed bar after the last stored one, so downtime gaps self-heal
    (up to the venue's history limit; Hyperliquid serves ~5000 bars ≈ 3.5 days)."""

    def __init__(self, adapter: MarketAdapter, sink: ParquetSink, universe: Universe, status: Status,
                 poll_seconds: float, backfill_days: float, last_ts: dict[str, int] | None = None,
                 concurrency: int = 8, timeframe: str = "1m"):
        self.adapter = adapter
        self.sink = sink
        self.universe = universe
        self.status = status
        self.poll_seconds = poll_seconds
        self.backfill_ms = int(backfill_days * 86_400_000)
        self.last_ts: dict[str, int] = dict(last_ts or {})
        self.sem = asyncio.Semaphore(concurrency)
        self.timeframe = timeframe
        self.tf_ms = TF_MS[timeframe]
        self.dataset = candle_dataset(timeframe)
        self.name = f"{self.dataset}/{adapter.name}"

    def _coins(self) -> list[str]:
        return coins_for(self.adapter, self.universe)

    async def _one(self, coin: str, until: int) -> int:
        since = self.last_ts.get(coin, now_ms() - self.backfill_ms) + self.tf_ms
        since = max(since, now_ms() - self.backfill_ms)  # never request beyond the backfill window
        since = (since // self.tf_ms) * self.tf_ms
        if since > until:
            return 0
        async with self.sem:
            rows = await self.adapter.fetch_candles(coin, since, until, self.timeframe)
        if rows:
            self.sink.add(self.dataset, self.adapter.name, rows)
            self.last_ts[coin] = max(r["ts"] for r in rows)
        return len(rows)

    async def cycle(self) -> int:
        until = last_closed_bar_open(tf_ms=self.tf_ms)
        coins = self._coins()
        n = await _gather_coins(self.name, self.status, coins, lambda c: self._one(c, until))
        self.status.ok(self.name, rows=n, coins=len(coins))
        await self.sink.maybe_flush()
        return n

    async def run(self) -> None:
        while True:
            t0 = asyncio.get_running_loop().time()
            try:
                n = await self.cycle()
                log.info("%s: +%d bars", self.name, n)
            except Exception as e:  # keep the loop alive no matter what
                self.status.error(self.name, e)
                log.exception("%s cycle failed", self.name)
            elapsed = asyncio.get_running_loop().time() - t0
            await asyncio.sleep(max(5.0, self.poll_seconds - elapsed))


class MarketCtxCollector:
    def __init__(self, adapter: MarketAdapter, sink: ParquetSink, universe: Universe, status: Status,
                 interval_seconds: float):
        self.adapter = adapter
        self.sink = sink
        self.universe = universe
        self.status = status
        self.interval = interval_seconds
        self.name = f"market_ctx/{adapter.name}"

    async def cycle(self) -> int:
        rows = await self.adapter.fetch_market_ctx(self.universe.coins)
        self.sink.add("market_ctx", self.adapter.name, rows)
        self.status.ok(self.name, rows=len(rows))
        return len(rows)

    async def run(self) -> None:
        while True:
            t0 = asyncio.get_running_loop().time()
            try:
                await self.cycle()
            except Exception as e:
                self.status.error(self.name, e)
                log.exception("%s cycle failed", self.name)
            elapsed = asyncio.get_running_loop().time() - t0
            # align roughly to the interval grid
            await asyncio.sleep(max(1.0, self.interval - elapsed))
