"""Hyperliquid public data via the official HTTP info endpoint.

Docs: https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api
Rate limit: 1200 weight / minute / IP. candleSnapshot & metaAndAssetCtxs = 20 weight
(+1 per 60 returned items for candles). We budget below the limit to leave room for trading later.
"""
from __future__ import annotations

import asyncio
import logging

import aiohttp

from .base import TF_MS, MarketAdapter, last_closed_bar_open, now_ms
from .ratelimit import WeightLimiter

log = logging.getLogger(__name__)

INFO_URL = "https://api.hyperliquid.xyz/info"
WS_URL = "wss://api.hyperliquid.xyz/ws"
MAX_CANDLES_PER_CALL = 5000
FUNDING_INTERVAL_H = 1.0  # Hyperliquid pays funding hourly


def _f(x) -> float | None:
    try:
        return float(x) if x is not None else None
    except (TypeError, ValueError):
        return None


class HyperliquidAdapter(MarketAdapter):
    name = "hyperliquid"

    def __init__(self, weight_per_minute: float = 800, session: aiohttp.ClientSession | None = None):
        self.limiter = WeightLimiter(weight_per_minute)
        self._session = session
        self._own_session = session is None

    async def session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=30))
        return self._session

    async def info(self, payload: dict, weight: float = 20, retries: int = 5):
        await self.limiter.acquire(weight)
        delay = 1.0
        for attempt in range(retries):
            try:
                s = await self.session()
                async with s.post(INFO_URL, json=payload) as r:
                    if r.status == 429 or r.status >= 500:
                        raise aiohttp.ClientResponseError(r.request_info, r.history, status=r.status)
                    r.raise_for_status()
                    return await r.json()
            except (aiohttp.ClientError, asyncio.TimeoutError) as e:
                if attempt == retries - 1:
                    raise
                log.warning("HL info %s failed (%s), retry in %.0fs", payload.get("type"), e, delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30)

    # ---- universe / context -------------------------------------------------
    async def meta_and_ctxs(self, dex: str | None = None) -> list[dict]:
        """Perp universe merged with live asset contexts. `dex` = a HIP-3 builder dex (its coins are named
        "<dex>:<COIN>"); None = the main HL perp dex."""
        payload = {"type": "metaAndAssetCtxs"}
        if dex:
            payload["dex"] = dex
        meta, ctxs = await self.info(payload)
        out = []
        for asset, ctx in zip(meta["universe"], ctxs):
            out.append({**asset, **ctx, "symbol": asset["name"]})
        return out

    async def perp_dexs(self) -> list[dict]:
        """HIP-3 builder-deployed perp dexes (the main dex, listed as null, is dropped)."""
        return [d for d in await self.info({"type": "perpDexs"}) if d and d.get("name")]

    async def fetch_market_ctx(self, symbols: list[str] | None = None) -> list[dict]:
        return ctx_rows(await self.meta_and_ctxs(), now_ms(), symbols)

    # ---- candles ------------------------------------------------------------
    async def fetch_candles(self, symbol: str, since_ms: int, until_ms: int, timeframe: str = "1m") -> list[dict]:
        tf = TF_MS[timeframe]
        until_ms = min(until_ms, last_closed_bar_open(tf_ms=tf))
        rows: list[dict] = []
        start = since_ms
        while start <= until_ms:
            end = min(until_ms, start + (MAX_CANDLES_PER_CALL - 1) * tf)
            data = await self.info({
                "type": "candleSnapshot",
                "req": {"coin": symbol, "interval": timeframe, "startTime": start, "endTime": end + tf - 1},
            })
            self.limiter.charge(len(data) / 60)
            for c in data:
                t = int(c["t"])
                if since_ms <= t <= until_ms:
                    rows.append({
                        "ts": t, "symbol": symbol,
                        "open": float(c["o"]), "high": float(c["h"]), "low": float(c["l"]), "close": float(c["c"]),
                        "volume": float(c["v"]), "trades": int(c.get("n", 0)),
                    })
            start = end + tf  # empty windows (before listing / beyond retention) are simply skipped
        return rows

    # ---- order book snapshot --------------------------------------------------
    async def fetch_l2(self, symbol: str, depth: int = 5) -> list[dict]:
        """Top-of-book snapshot as rows of schema 'l2' (weight 2)."""
        d = await self.info({"type": "l2Book", "coin": symbol}, weight=2)
        if not d or "levels" not in d:
            return []
        ts = int(d.get("time") or now_ms())
        rows = []
        for side, levels in zip(("bid", "ask"), d["levels"]):
            for i, lv in enumerate(levels[:depth]):
                rows.append({"ts": ts, "symbol": symbol, "side": side, "level": i,
                             "px": float(lv["px"]), "sz": float(lv["sz"]), "n": int(lv["n"])})
        return rows

    # ---- funding history ----------------------------------------------------
    async def fetch_funding_history(self, symbol: str, since_ms: int) -> list[dict]:
        rows: list[dict] = []
        start = since_ms
        end = now_ms()
        while start < end:
            data = await self.info({"type": "fundingHistory", "coin": symbol, "startTime": start, "endTime": end})
            self.limiter.charge(len(data) / 20)
            if not data:
                break
            for d in data:
                rows.append({"ts": int(d["time"]), "symbol": symbol, "rate": float(d["fundingRate"]),
                             "interval_h": FUNDING_INTERVAL_H, "premium": _f(d.get("premium"))})
            nxt = int(data[-1]["time"]) + 1
            if nxt <= start or len(data) < 500:
                break
            start = nxt
        return rows

    async def close(self) -> None:
        if self._own_session and self._session and not self._session.closed:
            await self._session.close()


def ctx_rows(assets: list[dict], ts: int, symbols: list[str] | None = None) -> list[dict]:
    """Rows of schema 'market_ctx' from metaAndAssetCtxs assets (main dex or a HIP-3 dex)."""
    wanted = set(symbols) if symbols else None
    rows = []
    for a in assets:
        if wanted is not None and a["symbol"] not in wanted:
            continue
        mark = _f(a.get("markPx"))
        oi = _f(a.get("openInterest"))
        rows.append({
            "ts": ts,
            "symbol": a["symbol"],
            "mark": mark,
            "index": _f(a.get("oraclePx")),
            "mid": _f(a.get("midPx")),
            "funding_rate": _f(a.get("funding")),
            "funding_interval_h": FUNDING_INTERVAL_H,
            "open_interest": oi,
            "open_interest_usd": oi * mark if oi is not None and mark is not None else None,
            "premium": _f(a.get("premium")),
            "day_volume_usd": _f(a.get("dayNtlVlm")),
        })
    return rows
