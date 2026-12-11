"""new_listing: listing time comes from the all-asset universe snapshots, not from the first collected candle."""
import pandas as pd

from botterter.scanners.base import DAY, HOUR, ScanContext
from botterter.scanners.market import NewListing

NOW = 1_797_000_000_000
CFG = {"lookback_days": 7}


def _write(tmp_path, dataset, df, day="2026-12-11"):
    d = tmp_path / dataset / "exchange=hyperliquid" / f"date={day}"
    d.mkdir(parents=True, exist_ok=True)
    df.to_parquet(d / f"part-{len(list(d.iterdir()))}.parquet", index=False)


def test_only_coins_absent_from_the_first_snapshot_day_are_new(tmp_path):
    start = NOW - 5 * DAY
    rows = [{"ts": start + k * HOUR, "symbol": s, "day_volume_usd": 1e6, "mark": 1.0, "is_delisted": False,
             "in_universe": True} for k in range(0, 120) for s in ("OLD", "CAKE")]
    rows += [{"ts": start + k * HOUR, "symbol": "NEWC", "day_volume_usd": 1e6, "mark": 1.0, "is_delisted": False,
              "in_universe": True} for k in range(72, 120)]                   # appears 3 days in
    u = pd.DataFrame(rows)
    for day, g in u.groupby(pd.to_datetime(u["ts"], unit="ms", utc=True).dt.strftime("%Y-%m-%d")):
        _write(tmp_path, "universe", g, day)
    # CAKE's first collected candle is recent (backfill), which used to make it a "new listing"
    c = pd.DataFrame([{"ts": NOW - 2 * DAY + k * HOUR, "symbol": s, "open": 1.0, "high": 1.0, "low": 1.0,
                       "close": 1.0, "volume": 1000.0} for k in range(40) for s in ("CAKE", "NEWC")])
    for day, g in c.groupby(pd.to_datetime(c["ts"], unit="ms", utc=True).dt.strftime("%Y-%m-%d")):
        _write(tmp_path, "candles_1h", g, day)
    hits = NewListing(CFG).scan(ScanContext(tmp_path, NOW))
    assert [h.symbol for h in hits] == ["NEWC"]
    assert 1.9 < hits[0].metrics["age_days"] < 2.1 and hits[0].metrics["usd_since_listing"] > 0


def test_no_universe_history_no_hits(tmp_path):
    assert NewListing(CFG).scan(ScanContext(tmp_path, NOW)) == []
