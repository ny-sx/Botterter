"""Reference venues (Binance USD-M, Bybit linear) via ccxt — public data only, no API keys."""
from __future__ import annotations

import asyncio
import logging

import ccxt.async_support as ccxt_async

from .base import TF_MS, MarketAdapter, last_closed_bar_open, now_ms

log = logging.getLogger(__name__)

OHLCV_LIMIT = {"binanceusdm": 1500, "bybit": 1000}
SUPPORTED = ("binanceusdm", "bybit")


RETRYABLE = (ccxt_async.RateLimitExceeded, ccxt_async.DDoSProtection, ccxt_async.NetworkError,
             ccxt_async.ExchangeNotAvailable, ccxt_async.RequestTimeout)


async def _retry(fn, *args, retries: int = 6, **kwargs):
    """Call a ccxt coroutine, backing off on rate limits / transient network errors."""
    delay = 2.0
    for attempt in range(retries):
        try:
            return await fn(*args, **kwargs)
        except RETRYABLE as e:
            if attempt == retries - 1:
                raise
            log.debug("ccxt %s retry in %.0fs: %s", getattr(fn, "__name__", fn), delay, e)
            await asyncio.sleep(delay)
            delay = min(delay * 2, 60)


def _f(x) -> float | None:
    try:
        return float(x) if x not in (None, "") else None
    except (TypeError, ValueError):
        return None


class CcxtRefAdapter(MarketAdapter):
    def __init__(self, exchange_id: str):
        if exchange_id not in SUPPORTED:
            raise ValueError(f"unsupported reference exchange {exchange_id}")
        self.name = exchange_id
        opts = {"enableRateLimit": True, "timeout": 30000}
        if exchange_id == "bybit":
            # load() keeps linear USDT swaps only: loading Bybit's spot, inverse and option markets as well only held
            # thousands of unused market dicts in the collector all day (2026-12-20). ccxt deep-merges this into its
            # defaults (fetchMarkets.types = spot, linear, inverse, option).
            opts["options"] = {"defaultType": "swap", "fetchMarkets": {"types": ["linear"]}}
        self.ex = getattr(ccxt_async, exchange_id)(opts)
        self.symbol_map: dict[str, str] = {}  # canonical coin -> ccxt symbol (set by Universe)

    async def load(self) -> dict[str, dict]:
        markets = await self.ex.load_markets()
        return {s: m for s, m in markets.items() if m.get("swap") and m.get("linear") and m.get("quote") == "USDT"}

    def _sym_from_id(self, market_id: str) -> str | None:
        m = self.ex.markets_by_id.get(market_id) if self.ex.markets_by_id else None
        if not m:
            return None
        if isinstance(m, list):  # ccxt v4 stores a list per id
            m = next((x for x in m if x.get("swap") and x.get("linear")), m[0])
        return m["symbol"]

    # ---- raw all-symbol snapshots -------------------------------------------
    async def _snapshot(self) -> dict[str, dict]:
        """ccxt symbol -> dict(mark, index, mid, funding_rate, funding_interval_h, oi, oi_usd, day_volume_usd)."""
        out: dict[str, dict] = {}
        if self.name == "binanceusdm":
            prem, tick, finfo = await asyncio.gather(
                self.ex.fapiPublicGetPremiumIndex(),
                self.ex.fapiPublicGetTicker24hr(),
                self.ex.fapiPublicGetFundingInfo(),
            )
            vol = {t["symbol"]: _f(t.get("quoteVolume")) for t in tick}
            interval = {f["symbol"]: _f(f.get("fundingIntervalHours")) for f in finfo}
            for p in prem:
                sym = self._sym_from_id(p["symbol"])
                if not sym:
                    continue
                out[sym] = {
                    "id": p["symbol"],
                    "mark": _f(p.get("markPrice")),
                    "index": _f(p.get("indexPrice")),
                    "mid": None,
                    "funding_rate": _f(p.get("lastFundingRate")),
                    "funding_interval_h": interval.get(p["symbol"]) or 8.0,
                    "open_interest": None,
                    "open_interest_usd": None,
                    "day_volume_usd": vol.get(p["symbol"]),
                }
        else:  # bybit
            res = await self.ex.publicGetV5MarketTickers({"category": "linear"})
            for t in res["result"]["list"]:
                sym = self._sym_from_id(t["symbol"])
                if not sym:
                    continue
                bid, ask = _f(t.get("bid1Price")), _f(t.get("ask1Price"))
                out[sym] = {
                    "id": t["symbol"],
                    "mark": _f(t.get("markPrice")),
                    "index": _f(t.get("indexPrice")),
                    "mid": (bid + ask) / 2 if bid and ask else None,
                    "funding_rate": _f(t.get("fundingRate")),
                    "funding_interval_h": _f(t.get("fundingIntervalHour")) or 8.0,
                    "open_interest": _f(t.get("openInterest")),
                    "open_interest_usd": _f(t.get("openInterestValue")),
                    "day_volume_usd": _f(t.get("turnover24h")),
                }
        return out

    async def marks(self) -> dict[str, float]:
        return {s: d["mark"] for s, d in (await self._snapshot()).items() if d["mark"]}

    async def _binance_oi(self, market_id: str) -> float | None:
        try:
            r = await _retry(self.ex.fapiPublicGetOpenInterest, {"symbol": market_id})
            return _f(r.get("openInterest"))
        except Exception as e:  # one failing symbol must not kill the snapshot
            log.debug("binance OI %s failed: %s", market_id, e)
            return None

    async def fetch_market_ctx(self, symbols: list[str]) -> list[dict]:
        ts = now_ms()
        snap = await self._snapshot()
        wanted = [(c, self.symbol_map[c]) for c in symbols if c in self.symbol_map and self.symbol_map[c] in snap]
        if self.name == "binanceusdm":
            sem = asyncio.Semaphore(10)

            async def one(sym: str):
                async with sem:
                    return await self._binance_oi(snap[sym]["id"])

            ois = await asyncio.gather(*(one(s) for _, s in wanted))
            for (_, sym), oi in zip(wanted, ois):
                snap[sym]["open_interest"] = oi
                mark = snap[sym]["mark"]
                snap[sym]["open_interest_usd"] = oi * mark if oi is not None and mark else None
        rows = []
        for coin, sym in wanted:
            d = snap[sym]
            rows.append({
                "ts": ts, "symbol": coin,
                "mark": d["mark"], "index": d["index"], "mid": d["mid"],
                "funding_rate": d["funding_rate"], "funding_interval_h": d["funding_interval_h"],
                "open_interest": d["open_interest"], "open_interest_usd": d["open_interest_usd"],
                "premium": (d["mark"] / d["index"] - 1) if d["mark"] and d["index"] else None,
                "day_volume_usd": d["day_volume_usd"],
            })
        return rows

    async def fetch_funding_history(self, symbol: str, since_ms: int) -> list[dict]:
        sym = self.symbol_map.get(symbol)
        if not sym:
            return []
        rows: list[dict] = []
        start = since_ms
        limit = 1000 if self.name == "binanceusdm" else 200
        end = now_ms()
        while start < end:
            params = {} if self.name == "binanceusdm" else {"endTime": min(end, start + limit * 3_600_000)}
            data = await _retry(self.ex.fetch_funding_rate_history, sym, since=start, limit=limit, params=params)
            data = sorted((d for d in data if d.get("timestamp") and d["timestamp"] >= start), key=lambda d: d["timestamp"])
            for d in data:
                rows.append({"ts": int(d["timestamp"]), "symbol": symbol, "rate": float(d["fundingRate"]),
                             "interval_h": None, "premium": None})
            if self.name == "binanceusdm":
                if not data or len(data) < limit:
                    break
                start = int(data[-1]["timestamp"]) + 1
            else:  # bybit pages by [start, endTime]; walk forward window by window
                start = int(params["endTime"]) + 1
        # infer the funding interval from settlement spacing (venues change it per symbol)
        rows.sort(key=lambda r: r["ts"])
        for i, r in enumerate(rows):
            j = i - 1 if i > 0 else (1 if len(rows) > 1 else None)
            r["interval_h"] = round(abs(r["ts"] - rows[j]["ts"]) / 3_600_000, 2) if j is not None else 8.0
        return rows

    async def fetch_candles(self, symbol: str, since_ms: int, until_ms: int, timeframe: str = "1m") -> list[dict]:
        sym = self.symbol_map.get(symbol)
        if not sym:
            return []
        tf = TF_MS[timeframe]
        until_ms = min(until_ms, last_closed_bar_open(tf_ms=tf))
        limit = OHLCV_LIMIT[self.name]
        rows: list[dict] = []
        start = since_ms
        while start <= until_ms:
            data = await _retry(self.ex.fetch_ohlcv, sym, timeframe, since=start, limit=limit)
            if not data:
                break
            for t, o, h, l, c, v in data:
                if since_ms <= t <= until_ms:
                    rows.append({"ts": int(t), "symbol": symbol, "open": float(o), "high": float(h),
                                 "low": float(l), "close": float(c), "volume": float(v or 0.0), "trades": None})
            # venues may cap the page below our limit, so paginate until we pass `until` or stop advancing
            nxt = int(data[-1][0]) + tf
            if nxt <= start:
                break
            start = nxt
        return rows

    async def close(self) -> None:
        await self.ex.close()
