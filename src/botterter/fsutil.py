"""Atomic file replacement that survives Windows sharing violations (2026-12-17).

Every state / data file is written to a temporary file and moved over the destination with os.replace, so readers
never see a half-written file. On Windows os.replace fails with PermissionError (WinError 5 / 32) while another
process has the destination open without FILE_SHARE_DELETE: a reader of the same JSON (ops reading a signal file the
worker is replacing), DuckDB reading a Parquet file, an antivirus or indexer scan. Those opens last milliseconds, so
the move is retried for a few seconds before the error is raised. On other systems the first attempt succeeds.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path


def replace_atomic(src: str | os.PathLike, dst: str | os.PathLike, timeout_s: float = 5.0) -> Path:
    """os.replace(src, dst), retried on PermissionError for up to `timeout_s` seconds. Returns dst as a Path."""
    deadline = time.monotonic() + timeout_s
    delay = 0.02
    while True:
        try:
            os.replace(src, dst)
            return Path(dst)
        except PermissionError:
            if time.monotonic() + delay > deadline:
                raise
            time.sleep(delay)
            delay = min(delay * 2, 0.5)


def write_json(p: str | os.PathLike, obj, indent: int | None = 1, default=float, ensure_ascii: bool = True) -> Path:
    """Write `obj` as JSON atomically (parent folders created, temp file `<name>.tmp` moved over the target)."""
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=indent, default=default, ensure_ascii=ensure_ascii), encoding="utf-8")
    return replace_atomic(tmp, p)


def read_json(p: str | os.PathLike) -> dict:
    """A JSON file's content, {} when it is missing or not valid JSON."""
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
