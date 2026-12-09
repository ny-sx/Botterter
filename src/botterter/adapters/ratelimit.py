from __future__ import annotations

import asyncio
import threading
import time


class WeightLimiter:
    """Token bucket measured in request weight per minute (e.g. Hyperliquid's 1200/min per IP).

    One bucket can be shared by coroutines (`acquire`) and worker threads (`acquire_blocking`, the live client's
    synchronous SDK calls run in asyncio.to_thread): the token arithmetic is guarded by a thread lock."""

    def __init__(self, weight_per_minute: float):
        self.capacity = weight_per_minute
        self.tokens = weight_per_minute
        self.rate = weight_per_minute / 60.0
        self.updated = time.monotonic()
        self._lock = asyncio.Lock()          # FIFO among coroutines
        self._tlock = threading.Lock()       # token arithmetic, shared with threads

    def _refill(self) -> None:
        now = time.monotonic()
        self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.rate)
        self.updated = now

    def _take(self, weight: float) -> float:
        """Take `weight` if available and return 0, else return the seconds to wait."""
        with self._tlock:
            self._refill()
            if self.tokens >= weight:
                self.tokens -= weight
                return 0.0
            return (weight - self.tokens) / self.rate

    async def acquire(self, weight: float) -> None:
        async with self._lock:
            while (wait := self._take(weight)) > 0:
                await asyncio.sleep(wait)

    def acquire_blocking(self, weight: float) -> None:
        """For synchronous callers in worker threads (never call from the event loop thread)."""
        while (wait := self._take(weight)) > 0:
            time.sleep(wait)

    def charge(self, weight: float) -> None:
        """Charge extra weight known only after the response (may go negative)."""
        with self._tlock:
            self._refill()
            self.tokens -= weight
