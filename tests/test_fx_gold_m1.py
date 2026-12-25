"""XM's GOLD# M1 bars for Python research (fx/gold/m1.py, 2026-12-20)."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone

import pandas as pd

from botterter.fx.gold import m1
from botterter.fx.servertime import utc_to_server_s


def _ms(s):
    return int(pd.Timestamp(s, tz="UTC").value // 1_000_000)


class FakeLauncher:
    def __init__(self, running=False, free=10_000.0):
        self._running, self._free = running, free

    def running(self, terminal):
        return self._running

    def free_mb(self):
        return self._free


class FakeSession:
    """Every weekday minute 00:00-23:00 UTC of the asked range (server-clock seconds back)."""
    calls: list = []

    def __init__(self, terminal):
        self.terminal = terminal

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def rates(self, symbol, from_s, to_s):
        FakeSession.calls.append((symbol, from_s, to_s))
        rule = "ny_close"
        f = pd.Timestamp(from_s, unit="s", tz="UTC")
        out = []
        # walk UTC minutes through the range; server seconds = utc_to_server_s(utc)
        start = _ms("2000-01-01")
        t = start
        lo, hi = from_s, to_s
        day = pd.Timestamp(lo - 4 * 3600, unit="s", tz="UTC").normalize()
        end = pd.Timestamp(hi + 4 * 3600, unit="s", tz="UTC")
        while day <= end:
            if day.weekday() < 5:
                for i in range(0, 23 * 60, 1):
                    u = int(day.value // 1_000_000) + i * 60_000
                    s = utc_to_server_s(u, rule)
                    if lo <= s <= hi:
                        out.append({"time": s, "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5,
                                    "tick_volume": 10, "spread": 20, "real_volume": 0})
            day += pd.Timedelta(days=1)
        return out


def _cfg(tmp_path):
    term = tmp_path / "terminal64.exe"
    term.write_text("x")
    g = {"symbol": "GOLD#", "tester": {"terminal": str(term), "history_from": "2026-09-01", "timeout_min": 1,
                                        "min_free_mb": 3000}}
    return {"server_time": "ny_close"}, g


def test_months_are_fetched_marked_done_and_skipped_until_tomorrow(tmp_path):
    cfg, g = _cfg(tmp_path)
    now = _ms("2026-11-20 12:00")
    FakeSession.calls = []
    out = m1.update(cfg, g, data_dir=tmp_path / "data", root=tmp_path, now_ms=now, opener=FakeSession,
                    launcher=FakeLauncher())
    assert "3 month(s) read" in out and "2 month(s) complete" in out, out
    sep = pd.read_parquet(m1.month_path(tmp_path / "data", date(2026, 9, 1)))
    assert list(sep.columns) == m1.COLS and sep["symbol"].iloc[0] == "GOLD#"
    assert sep["ts"].min() >= _ms("2026-09-01") and sep["ts"].max() < _ms("2026-10-01")
    assert sep["ts"].is_monotonic_increasing and not sep["ts"].duplicated().any()
    nov = pd.read_parquet(m1.month_path(tmp_path / "data", date(2026, 11, 1)))
    assert nov["ts"].max() + 60_000 <= now                      # no bar still forming
    st = json.loads((tmp_path / "data" / m1.DIR / "_state.json").read_text())
    assert st["done"] == ["2026-09-01", "2026-10-01"] and st["day"] == "2026-11-20"
    assert m1.update(cfg, g, data_dir=tmp_path / "data", root=tmp_path, now_ms=now + 3600_000, opener=FakeSession,
                     launcher=FakeLauncher()) == "m1 bars: done today"
    FakeSession.calls = []
    out = m1.update(cfg, g, data_dir=tmp_path / "data", root=tmp_path, now_ms=_ms("2026-11-21 12:00"),
                    opener=FakeSession, launcher=FakeLauncher())
    assert len(FakeSession.calls) == 2, out                     # the previous and the current month only


def test_nothing_starts_while_the_tester_is_open_busy_or_memory_is_short(tmp_path):
    cfg, g = _cfg(tmp_path)
    now = _ms("2026-11-20 12:00")
    kw = dict(data_dir=tmp_path / "data", root=tmp_path, now_ms=now, opener=FakeSession)
    assert "is open" in m1.update(cfg, g, launcher=FakeLauncher(running=True), **kw)
    assert "memory free" in m1.update(cfg, g, launcher=FakeLauncher(free=500), **kw)
    from botterter.fx.gold.settings import paths
    from botterter.fx.gold.tester import TesterLock
    lock = TesterLock(paths(tmp_path).tester_lock, 3600)
    assert lock.acquire(0)
    try:
        assert "busy" in m1.update(cfg, g, launcher=FakeLauncher(), **kw)
    finally:
        lock.release()
    assert not (tmp_path / "data" / m1.DIR / "_state.json").exists()


def test_a_terminal_error_is_reported_and_retried_next_run(tmp_path):
    cfg, g = _cfg(tmp_path)

    class Broken(FakeSession):
        def __enter__(self):
            raise RuntimeError("no answer")

    out = m1.update(cfg, g, data_dir=tmp_path / "data", root=tmp_path, now_ms=_ms("2026-11-20 12:00"), opener=Broken,
                    launcher=FakeLauncher())
    assert "not read" in out and "no answer" in out
    assert not (tmp_path / "data" / m1.DIR / "_state.json").exists()


def test_the_view_is_cut_like_the_bulk_data_and_to_the_holdout_in_gold_runs(tmp_path, monkeypatch):
    from botterter.data.query import GOLD_CUTOFF_ENV, connect

    d = tmp_path / m1.DIR
    d.mkdir()
    pd.DataFrame({"ts": [_ms("2025-06-01"), _ms("2026-03-01"), _ms("2026-08-01")], "symbol": "GOLD#",
                  "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "tick_volume": 1, "spread": 20}
                 ).to_parquet(d / "2026-01.parquet", index=False)
    (d / "_state.json").write_text("{}")
    monkeypatch.delenv("BOTTERTER_RESEARCH_CUTOFF_MS", raising=False)
    monkeypatch.setenv("BOTTERTER_BULK_CUTOFF_MS", str(_ms("2025-12-20")))
    monkeypatch.delenv(GOLD_CUTOFF_ENV, raising=False)
    assert connect(tmp_path).execute("select count(*) from fx_gold_m1").fetchone()[0] == 1
    monkeypatch.setenv(GOLD_CUTOFF_ENV, str(_ms("2026-07-13") - 3 * 3_600_000))
    assert connect(tmp_path).execute("select count(*) from fx_gold_m1").fetchone()[0] == 2
    monkeypatch.delenv("BOTTERTER_BULK_CUTOFF_MS")
    monkeypatch.delenv(GOLD_CUTOFF_ENV)
    assert connect(tmp_path).execute("select count(*) from fx_gold_m1").fetchone()[0] == 3


def test_expected_bars_counts_weekdays():
    assert m1.expected_bars(date(2026, 9, 1), date(2026, 12, 1)) == int(22 * 1380 * 0.7)
    assert m1.expected_bars(date(2026, 11, 1), date(2026, 11, 20)) == int(14 * 1380 * 0.7)


def test_profile_reads_xm_gold_m1_when_dukascopy_has_no_xauusd(tmp_path):
    """auto-fix 2026-12-21: `fx gold profile` read fx_duka only and wrote "no data" next to XM's GOLD# bars."""
    from botterter.data.query import connect
    from botterter.fx.gold import profile

    ts = [_ms("2026-03-02 14:00") + i * 60_000 for i in range(600)]
    bars = pd.DataFrame({"ts": ts, "symbol": "GOLD#", "open": 2000.0, "high": 2001.0, "low": 1999.5, "close": 2000.5,
                         "tick_volume": 10, "spread": 20})
    (tmp_path / "data" / m1.DIR).mkdir(parents=True)
    bars.to_parquet(m1.month_path(tmp_path / "data", date(2026, 3, 1)), index=False)
    con = connect(data_dir=tmp_path / "data", respect_cutoff=False)

    got = profile.load_m1(con, 3.0, _ms("2026-03-03 14:00"))
    assert len(got) == 600 and got.attrs["source"] == "xm"
    assert abs(float(got["a"].iloc[0] - got["c"].iloc[0]) - 0.20) < 1e-9          # 20 points = 0.20 USD

    class Hist:
        def __init__(self, con):
            self.con = con

        def calendar(self):
            return pd.DataFrame()

    g = {"symbol": "GOLD#", "holdout_days": 90, "history": {}}
    out = profile.build({"server_time": "ny_close"}, g, root=tmp_path, hist=Hist(con))
    text = out.read_text(encoding="utf-8")
    assert "データがありません" not in text and "fx_gold_m1" in text and "600 本" in text
    assert "| 0.2 |" in text                                                         # spread_med per hour
