"""moomoo / US equities kept separate from HL (human decision 2026-12-15): equity messages reach only the equity
Discord channel, the equity research run has its own prompt, run log and 日報, and short selling is allowed."""
import asyncio
import json
import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace

from botterter.agent import report as report_mod
from botterter.agent import research as R
from botterter.agent.research import RunRecord
from botterter.equity.settings import load_moomoo_limits
from botterter.ops.discord_bot import HL_ROUTES, route
from botterter.ops.equity_watch import EquityWatch

ROOT = Path(__file__).resolve().parents[1]


# ---- Discord routing ----------------------------------------------------------------------------------------------
def test_equity_events_go_only_to_the_equity_channel():
    ids = {"alerts": 1, "approvals": 2, "daily": 3, "trade": 4, "equity": 5}
    for kind in [*HL_ROUTES, "info", "anything"]:
        assert route({"kind": kind, "text": "x", "domain": "moomoo"}, ids) == "equity"
        assert route({"kind": kind, "text": "x"}, ids) != "equity"


def test_equity_events_are_dropped_without_the_equity_channel():
    ids = {"alerts": 1, "approvals": 2, "daily": 3, "trade": 4}
    for kind in [*HL_ROUTES, "info"]:
        assert route({"kind": kind, "text": "x", "domain": "moomoo"}, ids) is None


def test_ops_equity_task_alerts_are_tagged():
    src = (ROOT / "src" / "botterter" / "ops" / "app.py").read_text(encoding="utf-8")
    assert '"equity_watch": equity_watch.run' in src
    assert '{"domain": "moomoo"} if name.startswith("equity")' in src


# ---- equity watch -------------------------------------------------------------------------------------------------
def _drain(q: asyncio.Queue) -> list[dict]:
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


def _setup(tmp_path: Path) -> tuple[SimpleNamespace, Path]:
    (tmp_path / "state").mkdir()
    (tmp_path / "data").mkdir()
    con = sqlite3.connect(tmp_path / "state" / "eq_hypotheses.sqlite")
    con.execute("create table confirmations (seq integer primary key autoincrement, name text, file_hash text, "
                "ts real, horizon integer, side text, e real, passed integer, detail_json text)")
    con.commit()
    con.close()
    con = sqlite3.connect(tmp_path / "state" / "eq_registry.sqlite")
    con.execute("create table runs (id integer primary key autoincrement, name text, ts real, passed integer, "
                "n_trials integer, params_json text, oos_json text, dsr_json text, checks_json text, report text)")
    con.commit()
    con.close()
    return SimpleNamespace(data_dir=tmp_path / "data"), tmp_path


def test_equity_watch_posts_new_records_tagged_moomoo(tmp_path):
    s, root = _setup(tmp_path)
    runs = root / "state" / "eq_agent_runs.jsonl"
    runs.write_text(json.dumps({"run_id": "old", "started": 1, "finished": 2}) + "\n", encoding="utf-8")
    q: asyncio.Queue = asyncio.Queue()
    w = EquityWatch(s, q, root=root)
    asyncio.run(w.tick())
    assert _drain(q) == []                         # first start: existing records are not re-posted

    now = time.time()
    with runs.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"run_id": "r2", "started": now - 600, "finished": now, "warnings": ["w1"],
                            "strategies": [{"name": "eq_x", "to": "rejected"}]}) + "\n")
    (root / "state" / "eq_agent_skips.jsonl").write_text(json.dumps({"scheduled": now, "reason": "busy"}) + "\n",
                                                        encoding="utf-8")
    con = sqlite3.connect(root / "state" / "eq_hypotheses.sqlite")
    con.execute("insert into confirmations (name, horizon, side, e, passed, detail_json) values "
                "('eq_h', 5, 'follow', 3.2, 0, ?)", (json.dumps({"confirm": {"net_bps": 12.0, "t": 1.1}}),))
    con.commit()
    con.close()
    con = sqlite3.connect(root / "state" / "eq_registry.sqlite")
    con.execute("insert into runs (name, passed, oos_json, checks_json, report) values ('eq_x', 0, ?, ?, NULL)",
                (json.dumps({"alpha_total": -0.02, "alpha_sharpe": -0.3, "beta": 0.4}),
                 json.dumps({"oos_alpha": [False, "x"], "causality": [True, "ok"]})))
    con.commit()
    con.close()
    (s.data_dir / "eq_state.json").write_text(json.dumps({
        "last_update": time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime()), "last_rows": {"1d": 250},
        "last_error_count": 1, "last_errors": ["US.XYZ: boom"]}), encoding="utf-8")
    asyncio.run(w.tick())
    evs = _drain(q)
    assert evs and all(e["domain"] == "moomoo" for e in evs)
    text = "\n".join(e["text"] for e in evs)
    for needle in ("r2", "w1", "スキップ", "eq_h", "不合格", "eq_x", "FAIL", "oos_alpha", "株データ更新", "US.XYZ"):
        assert needle in text, needle
    asyncio.run(w.tick())
    assert _drain(q) == []                         # each record is posted once
    assert json.loads((root / "state" / "eq_watch.json").read_text(encoding="utf-8"))["confirm_seq"] == 1


def test_equity_watch_alerts_stale_data_once(tmp_path):
    s, root = _setup(tmp_path)
    (s.data_dir / "eq_state.json").write_text(json.dumps({"last_update": "2020-01-01T00:00:00+00:00"}),
                                              encoding="utf-8")
    q: asyncio.Queue = asyncio.Queue()
    w = EquityWatch(s, q, root=root)
    asyncio.run(w.tick())
    asyncio.run(w.tick())
    evs = _drain(q)
    assert len(evs) == 1 and evs[0]["domain"] == "moomoo" and "更新されていません" in evs[0]["text"]


# ---- research runs ------------------------------------------------------------------------------------------------
def test_equity_research_has_its_own_prompt_log_and_report():
    eq, hl = R.domain_cfg("eq"), R.domain_cfg("hl")
    for k in ("prompt", "runs_log", "report_file", "report_dir", "skips_log"):
        assert eq[k] != hl[k], k
    p = R.render_prompt("RID", 1, 4, 1, domain="eq")
    assert "eq-RID" in p and "eq screen" in p and "research/eq_daily_report.md" in p and "{max" not in p
    assert "botterter screen hypotheses" not in p.replace("eq screen", "")
    assert "NOT part of this run" in R.render_prompt("RID", 1, domain="hl")


def test_equity_daily_report_is_separate(tmp_path, monkeypatch):
    monkeypatch.setattr(report_mod, "_eq_pipeline_lines", lambda: ["- registry (equity): empty"])
    rec = RunRecord(run_id="r1", started=time.time() - 60, finished=time.time(), summary="株の報告")
    path = report_mod.write_daily_report(rec, tmp_path / "eq_daily", domain="eq")
    text = path.read_text(encoding="utf-8")
    assert path.parent.name == "eq_daily" and "株" in text.splitlines()[0]
    assert "collector" not in text and "過去24hの候補" not in text and "registry (equity)" in text


def test_agent_cli_and_task_take_a_domain():
    cli = (ROOT / "src" / "botterter" / "cli.py").read_text(encoding="utf-8")
    assert '"--domain", choices=["hl", "eq", "fx", "gold", "jp225", "majors"], default="hl"' in cli
    ps = (ROOT / "scripts" / "install_agent_task.ps1").read_text(encoding="utf-8")
    assert "--domain $Domain" in ps and "botterter-agent-eq" in ps


# ---- shorts ------------------------------------------------------------------------------------------------------
def test_repo_allows_shorts_but_not_trading():
    lim = load_moomoo_limits(ROOT)
    assert lim.allow_short is True                 # human decision 2026-12-15
    assert lim.trading_enabled is False and lim.trd_env == "SIMULATE"
