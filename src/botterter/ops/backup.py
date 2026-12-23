"""Daily backup of the app's records in state/ (human decision 2026-12-23: a folder on C:, outside the repository).

state/ is not in git: the GOLD lane's approvals journal, gate results and forward events (state/fx/gold/registry.sqlite),
the HL discovery ledger, the registries, the watch states. Once a day the ops service copies

- every *.sqlite with SQLite's own backup API (a consistent copy while a process writes to it),
- every *.json / *.jsonl (append-only records like gold_agent_runs.jsonl, the hosts' build states),
- the pinned GOLD modules (state/fx/gold/modules/, the files whose hashes the live approvals name),

into <dest>/<YYYYMMDD>/ (written as <YYYYMMDD>.partial and renamed when complete) and keeps the newest KEEP_DAYS days.
Not copied: secrets/ (off-limits), state/agent_runs/ (run transcripts, large), state/fx/gold/runs/ (raw tester runs).
"""
from __future__ import annotations

import logging
import re
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from ..config import PROJECT_ROOT

log = logging.getLogger(__name__)

DEST = Path("C:/botterter_backup")
KEEP_DAYS = 14
SKIP_DIRS = ("agent_runs", "fx/gold/runs")
DAY_DIR = re.compile(r"^\d{8}$")


def _skipped(rel: Path) -> bool:
    s = rel.as_posix()
    return any(s == d or s.startswith(d + "/") for d in SKIP_DIRS)


def _copy_sqlite(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    s = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        d = sqlite3.connect(dst)
        try:
            s.backup(d)
        finally:
            d.close()
    finally:
        s.close()


def backup_state(root: Path = PROJECT_ROOT, dest: Path = DEST, keep_days: int = KEEP_DAYS,
                 now: datetime | None = None) -> dict:
    """One backup of root/state into dest/<YYYYMMDD>/ (replaced when it exists), then the old days pruned."""
    state = Path(root) / "state"
    day = (now or datetime.now()).strftime("%Y%m%d")
    dest = Path(dest)
    tmp, final = dest / f"{day}.partial", dest / day
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    n_db = n_files = 0
    size = 0
    failed: list[str] = []
    for p in sorted(state.rglob("*")) if state.exists() else []:
        if not p.is_file():
            continue
        rel = p.relative_to(state)
        if _skipped(rel.parent):
            continue
        out = tmp / rel
        try:
            if p.suffix == ".sqlite":
                _copy_sqlite(p, out)
                n_db += 1
            elif p.suffix in (".json", ".jsonl") or rel.parts[:3] == ("fx", "gold", "modules"):
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(p, out)
                n_files += 1
            else:
                continue
            size += out.stat().st_size
        except (OSError, sqlite3.Error) as e:
            failed.append(f"{rel.as_posix()}: {e}")
            log.warning("backup of %s failed: %s", rel, e)
    if final.exists():
        shutil.rmtree(final)
    tmp.rename(final)
    pruned = []
    days = sorted(d.name for d in dest.iterdir() if d.is_dir() and DAY_DIR.match(d.name))
    for old in days[:-keep_days] if keep_days > 0 else []:
        shutil.rmtree(dest / old, ignore_errors=True)
        pruned.append(old)
    res = {"dir": str(final), "databases": n_db, "files": n_files, "mb": round(size / 2 ** 20, 1),
           "failed": failed, "pruned": pruned, "ts": time.time()}
    log.info("state backup: %s", res)
    return res
