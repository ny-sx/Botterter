"""The red team before the gate (2026-12-29): what counts as an answer, a stop keeps the version from the gate and tells
research only the kind of defect, one more try after a fix, a failed check changes nothing."""
from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

import pytest

from gold_helpers import gold_cfg, make_root, write_module

from botterter.agent import redteam as RT
from botterter.fx.gold import gate as G
from botterter.fx.gold.cli import status_text
from botterter.fx.gold.mql import load_module
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import paths

STOP = {"verdict": "stop", "category": "overlap", "evidence": "slow_pool を比べる相手から外している", "notes": [], "id": "1"}
PASS = {"verdict": "pass", "category": "none", "evidence": "", "notes": ["薄い"], "id": "2"}


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = make_root(tmp_path)
    monkeypatch.setattr("botterter.fx.gold.settings.PROJECT_ROOT", r)
    for k in ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_BULK_CUTOFF_MS", "BOTTERTER_GOLD_RUN",
              "BOTTERTER_GOLD_CUTOFF_MS"):
        monkeypatch.delenv(k, raising=False)
    return r


def _tested(root, name="gold_ema_cross"):
    """A module with one recorded test, so that it may be sent to the gate."""
    p = write_module(root, name)
    m = load_module(p, root)
    with GoldRegistry(root=root) as reg:
        reg.record_run({"run_id": f"t-{name}", "kind": "test", "name": m.name, "version": m.version,
                        "from_date": "2025-01-01", "to_date": "2025-06-01",
                        "status": "done", "research_run": None})
    return p, m


def _fenced(d: dict) -> str:
    return f"text\n```json\n{json.dumps(d, ensure_ascii=False)}\n```"


def test_a_stop_needs_a_known_kind_of_defect_and_evidence():
    assert RT.parse(_fenced(STOP))["category"] == "overlap"
    assert RT.parse(json.dumps(PASS))["verdict"] == "pass"
    assert RT.parse(_fenced({**PASS, "category": "cost"}))["category"] == "none"
    for bad in ({**STOP, "category": "weak"}, {**STOP, "evidence": " "}, {"verdict": "reject"}):
        assert RT.parse(_fenced(bad)) is None
    assert RT.parse("") is None and RT.parse("{broken") is None


def test_a_stopped_version_never_reaches_the_gate_and_may_be_sent_once_more(tmp_path, root):
    _cfg, g = gold_cfg(tmp_path, root)
    p, m = _tested(root)
    jid = G.request_gate(p, g, root)
    out, warnings = RT.check_queued(None, root, lambda *a: STOP)
    assert out == [{"name": m.name, "version": m.version, "verdict": "stop", "category": "overlap"}] and not warnings
    with GoldRegistry(root=root) as reg:
        assert reg.jobs(("queued", "running")) == [] and reg.status(m.name, m.version) == "gate returned"
    text = status_text(root)
    assert "overlap, may be sent once more" in text and STOP["evidence"] not in text
    assert G.request_gate(p, g, root) == jid                         # the same job: no second gate call
    with GoldRegistry(root=root) as reg:
        assert len(reg.gate_calls_since(0)) == 1 and reg.status(m.name, m.version) == "gate queued"
    RT.check_queued(None, root, lambda *a: {**STOP, "id": "3"})      # checked again, stopped again: final
    assert "overlap, final" in status_text(root)
    with pytest.raises(G.GoldRefused, match="final"):
        G.request_gate(p, g, root)


def test_a_version_that_passed_the_check_stays_queued_and_is_not_checked_twice(tmp_path, root):
    _cfg, g = gold_cfg(tmp_path, root)
    p, m = _tested(root)
    G.request_gate(p, g, root)
    calls = []
    for _ in range(2):
        RT.check_queued(None, root, lambda *a: calls.append(a) or PASS)
    assert len(calls) == 1
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "gate queued"
    with pytest.raises(G.GoldRefused, match="already sent"):
        G.request_gate(p, g, root)


@pytest.mark.parametrize("answer", ["error", "raises"])
def test_a_failed_check_lets_the_version_through_with_a_warning(tmp_path, root, answer):
    _cfg, g = gold_cfg(tmp_path, root)
    p, m = _tested(root)
    G.request_gate(p, g, root)

    def checker(*_a):
        if answer == "raises":
            raise FileNotFoundError("claude CLI not found")
        return {"verdict": "error", "category": "none", "evidence": "timeout", "notes": []}
    out, warnings = RT.check_queued(None, root, checker)
    assert out == [] and len(warnings) == 1 and "unchecked" in warnings[0]
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "gate queued"


def test_sending_again_counts_in_the_budget_of_the_research_run(tmp_path, root, monkeypatch):
    _cfg, g = gold_cfg(tmp_path, root, {"budget": {"gates_per_run": 1}})
    p, _m = _tested(root)
    G.request_gate(p, g, root)
    RT.check_queued(None, root, lambda *a: STOP)
    monkeypatch.setenv("BOTTERTER_GOLD_RUN", "RUN2")
    G.request_gate(p, g, root)
    p2, _m2 = _tested(root, "gold_other_x")
    with pytest.raises(G.GoldRefused, match="gates_per_run"):
        G.request_gate(p2, g, root)


def test_the_check_reads_only_and_keeps_its_files_where_research_may_not_look(tmp_path, root, monkeypatch):
    _cfg, g = gold_cfg(tmp_path, root)
    p, m = _tested(root)
    G.request_gate(p, g, root)
    sent = p.read_text(encoding="utf-8")
    p.write_text(sent.replace("PARAMS:", "# changed after it was sent\nPARAMS:", 1), encoding="utf-8")
    seen = {}

    def fake_run(cmd, prompt, timeout_s, run_dir, env=None):
        seen.update(cmd=cmd, prompt=prompt, dir=run_dir)
        return 0, False, {"result": _fenced(STOP), "total_cost_usd": 0.4}
    monkeypatch.setattr("botterter.agent.research._run_claude", fake_run)
    monkeypatch.setattr("botterter.agent.research.gold_data_env", lambda env: env)
    monkeypatch.setattr("botterter.agent.research.find_claude", lambda s: "claude")
    res = RT.check(SimpleNamespace(get=lambda *a, **k: {}), m.name, m.version, root)
    assert res["verdict"] == "stop" and res["cost_usd_equiv"] == 0.4
    assert seen["cmd"][seen["cmd"].index("--tools") + 1] == "Read,Grep,Glob"
    assert seen["dir"].is_relative_to(paths(root).state / "redteam")
    # the version that goes to the gate, not the file that lies there now (until 2026-12-30)
    text = seen["prompt"].replace("\r\n", "\n")           # on Windows the file has CRLF, and the check gets it as it is
    assert f"<module>\n{sent}" in text and "changed after it was sent" not in seen["prompt"]
    assert f"version `{m.version}`" in seen["prompt"]
    assert not any("{%s}" % k in seen["prompt"] for k in ("forward", "module", "version", "name", "page"))


def test_research_and_its_checkers_cannot_open_the_short_lane():
    """It was made from days that are hidden from them; the rule stood in the text only until 2026-12-30."""
    from botterter.config import PROJECT_ROOT
    for name in ("agent", "reviewer", "fixer"):
        deny = json.loads((PROJECT_ROOT / f"agents/{name}_settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
        assert {"Read(**/strategies/gold_short/**)", "Read(**/wiki/fx_gold/short_lane.md)"} <= set(deny), name
    assert "short_lane.md" in RT.PROMPT_FILE.read_text(encoding="utf-8")


def test_the_daily_record_names_the_kind_and_the_human_gets_the_evidence(tmp_path, root, monkeypatch):
    from botterter.agent import research
    from botterter.ops.gold_watch import GoldWatch

    _cfg, g = gold_cfg(tmp_path, root)
    monkeypatch.setattr("botterter.agent.research.PROJECT_ROOT", root)
    monkeypatch.setattr("botterter.fx.gold.gate.scan_taints", lambda g, root=None: [])
    monkeypatch.setattr(RT, "check", lambda *a: STOP)
    events: asyncio.Queue = asyncio.Queue()
    watch = GoldWatch(SimpleNamespace(), events, root=root)
    ctx = research._gold_before("RUN1")
    ctx["started"] -= 60
    p, m = _tested(root)
    G.request_gate(p, g, root)
    rec = research.RunRecord(run_id="RUN1", started=ctx["started"])
    research._gold_after(SimpleNamespace(get=lambda *a, **k: {}), {"reviewer_enabled": False}, rec, ctx, set())
    assert [s["to"] for s in rec.strategies] == ["gate returned"]
    said = "\n".join(rec.warnings)
    assert "差し戻し（今の戦略との重なり）" in said and STOP["evidence"] not in said
    asyncio.run(watch.check_returned())
    asyncio.run(watch.check_returned())
    post = events.get_nowait()
    assert events.empty() and post["kind"] == "gate" and STOP["evidence"] in post["text"]
