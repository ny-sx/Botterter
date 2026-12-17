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
    # (2026-12-17, execution lane) the part of l2_coins streamed with only `l2_extra_depth` levels: the ranks after
    # `l2_top_n` that only the quote simulator reads (it needs levels 0-1)
    l2_lite: list[str] = field(default_factory=list)
    # HL assets outside `coins` (below the volume floor or delisted): their 1h candles and funding are still
    # collected so the history is not limited to today's survivors
    inactive: list[str] = field(default_factory=list)
    version: int = 0
    # first refresh time of each HL asset seen by THIS process (0 = already listed at the first refresh). New listings
    # are collected from their first hour, below the volume floor too, for `new_listing_days` (2026-12-15: the edge
    # report's "new market monitor"; reports/new_listings.md reads what the collector records for them).
    first_seen: dict[str, int] = field(default_factory=dict)

    def update(self, coins: list[str], l2_coins: list[str], inactive: list[str] | None = None,
               l2_lite: list[str] | None = None) -> bool:
        if inactive is not None:
            self.inactive = inactive
        lite = list(l2_lite or [])
        if coins == self.coins and l2_coins == self.l2_coins and lite == self.l2_lite:
            return False
        self.coins, self.l2_coins, self.l2_lite = coins, l2_coins, lite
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
    new_listing_days: float = 0,
    l2_new_listings: bool = False,
    l2_extra_n: int = 0,
) -> bool:
    """l2_new_listings (2026-12-17, execution lane): young listings also get the 5 s WebSocket L2 stream, not only the
    `l2_top_n` largest coins, so the quote simulator (discovery/quote_sim.py) can measure their first days.

    l2_extra_n (2026-12-17, human decision): the next `l2_extra_n` coins by volume are streamed too, as `l2_lite`
    (the stream keeps only `l2_extra_depth` levels of them). Mid-size coins are where passive quoting has a chance;
    the top coins are the market makers' most contested books. Young listings keep the full depth."""
    assets = await hl.meta_and_ctxs()
    ts = now_ms()
    first = universe.first_seen
    seed = not first
    for a in assets:
        first.setdefault(a["symbol"], 0 if seed else ts)
    live = [a for a in assets if not a.get("isDelisted") and float(a.get("dayNtlVlm") or 0) >= min_volume]
    live.sort(key=lambda a: float(a.get("dayNtlVlm") or 0), reverse=True)
    if max_coins:
        live = live[:max_coins]
    young = [a["symbol"] for a in assets if new_listing_days > 0 and not a.get("isDelisted")
             and first[a["symbol"]] > 0 and ts - first[a["symbol"]] <= new_listing_days * 86_400_000]
    if young:                                 # new listings: collected below the volume floor while they are young
        have = {a["symbol"] for a in live}
        live += [a for a in assets if a["symbol"] in set(young) and a["symbol"] not in have]
    coins = [a["symbol"] for a in live]
    inactive = sorted(a["symbol"] for a in assets if a["symbol"] not in set(coins))
    hl_marks = {a["symbol"]: float(a["markPx"]) for a in live if a.get("markPx")}
    if sink is not None:
        sink.add("universe", hl.name, snapshot_rows(assets, coins, ts))

    for ref in refs:
        markets = await ref.load()
        marks = await ref.marks()
        ref.symbol_map = resolve_reference_symbols(hl_marks, markets, marks, max_mismatch)
        log.info("%s: mapped %d/%d coins", ref.name, len(ref.symbol_map), len(coins))

    l2 = coins[:l2_top_n]
    if l2_new_listings:
        l2 += [c for c in young if c not in l2 and c in set(coins)]
    lite = [c for c in coins[l2_top_n:l2_top_n + max(int(l2_extra_n), 0)] if c not in l2]
    changed = universe.update(coins, l2 + lite, inactive, lite)
    if changed:
        log.info("universe v%d: %d coins (l2: %s; reduced depth: %d more), %d inactive HL assets kept for history",
                 universe.version, len(coins), ",".join(l2), len(lite), len(inactive))
    return changed
