"""New-listing monitor (2026-12-15): report of a listing's first days, and the collector keeping new listings."""
import asyncio

import pandas as pd

from botterter.collectors.universe import Universe, refresh_universe
from botterter.discovery import new_listings as NL

DAY = 86_400_000
T0 = 1_797_000_000_000 // DAY * DAY


def _write(tmp_path, dataset, df, date):
    d = tmp_path / dataset / "exchange=hyperliquid" / f"date={date}"
    d.mkdir(parents=True, exist_ok=True)
    df.to_parquet(d / f"part-{len(list(d.iterdir()))}.parquet", index=False)


def _date(ts):
    return pd.Timestamp(ts, unit="ms", tz="UTC").strftime("%Y-%m-%d")


def test_report_rows_per_listing_day(tmp_path):
    first = T0 + 2 * DAY + 3_600_000
    uni = [{"ts": T0 + h * 3_600_000, "symbol": "BTC", "day_volume_usd": 1e9, "mark": 1.0, "is_delisted": False,
            "in_universe": True} for h in range(0, 24 * 4)]
    uni += [{"ts": first + h * 3_600_000, "symbol": "NEW", "day_volume_usd": 1e5, "mark": 1.0, "is_delisted": False,
             "in_universe": True} for h in range(0, 30)]
    u = pd.DataFrame(uni)
    for dt, g in u.groupby(u["ts"].map(_date)):
        _write(tmp_path, "universe", g, dt)
    # 2 hours of market_ctx after listing: mark 30 bps above oracle in the first 10 minutes, then 1 bp
    ctx = pd.DataFrame([{"ts": first + m * 60_000, "symbol": "NEW", "mark": 1.003 if m < 10 else 1.0001,
                         "index": 1.0, "mid": 1.0, "funding_rate": 0.0002, "funding_interval_h": 1.0,
                         "open_interest": 1.0, "open_interest_usd": 2e6, "premium": 0.0, "day_volume_usd": 1e5}
                        for m in range(120)])
    _write(tmp_path, "market_ctx", ctx, _date(first))
    l2 = pd.DataFrame([{"ts": first + k * 300_000, "symbol": "NEW", "side": s, "level": 0,
                        "px": 1.001 if s == "ask" else 0.999, "sz": 10.0, "n": 1} for k in range(10)
                       for s in ("bid", "ask")])
    _write(tmp_path, "l2", l2, _date(first))
    now = first + DAY + 6 * 3_600_000
    df = NL.run(days=7, now_ms=now, data_dir=tmp_path, out=tmp_path / "r.md")
    assert list(df["day"]) == [1, 2] and list(df["partial"]) == [False, True]
    d1 = df.iloc[0]
    assert abs(d1["div_share_above_cost"] - 10 / 120) < 1e-9 and d1["div_longest_run_min"] == 10
    assert abs(d1["spread_med_bps"] - (1.001 / 0.999 - 1) * 1e4) < 1e-6
    assert abs(d1["funding_max_abs_bp_h"] - 2.0) < 1e-9
    text = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "| NEW |" in text and "BTC" not in text.split("|---|")[-1]      # BTC was there from the start


def test_delisted_slot_is_not_a_listing(tmp_path, monkeypatch):
    """2026-12-20 auto-fix: HIP-3 halted slots (isDelisted from the first snapshot: no book, mark = oracle, zero
    OI / volume) were reported as new listings with all-zero rows; a slot that goes live counts from then."""
    uni = [{"ts": T0 + h * 3_600_000, "symbol": "BTC", "day_volume_usd": 1e9, "mark": 1.0, "is_delisted": False,
            "in_universe": True} for h in range(0, 24 * 6)]
    slot, live = T0 + 2 * DAY, T0 + 4 * DAY
    uni += [{"ts": slot + h * 3_600_000, "symbol": "xyz:SLOT", "day_volume_usd": 0.0, "mark": 5.0,
             "is_delisted": True, "in_universe": False} for h in range(0, 24 * 3)]
    uni += [{"ts": slot + h * 3_600_000, "symbol": "xyz:LATE", "day_volume_usd": 0.0, "mark": 5.0,
             "is_delisted": slot + h * 3_600_000 < live, "in_universe": False} for h in range(0, 24 * 3)]
    u = pd.DataFrame(uni)
    for dt, g in u.groupby(u["ts"].map(_date)):
        _write(tmp_path, "universe", g, dt)
    import duckdb
    monkeypatch.delenv("BOTTERTER_RESEARCH_CUTOFF_MS", raising=False)
    con = duckdb.connect()
    lst = NL.listings(con, tmp_path, T0 + 6 * DAY, 120)
    assert list(lst["symbol"]) == ["xyz:LATE"] and int(lst["first_ts"].iloc[0]) == live


class _HL:
    name = "hyperliquid"

    def __init__(self, assets):
        self.assets = assets

    async def meta_and_ctxs(self):
        return self.assets


def _asset(sym, vol):
    return {"symbol": sym, "dayNtlVlm": vol, "markPx": "1.0", "isDelisted": False}


def test_new_listing_is_collected_below_the_volume_floor():
    u = Universe()
    hl = _HL([_asset("BTC", 1e9), _asset("OLDTHIN", 1e3)])
    asyncio.run(refresh_universe(u, hl, [], 5e5, 0, 20, 0.05, new_listing_days=7))
    assert u.coins == ["BTC"]                               # first refresh: everything counts as already listed
    hl.assets.append(_asset("NEW", 1e3))
    asyncio.run(refresh_universe(u, hl, [], 5e5, 0, 20, 0.05, new_listing_days=7))
    assert u.coins == ["BTC", "NEW"] and "OLDTHIN" in u.inactive
    asyncio.run(refresh_universe(u, hl, [], 5e5, 0, 20, 0.05, new_listing_days=0))
    assert u.coins == ["BTC"]                               # switched off
