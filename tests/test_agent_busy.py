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


def test_screen_costs_use_data_before_the_research_cutoff(tmp_path, monkeypatch):
    """2026-12-08 agent report: with the holdout cutoff every coin got the worst cost tier."""
    import time as _t

    import pandas as pd

    from botterter.data.query import CUTOFF_ENV
    from botterter.discovery import screen as S

    day = 86_400_000
    cut = int(_t.time() * 1000) - 45 * day
    ts = [cut - h * 3_600_000 for h in range(1, 30)]
    for dd in {pd.Timestamp(t, unit="ms", tz="UTC").date().isoformat() for t in ts}:
        p = tmp_path / "candles_1h" / "exchange=hyperliquid" / f"date={dd}"
        p.mkdir(parents=True)
        rows = [t for t in ts if pd.Timestamp(t, unit="ms", tz="UTC").date().isoformat() == dd]
        pd.DataFrame({"ts": rows, "symbol": "BTC", "open": 1.0, "high": 1.0, "low": 1.0,
                      "close": 100_000.0, "volume": 1_000.0}).to_parquet(p / "x.parquet")
    monkeypatch.setenv(CUTOFF_ENV, str(cut))
    c = S.hl_costs(tmp_path, ["BTC", "NOPE"])
    worst = S.round_trip_cost_bps(None, *S.load_costs())
    assert c["BTC"] < worst and c["NOPE"] == worst
