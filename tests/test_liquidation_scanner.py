"""liq_cluster / liq_cluster_cleared: top-100 accounts' liquidation notional near the mark (H1b, 2026-12-15)."""
from datetime import datetime, timezone

import pandas as pd

from botterter.scanners.base import ScanContext
from botterter.scanners.liquidation import LiqCluster, LiqClusterCleared, complete_round

NOW = int(datetime(2026, 12, 15, 12, 5, tzinfo=timezone.utc).timestamp() * 1000)
R = 15 * 60_000
CFG = {"band": 0.01, "min_usd": 250_000, "min_density": 0.25}
CFG_CLR = {**CFG, "lookback_rounds": 4, "min_drop": 0.5}
DATE = "date=2026-12-15"


def _write(tmp_path, dataset, df):
    d = tmp_path / dataset / "exchange=hyperliquid" / DATE
    d.mkdir(parents=True, exist_ok=True)
    df.to_parquet(d / f"part-{len(list(d.iterdir()))}.parquet", index=False)


def _positions(tmp_path, rows):
    _write(tmp_path, "positions", pd.DataFrame(rows, columns=["ts", "address", "symbol", "szi", "entry_px",
                                                              "position_value", "liquidation_px", "leverage",
                                                              "unrealized_pnl", "account_value"]))


def _filler(ts, n=20):
    """Other accounts (far from liquidation) so every round looks complete."""
    return [[ts, f"0xf{i}", "BTC", 1.0, 100.0, 100.0, 10.0, 2.0, 0.0, 1e6] for i in range(n)]


def _candles(tmp_path, closes, sym="AAA", usd_per_min=50_000.0):
    """1m bars ending at NOW (closes oldest first); volume set so each minute trades usd_per_min."""
    n = len(closes)
    rows = [[NOW - (n - k) * 60_000, sym, c, c, c, c, usd_per_min / c, 10, ] for k, c in enumerate(closes)]
    _write(tmp_path, "candles", pd.DataFrame(rows, columns=["ts", "symbol", "open", "high", "low", "close",
                                                            "volume", "trades"]))


def _ctx(tmp_path, mark, sym="AAA"):
    _write(tmp_path, "market_ctx", pd.DataFrame([{
        "ts": NOW - 30_000, "symbol": sym, "mark": mark, "index": mark, "mid": mark, "funding_rate": 0.0,
        "funding_interval_h": 1.0, "open_interest": 1.0, "open_interest_usd": 1.0, "premium": 0.0,
        "day_volume_usd": 1e8}]))


def test_dense_short_liquidations_above_mark_are_a_follow_up_hit(tmp_path):
    ts = NOW - R // 2
    # bars 10:05-12:04 -> hourly sums 55 / 60 / 5 min, median 2.75M; 1.206M of shorts liquidate at 100.5
    _positions(tmp_path, _filler(ts) + [[ts, "0xa", "AAA", -12_000.0, 99.0, 1.2e6, 100.5, 20.0, 0.0, 1e5],
                                        [ts, "0xb", "AAA", 50.0, 101.0, 5e3, 50.0, 2.0, 0.0, 1e5]])
    _candles(tmp_path, [100.0] * 120)
    _ctx(tmp_path, 100.0)
    hits = LiqCluster(CFG).scan(ScanContext(tmp_path, NOW))
    assert len(hits) == 1 and hits[0].direction == 1
    assert abs(hits[0].metrics["density"] - 1.206 / 2.75) < 1e-3 and hits[0].metrics["n_accounts"] == 1


def test_far_or_small_clusters_are_not_hits(tmp_path):
    ts = NOW - R // 2
    _positions(tmp_path, _filler(ts) + [[ts, "0xa", "AAA", -12_000.0, 99.0, 1.2e6, 102.0, 20.0, 0.0, 1e5],  # 2 % away
                                        [ts, "0xb", "AAA", 1_000.0, 101.0, 1e5, 99.5, 20.0, 0.0, 1e5]])    # 100k only
    _candles(tmp_path, [100.0] * 120)
    _ctx(tmp_path, 100.0)
    assert LiqCluster(CFG).scan(ScanContext(tmp_path, NOW)) == []


def test_incomplete_newest_round_is_ignored():
    pos = pd.DataFrame({"round": [1] * 20 + [2] * 20 + [3] * 5, "address": [f"a{i}" for i in range(20)] * 2
                        + [f"a{i}" for i in range(5)]})
    assert complete_round(pos) == 2


def test_cleared_cluster_needs_touch_and_drop_and_ignores_unpolled_accounts(tmp_path):
    t_prev, t_now = NOW - 4 * R - R // 2, NOW - R // 2
    rows = _filler(t_prev) + _filler(t_now)
    # an hour ago: longs of 0xa liquidate at 99.5 (1.2M) and of 0xgone at 99.6 (1.2M); price was 100
    rows += [[t_prev, "0xa", "AAA", 12_060.0, 101.0, 1.2e6, 99.5, 20.0, 0.0, 1e5],
             [t_prev, "0xgone", "AAA", 12_048.0, 101.0, 1.2e6, 99.6, 20.0, 0.0, 1e5]]
    rows += [[t_now, "0xa", "BTC", 0.1, 100.0, 10.0, 1.0, 1.0, 0.0, 1e5]]   # 0xa polled now, its AAA long is gone
    _positions(tmp_path, rows)
    _candles(tmp_path, [100.0] * 60 + [99.4] * 30 + [99.0] * 30)            # price went through 99.5
    hits = LiqClusterCleared(CFG_CLR).scan(ScanContext(tmp_path, NOW))
    assert len(hits) == 1 and hits[0].direction == -1
    assert abs(hits[0].metrics["liq_usd"] - 12_060 * 99.5) < 1        # 0xgone (not polled now) is not counted


def test_cluster_not_reached_is_not_cleared(tmp_path):
    t_prev, t_now = NOW - 4 * R - R // 2, NOW - R // 2
    rows = _filler(t_prev) + _filler(t_now)
    rows += [[t_prev, "0xa", "AAA", 12_060.0, 101.0, 1.2e6, 99.5, 20.0, 0.0, 1e5],
             [t_now, "0xa", "BTC", 0.1, 100.0, 10.0, 1.0, 1.0, 0.0, 1e5]]
    _positions(tmp_path, rows)
    _candles(tmp_path, [100.0] * 120)
    assert LiqClusterCleared(CFG_CLR).scan(ScanContext(tmp_path, NOW)) == []
