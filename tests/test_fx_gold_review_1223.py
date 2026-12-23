"""Fixes of the GOLD EA review of 2026-12-23: the lane's clock, early closes, the compile that keeps the old build, the
gate in JPY and R, and gate reports without the holdout's figures for research."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from botterter.fx.gold import gate as G
from botterter.fx.gold import live as L
from botterter.fx.gold import m1 as M1
from botterter.fx.gold import tester as T
from botterter.fx.gold.mql import load_module
from botterter.fx.gold.settings import (early_close_gap, limits_path, load_gold_limits, load_gold_settings,
                                        render_limits_mqh)
from botterter.fx.servertime import server_to_utc_ms, utc_to_server_ms

from gold_helpers import ROOT, FakeLauncher, gold_cfg, make_root, synthetic_trades, write_module

F, TO = date(2021, 1, 4), date(2026, 12, 1)
REQ = {"gate": {"recent_folds": 2, "required": ["history", "log_matches_tester", "recent_windows",
                                                "recent_costs_stressed", "holdout"]}}


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


def _ms(*a) -> int:
    return int(datetime(*a, tzinfo=timezone.utc).timestamp() * 1000)


# ---------------------------------------------------------------- the clock
def test_the_lane_has_its_own_clock_rule(tmp_path, root):
    cfg, g = gold_cfg(tmp_path, root)
    assert g["server_time"] == "ny_close"                       # the shared rule without one of its own
    cfg["gold"]["server_time"] = "eet"
    assert load_gold_settings(cfg, root)["server_time"] == "eet" and cfg["server_time"] == "ny_close"
    cfg["gold"]["server_time"] = "utc"
    with pytest.raises(ValueError):
        load_gold_settings(cfg, root)


def test_releases_of_the_weeks_between_us_and_eu_summer_time(tmp_path):
    """CPI of 2026-03-11 (12:30 UTC): GOLD# moved at 14:30 server time, not at 15:30."""
    p = tmp_path / "data" / "fx_calendar" / "calendar.parquet"
    p.parent.mkdir(parents=True)
    pd.DataFrame({"ts": [_ms(2026, 3, 11, 12, 30), _ms(2026, 7, 14, 12, 30)], "currency": "USD", "importance": 3,
                  "time_mode": 0, "event_code": "consumer-price-index-mm"}).to_parquet(p)
    T.write_news_file(tmp_path / "c", {"server_time": "ny_close", "bridges": {}, "gold": {"server_time": "eet"}},
                      tmp_path / "data")
    rows = (tmp_path / "c" / T.NEWS_FILE).read_text(encoding="utf-8").splitlines()[1:]
    assert [datetime.fromtimestamp(int(r.split("\t")[0]), tz=timezone.utc).strftime("%H:%M") for r in rows] == \
        ["14:30", "15:30"]


def test_the_stored_bars_move_to_the_new_clock_rule(tmp_path):
    srv = [_ms(2026, 3, 11, 22, 58), _ms(2026, 7, 14, 23, 58), _ms(2024, 10, 31, 22, 30), _ms(2024, 11, 1, 0, 0)]
    ts = server_to_utc_ms(srv, "ny_close")
    df = pd.DataFrame({"ts": ts, "symbol": "GOLD#", "open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0,
                       "tick_volume": 1, "spread": 20})
    d = tmp_path / M1.DIR
    d.mkdir(parents=True)
    for m, part in df.groupby(pd.to_datetime(df["ts"], unit="ms").dt.strftime("%Y-%m")):
        part.to_parquet(d / f"{m}.parquet", index=False)
    assert M1.reclock(tmp_path, "ny_close", "eet") == 4
    new = pd.concat([pd.read_parquet(f) for f in sorted(d.glob("*.parquet"))])
    assert sorted(utc_to_server_ms(new["ts"].to_numpy("int64"), "eet")) == sorted(srv)
    for f in d.glob("*.parquet"):                                 # every bar in the file of its own month
        assert set(pd.to_datetime(pd.read_parquet(f)["ts"], unit="ms").dt.strftime("%Y-%m")) == {f.stem}


def test_the_worker_moves_the_bars_even_when_today_is_done(tmp_path, root):
    _cfg, g = gold_cfg(tmp_path, root)
    g["server_time"] = "eet"
    d, srv = tmp_path / M1.DIR, _ms(2026, 3, 11, 14, 30)
    d.mkdir(parents=True)
    pd.DataFrame({"ts": [server_to_utc_ms(srv, "ny_close")], "close": 1.0}).to_parquet(d / "2026-03.parquet")
    (d / "_state.json").write_text(json.dumps({"day": "2026-12-23", "done": []}), encoding="utf-8")
    now = _ms(2026, 12, 23, 8)
    for _ in range(2):                                           # the second run must not move them again
        assert M1.update({"server_time": "ny_close"}, g, data_dir=tmp_path, root=root, now_ms=now) == "m1 bars: done today"
        assert pd.read_parquet(d / "2026-03.parquet")["ts"].tolist() == [server_to_utc_ms(srv, "eet")]


# ---------------------------------------------------------------- early closes
def test_the_early_closes_reach_the_build(root):
    lim = load_gold_limits(root)
    assert lim["early_closes"]["2026-12-24"] == "20:00"
    assert "20261224=2000" in render_limits_mqh(lim, "h").split("BG_EARLY_CLOSES")[1].splitlines()[0]
    assert early_close_gap(lim, date(2026, 12, 23)) is None and "2028" in early_close_gap(lim, date(2027, 12, 10))


@pytest.mark.parametrize("bad", ['"2026-12-26": "20:00"', '"2026-12-24": "8pm"', '"12/24": "20:00"'])
def test_a_wrong_early_close_stops_the_build(root, bad):
    p = limits_path(root)
    p.write_text(p.read_text(encoding="utf-8").replace('"2026-12-24": "20:00"', bad), encoding="utf-8")
    with pytest.raises(ValueError, match="early_closes"):
        load_gold_limits(root)


def test_the_framework_uses_the_close_of_the_day_and_closes_until_it_is_done():
    d = ROOT / "mql5" / "Include" / "Botterter" / "Gold"
    risk, fw = (d / "Risk.mqh").read_text(encoding="utf-8"), (d / "Framework.mqh").read_text(encoding="utf-8")
    assert "BG_EARLY_CLOSES" in risk and "UsAhead(d) ? 60 : 0" in risk and "CloseMinute(t) - MinuteOfDay(t)" in risk
    assert "if(m_day_halted && AnyPosition())" in fw and 'CloseAll("account_stop");           // until' in fw
    assert fw.index("RestorePos(s);  ") < fw.index("Sync(s);                         // its position is found")


# ---------------------------------------------------------------- the build
def test_a_failed_compile_keeps_the_old_build(tmp_path, root):
    _cfg, g = gold_cfg(tmp_path, root)
    folder = tmp_path / "MT5" / "MQL5" / "Experts"
    ok = FakeLauncher(root, tmp_path / "common")
    ex5 = T.compile_mq5("v1", folder, "Host", g, ok, "h1")
    ex5.write_bytes(b"the good build")
    for out, err in (("x.mq5(1,1) : error 1: bad\nResult: 1 errors, 0 warnings", T.CompileError),
                     ("", T.TesterUnavailable)):
        with pytest.raises(err):
            T.compile_mq5("v2", folder, "Host", g, FakeLauncher(root, tmp_path / "common", compile_out=out), "h2")
        assert ex5.read_bytes() == b"the good build" and not list(folder.glob("*.keep"))
    assert T.compile_mq5("v2", folder, "Host", g, ok, "h2").read_bytes() == b"ex5"


# ---------------------------------------------------------------- the gate
def _results(root, pts):
    m = load_module(write_module(root), root)
    out = []
    for i, tr in enumerate(pts):
        r = T.RunResult(T.RunSpec("gate", m, m.grid()[i], F, TO), "done", trades=tr, quality=1.0)
        r.stats = T.trade_stats(tr, 100000)
        out.append(r)
    return m, out


def _jpy_only(seed):
    """Wins in JPY on a few trades of high risk, loses in R on the many of normal risk."""
    t = synthetic_trades(F, TO, -0.12, seed=seed, sd=0.3)
    big = t.index % 10 == 0
    t.loc[big, ["risk_money", "r"]] = [8000.0, 0.6]
    t["net"] = t["profit"] = t["r"] * t["risk_money"]
    return t


def test_a_module_that_wins_in_jpy_but_loses_in_r_fails(tmp_path, root):
    _cfg, g = gold_cfg(tmp_path, root, gold=REQ)
    m, rs = _results(root, [_jpy_only(1), _jpy_only(2)])
    ok, checks, s = G.evaluate(rs, m.grid(), g, 0, 0, F, TO)
    assert s["recent_net"] > 0 and s["recent_net_stressed"] > 0 and s["holdout_net"] > 0
    assert s["recent_r"] < 0 and s["recent_r_stressed"] < s["recent_r"] and s["holdout_r"] < 0
    assert not ok and not any(checks[k][0] for k in ("recent_windows", "recent_costs_stressed", "holdout"))


def test_research_reads_no_figure_of_the_holdout(tmp_path, root):
    _cfg, g = gold_cfg(tmp_path, root, gold=REQ)
    m, rs = _results(root, [synthetic_trades(F, TO, 0.3, seed=5), synthetic_trades(F, TO, 0.2, seed=6)])
    ok, checks, s = G.evaluate(rs, m.grid(), g, 0, 0, F, TO)
    assert ok
    G.write_reports(m, 1, ok, checks, s, rs, g, root)
    seen = (root / "reports" / "fx_gold" / "gate" / f"{m.name}_{m.version}.md").read_text(encoding="utf-8")
    full = G.full_report_path(m.name, m.version, root).read_text(encoding="utf-8")
    h = pd.Timestamp(s["holdout_start"])
    net = f"{s['holdout_net']:+,.0f}"
    months = [(h + pd.DateOffset(months=k)).strftime("%Y-%m") for k in (1, 2)]
    assert net in full and all(f"| {x} |" in full for x in months)
    assert net not in seen and not any(f"| {x} |" in seen for x in months)
    for r in rs:
        assert f"{r.stats['net']:+,.0f}" in full and f"{r.stats['net']:+,.0f}" not in seen
    assert "| holdout | yes | yes |" in seen


# ---------------------------------------------------------------- live
def test_live_trades_without_a_known_risk_stay_out_of_r(tmp_path, root, monkeypatch):
    from botterter.fx.gold.registry import GoldRegistry

    _cfg, g = gold_cfg(tmp_path, root)
    monkeypatch.setattr(L, "check_trials", lambda *a, **k: [])
    monkeypatch.setattr(GoldRegistry, "slots", lambda self: {78001: ("gold_a", "v1")})
    now = datetime(2026, 12, 22, 12, tzinfo=timezone.utc).timestamp()
    monkeypatch.setattr(GoldRegistry, "forward_events",
                        lambda self, *a: [{"event": "live_entered", "ts": now - 10 * 86400, "detail_json": "{}"}])
    monkeypatch.setattr(GoldRegistry, "status", lambda self, *a: "live")
    t = synthetic_trades(date(2026, 12, 14), date(2026, 12, 18), 0.5, seed=1)
    t["magic"] = 78001
    known = t["r"].iloc[1:].sum()
    t.loc[t.index[0], ["risk_money", "r"]] = [0.0, 0.0]
    L.evaluate_live(g, root, now_s=now, force=True, trades=t)
    row = json.loads(L.live_eval_path(root).read_text(encoding="utf-8"))["rows"][0]
    assert row["trades"] == len(t) and row["r"] == pytest.approx(known)
