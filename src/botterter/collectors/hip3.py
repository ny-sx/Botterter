"""HIP-3 builder-deployed perp markets (2026-12-15, edge report idea 5 "nobody is here yet"): record only.

HIP-3 lets builders deploy their own perp dexes on HyperCore (coins named "<dex>:<COIN>", e.g. "xyz:TSLA"): equities,
indices, commodities and new tokens, with the builder's own oracle, funding multipliers and OI caps. Their books are
thin and new markets appear often, so they are where "first in an empty market" edges live (and where maker
markouts were positive in the Qiita HL measurement). Nothing here trades them.

Every `ctx_seconds` the collector reads every dex's metaAndAssetCtxs and writes, under exchange = "hip3" (separate
from "hyperliquid", so no existing scanner, backtest or ledger sees these coins):
  market_ctx   mark, oracle, mid, funding, OI, premium, day volume of every HIP-3 asset
  universe     one row per asset once an hour (in_universe = its L2 is sampled), the listing calendar
  l2           top-`l2_depth` REST snapshots of the `l2_top_n` largest assets by day volume and of every asset first
               seen within `new_listing_days`
and refreshes data/hip3_dexs.json (each dex's deployer, oracle updater and asset count) hourly.
reports/new_listings.md covers HIP-3 listings next to the main dex.
"""
from __future__ import annotations

import asyncio
import json
import logging
from pathlib import Path

from ..adapters.base import now_ms
from ..adapters.hyperliquid import HyperliquidAdapter, ctx_rows
from ..data.store import ParquetSink
from .status import Status
from .universe import snapshot_rows

log = logging.getLogger(__name__)
EXCHANGE = "hip3"
DAY = 86_400_000
HOUR = 3_600_000


class Hip3Collector:
    def __init__(self, hl: HyperliquidAdapter, sink: ParquetSink, status: Status, data_dir: Path,
                 first_seen: dict[str, int] | None = None, ctx_seconds: float = 300, l2_top_n: int = 10,
                 l2_depth: int = 5, new_listing_days: float = 7):
        self.hl = hl
        self.sink = sink
        self.status = status
        self.data_dir = Path(data_dir)
        self.interval = float(ctx_seconds)
        self.l2_top_n = int(l2_top_n)
        self.l2_depth = int(l2_depth)
        self.new_listing_days = float(new_listing_days)
        # first universe time per coin from the lake (survives restarts); empty lake = everything counts as old
        self.first_seen = dict(first_seen or {})
        self.dexes: list[dict] = []
        self._dex_at = 0
        self._universe_at = 0
        self.name = "hip3"

    def young(self, sym: str, ts: int) -> bool:
        f = self.first_seen.get(sym, 0)
        return f > 0 and ts - f <= self.new_listing_days * DAY

    def l2_coins(self, assets: list[dict], ts: int) -> list[str]:
        live = [a for a in assets if not a.get("isDelisted")]
        top = sorted(live, key=lambda a: float(a.get("dayNtlVlm") or 0), reverse=True)[:self.l2_top_n]
        out = [a["symbol"] for a in top]
        out += [a["symbol"] for a in live if self.young(a["symbol"], ts) and a["symbol"] not in set(out)]
        return out

    async def cycle(self) -> int:
        ts = now_ms()
        if not self.dexes or ts - self._dex_at >= HOUR:
            self.dexes = await self.hl.perp_dexs()
            self._dex_at = ts
            self._write_dexes(ts)
        assets: list[dict] = []
        for d in self.dexes:
            try:
                assets += await self.hl.meta_and_ctxs(d["name"])
            except Exception as e:                 # one broken dex must not stop the others
                log.warning("hip3 %s: metaAndAssetCtxs failed: %s", d["name"], e)
        if not assets:
            return 0
        seed = not self.first_seen
        for a in assets:
            self.first_seen.setdefault(a["symbol"], 0 if seed else ts)
        rows = ctx_rows(assets, ts)
        self.sink.add("market_ctx", EXCHANGE, rows)
        l2 = self.l2_coins(assets, ts)
        if ts - self._universe_at >= HOUR:
            self.sink.add("universe", EXCHANGE, snapshot_rows(assets, l2, ts))
            self._universe_at = ts
        n_l2 = 0
        for c in l2:
            try:
                book = await self.hl.fetch_l2(c, self.l2_depth)
            except Exception as e:
                log.warning("hip3 l2 %s failed: %s", c, e)
                continue
            self.sink.add("l2", EXCHANGE, book)
            n_l2 += 1
        self.status.ok(self.name, rows=len(rows), dexes=len(self.dexes), l2_coins=n_l2,
                       young=sum(self.young(a["symbol"], ts) for a in assets))
        return len(rows)

    def _write_dexes(self, ts: int) -> None:
        keep = ("name", "fullName", "deployer", "oracleUpdater", "feeRecipient")
        out = {"updated": ts, "dexes": [{**{k: d.get(k) for k in keep},
                                         "assets_with_oi_cap": len(d.get("assetToStreamingOiCap") or []),
                                         "funding_multipliers": d.get("assetToFundingMultiplier") or [],
                                         "funding_interest_rates": d.get("assetToFundingInterestRate") or [],
                                         "funding_clamps": d.get("assetToFundingClamp") or []}
                                        for d in self.dexes]}
        try:
            (self.data_dir / "hip3_dexs.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
        except OSError as e:
            log.warning("hip3 dex list not written: %s", e)

    async def run(self) -> None:
        while True:
            t0 = asyncio.get_running_loop().time()
            try:
                await self.cycle()
            except Exception as e:
                self.status.error(self.name, e)
                log.exception("hip3 cycle failed")
            await asyncio.sleep(max(5.0, self.interval - (asyncio.get_running_loop().time() - t0)))
