"""Busy detection for scheduled research runs (fixed 2026-12-08: synthetic input skipped every night run)."""
import asyncio
import json

from botterter.agent import research as R
from botterter.ops import app as A


def test_synthetic_input_is_ignored(monkeypatch):
    monkeypatch.setattr(R.time, "sleep", lambda s: None)
    monkeypatch.setattr(R, "_cli_claude_cpu_seconds", lambda: 100.0)
    monkeypatch.setattr(R, "_seconds_since_input", lambda: 0.0)      # refreshed continuously
    assert R.user_busy(sample_seconds=0) is None


def test_real_recent_input_counts_as_busy(monkeypatch):
    monkeypatch.setattr(R.time, "sleep", lambda s: None)
    monkeypatch.setattr(R, "_cli_claude_cpu_seconds", lambda: 100.0)
    monkeypatch.setattr(R, "_seconds_since_input", lambda: 120.0)    # 2 min ago
    assert "input" in R.user_busy(sample_seconds=0)


def test_cli_cpu_counts_as_busy_even_with_synthetic_input(monkeypatch):
    monkeypatch.setattr(R.time, "sleep", lambda s: None)
    cpu = iter([100.0, 110.0])
    monkeypatch.setattr(R, "_cli_claude_cpu_seconds", lambda: next(cpu))
    monkeypatch.setattr(R, "_seconds_since_input", lambda: 0.0)
    assert "active" in R.user_busy(sample_seconds=0)


def test_skipped_run_is_posted_once(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "PROJECT_ROOT", tmp_path)
    (tmp_path / "state").mkdir()
    sp = tmp_path / "state" / "agent_skips.jsonl"
    events = []

    class M:
        state = {"agent_runs_seen": 0, "agent_skips_seen": 0}

        async def emit(self, kind, text, **kw):
            events.append((kind, text))

    m = M()
    sp.write_text(json.dumps({"scheduled": 0, "reason": "busy"}) + "\n", encoding="utf-8")
    asyncio.run(A.Monitor.check_agent_skips(m))
    asyncio.run(A.Monitor.check_agent_skips(m))
    assert len(events) == 1 and events[0][0] == "daily" and "スキップ" in events[0][1]
