"""twap_flow scanner: running one-sided zero-hash taker flow that is large vs the coin's volume."""
from datetime import datetime, timezone

import pandas as pd

from botterter.scanners.base import ScanContext
from botterter.scanners.wallet import ZERO_HASH, TwapFlow

CFG = {"window_minutes": 15, "min_active_minutes": 8, "min_one_sided": 0.9, "max_idle_minutes": 3,
       "min_usd": 100_000, "min_share": 0.05}
NOW = int(datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc).timestamp() * 1000)


def _write(tmp_path, rows):
    df = pd.DataFrame(rows, columns=["ts", "symbol", "side", "px", "sz", "tid", "hash", "buyer", "seller"])
    d = tmp_path / "trades" / "exchange=hyperliquid" / "date=2026-12-11"
    d.mkdir(parents=True)
    df.to_parquet(d / "part-1.parquet", index=False)


def _twap(addr, side, start_min, end_min, usd_per_slice, sym="HYPE", h=ZERO_HASH):
    rows = []
    for k, s in enumerate(range(start_min * 60, end_min * 60, 30)):        # one slice every 30 s
        ts = NOW - 15 * 60_000 + s * 1000
        buyer, seller = (addr, "0xmaker") if side == "B" else ("0xmaker", addr)
        tid = hash((addr, side, sym, k)) & 0x7FFFFFFF                      # the lake de-duplicates by tid
        rows.append([ts, sym, side, 10.0, usd_per_slice / 10.0, tid, h, buyer, seller])
    return rows


def _noise(sym="HYPE", usd=1_000_000):
    return [[NOW - 60_000 * m, sym, "B" if m % 2 else "A", 10.0, usd / 15 / 10.0, 9000 + m, "0xabc", "0xa", "0xb"]
            for m in range(15)]


def test_running_twap_is_a_hit_with_its_side(tmp_path):
    _write(tmp_path, _twap("0xtwap", "A", 0, 15, 10_000) + _noise())
    hits = TwapFlow(CFG).scan(ScanContext(tmp_path, NOW))
    assert len(hits) == 1 and hits[0].symbol == "HYPE" and hits[0].direction == -1
    assert 0.2 < hits[0].metrics["share"] < 0.3                       # 300k of 1.3M


def test_finished_signed_short_or_mixed_flow_is_not_a_hit(tmp_path):
    rows = (_twap("0xold", "B", 0, 9, 30_000, sym="A1")                 # stopped 6 min ago
            + _twap("0xshort", "B", 13, 15, 100_000, sym="A2")          # only 2 active minutes
            + _twap("0xmix", "B", 0, 15, 10_000, sym="A3") + _twap("0xmix", "A", 0, 15, 9_000, sym="A3")
            + _twap("0xsigned", "B", 0, 15, 10_000, sym="A4", h="0xdeadbeef"))   # signed orders, not TWAP
    _write(tmp_path, rows)
    assert TwapFlow(CFG).scan(ScanContext(tmp_path, NOW)) == []


def test_small_vs_coin_volume_is_not_a_hit(tmp_path):
    _write(tmp_path, _twap("0xtwap", "B", 0, 15, 4_000) + _noise(usd=50_000_000))   # 120k of 50M = 0.2%
    assert TwapFlow(CFG).scan(ScanContext(tmp_path, NOW)) == []
