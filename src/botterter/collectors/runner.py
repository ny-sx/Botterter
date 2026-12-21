"""Long-running collector process: universe refresh, candles, market ctx, HL stream, flush, compaction."""
from __future__ import annotations

import asyncio
import logging
import re
import time
from datetime import datetime, timezone

from .. import memstat
from ..adapters.ccxt_ref import CcxtRefAdapter
from ..adapters.hyperliquid import HyperliquidAdapter
from ..config import Settings
from ..data.query import connect
from ..data.store import ParquetSink
from .hip3 import Hip3Collector
from .hl_stream import HLStream
from .polling import (CandleCollector, FundingCollector, L2SnapshotCollector, MarketCtxCollector, PositionsCollector,
                      VenueLimitsCollector)
from .status import Status
from .universe import Universe, refresh_universe

log = logging.getLogger(__name__)


def load_last_ts(settings: Settings, dataset: str = "candles") -> dict[str, dict[str, int]]:
    """exchange -> symbol -> last stored ts, so restarts resume where they left off."""
    try:
        con = connect(settings.data_dir, dedup=False)
        rows = con.execute(f"select exchange, symbol, max(ts) from {dataset} group by 1, 2").fetchall()
    except Exception:  # dataset has no files yet
        return {}
    out: dict[str, dict[str, int]] = {}
    for ex, sym, ts in rows:
        out.setdefault(ex, {})[sym] = int(ts)
    return out


def load_first_ts(settings: Settings, dataset: str) -> dict[str, dict[str, int]]:
    """exchange -> symbol -> earliest stored ts."""
    try:
        con = connect(settings.data_dir, dedup=False)
        rows = con.execute(f"select exchange, symbol, min(ts) from {dataset} group by 1, 2").fetchall()
    except Exception:
        return {}
    out: dict[str, dict[str, int]] = {}
    for ex, sym, ts in rows:
        out.setdefault(ex, {})[sym] = int(ts)
    return out


def hip3_first_seen(first: dict[str, int], day_ms: int = 86_400_000) -> dict[str, int]:
    """Lake first-seen times of HIP-3 coins; coins already present on the lake's first day count as old (0)."""
    if not first:
        return {}
    start = min(first.values())
    return {s: (0 if ts <= start + day_ms else ts) for s, ts in first.items()}


class CollectorApp:
    def __init__(self, settings: Settings, hl_weight_per_minute: float = 800, status_file: str = "_status.json"):
        self.s = settings
        self.sink = ParquetSink(settings.data_dir)
        self.status = Status(settings.data_dir / status_file)
        self.universe = Universe()
        self.hl = HyperliquidAdapter(weight_per_minute=hl_weight_per_minute)
        self.refs = [CcxtRefAdapter(x) for x in settings.get("exchanges.reference", [])]
        self._compacted_for: str | None = None
        self._compact_task: asyncio.Task | None = None

    async def _refresh_universe_once(self) -> None:
        u = self.s.get("universe")
        await refresh_universe(
            self.universe, self.hl, self.refs,
            min_volume=float(u["hl_min_day_volume_usd"]), max_coins=int(u["max_coins"]),
            l2_top_n=int(self.s.get("collect.hl_stream.l2_top_n", 20)),
            max_mismatch=float(u["max_price_mismatch"]),
            sink=self.sink,
            new_listing_days=float(u.get("new_listing_days", 0) or 0),
            l2_new_listings=bool(self.s.get("collect.hl_stream.l2_new_listings", False)),
        )
        self.status.ok("universe", coins=len(self.universe.coins), version=self.universe.version,
                       ref_mapped={r.name: len(r.symbol_map) for r in self.refs})

    async def universe_loop(self) -> None:
        interval = float(self.s.get("universe.refresh_seconds", 3600))
        while True:
            await asyncio.sleep(interval)
            try:
                await self._refresh_universe_once()
            except Exception as e:
                self.status.error("universe", e)
                log.exception("universe refresh failed (keeping previous universe)")

    async def housekeeping_loop(self) -> None:
        flush_s = float(self.s.get("collect.flush_seconds", 60))
        status_s = float(self.s.get("collect.status_seconds", 60))
        last_status = 0.0
        loop = asyncio.get_running_loop()
        while True:
            await asyncio.sleep(flush_s)
            try:
                n = await self.sink.flush()
                self.status.ok("flush", rows=n)
            except Exception as e:
                self.status.error("flush", e)
                log.exception("flush failed")
            if loop.time() - last_status >= status_s:
                self.status.dump(universe_version=self.universe.version, coins=len(self.universe.coins),
                                 written=dict(self.sink.written), buffered=self.sink.buffered(),
                                 mem=memstat.snapshot())
                last_status = loop.time()
            # daily compaction of finished UTC days, once per day after 00:15 UTC. Since 2026-12-20 a child process
            # (`botterter compact`) running beside this loop: the flushes go on meanwhile (they paused for the whole
            # compaction before) and the memory of sorting a day of l2 goes away with the child. Parts written during
            # the compaction survive it (compact.py), as they did when maybe_flush ran meanwhile.
            now = datetime.now(timezone.utc)
            today = now.strftime("%Y-%m-%d")
            if self._compacted_for != today and (now.hour, now.minute) >= (0, 15) and (
                    self._compact_task is None or self._compact_task.done()):
                self._compacted_for = today            # once a day; a failure is retried the next day
                self._compact_task = asyncio.create_task(self.compact_child())

    async def compact_child(self) -> None:
        from ..child import failure, run_child

        timeout = float(self.s.get("collect.compact_timeout_min", 240) or 240) * 60
        try:
            rc, tail = await asyncio.to_thread(run_child, ["compact"], timeout, "compact_child", self.s.log_dir)
            if rc != 0:
                raise ChildProcessError(failure("compaction child", rc, timeout, tail))
            m = re.search(r"compacted (\d+) partitions", tail)
            self.status.ok("compact", rows=int(m.group(1)) if m else 0)
        except Exception as e:
            self.status.error("compact", e)
            log.exception("compaction failed")

    async def run(self) -> None:
        c = self.s.get("collect")
        # initial universe (retry until it works: nothing else makes sense without it)
        delay = 5
        while True:
            try:
                await self._refresh_universe_once()
                break
            except Exception as e:
                self.status.error("universe", e)
                log.exception("initial universe load failed; retry in %ds", delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 300)

        last = load_last_ts(self.s, "candles")
        polls = c["candles"]["poll_seconds"]
        tasks = [
            self.universe_loop(),
            self.housekeeping_loop(),
            CandleCollector(self.hl, self.sink, self.universe, self.status, polls["hyperliquid"],
                            c["candles"]["backfill_days"], last.get("hyperliquid"), concurrency=4).run(),
            MarketCtxCollector(self.hl, self.sink, self.universe, self.status,
                               c["market_ctx"]["hyperliquid_seconds"]).run(),
            HLStream(self.sink, self.universe, self.status, trades=c["hl_stream"]["trades"],
                     l2_sample_seconds=c["hl_stream"]["l2_sample_seconds"],
                     l2_depth=c["hl_stream"]["l2_depth"]).run(),
        ]
        for ref in self.refs:
            tasks.append(CandleCollector(ref, self.sink, self.universe, self.status, polls.get(ref.name, 300),
                                         c["candles"]["backfill_days"], last.get(ref.name)).run())
            tasks.append(MarketCtxCollector(ref, self.sink, self.universe, self.status,
                                            c["market_ctx"]["reference_seconds"]).run())
        tasks += [col.run() for col in self.history_collectors()]
        tasks.append(L2SnapshotCollector(self.hl, self.sink, self.universe, self.status,
                                         c["hl_stream"].get("l2_rest_seconds", 300),
                                         c["hl_stream"].get("l2_rest_depth", 5)).run())
        hc = c.get("hip3") or {}
        if hc.get("enabled", False):              # HIP-3 builder dexes, record only (exchange = "hip3")
            tasks.append(Hip3Collector(self.hl, self.sink, self.status, self.s.data_dir,
                                       hip3_first_seen(load_first_ts(self.s, "universe").get("hip3", {})),
                                       float(hc.get("ctx_seconds", 300)), int(hc.get("l2_top_n", 10)),
                                       int(hc.get("l2_depth", 5)), float(hc.get("new_listing_days", 7))).run())
        pc = c.get("positions") or {}
        if pc.get("enabled", True):
            tasks.append(PositionsCollector(self.hl, self.sink, self.status, self.s.data_dir,
                                            float(pc.get("interval_seconds", 900)), int(pc.get("top_n", 100))).run())
        vc = c.get("venue_limits") or {}
        if vc.get("enabled", True):               # OI caps / max leverage of every HL asset (VR4, 2026-12-18)
            tasks.append(VenueLimitsCollector(self.hl, self.sink, self.status,
                                              float(vc.get("interval_seconds", 60))).run())
        try:
            await asyncio.gather(*tasks)
        finally:
            await self.shutdown()

    def history_collectors(self) -> list:
        """1h candles + settled funding for every venue (long lookback for backtests)."""
        h = self.s.get("collect.history")
        last_1h = load_last_ts(self.s, "candles_1h")
        last_f = load_last_ts(self.s, "funding")
        cols = []
        for ad in [self.hl, *self.refs]:
            # HL: also the assets outside today's universe (low volume / delisted), against survivorship bias
            inactive = ad is self.hl and bool(h.get("include_inactive_hl", True))
            cols.append(CandleCollector(ad, self.sink, self.universe, self.status, h["poll_seconds"],
                                        h["backfill_days"], last_1h.get(ad.name), concurrency=4, timeframe="1h",
                                        include_inactive=inactive))
            cols.append(FundingCollector(ad, self.sink, self.universe, self.status, h["poll_seconds"],
                                         h["backfill_days"], last_f.get(ad.name), include_inactive=inactive))
        return cols

    async def backfill(self) -> None:
        """One-shot: load universe, run each history collector once, flush, exit."""
        try:
            await self._refresh_universe_once()
            by_venue: dict[str, list] = {}
            for col in self.history_collectors():
                col.deep_inactive = True          # one-shot: full history for inactive HL assets too
                by_venue.setdefault(col.adapter.name, []).append(col)

            async def venue(cols: list) -> None:  # sequential within a venue, venues in parallel
                for col in cols:
                    n = await col.cycle()
                    log.info("backfill %s: +%d rows", col.name, n)
                    await self.sink.flush()

            await asyncio.gather(*(venue(v) for v in by_venue.values()))
        finally:
            await self.shutdown()

    async def backfill_long(self, exchange: str, days: float, concurrency: int = 3) -> dict[str, int]:
        """One-shot: extend 1h candles + settled funding of a reference venue back `days` (only the part
        older than what is stored). Feeds the gate's long-history check; HL itself only serves ~200 days."""
        from ..adapters.base import TF_MS
        from .polling import coins_for

        try:
            await self._refresh_universe_once()
            ad = next(r for r in self.refs if r.name == exchange)
            first_c = load_first_ts(self.s, "candles_1h").get(exchange, {})
            first_f = load_first_ts(self.s, "funding").get(exchange, {})
            start = (int(time.time() * 1000) - int(days * 86_400_000)) // TF_MS["1h"] * TF_MS["1h"]
            sem = asyncio.Semaphore(concurrency)
            totals = {"candles_1h": 0, "funding": 0}

            async def one(coin: str) -> None:
                async with sem:
                    until = first_c.get(coin, int(time.time() * 1000)) - TF_MS["1h"]
                    if until > start:
                        rows = await ad.fetch_candles(coin, start, until, "1h")
                        self.sink.add("candles_1h", exchange, rows)
                        totals["candles_1h"] += len(rows)
                    cut = first_f.get(coin)
                    if cut is None or cut > start + 86_400_000:
                        rows = [r for r in await ad.fetch_funding_history(coin, start) if cut is None or r["ts"] < cut]
                        self.sink.add("funding", exchange, rows)
                        totals["funding"] += len(rows)
                    await self.sink.maybe_flush()
                log.info("backfill-long %s %s done", exchange, coin)

            coins = coins_for(ad, self.universe)
            results = await asyncio.gather(*(one(c) for c in coins), return_exceptions=True)
            for c, r in zip(coins, results):
                if isinstance(r, BaseException):
                    log.warning("backfill-long %s %s failed: %s", exchange, c, r)
            return totals
        finally:
            await self.shutdown()

    async def shutdown(self) -> None:
        log.info("shutting down: flushing %d buffered rows", self.sink.buffered())
        try:
            await self.sink.flush()
            self.status.dump(stopped=True)
        finally:
            await self.hl.close()
            for r in self.refs:
                await r.close()
