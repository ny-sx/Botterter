"""Shared health status for all collectors, persisted to data/_status.json."""
from __future__ import annotations

import json
import os
import time
import traceback
from dataclasses import asdict, dataclass, field
from pathlib import Path
from ..fsutil import replace_atomic


@dataclass
class ComponentStatus:
    last_ok: float | None = None
    last_error: str | None = None
    last_error_at: float | None = None
    rows: int = 0
    errors: int = 0
    extra: dict = field(default_factory=dict)


class Status:
    def __init__(self, path: Path):
        self.path = path
        self.started = time.time()
        self.components: dict[str, ComponentStatus] = {}

    def c(self, name: str) -> ComponentStatus:
        return self.components.setdefault(name, ComponentStatus())

    def ok(self, name: str, rows: int = 0, **extra) -> None:
        s = self.c(name)
        s.last_ok = time.time()
        s.rows += rows
        s.extra.update(extra)

    def error(self, name: str, exc: BaseException) -> None:
        s = self.c(name)
        s.errors += 1
        s.last_error = "".join(traceback.format_exception_only(type(exc), exc)).strip()[:500]
        s.last_error_at = time.time()

    def dump(self, **extra) -> None:
        data = {"updated": time.time(), "started": self.started, **extra,
                "components": {k: asdict(v) for k, v in sorted(self.components.items())}}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        replace_atomic(tmp, self.path)
