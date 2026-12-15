"""HIP-3 builder dexes, record only (2026-12-15): collector and the new-listing report's HIP-3 section."""
import asyncio
import json

import pandas as pd

from botterter.collectors.hip3 import Hip3Collector
from botterter.collectors.runner import hip3_first_seen
from botterter.collectors.status import Status
from botterter.data.store import ParquetSink
from botterter.discovery import new_listings as NL


def _asset(sym, vol, mark="10.0", oracle="10.1"):
    return {"name": sym, "symbol": sym, "dayNtlVlm": str(vol), "markPx": mark, "oraclePx": oracle, "midPx": mark,
            "funding": "0.0001", "openInterest": "100", "premium": "0.0", "isDelisted": False}


class _HL:
    def __init__(self):
        self.dexes = {"xyz": [_asset("xyz:TSLA", 5e7), _asset("xyz:GOLD", 1e6)], "flx": [_asset("flx:ABC", 1e3)]}
        self.l2_calls = []

    async def perp_dexs(self):
        return [{"name": n, "fullName": n.upper(), "deployer": "0xd", "oracleUpdater": None} for n in self.dexes]

    async def meta_and_ctxs(self, dex=None):
        if dex == "flx" and getattr(self, "flx_broken", False):
            raise RuntimeError("down")
        return [dict(a) for a in self.dexes[dex]]

    async def fetch_l2(self, coin, depth=5):
        self.l2_calls.append(coin)
        return [{"ts": 1, "symbol": coin, "side": s, "level": 0, "px": 10.0, "sz": 1.0, "n": 1} for s in ("bid", "ask")]


def test_collector_writes_hip3_partitions_and_samples_l2_of_top_and_new(tmp_path):
    hl = _HL()
    sink = ParquetSink(tmp_path)
    col = Hip3Collector(hl, sink, Status(tmp_path / "_s.json"), tmp_path, l2_top_n=1)
    assert asyncio.run(col.cycle()) == 3
    assert hl.l2_calls == ["xyz:TSLA"]                                  # first cycle: nothing is new
    assert {k for k in sink._buf} == {("market_ctx", "hip3"), ("universe", "hip3"), ("l2", "hip3")}
    assert {r["symbol"] for r in sink._buf[("market_ctx", "hip3")]} == {"xyz:TSLA", "xyz:GOLD", "flx:ABC"}
    assert json.loads((tmp_path / "hip3_dexs.json").read_text())["dexes"][0]["name"] == "xyz"
    hl.dexes["flx"].append(_asset("flx:NEW", 10))                        # a listing appears
    hl.l2_calls.clear()
    hl.flx_broken = False
    asyncio.run(col.cycle())
    assert hl.l2_calls == ["xyz:TSLA", "flx:NEW"]
    asyncio.run(sink.flush())
    df = pd.read_parquet(next((tmp_path / "market_ctx" / "exchange=hip3").rglob("*.parquet")))
    assert abs(df.loc[df.symbol == "xyz:TSLA", "index"].iloc[0] - 10.1) < 1e-9


def test_one_broken_dex_does_not_stop_the_others(tmp_path):
    hl = _HL()
    hl.flx_broken = True
    col = Hip3Collector(hl, ParquetSink(tmp_path), Status(tmp_path / "_s.json"), tmp_path)
    assert asyncio.run(col.cycle()) == 2


def test_first_seen_from_lake_treats_the_first_day_as_old():
    d = 86_400_000
    assert hip3_first_seen({"a": 0 + 5, "b": d // 2, "c": 3 * d}) == {"a": 0, "b": 0, "c": 3 * d}
    assert hip3_first_seen({}) == {}


def test_report_has_a_hip3_section(tmp_path):
    d_ = 86_400_000
    t0 = 1_797_000_000_000 // d_ * d_
    first = t0 + 2 * d_
    uni = [{"ts": t0, "symbol": "xyz:OLD", "day_volume_usd": 1e6, "mark": 1.0, "is_delisted": False,
            "in_universe": True},
           {"ts": first, "symbol": "xyz:NEW", "day_volume_usd": 1e5, "mark": 1.0, "is_delisted": False,
            "in_universe": True}]
    for r in uni:
        dd = tmp_path / "universe" / "exchange=hip3" / f"date={pd.Timestamp(r['ts'], unit='ms'):%Y-%m-%d}"
        dd.mkdir(parents=True, exist_ok=True)
        pd.DataFrame([r]).to_parquet(dd / f"p{r['ts']}.parquet", index=False)
    ctx = pd.DataFrame([{"ts": first + k * 300_000, "symbol": "xyz:NEW", "mark": 1.01 if k < 3 else 1.0,
                         "index": 1.0, "mid": 1.0, "funding_rate": 0.0, "funding_interval_h": 1.0,
                         "open_interest": 1.0, "open_interest_usd": 1e6, "premium": 0.0, "day_volume_usd": 2e6 + k}
                        for k in range(20)])
    dd = tmp_path / "market_ctx" / "exchange=hip3" / f"date={pd.Timestamp(first, unit='ms'):%Y-%m-%d}"
    dd.mkdir(parents=True)
    ctx.to_parquet(dd / "p.parquet", index=False)
    df = NL.run(now_ms=first + 3_600_000, data_dir=tmp_path, out=tmp_path / "r.md")
    r = df.iloc[0]
    assert r["venue"] == "hip3" and r["div_longest_run_min"] == 15 and r["volume_usd"] == 2e6 + 12        # last sample at listing + 60 min (the window end)
    text = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "## HIP-3 builder dexes" in text and "| xyz:NEW |" in text and "## Main HL perp dex" in text
