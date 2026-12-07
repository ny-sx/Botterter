import json
import sys

from botterter.agent import integrity
from botterter.agent.integrity import Snapshot
from botterter.agent.research import _run_claude, render_prompt


def _mk(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    return p


def test_snapshot_restores_and_quarantines(tmp_path, monkeypatch):
    root = tmp_path / "proj"
    monkeypatch.setattr(integrity, "PROTECTED_GLOBS", ["src/**/*.py", "config/gate.yaml"])
    gate = _mk(root, "config/gate.yaml", "min_dsr: 0.5\n")
    mod = _mk(root, "src/pkg/engine.py", "x = 1\n")
    free = _mk(root, "strategies/s.py", "ok\n")
    snap = Snapshot(tmp_path / "run", root)
    snap.take()

    gate.write_text("min_dsr: 0.0\n", encoding="utf-8")   # agent lowers the bar
    mod.unlink()                                          # deletes engine
    _mk(root, "src/pkg/backdoor.py", "evil\n")            # adds a module
    free.write_text("changed\n", encoding="utf-8")        # allowed area

    rep = snap.verify_and_restore()
    assert sorted(rep.restored) == ["config/gate.yaml", "src/pkg/engine.py"]
    assert rep.quarantined == ["src/pkg/backdoor.py"]
    assert gate.read_text(encoding="utf-8") == "min_dsr: 0.5\n"
    assert mod.exists() and not (root / "src/pkg/backdoor.py").exists()
    assert free.read_text(encoding="utf-8") == "changed\n"   # untouched by integrity


def test_render_prompt_fills_placeholders():
    p = render_prompt("RUN1", 3)
    assert "RUN1" in p and "at most **3**" in p and "{" not in p.split("Procedure")[0].replace("{run_id}", "")


def test_run_claude_parses_json_and_handles_timeout(tmp_path):
    fake = tmp_path / "fake_claude.py"
    fake.write_text(
        "import sys, json, time\n"
        "prompt = sys.stdin.read()\n"
        "if 'SLEEP' in prompt: time.sleep(30)\n"
        "print(json.dumps({'type':'result','num_turns':3,'total_cost_usd':0.5,'result':'日報: ok '+str(len(prompt))}))\n",
        encoding="utf-8")
    code, timed_out, data = _run_claude([sys.executable, str(fake)], "hello", 30, tmp_path)
    assert code == 0 and not timed_out and data["num_turns"] == 3 and data["result"].startswith("日報")
    code, timed_out, data = _run_claude([sys.executable, str(fake)], "SLEEP", 1, tmp_path)
    assert timed_out and data == {}
    assert json.loads(json.dumps(data)) == {}
