"""fsutil.replace_atomic (2026-12-17): the atomic move retries while Windows reports a sharing violation."""
from __future__ import annotations

import os
import sys
import threading

import pytest

from botterter import fsutil


def test_replace_atomic_retries_permission_errors(tmp_path, monkeypatch):
    src, dst = tmp_path / "a.tmp", tmp_path / "a.json"
    src.write_text("new", encoding="utf-8")
    dst.write_text("old", encoding="utf-8")
    real, calls = os.replace, []

    def flaky(a, b):
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError(5, "Access is denied")
        return real(a, b)

    monkeypatch.setattr(fsutil.os, "replace", flaky)
    assert fsutil.replace_atomic(src, dst) == dst
    assert len(calls) == 3 and dst.read_text(encoding="utf-8") == "new" and not src.exists()


def test_replace_atomic_gives_up_after_the_timeout(tmp_path, monkeypatch):
    def denied(a, b):
        raise PermissionError(5, "Access is denied")

    monkeypatch.setattr(fsutil.os, "replace", denied)
    with pytest.raises(PermissionError):
        fsutil.replace_atomic(tmp_path / "a", tmp_path / "b", timeout_s=0.1)


@pytest.mark.skipif(sys.platform != "win32", reason="sharing violations are a Windows behaviour")
def test_replace_atomic_waits_for_a_reader_on_windows(tmp_path):
    src, dst = tmp_path / "s.tmp", tmp_path / "s.json"
    src.write_text("new", encoding="utf-8")
    dst.write_text("old", encoding="utf-8")
    reader = open(dst, encoding="utf-8")            # another process reading the file: os.replace is denied
    try:
        with pytest.raises(PermissionError):
            os.replace(src, dst)
        threading.Timer(0.3, reader.close).start()
        fsutil.replace_atomic(src, dst)
    finally:
        reader.close()
    assert dst.read_text(encoding="utf-8") == "new"


def test_write_json_is_atomic_and_read_json_tolerates_missing_or_broken(tmp_path):
    p = tmp_path / "a" / "b.json"
    assert fsutil.read_json(p) == {}
    fsutil.write_json(p, {"x": 1.5, "s": "株"}, ensure_ascii=False)
    assert fsutil.read_json(p) == {"x": 1.5, "s": "株"} and not (tmp_path / "a" / "b.json.tmp").exists()
    p.write_text("{broken", encoding="utf-8")
    assert fsutil.read_json(p) == {}
