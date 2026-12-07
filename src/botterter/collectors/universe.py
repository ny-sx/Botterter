"""Tradable universe: Hyperliquid perps above a volume floor, plus their reference-venue symbols.

Point-in-time record (added 2026-12-07 after review): every refresh writes one `universe` row per HL asset
(listed or delisted, above or below the floor), so later backtests can reconstruct which coins existed and how
liquid they were at the time, instead of using today's survivors.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from ..adapters.base import now_ms
from ..adapters.ccxt_ref import CcxtRefAdapter
from ..adapters.hyperliquid import HyperliquidAdapter
from ..adapters.symbols import resolve_reference_symbols

log = logging.getLogger(__name__)


@dataclass
class Universe:
    coins: list[str] = field(default_factory=list)       # sorted by 24h volume, desc
    l2_coins: list[str] = field(default_factory=list)
    # HL assets outside `coins` (below the volume floor or delisted): their 1h candles and funding are still
    # collected so the history is not limited to today's survivors
    inactive: list[str] = field(default_factory=list)
    version: int = 0

    def update(self, coins: list[str], l2_coins: list[str], inactive: list[str] | None = None) -> bool:
        if inactive is not None:
            self.inactive = inactive
        if coins == self.coins and l2_coins == self.l2_coins:
            return False
        self.coins, self.l2_coins = coins, l2_coins
        self.version += 1
        return True


def snapshot_rows(assets: list[dict], coins: list[str], ts: int) -> list[dict]:
    chosen = set(coins)
    out = []
    for a in assets:
        vol = a.get("dayNtlVlm")
        mark = a.get("markPx")
        out.append({"ts": ts, "symbol": a["symbol"],
                    "day_volume_usd": float(vol) if vol is not None else None,
                    "mark": float(mark) if mark is not None else None,
                    "is_delisted": bool(a.get("isDelisted", False)),
                    "in_universe": a["symbol"] in chosen})
    return out


async def refresh_universe(
    universe: Universe,
    hl: HyperliquidAdapter,
    refs: list[CcxtRefAdapter],
    min_volume: float,
    max_coins: int,
    l2_top_n: int,
    max_mismatch: float,
    sink=None,
) -> bool:
    assets = await hl.meta_and_ctxs()
    live = [a for a in assets if not a.get("isDelisted") and float(a.get("dayNtlVlm") or 0) >= min_volume]
    live.sort(key=lambda a: float(a.get("dayNtlVlm") or 0), reverse=True)
    if max_coins:
        live = live[:max_coins]
    coins = [a["symbol"] for a in live]
    inactive = sorted(a["symbol"] for a in assets if a["symbol"] not in set(coins))
    hl_marks = {a["symbol"]: float(a["markPx"]) for a in live if a.get("markPx")}
    if sink is not None:
        sink.add("universe", hl.name, snapshot_rows(assets, coins, now_ms()))

    for ref in refs:
        markets = await ref.load()
        marks = await ref.marks()
        ref.symbol_map = resolve_reference_symbols(hl_marks, markets, marks, max_mismatch)
        log.info("%s: mapped %d/%d coins", ref.name, len(ref.symbol_map), len(coins))

    changed = universe.update(coins, coins[:l2_top_n], inactive)
    if changed:
        log.info("universe v%d: %d coins (l2: %s), %d inactive HL assets kept for history",
                 universe.version, len(coins), ",".join(universe.l2_coins), len(inactive))
    return changed
