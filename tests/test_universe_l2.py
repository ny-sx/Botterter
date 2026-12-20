"""The collector gives young listings the 5 s L2 stream (collect.hl_stream.l2_new_listings)."""
import asyncio

from botterter.collectors.universe import Universe, refresh_universe


class _HL:
    name = "hyperliquid"

    def __init__(self, assets):
        self.assets = assets

    async def meta_and_ctxs(self):
        return self.assets


def _asset(sym, vol):
    return {"symbol": sym, "dayNtlVlm": vol, "markPx": "1.0", "isDelisted": False}


def test_young_listings_get_the_l2_stream():
    for flag, want in ((True, ["BTC", "NEW"]), (False, ["BTC"])):
        u = Universe()
        hl = _HL([_asset("BTC", 1e9), _asset("ETH", 5e8)])
        asyncio.run(refresh_universe(u, hl, [], 5e5, 0, 1, 0.05, new_listing_days=7, l2_new_listings=flag))
        assert u.l2_coins == ["BTC"]
        hl.assets.append(_asset("NEW", 1e3))
        asyncio.run(refresh_universe(u, hl, [], 5e5, 0, 1, 0.05, new_listing_days=7, l2_new_listings=flag))
        assert u.coins == ["BTC", "ETH", "NEW"] and u.l2_coins == want
