"""Collector error alerts fire on bursts, not on every error once the cumulative counter passed 5 (2026-12-10)."""
import asyncio
import json
import time

from botterter.config import load_settings
from botterter.ops import app as A


def _monitor(tmp_path, monkeypatch):
    s = load_settings()
    monkeypatch.setattr(A, "PROJECT_ROOT", tmp_path)
    (tmp_path / "state").mkdir()
    m = A.Monitor(s, asyncio.Queue(), None)
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setattr(type(m.s), "data_dir", property(lambda self: data), raising=False)
    return m, data / "_status.json"


def _write(p, errors):
    p.write_text(json.dumps({"updated": time.time(), "components": {
        "stream/hyperliquid": {"errors": errors, "last_error": "websocket closed", "last_error_at": time.time()}}}))


def test_single_reconnects_do_not_alert_but_a_burst_does(tmp_path, monkeypatch):
    m, p = _monitor(tmp_path, monkeypatch)
    for n in (14, 15, 16):                  # first look, then one reconnect at a time
        _write(p, n)
        asyncio.run(m.check_collector())
    assert m.events.empty()
    _write(p, 17)                           # third new error inside the window
    asyncio.run(m.check_collector())
    text = m.events.get_nowait()["text"]
    assert "10分で 3 件" in text and "websocket closed" in text
