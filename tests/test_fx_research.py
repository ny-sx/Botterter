"""FX stage 2 wiring (2026-12-18): the `--domain fx` research run has its own prompt, run log, 日報 and reviewer; FX
messages reach only the FX Discord channels; the ops service watches FX runs, gate results, the sweep and the
demo engine."""
import asyncio
import json
import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace

from botterter.agent import report as report_mod
from botterter.agent import research as R
from botterter.agent import strategy_status as SS
from botterter.agent.research import RunRecord
from botterter.ops.discord_bot import HL_ROUTES, route
from botterter.ops.fx_watch import FxWatch

ROOT = Path(__file__).resolve().parents[1]


# ---- Discord routing ----------------------------------------------------------------------------------------------
def test_fx_events_go_only_to_the_fx_channels():
    ids = {"alerts": 1, "approvals": 2, "daily": 3, "trade": 4, "equity": 5, "strategy": 6, "eq_strategy": 7,
           "fx": 8, "fx_strategy": 9}
    for kind in [*HL_ROUTES, "info", "anything"]:
        want = "fx_strategy" if kind == "strategy" else "fx"
        assert route({"kind": kind, "text": "x", "domain": "mt5"}, ids) == want
        assert route({"kind": kind, "text": "x"}, ids) not in ("fx", "fx_strategy")
        assert route({"kind": kind, "text": "x", "domain": "moomoo"}, ids) not in ("fx", "fx_strategy")
    no_strat = {k: v for k, v in ids.items() if k != "fx_strategy"}       # status falls back to the FX channel
    assert route({"kind": "strategy", "text": "x", "domain": "mt5"}, no_strat) == "fx"
    no_fx = {k: v for k, v in ids.items() if k not in ("fx", "fx_strategy")}
    for kind in [*HL_ROUTES, "info"]:
        assert route({"kind": kind, "text": "x", "domain": "mt5"}, no_fx) is None     # dropped, never elsewhere


def test_ops_runs_the_fx_watch_and_tags_its_alerts():
    src = (ROOT / "src" / "botterter" / "ops" / "app.py").read_text(encoding="utf-8")
    assert '"fx_watch": fx_watch.run' in src and '{"domain": "mt5"} if name.startswith("fx")' in src
    bot = (ROOT / "src" / "botterter" / "ops" / "discord_bot.py").read_text(encoding="utf-8")
    assert 'secrets["DISCORD_CHANNEL_FX"]' in bot and 'secrets["DISCORD_CHANNEL_FX_STRATEGY"]' in bot


# ---- the FX watch -------------------------------------------------------------------------------------------------
def _drain(q: asyncio.Queue) -> list[dict]:
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


def _engine_status(root: Path, **kw) -> None:
    st = {"ts": int(time.time() * 1000), "account": {"equity": 10_500, "currency": "JPY"}, "start_equity": 10_000,
          "stopped": False, "calendar": {"state": "on"},
          "books": {"seed_trend_h4": {"version": "abc", "tf": "H4", "status": "active", "validated": False,
                                      "sharpe_used": 0.5, "cum_pnl": 120.0}}}
    st.update(kw)
    p = root / "state" / "fx" / "engine_status.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st), encoding="utf-8")


def test_fx_watch_posts_runs_gate_results_and_the_sweep_once_tagged_mt5(tmp_path):
    st = tmp_path / "state"
    st.mkdir()
    con = sqlite3.connect(st / "fx_registry.sqlite")
    con.execute("create table runs (id integer primary key autoincrement, name text, ts real, passed integer, "
                "n_trials integer, params_json text, oos_json text, dsr_json text, checks_json text, report text)")
    con.commit()
    con.close()
    runs = st / "fx_agent_runs.jsonl"
    runs.write_text(json.dumps({"run_id": "old", "started": 1, "finished": 2}) + "\n", encoding="utf-8")
    q: asyncio.Queue = asyncio.Queue()
    w = FxWatch(SimpleNamespace(data_dir=tmp_path / "data"), q, root=tmp_path)
    asyncio.run(w.tick())
    assert _drain(q) == []                         # first start: existing records are not re-posted

    now = time.time()
    started = now - 600
    with runs.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"run_id": "r2", "started": started, "finished": now, "warnings": ["w1"],
                            "strategies": [{"name": "fx_fix_fade", "to": "rejected"}]}) + "\n")
    sp = SS.status_path(started, "fx", tmp_path)
    sp.parent.mkdir(parents=True)
    sp.write_text("📋 FX の戦略の現状", encoding="utf-8")
    (st / "fx_agent_skips.jsonl").write_text(json.dumps({"scheduled": now, "reason": "busy"}) + "\n",
                                             encoding="utf-8")
    con = sqlite3.connect(st / "fx_registry.sqlite")
    con.execute("insert into runs (name, passed, oos_json, dsr_json, checks_json, report) values "
                "('fx_fix_fade', 0, ?, ?, ?, NULL)",
                (json.dumps({"total_return": -0.04, "sharpe": -0.2, "holdout_return": -0.01}),
                 json.dumps({"dsr": 0.01}), json.dumps({"oos_return": [False, "x"], "causality": [True, "ok"]})))
    con.commit()
    con.close()
    (tmp_path / "reports" / "fx_factors.md").write_text("# FX\n## Leads (3)\n", encoding="utf-8")
    asyncio.run(w.tick())
    evs = _drain(q)
    assert evs and all(e["domain"] == "mt5" for e in evs)
    assert [e["kind"] for e in evs].count("strategy") == 1
    text = "\n".join(e["text"] for e in evs)
    for needle in ("r2", "w1", "スキップ", "fx_fix_fade", "FAIL", "oos_return", "リード 3 件", "FX の戦略の現状"):
        assert needle in text, needle
    asyncio.run(w.tick())
    assert _drain(q) == []                         # each record is posted once


def test_fx_watch_alerts_on_the_engine_once(tmp_path):
    _engine_status(tmp_path)
    q: asyncio.Queue = asyncio.Queue()
    w = FxWatch(SimpleNamespace(data_dir=tmp_path / "data"), q, root=tmp_path)
    asyncio.run(w.tick())
    assert _drain(q) == []                         # a healthy engine says nothing

    books = {"seed_trend_h4": {"version": "abc", "tf": "H4", "status": "disabled", "reason": "loss limit"}}
    _engine_status(tmp_path, stopped=True, calendar={"state": "stale"}, books=books)
    asyncio.run(w.tick())
    asyncio.run(w.tick())
    evs = _drain(q)
    text = "\n".join(e["text"] for e in evs)
    assert len(evs) == 3 and all(e["domain"] == "mt5" and e["kind"] == "alert" for e in evs)
    assert "口座停止" in text and "stale" in text and "seed_trend_h4" in text and "loss limit" in text

    _engine_status(tmp_path, ts=int((time.time() - 3600) * 1000))      # silent for an hour, calendar back
    asyncio.run(w.tick())
    text = "\n".join(e["text"] for e in _drain(q))
    assert "60 分更新されていません" in text and "復旧" in text


# ---- the research run ---------------------------------------------------------------------------------------------
def test_fx_research_has_its_own_prompt_log_report_and_reviewer(monkeypatch):
    fx, eq, hl = R.domain_cfg("fx"), R.domain_cfg("eq"), R.domain_cfg("hl")
    for k in ("prompt", "runs_log", "report_file", "report_dir", "skips_log"):
        assert fx[k] not in (eq[k], hl[k]), k
    p = R.render_prompt("RID", 2, 4, 1, domain="fx")
    assert "fx-RID" in p and "fx backtest" in p and "research/fx_daily_report.md" in p and "{max" not in p
    assert "at most 2 strategies" in p
    from botterter.agent import review
    from botterter.fx import gate

    monkeypatch.setattr(gate, "registry", lambda root=None: "the FX registry")     # no state/ file on this PC
    reg, d = review._domain_paths("fx")
    assert d == ROOT / "strategies" / "fx" and reg == "the FX registry"
    assert review.prompt_file("fx").exists() and "{path}" in review.prompt_file("fx").read_text(encoding="utf-8")


def test_fx_daily_report_is_separate_and_in_japanese(tmp_path, monkeypatch):
    monkeypatch.setattr(report_mod, "_fx_pipeline_lines", lambda: ["- 戦略（FX ゲート）: まだありません"])
    rec = RunRecord(run_id="r1", started=time.time() - 60, finished=time.time(), summary="FX の報告",
                    warnings=["strategies/fx/fx_x.py was written but never recorded through the gate"])
    rec.strategies = [{"name": "fx_x", "from": None, "to": "paper", "report": "reports/fx_backtests/fx_x.md"}]
    path = report_mod.write_daily_report(rec, tmp_path / "fx_daily", domain="fx")
    text = path.read_text(encoding="utf-8")
    assert path.parent.name == "fx_daily" and "FX" in text.splitlines()[0]
    assert "ゲートを通していません" in text and "ゲート合格（デモ口座で取引）" in text
    assert "全体の状況（FX）" in text and "collector" not in text and "過去24hの候補" not in text


def test_fx_status_lists_the_engine_books_and_gate_verdicts(tmp_path):
    _engine_status(tmp_path)
    from botterter.fx.gate import registry

    reg = registry(tmp_path)
    now = time.time()
    reg.db.execute("insert into strategies (name, family, path, status, params_json, created, updated, last_report) "
                   "values ('seed_trend_h4', 'fx_other', 'strategies/fx/seed_trend_h4.py', 'rejected', '{}', ?, ?, "
                   "NULL)", (now, now))
    reg.db.commit()
    reg.db.close()
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "fx_factors.md").write_text("## Leads (5)\n", encoding="utf-8")
    text = SS.build("fx", tmp_path)
    assert "FX（MT5・XM）" in text and "10,500 JPY（開始比 +5.0%）" in text
    assert "`seed_trend_h4` [H4]：取引中、未検証（試験用の Sharpe） 0.50" in text and "ゲート不合格" in text
    assert "リード 5 件" in text


def test_agent_cli_and_tasks_take_the_fx_domain():
    cli = (ROOT / "src" / "botterter" / "cli.py").read_text(encoding="utf-8")
    assert '"--domain", choices=["hl", "eq", "fx", "gold", "jp225", "majors"], default="hl"' in cli
    ps = (ROOT / "scripts" / "install_agent_task.ps1").read_text(encoding="utf-8")
    assert '"hl", "eq", "fx", "gold"' in ps and '"fx" = @("07:00")' in ps
    fx = (ROOT / "scripts" / "install_fx_tasks.ps1").read_text(encoding="utf-8")
    assert '"fx sweep"' in fx and "-Action @($da, $sw)" in fx


def test_the_fx_gate_trials_are_append_only_records():
    from botterter.agent.integrity import APPEND_ONLY

    assert APPEND_ONLY["state/fx_registry.sqlite"] == {"gate_calls": "id"}
