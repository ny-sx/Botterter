"""Market adapter interface. Strategies and collectors talk only to this interface,
so new venues (FX, stocks) can be added by implementing it."""
from __future__ import annotations

import abc
import time

MINUTE_MS = 60_000
HOUR_MS = 3_600_000
TF_MS = {"1m": MINUTE_MS, "5m": 5 * MINUTE_MS, "15m": 15 * MINUTE_MS, "1h": HOUR_MS, "4h": 4 * HOUR_MS}


def now_ms() -> int:
    return int(time.time() * 1000)


def last_closed_bar_open(now: int | None = None, tf_ms: int = MINUTE_MS) -> int:
    """Open time of the most recent fully closed bar."""
    now = now if now is not None else now_ms()
    return (now // tf_ms) * tf_ms - tf_ms


class MarketAdapter(abc.ABC):
    """Data side of a venue. Order methods are added in Phase 4 (live runtime)."""

    name: str

    @abc.abstractmethod
    async def fetch_candles(self, symbol: str, since_ms: int, until_ms: int, timeframe: str = "1m") -> list[dict]:
        """Closed bars with since_ms <= ts <= until_ms, as rows of schema 'candles'.
        `symbol` is the canonical coin name."""

    @abc.abstractmethod
    async def fetch_market_ctx(self, symbols: list[str]) -> list[dict]:
        """One snapshot row (schema 'market_ctx') per canonical symbol."""

    @abc.abstractmethod
    async def fetch_funding_history(self, symbol: str, since_ms: int) -> list[dict]:
        """Settled funding payments with ts >= since_ms, as rows of schema 'funding'."""

    async def close(self) -> None:  # pragma: no cover - default no-op
        return None
