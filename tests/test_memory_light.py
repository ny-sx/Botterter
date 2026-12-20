"""Operating-PC memory work (2026-12-20): measurement (memstat) and the behaviour-neutral slimming."""
from __future__ import annotations

import json
import logging
import sys

import pytest

from botterter import memstat


@pytest.mark.skipif(sys.platform != "win32", reason="GetProcessMemoryInfo is Windows only")
def test_memstat_snapshot_positive():
    s = memstat.snapshot()
    assert set(s) == {"ws_mb", "ws_peak_mb", "private_mb", "private_peak_mb"}
    assert all(v > 0 for v in s.values())
    assert s["ws_peak_mb"] >= s["ws_mb"] and s["private_peak_mb"] >= s["private_mb"]
    assert "private" in memstat.fmt(s)


def test_memstat_off_windows(monkeypatch):
    monkeypatch.setattr(memstat.sys, "platform", "linux")
    assert memstat.snapshot() == {}
    assert memstat.fmt({}) == "n/a"


@pytest.mark.skipif(sys.platform != "win32", reason="GetProcessMemoryInfo is Windows only")
def test_memstat_job_logs_before_after(caplog):
    log = logging.getLogger("test.memstat")
    with caplog.at_level(logging.INFO, logger="test.memstat"):
        with memstat.job(log, "unit"):
            _ = bytearray(8 * 1024 * 1024)
    assert any("mem unit: before" in r.getMessage() and "| after" in r.getMessage() for r in caplog.records)


def test_collector_status_carries_mem(tmp_path):
    from botterter.collectors.status import Status

    st = Status(tmp_path / "_status.json")
    st.dump(mem=memstat.snapshot(), buffered=3)
    d = json.loads((tmp_path / "_status.json").read_text(encoding="utf-8"))
    assert "mem" in d and d["buffered"] == 3
