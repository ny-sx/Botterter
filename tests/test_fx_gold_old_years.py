"""GOLD# before the tester's real ticks, up to 2023-12 (fx/gold/old_years.py, human decision 2026-12-24): the bars for
research without 2021-2023, a module's run on those years at today's cost, the gate's rule for modules with few holdout
trades, the passes run afterwards, and what people and research runs are shown of it."""
from __future__ import annotations

import asyncio
import json
from datetime import date, timedelta
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from botterter.data.query import GOLD_CUTOFF_ENV, connect
from botterter.fx.gold import gate as G
from botterter.fx.gold import m1
from botterter.fx.gold import old_years as O
from botterter.fx.gold import tester as T
from botterter.fx.gold.mql import load_module
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import load_gold_settings, paths
from botterter.ops.gold_report import gate_text
from botterter.ops.gold_watch import GoldWatch
from gold_helpers import (FakeLauncher, gold_cfg, make_root, parse_ini, synthetic_trades, write_agent_journal,
                          write_module, write_outputs)
from test_fx_gold_lane import _enter, _passed
from test_fx_gold_m1 import FakeLauncher as FakePC
from test_fx_gold_m1 import FakeSession, _cfg, _ms

REQUIRED = ["history", "log_matches_tester", "recent_windows", "recent_costs_stressed", "holdout"]    # as in fx.yaml
SLOW = {"holdout_days": 90, "gate": {"required": REQUIRED}}


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = make_root(tmp_path)
    monkeypatch.setattr("botterter.fx.gold.settings.PROJECT_ROOT", r)
    return r


# ---------------------------------------------------------------- the bars
def _bars(ts, price=1200.0, width=1.0, spread=0) -> pd.DataFrame:
    return pd.DataFrame({"ts": np.asarray(ts, dtype="int64"), "symbol": "GOLD#", "open": price, "close": price,
                         "high": price + width / 2, "low": price - width / 2, "tick_volume": 10, "spread": spread})


def _write(data_dir, df, name="x"):
    d = data_dir / O.GOLD_OLD_VIEW
    d.mkdir(parents=True, exist_ok=True)
    df.to_parquet(d / f"{name}.parquet", index=False)


def test_research_sessions_never_see_2021_to_2023(tmp_path, monkeypatch):
    _write(tmp_path, _bars([_ms("2016-03-01"), _ms("2020-12-31 20:00"), _ms("2021-01-04"), _ms("2023-06-01")]))
    n = lambda: connect(tmp_path).execute(f"select count(*) from {O.GOLD_OLD_VIEW}").fetchone()[0]
    for env in ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_BULK_CUTOFF_MS", GOLD_CUTOFF_ENV):
        monkeypatch.delenv(env, raising=False)
    assert n() == 4                                             # the gate and a human's session
    for env in ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_BULK_CUTOFF_MS", GOLD_CUTOFF_ENV):
        monkeypatch.setenv(env, str(_ms("2026-09-25")))         # any one of them marks a research session
        assert n() == 2, env
        monkeypatch.delenv(env)


def test_the_old_months_are_read_once_into_their_own_folder(tmp_path, monkeypatch):
    cfg, g = _cfg(tmp_path)
    monkeypatch.setattr(O, "FROM", date(2023, 11, 1))
    kw = dict(data_dir=tmp_path / "data", now_ms=_ms("2026-11-20 12:00"), opener=FakeSession, launcher=FakePC())
    out, = O.fetch(cfg, g, tmp_path, **kw)
    assert "2 month(s) read" in out and "2 month(s) complete" in out, out
    d = tmp_path / "data" / O.GOLD_OLD_VIEW
    assert sorted(p.name for p in d.glob("*.parquet")) == ["2023-11.parquet", "2023-12.parquet"]
    assert not (tmp_path / "data" / m1.DIR).exists()            # the bars since 2024 are another dataset
    FakeSession.calls = []
    assert O.fetch(cfg, g, tmp_path, **kw) == [] and FakeSession.calls == []


def test_the_bars_cost_the_same_share_of_the_range_in_every_year(tmp_path):
    """The recorded spread is 0 before 2019 and a range of 2016 is a tenth of today's."""
    day = [i * 60_000 for i in range(600)]
    _write(tmp_path, pd.concat([_bars([_ms(f"2016-03-{d:02d} 08:00") + x for x in day], width=1.0) for d in (1, 2, 3)]))
    d = O.bars(connect(tmp_path, respect_cutoff=False))
    assert list(d.columns) == ["ts", "open", "high", "low", "close", "spread", "tick_volume"] and len(d) == 1800
    assert d["spread"].to_numpy() * 0.01 == pytest.approx(np.full(1800, O.COST_SHARE * 1.0))


def test_the_cost_of_a_bar_follows_the_closed_bars_only(tmp_path):
    ts = [_ms("2016-03-01 08:00") + i * 60_000 for i in range(3000)]
    b = _bars(ts, width=1.0)
    b.loc[2010:, ["high", "low"]] = [1210.0, 1190.0]            # the market wakes up in the M15 bar 2010 .. 2024
    _write(tmp_path, b)
    s = O.bars(connect(tmp_path, respect_cutoff=False))["spread"].to_numpy()
    assert (s[:2025] == s[0]).all() and s[2025] > s[0]


def test_minutes_that_hold_a_whole_day_are_left_out_for_everyone(tmp_path, monkeypatch):
    """XM's history until 2018-04: at 00:00 server time a bar with the range, volume and close of the coming day."""
    b = _bars([_ms("2016-03-01 21:59"), _ms("2016-03-01 22:00"), _ms("2016-03-01 23:00")])
    b.loc[1, ["high", "low", "close", "tick_volume"]] = [1240.0, 1190.0, 1235.0, 26_036]
    _write(tmp_path, b)
    for env in ({}, {GOLD_CUTOFF_ENV: str(_ms("2026-09-25"))}):
        for k, v in env.items():
            monkeypatch.setenv(k, v)
        d = O.bars(connect(tmp_path))
        assert len(d) == 2 and d["high"].max() < 1201


# ---------------------------------------------------------------- one module on the old years
def _trades(edge_by_year: dict[int, float], step: int = 4, spread_cost: float = 30.0) -> pd.DataFrame:
    """Trades of exactly these average R, some every year; the log's own spread is spread_cost / 1,000 R."""
    out = []
    for y, e in edge_by_year.items():
        t = synthetic_trades(date(y, 1, 4), date(y, 12, 20), e, per_day=1, seed=y, spread_cost=spread_cost)
        t = t.iloc[::step].copy()
        t["r"] += e - t["r"].mean()
        out.append(t)
    return pd.concat(out, ignore_index=True)


def test_the_recorded_spread_is_replaced_by_the_modules_own_share_of_today():
    old = _trades({2016: 0.10, 2020: 0.10, 2021: -0.02, 2023: 0.04})
    gate_log = synthetic_trades(date(2025, 1, 1), date(2025, 3, 1), 0.2, spread_cost=50.0)
    assert O.cost_share(gate_log) == pytest.approx(0.05)
    f = O.figures(old, O.cost_share(gate_log))
    assert f["cost"] == pytest.approx(0.05)
    assert f["seen"]["avg_r"] == pytest.approx(0.10 + 0.03 - 0.05) and set(f["seen"]["years"]) == {"2016", "2020"}
    assert f["hidden"]["avg_r"] == pytest.approx(0.01 + 0.03 - 0.05, abs=0.002)
    assert f["hidden"]["years"]["2023"][1] == pytest.approx(0.02) and O.positive_years(f["hidden"]) == "1 of 2"
    free = O.figures(_trades({2016: 0.10}, spread_cost=0.0), 0.05)              # 2015-2018 have no recorded spread
    assert free["seen"]["avg_r"] == pytest.approx(0.05)
    assert free["hidden"] == {"n": 0, "avg_r": 0.0, "t": 0.0, "years": {}}
    assert O.figures(old.iloc[:0], 0.05)["seen"]["n"] == 0


def test_the_ini_asks_for_real_ticks_unless_told_otherwise(tmp_path, root):
    _cfg_, g = gold_cfg(tmp_path, root)
    a = (g, "E.ex5", "s.set", "M15", O.TEST_FROM, O.TO, "r")
    assert "Model=4\n" in T.ini_text(*a) and f"Deposit={g['tester']['deposit']}\n" in T.ini_text(*a)
    old = T.ini_text(*a, model=1, deposit=3e6)
    assert "Model=1\n" in old and "Deposit=3000000\n" in old


# ---------------------------------------------------------------- the gate's rule
F, TO = date(2025, 1, 1), date(2026, 12, 24)
H = TO - timedelta(days=90)
OLD = {"seen": {"n": 700, "avg_r": 0.1, "t": 2.0, "years": {}},
       "hidden": {"n": 400, "avg_r": 0.05, "t": 0.5, "years": {}}, "cost": 0.012}


def _judge(root, tmp_path, holdout_trades: int, old, holdout_edge=0.6):
    _c, g = gold_cfg(tmp_path, root, gold=SLOW)
    m = load_module(write_module(root), root)
    results = []
    for i, p in enumerate(m.grid()):
        t = synthetic_trades(F, TO, 0.5 - 0.3 * i, per_day=1, seed=i, sd=0.5, late_edge=holdout_edge, late_from=H)
        late = t["close_time"] >= pd.Timestamp(H)
        t = pd.concat([t[~late], t[late].iloc[:holdout_trades]], ignore_index=True)
        results.append(T.RunResult(T.RunSpec("gate", m, p, F, TO), "done", trades=t, quality=1.0))
    ok, checks, s = G.evaluate(results, m.grid(), g, 0, F, TO, H, old)
    assert s["holdout_trades"] == holdout_trades and all(checks[k][0] for k in REQUIRED if k != "holdout"), checks
    return ok, checks["holdout"][1], s, checks, g


def _hidden(**kw) -> dict:
    return {**OLD, "hidden": {**OLD["hidden"], **kw}}


@pytest.mark.parametrize("n, old, ok", [
    (60, None, True),                                   # as before: the old years are not asked for
    (50, _hidden(avg_r=-0.2), True),
    (49, OLD, True),
    (36, OLD, True),
    (15, OLD, True),
    (36, _hidden(avg_r=-0.01), False),
    (36, _hidden(avg_r=0.0), False),
    (36, _hidden(n=49), False),                         # an average of a few trades says nothing
    (36, None, False),
    (36, {"failed": "no result in 6 tester runs"}, False),
    (14, OLD, False),
])
def test_few_holdout_trades_need_2021_to_2023(root, tmp_path, n, old, ok):
    got, why, s, _checks, _g = _judge(root, tmp_path, n, old)
    assert got is ok, why
    assert s["slow"] is (15 <= n < 50)
    assert not (old or {}).get("failed") or old["failed"] in why


def test_a_losing_holdout_fails_whatever_the_old_years_say(root, tmp_path):
    for n in (60, 36):
        ok, _why, s, checks, g = _judge(root, tmp_path, n, OLD, holdout_edge=-0.6)
        assert not ok and not G._wants_old_years(checks, s, g)          # and no tester time is spent on it


def test_the_thresholds_are_checked(tmp_path, root):
    cfg, g = gold_cfg(tmp_path, root)
    assert (g["gate"]["slow_holdout_min_trades"], g["gate"]["slow_old_min_trades"]) == (15, 50)
    for bad in ({"slow_holdout_min_trades": 51}, {"slow_holdout_min_trades": 0}, {"slow_old_min_trades": 0}):
        cfg["gold"]["gate"] = bad
        with pytest.raises(ValueError, match="slow_holdout_min_trades"):
            load_gold_settings(cfg, root)


# ---------------------------------------------------------------- the gate job of a slow module
def _slow_job(tmp_path, root, hidden=0.12, step=2):
    """A module with ~32 trades in 90 days, good since 2025; its old years: +0.10 R before 2021, `hidden` after."""
    cfg, g = gold_cfg(tmp_path, root, gold=SLOW)
    p = write_module(root)

    def trades(prm, f, t):
        if f == O.TEST_FROM:
            return _trades({y: 0.10 if y < 2021 else hidden for y in range(2019, 2024)})
        edge = 0.8 if prm["slow"] == 50 else 0.5
        return synthetic_trades(f, t, edge, per_day=1, sd=0.5, seed=int(prm["slow"])).iloc[::step]

    fl = FakeLauncher(root, tmp_path / "common", trades_fn=trades)
    tst = T.Tester(cfg, g, root, launcher=fl)
    _res, text = G.run_test(p, None, "2024-01-01", "2024-06-01", cfg, g, root, tester=tst)
    assert ("a slow module" in text) is (step > 1), text
    jid = G.request_gate(p, cfg, g, root)
    return cfg, g, tst, fl, load_module(p, root), jid


def _result(root, m):
    with GoldRegistry(root=root) as reg:
        return reg.gate_result(m.name, m.version)


@pytest.mark.parametrize("hidden, passed", [(0.12, 1), (-0.05, 0)])
def test_a_slow_module_is_judged_on_the_unseen_old_years_too(tmp_path, root, hidden, passed):
    cfg, g, tst, fl, m, jid = _slow_job(tmp_path, root, hidden)
    assert "done" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]
    r = _result(root, m)
    assert r["passed"] == passed, json.loads(r["checks_json"])
    assert len(fl.runs) == 1 + 2 + 1                    # the test, two grid points, the chosen one on the old years
    ini = parse_ini(fl.runs[-1])
    assert (ini["Model"], ini["Deposit"]) == ("1", "3000000")
    assert (ini["FromDate"], ini["ToDate"]) == ("2018.07.01", "2023.12.31")
    assert all(parse_ini(x)["Model"] == "4" for x in fl.runs[:-1])
    with GoldRegistry(root=root) as reg:
        old, = reg.runs(kind="old")                             # recorded, or the journal scan would taint the version
        assert old["job_id"] == jid and json.loads(old["params_json"]) == json.loads(r["summary_json"])["params"]
        assert len(reg.runs(kind="gate", job_id=jid)) == 2 and G.scan_taints(g, root) == []
    # research runs read whether 2021-2023 were above 0, never how far; the human's report has the figures
    avg = f"{json.loads(r['summary_json'])['old_years']['hidden']['avg_r']:+.3f} R"
    seen = (root / r["report"]).read_text(encoding="utf-8")
    full = G.full_report_path(m.name, m.version, root).read_text(encoding="utf-8")
    assert avg in full and avg not in seen and f"2021-2023: {'' if passed else 'not '}above 0 (" in seen
    assert f"2021〜2023 年もプラスが条件: 1 回平均 {float(avg.split()[0]):+.2f} R" in gate_text(r, root)


def test_a_module_with_enough_holdout_trades_takes_no_extra_run(tmp_path, root):
    cfg, g, tst, fl, m, jid = _slow_job(tmp_path, root, step=1)
    assert "done" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]
    r = _result(root, m)
    assert r["passed"] == 1 and len(fl.runs) == 1 + 2 and "2021〜2023" not in gate_text(r, root)


def test_a_tester_that_gives_no_result_is_tried_again_and_then_fails_the_module(tmp_path, root, monkeypatch):
    cfg, g, tst, fl, m, jid = _slow_job(tmp_path, root)
    monkeypatch.setattr(T, "RUN_RETRY_S", 0)
    real, asked = tst.run, []

    def run(spec, **kw):
        if spec.kind != "old":
            return real(spec, **kw)
        asked.append(spec.run_id)
        if len(asked) == 1:
            raise T.TesterBusy("another tester job is running")          # waits, not counted as a try
        return T.RunResult(spec, T.NOT_RUN, message="crashed at start")

    monkeypatch.setattr(tst, "run", run)
    for _ in range(G.GATE_OLD_YEARS_TRIES):
        assert "running" in G.run_gate_jobs(cfg, g, root, tester=tst)[0] and _result(root, m) is None
    assert "done" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]
    r = _result(root, m)
    assert r["passed"] == 0 and "crashed at start" in r["checks_json"] and "結果が出ませんでした" in gate_text(r, root)
    assert len(asked) == 1 + G.GATE_OLD_YEARS_TRIES
    with GoldRegistry(root=root) as reg:
        assert reg.runs(kind="old") == []                       # nothing ran, so nothing is recorded


def test_the_verdict_waits_for_a_research_run_that_began_meanwhile(tmp_path, root, monkeypatch):
    cfg, g, tst, fl, m, jid = _slow_job(tmp_path, root)
    lock, real = paths(root).research_lock, tst.run

    def run(spec, **kw):
        res = real(spec, **kw)
        if spec.kind == "old":
            lock.write_text("run", encoding="utf-8")
        return res

    monkeypatch.setattr(tst, "run", run)
    assert "running" in G.run_gate_jobs(cfg, g, root, tester=tst)[0] and _result(root, m) is None
    lock.unlink()
    n = len(fl.runs)
    assert "done" in G.run_gate_jobs(cfg, g, root, tester=tst)[0]
    assert _result(root, m)["passed"] == 1 and len(fl.runs) == n         # from the kept figures, not run again


def test_an_imported_slow_job_goes_back_to_the_worker(tmp_path, root):
    cfg, g, tst, fl, m, jid = _slow_job(tmp_path, root)
    fl.mode = "timeout"
    G.run_gate_jobs(cfg, g, root, tester=tst)
    G.run_gate_jobs(cfg, g, root, tester=tst)
    with GoldRegistry(root=root) as reg:
        st = json.loads(reg.job(jid)["state_json"])
        assert reg.job(jid)["status"] == "manual"
    f, t = (date.fromisoformat(x) for x in st["window"])
    for rid, p in zip(st["run_ids"], m.grid()):
        write_outputs(tmp_path / "common", rid, m.version, root, fl.trades_fn(p, f, t), f, t)
        write_agent_journal(tmp_path / "MT5", f"GoldTest_{m.name}_{m.version}.ex5", rid, f, t, g["symbol"], f)
    assert "still has to run it on the old years" in G.import_manual(jid, cfg, g, root, tester=tst)
    fl.mode = "ok"
    assert "done" in G.run_gate_jobs(cfg, g, root, tester=tst)[0] and _result(root, m)["passed"] == 1


# ---------------------------------------------------------------- the passes that have none yet
def _pass_with_log(root, name, **kw):
    """A pass whose gate log holds one trade cost of 0.02 R."""
    m = _passed(root, name, summary={"chosen": 0, "holdout_start": "2026-09-25"}, **kw)
    rid = f"g_{name}"
    with GoldRegistry(root=root) as reg:
        reg.update_job(int(reg.gate_result(m.name, m.version)["job_id"]), "done", {"run_ids": [rid]})
    d = paths(root).runs / rid
    d.mkdir(parents=True)
    t = synthetic_trades(date(2026, 1, 5), date(2026, 12, 1), 0.2, spread_cost=20.0)
    t.loc[t["close_time"] >= "2026-09-25", "spread_cost"] = 500.0       # the holdout is not looked at
    for c in ("signal_time", "open_time", "close_time"):
        t[c] = t[c].dt.strftime("%Y.%m.%d %H:%M:%S")
    t.to_csv(d / f"{rid}.csv", index=False)
    return m


def _old_tester(tmp_path, root, hidden=-0.05):
    cfg, g = gold_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common",
                      trades_fn=lambda p, f, t: _trades({y: 0.10 if y < 2021 else hidden for y in range(2019, 2024)}))
    return cfg, g, fl, T.Tester(cfg, g, root, launcher=fl)


def _events(root, m):
    with GoldRegistry(root=root) as reg:
        return [json.loads(e["detail_json"]) for e in reg.forward_events(m.name, m.version) if e["event"] == O.EVENT]


def test_every_pass_is_run_once_the_ones_nearest_to_live_first(tmp_path, root):
    a, b, c = (_pass_with_log(root, n) for n in ("gold_waits", "gold_runs", "gold_asked"))
    _enter(root, b, 1.0)
    _enter(root, c, 2.0)
    with GoldRegistry(root=root) as reg:
        reg.forward_event(c.name, c.version, "alarm", {})
        before = {m.name: reg.status(m.name, m.version) for m in (a, b, c)}
    cfg, g, fl, tst = _old_tester(tmp_path, root)
    out = O.check_passes(cfg, g, root, tester=tst)
    assert [x.split()[0] for x in out] == ["gold_asked", "gold_runs", "gold_waits"], out
    fig, = _events(root, a)
    assert fig["cost"] == pytest.approx(0.02) and fig["seen"]["avg_r"] == pytest.approx(0.10 + 0.03 - 0.02)
    with GoldRegistry(root=root) as reg:
        assert {m.name: reg.status(m.name, m.version) for m in (a, b, c)} == before          # a record, no change
        assert reg.count_tests() == 0 and G.scan_taints(g, root) == []
    assert O.check_passes(cfg, g, root, tester=tst) == [] and len(fl.runs) == 3
    rep = (paths(root).reports / "old_years.md").read_text(encoding="utf-8")
    assert "gold_asked" in rep and "| +0.110 R |" in rep and "プラスではない" in rep
    assert f"{fig['hidden']['avg_r']:+.3f}" not in rep and str(fig["hidden"]["n"]) not in rep.split("|---|---|")[1]


def test_the_old_years_wait_for_research_runs_and_gate_jobs(tmp_path, root):
    m = _pass_with_log(root, "gold_waits")
    cfg, g, fl, tst = _old_tester(tmp_path, root)
    lock = paths(root).research_lock
    lock.write_text("run", encoding="utf-8")
    assert "wait" in O.check_passes(cfg, g, root, tester=tst)[0]
    lock.unlink()
    with GoldRegistry(root=root) as reg:
        jid = reg.request_gate("gold_next", "n1", "gold_trend", 2, None)
        assert O.check_passes(cfg, g, root, tester=tst) == [] and fl.runs == []
        reg.update_job(jid, "done")
    real = tst.run
    tst.run = lambda spec, **kw: (real(spec, **kw), lock.write_text("run", encoding="utf-8"))[0]
    assert "wait" in O.check_passes(cfg, g, root, tester=tst)[-1] and _events(root, m) == []  # its end would remove it
    lock.unlink()
    tst.run = real
    assert len(O.check_passes(cfg, g, root, tester=tst)) == 1 and len(_events(root, m)) == 1


def test_a_pass_without_a_result_is_left_alone_after_three_tries(tmp_path, root):
    m = _pass_with_log(root, "gold_waits")
    cfg, g, fl, tst = _old_tester(tmp_path, root)
    fl.mode = "no_output"
    out = [O.check_passes(cfg, g, root, tester=tst) for _ in range(O.TRIES + 1)]
    assert [len(x) for x in out] == [1, 1, 1, 0] and _events(root, m) == []
    assert [x[0].startswith("FAILED") for x in out[:3]] == [False, False, True]     # told once, by the ops service


def test_the_question_for_live_says_how_the_module_did_in_the_old_years(root):
    m = _pass_with_log(root, "gold_asked")
    q: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), q, root=root)

    async def ask() -> str:
        with GoldRegistry(root=root) as reg:
            reg.forward_event(m.name, m.version, "alarm", {"why": "x"})
        await w.check_forward()
        return (await q.get())["text"]

    assert "まだ終わっていません" in asyncio.run(ask())
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, O.EVENT, O.figures(_trades({2019: 0.05, 2020: -0.2, 2022: -0.1}), 0.03))
    text = asyncio.run(ask())
    assert "1 回平均 -0.08R" in text and "3 年のうち 1 年がプラス" in text and "2024 年からの相場でだけ" in text
