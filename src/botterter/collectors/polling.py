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


def coins_for(adapter: MarketAdapter, universe: Universe, include_inactive: bool = False) -> list[str]:
    """Universe coins this adapter can serve (reference venues only have mapped coins). include_inactive adds
    the HL assets outside the universe (low volume / delisted), for history datasets only."""
    symbol_map = getattr(adapter, "symbol_map", None)
    coins = [c for c in universe.coins if symbol_map is None or c in symbol_map]
    if include_inactive and symbol_map is None:
        coins += [c for c in universe.inactive if c not in set(coins)]
    return coins


async def _gather_coins(name: str, status: Status, coins: list[str], fn, quiet: set[str] | None = None) -> int:
    """quiet: coins whose failures are only logged (delisted assets may legitimately have no data)."""
    results = await asyncio.gather(*(fn(c) for c in coins), return_exceptions=True)
    n = 0
    for coin, r in zip(coins, results):
        if isinstance(r, BaseException):
            if quiet and coin in quiet:
                log.debug("%s %s (inactive) failed: %s", name, coin, r)
                continue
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


class PositionsCollector:
    """Positions, leverage and liquidation prices of the largest HL traders (info `clearinghouseState`).

    Hyperliquid makes every account's positions public. Who is crowded on which side, at what leverage and where
    they get liquidated is information a CEX-only trader cannot see. Addresses = the top `top_n` by traded
    notional over the last day in our own `trades` dataset."""

    def __init__(self, adapter, sink: ParquetSink, status: Status, data_dir, interval_seconds: float = 900,
                 top_n: int = 100, concurrency: int = 4):
        self.adapter = adapter
        self.sink = sink
        self.status = status
        self.data_dir = data_dir
        self.interval = interval_seconds
        self.top_n = top_n
        self.sem = asyncio.Semaphore(concurrency)
        self.name = "positions/hyperliquid"

    def top_addresses(self) -> list[str]:
        import duckdb

        from ..data.query import range_sql

        end = now_ms()
        src = range_sql(self.data_dir, "trades", end - 86_400_000, end, "hyperliquid")
        if src is None:
            return []
        rows = duckdb.connect().execute(f"""
            select addr, sum(n) v from (
                select buyer as addr, px * sz as n from {src} t union all
                select seller as addr, px * sz as n from {src} t)
            where addr is not null group by 1 order by 2 desc limit {int(self.top_n)}""").fetchall()
        return [r[0] for r in rows]

    async def _one(self, addr: str, ts: int) -> int:
        async with self.sem:
            st = await self.adapter.info({"type": "clearinghouseState", "user": addr}, weight=2)
        acct = float((st.get("marginSummary") or {}).get("accountValue") or 0)
        rows = []
        for ap in st.get("assetPositions", []):
            p = ap.get("position", {})
            lev = p.get("leverage") or {}
            rows.append({"ts": ts, "address": addr, "symbol": p.get("coin"), "szi": float(p.get("szi") or 0),
                         "entry_px": float(p["entryPx"]) if p.get("entryPx") else None,
                         "position_value": float(p["positionValue"]) if p.get("positionValue") else None,
                         "liquidation_px": float(p["liquidationPx"]) if p.get("liquidationPx") else None,
                         "leverage": float(lev["value"]) if lev.get("value") is not None else None,
                         "unrealized_pnl": float(p["unrealizedPnl"]) if p.get("unrealizedPnl") else None,
                         "account_value": acct})
        self.sink.add("positions", "hyperliquid", rows)
        return len(rows)

    async def run(self) -> None:
        while True:
            t0 = asyncio.get_running_loop().time()
            try:
                addrs = await asyncio.to_thread(self.top_addresses)
                ts = now_ms()
                n = await _gather_coins(self.name, self.status, addrs, lambda a: self._one(a, ts))
                self.status.ok(self.name, rows=n, addresses=len(addrs))
            except Exception as e:
                self.status.error(self.name, e)
                log.exception("%s cycle failed", self.name)
            elapsed = asyncio.get_running_loop().time() - t0
            await asyncio.sleep(max(30.0, self.interval - elapsed))


def venue_limit_rows(meta: dict, capped, ts: int) -> list[dict]:
    """One `venue_limits` row per asset of `meta["universe"]`; `capped` = coins at their OI cap."""
    cap = set(capped or [])
    out = []
    for a in meta.get("universe", []):
        lev = a.get("maxLeverage")
        out.append({"ts": ts, "symbol": a["name"],
                    "max_leverage": float(lev) if lev is not None else None,
                    "oi_capped": a["name"] in cap,
                    "only_isolated": bool(a.get("onlyIsolated", False)),
                    "is_delisted": bool(a.get("isDelisted", False))})
    return out


class VenueLimitsCollector:
    """(2026-12-18, human decision) OI-cap membership and max leverage of every HL asset, for venue-rule research
    (VR4 in wiki/methods/hypothesis_library.md). Two info calls per poll (`meta`, `perpsAtOpenInterestCap`)."""

    def __init__(self, adapter, sink: ParquetSink, status: Status, interval_seconds: float = 60):
        self.adapter = adapter
        self.sink = sink
        self.status = status
        self.interval = interval_seconds
        self.name = "venue_limits/hyperliquid"

    async def cycle(self) -> int:
        meta = await self.adapter.info({"type": "meta"})
        capped = await self.adapter.info({"type": "perpsAtOpenInterestCap"})
        rows = venue_limit_rows(meta, capped, now_ms())
        self.sink.add("venue_limits", self.adapter.name, rows)
        self.status.ok(self.name, rows=len(rows), capped=sum(r["oi_capped"] for r in rows))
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
            await asyncio.sleep(max(10.0, self.interval - elapsed))


class FundingCollector:
    """Incremental settled-funding history (hourly on HL; 4h or 8h per symbol on CEXs)."""

    # inactive HL assets (outside the universe): the long-running collector keeps them current from now on; the deep
    # history comes from the one-shot `botterter backfill` (deep_inactive=True), so ~100 extra coins x 210 days
    # do not stall the shared rate limit of the live collectors for half an hour
    deep_inactive = False

    def _backfill_ms(self, coin: str) -> int:
        if coin in set(self.universe.inactive) and coin not in set(self.universe.coins) and not self.deep_inactive:
            return min(self.backfill_ms, 2 * 86_400_000)
        return self.backfill_ms

    def __init__(self, adapter: MarketAdapter, sink: ParquetSink, universe: Universe, status: Status,
                 poll_seconds: float, backfill_days: float, last_ts: dict[str, int] | None = None,
                 concurrency: int = 4, include_inactive: bool = False):
        self.include_inactive = include_inactive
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
        since = max(self.last_ts.get(coin, 0) + 1, now_ms() - self._backfill_ms(coin))
        async with self.sem:
            rows = await self.adapter.fetch_funding_history(coin, since)
        if rows:
            self.sink.add("funding", self.adapter.name, rows)
            self.last_ts[coin] = max(r["ts"] for r in rows)
        return len(rows)

    async def cycle(self) -> int:
        coins = coins_for(self.adapter, self.universe, self.include_inactive)
        n = await _gather_coins(self.name, self.status, coins, self._one, set(self.universe.inactive))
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

    # inactive HL assets (outside the universe): the long-running collector keeps them current from now on; the deep
    # history comes from the one-shot `botterter backfill` (deep_inactive=True), so ~100 extra coins x 210 days
    # do not stall the shared rate limit of the live collectors for half an hour
    deep_inactive = False

    def _backfill_ms(self, coin: str) -> int:
        if coin in set(self.universe.inactive) and coin not in set(self.universe.coins) and not self.deep_inactive:
            return min(self.backfill_ms, 2 * 86_400_000)
        return self.backfill_ms

    def __init__(self, adapter: MarketAdapter, sink: ParquetSink, universe: Universe, status: Status,
                 poll_seconds: float, backfill_days: float, last_ts: dict[str, int] | None = None,
                 concurrency: int = 8, timeframe: str = "1m", include_inactive: bool = False):
        self.include_inactive = include_inactive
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
        return coins_for(self.adapter, self.universe, self.include_inactive)

    async def _one(self, coin: str, until: int) -> int:
        window = self._backfill_ms(coin)
        since = self.last_ts.get(coin, now_ms() - window) + self.tf_ms
        since = max(since, now_ms() - window)  # never request beyond the backfill window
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
        n = await _gather_coins(self.name, self.status, coins, lambda c: self._one(c, until),
                                set(self.universe.inactive))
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
