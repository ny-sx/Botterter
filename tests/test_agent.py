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


def _git(root, *args):
    import subprocess
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout


def test_commit_all_only_agent_paths_and_refuses_secrets(tmp_path):
    from botterter.agent.gitlog import commit_all, git_exe

    if git_exe() is None:
        import pytest
        pytest.skip("git not available")
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@example.invalid")
    _git(root, "config", "user.name", "t")
    _mk(root, "src/engine.py", "x = 1\n")
    _mk(root, "wiki/index.md", "start\n")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "init")

    _mk(root, "src/engine.py", "x = 2  # human work in progress\n")
    _mk(root, "wiki/index.md", "start\nnew line\n")
    _mk(root, "hypotheses/h.py", "CONFIRM = None\n")
    _mk(root, "notes.txt", "stray file\n")
    assert commit_all("agent run 1", root)
    committed = set(_git(root, "show", "--name-only", "--format=", "HEAD").split())
    assert committed == {"wiki/index.md", "hypotheses/h.py"}
    status = _git(root, "status", "--porcelain")
    assert "src/engine.py" in status and "notes.txt" in status          # left for the human

    assert commit_all("agent run 2", root) is None                        # nothing new in agent paths

    _mk(root, "reports/r.md", "HL_API_WALLET_PRIVATE_KEY=0x" + "ab" * 32 + "\n")
    head = _git(root, "rev-parse", "HEAD")
    assert commit_all("agent run 3", root) is None                        # refused
    assert _git(root, "rev-parse", "HEAD") == head
    assert "reports/" not in _git(root, "diff", "--cached", "--name-only")   # unstaged again


def test_find_secrets_ignores_tx_hashes():
    from botterter.agent.gitlog import find_secrets

    diff = "+++ b/reports/x.md\n+trade hash 0x" + "cd" * 32 + " by 0x" + "ef" * 20 + "\n"
    assert find_secrets(diff) == []
    assert find_secrets("+++ b/wiki/a.md\n+-----BEGIN EC PRIVATE KEY-----\n") == ["wiki/a.md: pattern #1"]


def test_old_protected_snapshots_are_pruned(tmp_path):
    import os
    import time as _t

    from botterter.agent.integrity import prune_snapshots

    runs = tmp_path / "agent_runs"
    for name, age_days in (("old", 20), ("new", 1), ("current", 30)):
        snap = runs / name / "protected_snapshot"
        (snap / "src").mkdir(parents=True)
        (runs / name / "protected_manifest.json").write_text("{}", encoding="utf-8")
        t = _t.time() - age_days * 86400
        os.utime(snap, (t, t))
    assert prune_snapshots(runs, keep_days=14, keep=runs / "current") == 1
    assert not (runs / "old" / "protected_snapshot").exists() and (runs / "old" / "protected_manifest.json").exists()
    assert (runs / "new" / "protected_snapshot").exists() and (runs / "current" / "protected_snapshot").exists()
