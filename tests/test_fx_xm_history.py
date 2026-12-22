"""XM's own bars as the FX history where Dukascopy has none (fx/xm_history.py; design review C, human decision
2026-12-19): the per-symbol cache from fx_bars, its incremental refresh, and FxHistory's fallback and research cut."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from botterter.fx import xm_history as X
from botterter.fx.history import FxHistory
from test_fx_gate import H, _cfg, _duka, utc


def _write(data_dir: Path, date: str, name: str, rows: list[tuple]) -> None:
    d = data_dir / "fx_bars" / "exchange=xm_std_demo" / f"date={date}"
    d.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows, columns=["ts", "symbol", "tf", "open", "high", "low", "close", "tick_volume", "spread"]
                 ).assign(real_volume=0).to_parquet(d / name, index=False)


def _bars(data_dir: Path, start: str, days: int, sym="USDJPY", px=150.0) -> None:
    for i, day in enumerate(pd.date_range(start, periods=days, freq="D")):
        ms = int(day.value // 1_000_000)
        h1 = [(ms + h * H, sym, "H1", px + i, px + i + 1, px + i - 1, px + i + h / 100, 10, 12) for h in range(24)]
        d1 = [(ms - 2 * H, sym, "D1", px + i, px + i + 1, px + i - 1, px + i + 0.23, 240, 12)]
        other = [(ms, "EURUSD", "H1", 1.1, 1.1, 1.1, 1.1, 1, 1), (ms, sym, "M1", 1, 1, 1, 1, 1, 1)]
        _write(data_dir, day.strftime("%Y-%m-%d"), "part-1.parquet", h1 + d1 + other)


def test_build_keeps_wanted_rows_newest_file_wins_and_refreshes_incrementally(tmp_path):
    data = tmp_path / "data"
    _bars(data, "2026-03-02", 10)
    _write(data, "2026-03-04", "part-2.parquet", [(utc(2026, 3, 4, 5), "USDJPY", "H1", 1, 1, 1, 999.0, 1, 1)])
    r = X.build(data, "xm_std_demo", ["USDJPY"])
    assert r["date_folders"] == 10 and r["files_written"] == 2
    h1 = X.load(data, "xm_std_demo", "H1", "USDJPY")
    assert len(h1) == 240 and h1["ts"].is_monotonic_increasing
    assert h1.loc[h1["ts"] == utc(2026, 3, 4, 5), "close"].item() == 999.0           # the later file wins
    assert len(X.load(data, "xm_std_demo", "D1", "USDJPY")) == 10
    assert not X.path(data, "xm_std_demo", "H1", "EURUSD").exists()                  # not asked for
    _bars(data, "2026-03-12", 2)
    r2 = X.build(data, "xm_std_demo", ["USDJPY"])
    assert r2["date_folders"] == X.OVERLAP_DAYS + 3                 # since the last date - 3 days: 03-08 .. 03-13
    assert len(X.load(data, "xm_std_demo", "H1", "USDJPY")) == 288
    r3 = X.build(data, "xm_std_demo", ["USDJPY", "EURUSD"])                           # a new symbol: full read
    assert r3["date_folders"] == 12 and len(X.load(data, "xm_std_demo", "H1", "EURUSD")) == 12
    assert X.xm_name("XAUUSD") == "GOLD" and X.xm_name("EURUSD") == "EURUSD"
    assert "GOLD" in X.default_symbols({"dukascopy": {"instruments": {"XAUUSD": 1000}}})


def test_history_falls_back_to_xm_and_says_so(tmp_path):
    cfg = _cfg(tmp_path)
    data = tmp_path / "data"
    _duka(data, "EURUSD", "2026-03-02", "2026-03-14", seed=1)
    _bars(data, "2026-03-02", 12)
    X.build(data, "xm_std_demo", ["USDJPY"])
    hist = FxHistory.load(cfg, data, respect_cutoff=False)
    hist._point = {"USDJPY": 0.001}
    h1 = hist.symbol_bars("USDJPY", "H1")
    assert len(h1) == 288 and h1["spread_price"].iloc[0] == pytest.approx(0.012)
    assert hist.sources[("USDJPY", "H1")] == "xm:xm_std_demo:USDJPY"
    assert len(hist.symbol_bars("EURUSD", "H1")) and hist.sources[("EURUSD", "H1")] == "dukascopy"
    d1 = hist.symbol_bars("USDJPY", "D1")                                             # XM's own D1, not resampled
    assert len(d1) == 12 and d1["close"].iloc[0] == pytest.approx(150.23)
    assert hist.missing(["USDJPY", "GBPUSD"], "H4") == ["GBPUSD"]
    cut = FxHistory(cfg, hist.con, data_dir=data, end_ms=utc(2026, 3, 6))             # research sessions' cut
    assert cut.symbol_bars("USDJPY", "H1")["ts"].max() == utc(2026, 3, 6)         # ts <= cut, like the views
    assert FxHistory(cfg, hist.con).missing(["USDJPY"], "H1") == ["USDJPY"]           # no data_dir: no fallback


def test_a_stalled_dukascopy_download_gives_way_to_longer_xm_history(tmp_path):
    cfg = _cfg(tmp_path)
    data = tmp_path / "data"
    _bars(data, "2024-01-01", 500, sym="EURUSD", px=1.0)         # XM: 500 days
    _duka(data, "EURUSD", "2025-04-01", "2025-05-01", seed=1)      # Dukascopy: one month, > 1 year later
    X.build(data, "xm_std_demo", ["EURUSD"])
    hist = FxHistory.load(cfg, data, respect_cutoff=False)
    assert len(hist.symbol_bars("EURUSD", "H1")) == 500 * 24
    assert hist.sources[("EURUSD", "H1")] == "xm:xm_std_demo:EURUSD"
    _duka(data, "EURUSD", "2023-12-01", "2024-03-01", seed=2)      # Dukascopy earlier than XM: Dukascopy stays
    hist = FxHistory.load(cfg, data, respect_cutoff=False)
    hist.symbol_bars("EURUSD", "H1")
    assert hist.sources[("EURUSD", "H1")] == "dukascopy"


def test_an_early_dukascopy_fragment_gives_way_to_longer_xm_history(tmp_path):
    """auto-fix 2026-12-20: a Dukascopy fragment that starts BEFORE XM but covers two months (EURUSD 2015-01 ..
    2015-02) kept the history at 41 D1 bars; the covered span decides, not the start."""
    cfg = _cfg(tmp_path)
    data = tmp_path / "data"
    _bars(data, "2024-01-01", 500, sym="EURUSD", px=1.0)         # XM: 500 days
    _duka(data, "EURUSD", "2023-10-01", "2023-11-01", seed=1)      # Dukascopy: one month, before XM
    X.build(data, "xm_std_demo", ["EURUSD"])
    hist = FxHistory.load(cfg, data, respect_cutoff=False)
    assert len(hist.symbol_bars("EURUSD", "H1")) == 500 * 24
    assert hist.sources[("EURUSD", "H1")] == "xm:xm_std_demo:EURUSD"
    assert len(hist.symbol_bars("EURUSD", "D1")) == 500                               # XM's own D1


def test_xm_spread_point_ignores_the_research_cut(tmp_path, monkeypatch):
    """auto-fix 2026-12-20: research sessions' fx_symbols view is cut at the holdout and was empty (collected since
    2026-12-18), so every XM bar had spread 0 there. The point is a spec: read it without the cut."""
    cfg = _cfg(tmp_path)
    data = tmp_path / "data"
    _bars(data, "2026-03-02", 12)
    X.build(data, "xm_std_demo", ["USDJPY"])
    spec = data / "fx_symbols" / "exchange=xm_std_demo" / "date=2026-03-20"
    spec.mkdir(parents=True)
    pd.DataFrame({"ts": [utc(2026, 3, 20), utc(2026, 3, 20)], "symbol": ["USDJPY", "EURUSD"],
                  "point": [0.001, 0.00001]}).to_parquet(spec / "part-1.parquet", index=False)
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", str(utc(2026, 3, 10)))         # specs after the cut
    monkeypatch.setenv("BOTTERTER_BULK_CUTOFF_MS", str(utc(2026, 3, 10)))
    hist = FxHistory.load(cfg, data, respect_cutoff=True)
    assert hist.con.execute("select count(*) from fx_symbols").fetchone()[0] == 0     # the cut view: nothing
    h1 = hist.symbol_bars("USDJPY", "H1")
    assert len(h1) and h1["spread_price"].iloc[0] == pytest.approx(0.012)            # 12 points x 0.001


def test_latest_specs_ignore_the_research_cut_but_hide_prices(tmp_path, monkeypatch):
    """auto-fix 2026-12-20: the cut view left latest_specs empty in research sessions, so `fx backtest --dry-run`
    charged no swaps ("fx_symbols missing"). Specs and swaps are read without the cut; the price columns stay NULL."""
    cfg = _cfg(tmp_path)
    data = tmp_path / "data"
    spec = data / "fx_symbols" / "exchange=xm_std_demo" / "date=2026-03-20"
    spec.mkdir(parents=True)
    pd.DataFrame({"ts": [utc(2026, 3, 19), utc(2026, 3, 20)], "symbol": ["US500Cash", "US500Cash"],
                  "swap_mode": [3, 3], "swap_long": [-1.0, -1.31], "swap_short": [0.2, 0.23],
                  "price": [6800.0, 6810.0], "notional_1lot": [6800.0, 6810.0]}
                 ).to_parquet(spec / "part-1.parquet", index=False)
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", str(utc(2026, 3, 10)))         # specs after the cut
    monkeypatch.setenv("BOTTERTER_BULK_CUTOFF_MS", str(utc(2026, 3, 10)))
    s = FxHistory.load(cfg, data, respect_cutoff=True).latest_specs("xm_std_demo")
    assert list(s.index) == ["US500Cash"] and s.loc["US500Cash", "swap_long"] == -1.31     # the newest row
    assert pd.isna(s.loc["US500Cash", "price"]) and pd.isna(s.loc["US500Cash", "notional_1lot"])
    g = FxHistory.load(cfg, data, respect_cutoff=False).latest_specs("xm_std_demo")      # the gate: prices kept
    assert g.loc["US500Cash", "price"] == 6810.0


def test_btcusd_history_starts_after_the_price_source_change(tmp_path):
    """auto-fix 2026-12-23: XM's BTCUSD jumps +426 % from 2014-02-24 to 2014-03-02 22:00 UTC (another price source)."""
    data = tmp_path / "data"
    ts = [utc(2014, 2, 20, 22), utc(2014, 2, 24, 22), utc(2014, 3, 2, 22), utc(2014, 3, 3, 22)]
    closes = [109.47, 127.70, 671.60, 666.15]
    for sym in ("BTCUSD", "EURUSD"):
        p = X.path(data, "xm_std_demo", "D1", sym)
        p.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"ts": ts, "open": closes, "high": closes, "low": closes, "close": closes, "tick_volume": 1,
                      "spread": 0}).to_parquet(p, index=False)
    d = X.load(data, "xm_std_demo", "D1", "BTCUSD")
    assert d["ts"].tolist() == ts[2:] and d.index.tolist() == [0, 1]
    assert X.load(data, "xm_std_demo", "D1", "BTCUSD", end_ms=ts[2])["close"].tolist() == [671.60]
    assert X.load(data, "xm_std_demo", "D1", "EURUSD")["close"].tolist() == closes      # others untouched
