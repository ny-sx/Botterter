"""Daily backup of state/ to a folder on C: (human decision 2026-12-23, ops/backup.py)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta

from botterter.ops.backup import backup_state


def _db(p, rows):
    p.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(p)
    c.execute("create table t (x integer)")
    c.executemany("insert into t values (?)", [(r,) for r in rows])
    c.commit()
    return c


def test_backup_copies_databases_records_and_pinned_modules_but_not_runs(tmp_path):
    root, dest = tmp_path / "proj", tmp_path / "bk"
    st = root / "state"
    open_conn = _db(st / "fx" / "gold" / "registry.sqlite", [1, 2, 3])        # still open by a writer
    _db(st / "discovery.sqlite", [7]).close()
    (st / "gold_agent_runs.jsonl").write_text('{"a": 1}\n', encoding="utf-8")
    (st / "fx" / "gold" / "host_fwd.json").write_text(json.dumps({"build_id": "fwd-x"}), encoding="utf-8")
    (st / "fx" / "gold" / "modules").mkdir(parents=True)
    (st / "fx" / "gold" / "modules" / "gold_x_abc.mqh").write_text("// pinned", encoding="utf-8")
    (st / "fx" / "gold" / "runs" / "g1").mkdir(parents=True)
    (st / "fx" / "gold" / "runs" / "g1" / "big.json").write_text("{}", encoding="utf-8")
    (st / "agent_runs").mkdir()
    (st / "agent_runs" / "run.json").write_text("{}", encoding="utf-8")
    (st / "tester.lock").write_text("{}", encoding="utf-8")
    res = backup_state(root, dest, now=datetime(2026, 12, 23, 3))
    open_conn.close()
    out = dest / "20261223"
    assert res["dir"] == str(out) and res["databases"] == 2 and res["failed"] == []
    c = sqlite3.connect(out / "fx" / "gold" / "registry.sqlite")
    assert c.execute("select count(*) from t").fetchone()[0] == 3
    c.close()
    assert (out / "gold_agent_runs.jsonl").exists() and (out / "fx" / "gold" / "host_fwd.json").exists()
    assert (out / "fx" / "gold" / "modules" / "gold_x_abc.mqh").read_text(encoding="utf-8") == "// pinned"
    assert not (out / "fx" / "gold" / "runs").exists() and not (out / "agent_runs").exists()
    assert not (out / "tester.lock").exists() and not (dest / "20261223.partial").exists()


def test_backup_keeps_the_newest_days_and_replaces_the_same_day(tmp_path):
    root, dest = tmp_path / "proj", tmp_path / "bk"
    _db(root / "state" / "registry.sqlite", [1]).close()
    d0 = datetime(2026, 12, 1, 3)
    for i in range(5):
        backup_state(root, dest, keep_days=3, now=d0 + timedelta(days=i))
    (dest / "notes").mkdir()                                                  # not a day folder: left alone
    res = backup_state(root, dest, keep_days=3, now=d0 + timedelta(days=4))   # the same day again
    assert sorted(p.name for p in dest.iterdir()) == ["20261203", "20261204", "20261205", "notes"]
    assert res["pruned"] == []


def test_the_ops_monitor_runs_the_backup_once_a_day_and_alerts_on_failures(monkeypatch):
    import asyncio
    from types import SimpleNamespace

    from botterter.ops import app, backup

    calls = []
    results = [{"failed": []}, {"failed": ["x.sqlite: locked"]}]

    def backup_state():
        calls.append(1)
        if len(calls) > 2:
            raise RuntimeError("disk gone")
        return results[len(calls) - 1]
    monkeypatch.setattr(backup, "backup_state", backup_state)
    events: asyncio.Queue = asyncio.Queue()
    m = SimpleNamespace(state={"alerted": {}}, events=events)
    m.emit = lambda kind, text, **kw: events.put({"kind": kind, "text": text, **kw})
    asyncio.run(app.Monitor.check_backup(m))
    asyncio.run(app.Monitor.check_backup(m))                                  # same day: nothing
    assert calls == [1] and events.empty()
    m.state["backup_ts"] = 0
    asyncio.run(app.Monitor.check_backup(m))
    hl, gold = events.get_nowait(), events.get_nowait()                        # the HL channels are not read now
    assert "domain" not in hl and gold["domain"] == "gold" and hl["text"] == gold["text"] and events.empty()
    assert gold["kind"] == "alert" and gold["once"] and "x.sqlite: locked" in gold["text"]
    assert "EA と建玉には影響しません" in gold["text"] and "明日また自動で試します" in gold["text"]
    m.state["backup_ts"] = 0                                                  # the next day, a little earlier
    asyncio.run(app.Monitor.check_backup(m))
    assert "RuntimeError: disk gone" in events.get_nowait()["text"] and events.get_nowait()["domain"] == "gold"
