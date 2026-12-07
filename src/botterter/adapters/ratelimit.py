from __future__ import annotations

import asyncio
import time


class WeightLimiter:
    """Token bucket measured in request weight per minute (e.g. Hyperliquid's 1200/min per IP)."""

    def __init__(self, weight_per_minute: float):
        self.capacity = weight_per_minute
        self.tokens = weight_per_minute
        self.rate = weight_per_minute / 60.0
        self.updated = time.monotonic()
        self._lock = asyncio.Lock()

    def _refill(self) -> None:
        now = time.monotonic()
        self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.rate)
        self.updated = now

    async def acquire(self, weight: float) -> None:
        async with self._lock:
            while True:
                self._refill()
                if self.tokens >= weight:
                    self.tokens -= weight
                    return
                await asyncio.sleep((weight - self.tokens) / self.rate)

    def charge(self, weight: float) -> None:
        """Charge extra weight known only after the response (may go negative)."""
        self._refill()
        self.tokens -= weight
