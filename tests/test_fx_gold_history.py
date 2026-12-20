"""Plan 1 of the GOLD EA lane (human decision 2026-12-20): Dukascopy XAUUSD real ticks -> a tester custom symbol for
the walk-forward, XM's own real ticks (GOLD) for the holdout; research tests see the custom symbol only."""
from __future__ import annotations

import io
import json
import lzma
import struct
from datetime import date, datetime, timezone
from urllib.error import URLError

import numpy as np
import pandas as pd
import pytest

from gold_helpers import FakeLauncher, gold_cfg, make_root, synthetic_trades, write_module

from botterter.fx.dukascopy import Fetcher
from botterter.fx.gold import gate as G
from botterter.fx.gold import history as H
from botterter.fx.gold import tester as T
from botterter.fx.gold.mql import load_module
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import paths


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


@pytest.fixture(autouse=True)
def no_research_env(monkeypatch):
    for k in ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_BULK_CUTOFF_MS", G.RUN_ENV):
        monkeypatch.delenv(k, raising=False)


def _hist(tmp_path, root, frm="2026-06-29", xm="2026-07-06", **kw):
    h = {"source": "dukascopy", "from": frm, "xm_real_from": xm, "sleep_s": 0, "import_min_days": 1,
         "prehistory_days": 0, **kw}
    return gold_cfg(tmp_path, root, gold={"history": h})


def _bi5(day: date, hour: int, n: int = 5) -> bytes:
    base = 2000_000 + day.day * 1000 + hour * 10            # price x 1000
    recs = b"".join(struct.pack(">IIIff", i * 60_000, base + 300 + i, base + i, 1.0, 1.0) for i in range(n))
    return lzma.compress(recs, format=lzma.FORMAT_ALONE)


class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def _opener(log: list, refuse: bool = False):
    def op(req, timeout):
        url = req.full_url
        log.append(url)
        if refuse:
            raise URLError(TimeoutError(10060, "timed out"))
        y, m, d, hh = url.split("/")[-4:-1] + [url.split("/")[-1][:2]]
        day = date(int(y), int(m) + 1, int(d))
        if day.weekday() == 6 and int(hh) < 22:              # Sunday before the open: an empty file
            return _Resp(b"")
        return _Resp(_bi5(day, int(hh)))
    return op


def _fetcher(log, refuse=False):
    return Fetcher(sleep_s=0, retries=0, backoff_s=0, opener=_opener(log, refuse))


# ---------------------------------------------------------------- settings and plan
def test_settings_need_the_xm_start_and_a_distinct_custom_symbol(tmp_path, root):
    _cfg, g = _hist(tmp_path, root)
    for sub in "abcde":
        (tmp_path / sub).mkdir()
    assert H.dukascopy_on(g) and H.xm_real_from(g) == date(2026, 7, 6)
    with pytest.raises(ValueError, match="xm_real_from"):
        gold_cfg(tmp_path / "a", root, gold={"history": {"source": "dukascopy"}})
    with pytest.raises(ValueError, match="before"):
        _hist(tmp_path / "b", root, frm="2026-07-06")
    with pytest.raises(ValueError, match="differ"):
        _hist(tmp_path / "c", root, custom_symbol="GOLD")
    with pytest.raises(ValueError, match="source"):
        gold_cfg(tmp_path / "d", root, gold={"history": {"source": "other"}})
    pl = H.plan(g, date(2026, 12, 20))
    assert pl["segments"] == [("GOLD_DK", date(2026, 6, 29), date(2026, 7, 6)), ("GOLD", date(2026, 7, 6),
                                                                                  date(2026, 12, 20))]
    assert pl["holdout_start"] == date(2026, 7, 6)
    days = H.wanted_days(g)
    assert len(days) == 6 and date(2026, 7, 4) not in days            # no Saturday
    _c, gx = gold_cfg(tmp_path / "e", root)
    assert H.plan(gx, date(2026, 12, 20))["segments"][0][0] == "GOLD" and not H.dukascopy_on(gx)


# ---------------------------------------------------------------- download
def test_download_fetches_whole_days_newest_first_and_resumes(tmp_path, root):
    _cfg, g = _hist(tmp_path, root)
    log: list = []
    out = H.download(g, root, budget_files=48, fetcher=_fetcher(log))
    assert "2 day(s) fetched" in out and len(log) == 48
    assert H.day_path(g, date(2026, 7, 5), root).exists() and H.day_path(g, date(2026, 7, 3), root).exists()
    assert not H.day_path(g, date(2026, 7, 2), root).exists()
    assert "/2026/06/03/" in log[24]                                   # month 0-based: July = 06
    sun = pd.read_parquet(H.day_path(g, date(2026, 7, 5), root))
    assert len(sun) == 2 * 5                                           # 22h and 23h only
    fri = pd.read_parquet(H.day_path(g, date(2026, 7, 3), root))
    assert len(fri) == 24 * 5 and fri["ts"].is_monotonic_increasing
    assert fri["ts"].iloc[0] == int(datetime(2026, 7, 3, tzinfo=timezone.utc).timestamp() * 1000)
    assert fri["bid"].iloc[0] == pytest.approx(2003.0) and fri["ask"].iloc[0] == pytest.approx(2003.3)
    out = H.download(g, root, budget_files=10 ** 6, fetcher=_fetcher(log))
    assert "4 day(s) fetched" in out and not H.missing_days(g, root)
    assert "all 6 days present" in H.download(g, root, fetcher=_fetcher(log))


def test_a_refusal_stops_the_run_and_writes_nothing(tmp_path, root):
    _cfg, g = _hist(tmp_path, root)
    log: list = []
    out = H.download(g, root, budget_files=10 ** 6, fetcher=_fetcher(log, refuse=True))
    assert "refused" in out and len(log) == 1                         # stops at the first refusal
    assert len(H.missing_days(g, root)) == 6
    st = json.loads(H.status_path(root).read_text(encoding="utf-8"))
    assert st["blocked_at"] and "refused" in st["blocked_msg"]
    assert "last refusal" in H.status_text(g, root)


# ---------------------------------------------------------------- the tester's clock, tick size and spread floor
def test_day_arrays_use_the_server_clock_the_tick_grid_and_the_spread_floor(tmp_path, root):
    _cfg, g = _hist(tmp_path, root)
    t0 = int(datetime(2026, 7, 1, 12, 0, tzinfo=timezone.utc).timestamp() * 1000)
    df = pd.DataFrame({"ts": [t0, t0 + 500, t0 + 61_000], "bid": [2000.123, 2000.0, 2001.004],
                       "ask": [2000.153, 2000.5, 2001.011]})
    a = H.day_arrays(df, g)
    assert list(a["time_msc"] - df["ts"].to_numpy()) == [3 * 3600 * 1000] * 3       # summer: UTC+3
    sp = np.round((a["ask"] - a["bid"]) / 0.01)
    assert sp[0] >= 23 and sp[1] == 50                                 # floor applied / wider spread kept
    assert a["bid"][0] <= 2000.123 and a["ask"][0] >= 2000.153         # widened outwards around the mid
    assert np.allclose(a["bid"] * 100, np.round(a["bid"] * 100)) and np.allclose(a["ask"] * 100, np.round(a["ask"] * 100))
    assert list(a["bar_time"]) == [(t0 // 1000 + 3 * 3600), (t0 // 1000 + 3 * 3600 + 60)]
    assert list(a["tick_volume"]) == [2, 1] and a["open"][0] == a["bid"][0] and a["low"][0] == min(a["bid"][:2])
    p = tmp_path / "d.bin"
    H.write_day_file(p, a)
    raw = p.read_bytes()
    n = struct.unpack("<i", raw[:4])[0]
    assert n == 3 and list(np.frombuffer(raw[4:4 + 24], "<i8")) == list(a["time_msc"])
    m_off = 4 + n * 24
    assert struct.unpack("<i", raw[m_off:m_off + 4])[0] == 2
    assert len(raw) == m_off + 4 + 2 * (8 * 6 + 4)


# ---------------------------------------------------------------- import into the tester terminal
def _downloaded(tmp_path, root, **kw):
    cfg, g = _hist(tmp_path, root, **kw)
    H.download(g, root, budget_files=10 ** 6, fetcher=_fetcher([]))
    return cfg, g


def test_import_runs_the_script_and_lists_the_days(tmp_path, root):
    cfg, g = _downloaded(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    assert H.readiness(g, root) is not None
    out = H.import_days(cfg, g, root, launcher=fl)
    assert "6 of 6 day(s) imported" in out, out
    assert fl.created == [("GOLD_DK", "GOLD")] and len(fl.imported_files) == 6
    assert any(p.name == "GoldImportTicks.mq5" and "Scripts" in str(p) for p in fl.compiles)
    ini = fl.runs[-1].read_text(encoding="utf-8")
    assert "[StartUp]" in ini and "Script=Botterter\\Gold\\GoldImportTicks" in ini and "Symbol=GOLD" in ini
    have = H.imported(root)
    assert have["2026-07-03"] == 120 and have["2026-07-05"] == 10
    assert H.readiness(g, root) is None and H.first_imported(g, root) == date(2026, 6, 29)
    assert H.imported_range(root) == (date(2026, 6, 29), date(2026, 7, 5))
    assert not list((tmp_path / "common" / "botterter_gold" / "import").glob("*.bin"))   # day files cleaned up
    assert H.import_days(cfg, g, root, launcher=fl).endswith("nothing to import")


def test_an_import_that_loses_ticks_or_stops_early_is_not_counted(tmp_path, root):
    cfg, g = _downloaded(tmp_path, root)
    out = H.import_days(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common", mode="short_import"))
    assert "0 of 6" in out and H.readiness(g, root) is not None
    out = H.import_days(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common", mode="no_end"))
    assert "did not reach its end" in out


def test_the_worker_step_downloads_then_imports(tmp_path, root, monkeypatch):
    cfg, g = _hist(tmp_path, root)
    monkeypatch.setattr(H, "Fetcher", lambda **kw: _fetcher([]))
    fl = FakeLauncher(root, tmp_path / "common")
    out = H.worker_step(cfg, g, root, launcher=fl)
    assert "6 day(s) fetched" in out[0] and "6 of 6 day(s) imported" in out[1]
    (tmp_path / "x").mkdir()
    _c, gx = gold_cfg(tmp_path / "x", root)
    assert H.worker_step(cfg, gx, root) == []


# ---------------------------------------------------------------- tests and the gate on two segments
def test_research_tests_run_on_the_custom_symbol_up_to_the_xm_start(tmp_path, root, monkeypatch):
    cfg, g = _downloaded(tmp_path, root)
    p = write_module(root)
    fl = FakeLauncher(root, tmp_path / "common")
    tst = T.Tester(cfg, g, root, launcher=fl)
    with pytest.raises(G.GoldRefused, match="not in the tester"):
        G.run_test(p, None, "2026-06-29", "2026-07-06", cfg, g, root, tester=tst)
    H.import_days(cfg, g, root, launcher=fl)
    cut = pd.Timestamp("2025-12-20", tz="UTC")
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", str(int(cut.value // 1_000_000)))
    monkeypatch.setenv("BOTTERTER_BULK_CUTOFF_MS", str(int(cut.value // 1_000_000)))
    res, text = G.run_test(p, None, None, "2026-12-01", cfg, g, root, tester=tst)
    assert res.spec.symbol == "GOLD_DK" and fl.symbols[-1] == "GOLD_DK"
    assert res.spec.to_date == date(2026, 7, 6) and res.spec.from_date == date(2026, 6, 29) and "cut" in text
    monkeypatch.delenv("BOTTERTER_RESEARCH_CUTOFF_MS")
    monkeypatch.delenv("BOTTERTER_BULK_CUTOFF_MS")
    res, _ = G.run_test(p, None, "2026-08-03", "2026-09-01", cfg, g, root, tester=tst)
    assert res.spec.symbol == "GOLD" and fl.symbols[-1] == "GOLD"
    res, _ = G.run_test(p, None, None, None, cfg, g, root, tester=tst)     # default: the newest days, XM only
    assert res.spec.symbol == "GOLD" and res.spec.from_date >= date(2026, 7, 6)
    with pytest.raises(G.GoldRefused, match="split"):
        G.run_test(p, None, "2026-07-01", "2026-08-01", cfg, g, root, tester=tst)


def test_the_custom_symbol_quality_falls_back_to_the_imported_days(tmp_path, root):
    cfg, g = _downloaded(tmp_path, root)
    H.import_days(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    m = load_module(write_module(root), root)
    spec = T.RunSpec("test", m, m.defaults(), date(2026, 6, 29), date(2026, 7, 4), symbol="GOLD_DK")
    res = T.Tester(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common", real_from=None)).run(spec)
    assert res.real_from == date(2026, 6, 29) and res.quality == pytest.approx(1.0)
    spec2 = T.RunSpec("test", m, m.defaults(), date(2026, 8, 3), date(2026, 8, 10))
    res2 = T.Tester(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common", real_from=None)).run(spec2)
    assert res2.real_from is None and res2.quality == 0.0               # XM's symbol: no fallback


def test_the_gate_waits_for_the_history_then_runs_both_segments(tmp_path, root):
    cfg, g = _downloaded(tmp_path, root, frm="2026-01-05", xm="2026-07-06")
    fl = FakeLauncher(root, tmp_path / "common",
                      trades_fn=lambda prm, f, t: synthetic_trades(f, t, 0.25 if prm["slow"] == 50 else 0.0,
                                                                   seed=int(prm["slow"])))
    tst = T.Tester(cfg, g, root, launcher=fl)
    days = H.wanted_days(g)
    H.import_days(cfg, g, root, launcher=fl, days=days[-10:])          # only the newest days so far
    p = write_module(root)
    G.run_test(p, None, "2026-06-22", "2026-07-06", cfg, g, root, tester=tst)
    m = load_module(p, root)
    jid = G.request_gate(p, cfg, g, root)
    n = len(fl.runs)
    out = G.run_gate_jobs(cfg, g, root, tester=tst)
    assert "waits" in out[0] and "not complete" in out[0] and len(fl.runs) == n
    with GoldRegistry(root=root) as reg:
        assert reg.job(jid)["status"] == "queued" and reg.gate_result(m.name, m.version) is None
    H.import_days(cfg, g, root, launcher=fl, max_days=10 ** 6)
    out = G.run_gate_jobs(cfg, g, root, tester=tst)
    assert "done" in out[0], out
    assert fl.symbols[-4:] == ["GOLD_DK", "GOLD_DK", "GOLD", "GOLD"]
    with GoldRegistry(root=root) as reg:
        st = json.loads(reg.job(jid)["state_json"])
        assert st["holdout_start"] == "2026-07-06" and len(st["run_ids"]) == 4
        assert [s[0] for s in st["segments"]] == ["GOLD_DK", "GOLD"]
        assert len(reg.runs(kind="gate", job_id=jid)) == 4
        r = reg.gate_result(m.name, m.version)
        checks = json.loads(r["checks_json"])
        summary = json.loads(r["summary_json"]) if "summary_json" in r.keys() else {}
    assert "holdout from 2026-07-06" in checks["holdout"][1]
    if summary:
        assert summary["holdout_start"] == "2026-07-06"
    rep = (root / r["report"]).read_text(encoding="utf-8")
    assert "GOLD_DK 2026-01-05 .. 2026-07-06" in rep and "holdout on XM" in rep


def test_combine_points_joins_segments_per_point(tmp_path, root):
    m = load_module(write_module(root), root)
    f1, t1, t2 = date(2026, 1, 5), date(2026, 3, 2), date(2026, 4, 6)
    rs = []
    for k, (f, t) in enumerate(((f1, t1), (t1, t2))):
        for i in range(2):
            r = T.RunResult(T.RunSpec("gate", m, m.grid()[i], f, t), "done",
                            trades=synthetic_trades(f, t, 0.1, seed=k * 10 + i), quality=0.99 - 0.1 * k)
            r.daily = pd.DataFrame({"day": pd.to_datetime([f]), "ticks": [5000]})
            rs.append(r)
    out = G.combine_points(rs, 2)
    assert len(out) == 2 and out[0].spec is rs[0].spec
    assert len(out[0].trades) == len(rs[0].trades) + len(rs[2].trades)
    assert out[0].trades["close_time"].is_monotonic_increasing and out[1].quality == pytest.approx(0.89)


def test_the_custom_symbol_holds_a_warm_up_before_the_window(tmp_path, root):
    _cfg, g = _hist(tmp_path, root, prehistory_days=7)
    days = H.wanted_days(g)
    assert days[0] == date(2026, 6, 22) and days[-1] == date(2026, 7, 5)
    assert H.plan(g, date(2026, 12, 20))["segments"][0][1] == date(2026, 6, 29)     # the window itself is unchanged


# ---------------------------------------------------------------- plan A: XM's own ticks, holdout from a fixed day
def _plan_a(tmp_path, root, frm="2026-01-05", x="2026-07-06"):
    return gold_cfg(tmp_path, root, gold={"history": {"source": "xm", "from": frm, "xm_real_from": x}})


def test_plan_a_runs_the_gate_on_gold_alone_with_the_holdout_from_the_fixed_day(tmp_path, root):
    cfg, g = _plan_a(tmp_path, root)
    assert H.plan(g, date(2026, 12, 20)) == {"segments": [("GOLD", date(2026, 1, 5), date(2026, 12, 20))],
                                             "holdout_start": date(2026, 7, 6)}
    assert H.readiness(g, root) is None and H.worker_step(cfg, g, root) == []
    fl = FakeLauncher(root, tmp_path / "common",
                      trades_fn=lambda prm, f, t: synthetic_trades(f, t, 0.25 if prm["slow"] == 50 else 0.0,
                                                                   seed=int(prm["slow"])))
    tst = T.Tester(cfg, g, root, launcher=fl)
    p = write_module(root)
    G.run_test(p, None, "2026-06-22", "2026-07-06", cfg, g, root, tester=tst)
    m = load_module(p, root)
    jid = G.request_gate(p, cfg, g, root)
    out = G.run_gate_jobs(cfg, g, root, tester=tst)
    assert "done" in out[0], out
    assert fl.symbols[-2:] == ["GOLD", "GOLD"]
    with GoldRegistry(root=root) as reg:
        st = json.loads(reg.job(jid)["state_json"])
        assert st["holdout_start"] == "2026-07-06" and st["segments"][0][:2] == ["GOLD", "2026-01-05"]
        assert len(st["run_ids"]) == 2
        r = reg.gate_result(m.name, m.version)
        checks = json.loads(r["checks_json"])
    assert "holdout from 2026-07-06" in checks["holdout"][1]
    assert "(XM's real ticks)" in (root / r["report"]).read_text(encoding="utf-8")


def test_plan_a_research_tests_end_at_the_holdout(tmp_path, root, monkeypatch):
    cfg, g = _plan_a(tmp_path, root)
    cut = pd.Timestamp("2025-12-20", tz="UTC")
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", str(int(cut.value // 1_000_000)))
    monkeypatch.setenv("BOTTERTER_BULK_CUTOFF_MS", str(int(cut.value // 1_000_000)))
    start, end, note, sym = G.test_window(g, None, "2026-12-01")
    assert end == date(2026, 7, 6) and sym == "GOLD" and "holdout" in note
    assert G.test_window(g, "2026-03-02", "2026-05-01")[1] == date(2026, 5, 1)
