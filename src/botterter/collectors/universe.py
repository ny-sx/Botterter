"""Tradable universe: Hyperliquid perps above a volume floor, plus their reference-venue symbols."""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from ..adapters.ccxt_ref import CcxtRefAdapter
from ..adapters.hyperliquid import HyperliquidAdapter
from ..adapters.symbols import resolve_reference_symbols

log = logging.getLogger(__name__)


@dataclass
class Universe:
    coins: list[str] = field(default_factory=list)       # sorted by 24h volume, desc
    l2_coins: list[str] = field(default_factory=list)
    version: int = 0

    def update(self, coins: list[str], l2_coins: list[str]) -> bool:
        if coins == self.coins and l2_coins == self.l2_coins:
            return False
        self.coins, self.l2_coins = coins, l2_coins
        self.version += 1
        return True


async def refresh_universe(
    universe: Universe,
    hl: HyperliquidAdapter,
    refs: list[CcxtRefAdapter],
    min_volume: float,
    max_coins: int,
    l2_top_n: int,
    max_mismatch: float,
) -> bool:
    assets = await hl.meta_and_ctxs()
    live = [a for a in assets if not a.get("isDelisted") and float(a.get("dayNtlVlm") or 0) >= min_volume]
    live.sort(key=lambda a: float(a.get("dayNtlVlm") or 0), reverse=True)
    if max_coins:
        live = live[:max_coins]
    coins = [a["symbol"] for a in live]
    hl_marks = {a["symbol"]: float(a["markPx"]) for a in live if a.get("markPx")}

    for ref in refs:
        markets = await ref.load()
        marks = await ref.marks()
        ref.symbol_map = resolve_reference_symbols(hl_marks, markets, marks, max_mismatch)
        log.info("%s: mapped %d/%d coins", ref.name, len(ref.symbol_map), len(coins))

    changed = universe.update(coins, coins[:l2_top_n])
    if changed:
        log.info("universe v%d: %d coins (l2: %s)", universe.version, len(coins), ",".join(universe.l2_coins))
    return changed
