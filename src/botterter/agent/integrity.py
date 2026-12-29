"""Protected-file integrity for unattended agent runs.

Before a run every protected file is hashed and copied to a snapshot. After the run, anything that
changed is restored from the snapshot, new files in protected areas are moved to quarantine, and the
violation is reported. This works no matter how the change was made (edit tool, shell, python...).
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..config import PROJECT_ROOT

# Human-owned files. The agent may write strategies/, wiki/, reports/, research/ and config/scanners.yaml.
PROTECTED_GLOBS = [
    "src/**/*.py",
    "src/botterter/ops/gold_app/web/**/*",   # the pages of the human's GOLD app (2026-12-25)
    "tests/**/*.py",
    "agents/**/*",
    "scripts/**/*",
    "config/risk_limits.yaml",
    "config/gate.yaml",
    "config/settings.yaml",
    "config/moomoo.yaml",              # moomoo equity domain settings (2026-12-15)
    "config/moomoo_risk_limits.yaml",  # moomoo allotment: the human's money shares that account
    "config/fx.yaml",                  # MT5 / XM domain settings: terminals, bridges, server clock (2026-12-18)
    "config/fx_majors.yaml",           # the major currencies lane: its limits, costs and pass lines (2026-12-28)
    "config/ai_trader.yaml",           # the AI trader on paper: its rules and what it must reach (2026-12-29)
    "config/fx_risk_limits.yaml",      # MT5 money limits (stage 3/4; protected before it exists)
    "config/fx_gold_risk_limits.yaml",  # the GOLD EA lane's money rules, compiled into every EA (2026-12-20)
    "mql5/**/*",                       # MQL5 code that runs inside the MT5 terminals (calendar export, GOLD EA
                                       # framework and templates)
    "CLAUDE.md",
    "pyproject.toml",
    ".gitignore",
]


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def protected_files(root: Path = PROJECT_ROOT) -> list[Path]:
    out: set[Path] = set()
    for g in PROTECTED_GLOBS:
        out.update(p for p in root.glob(g) if p.is_file() and "__pycache__" not in p.parts)
    return sorted(out)


@dataclass
class IntegrityReport:
    restored: list[str] = field(default_factory=list)     # modified or deleted -> restored
    quarantined: list[str] = field(default_factory=list)  # new files in protected areas -> moved away

    @property
    def violated(self) -> bool:
        return bool(self.restored or self.quarantined)


SNAPSHOT_KEEP_DAYS = 14


def prune_snapshots(runs_dir: Path, keep_days: float = SNAPSHOT_KEEP_DAYS, keep: Path | None = None,
                    now: float | None = None) -> int:
    """Delete the `protected_snapshot/` copies (all of src/, tests/, agents/ ...: 1.5-3 MB per run) of runs older than
    `keep_days` (2026-12-20 cleanup: they were never removed). A snapshot is only needed until its run's
    verify_and_restore; the run's manifest, prompt, output and quarantine stay. Returns the number removed."""
    cutoff = (now if now is not None else time.time()) - keep_days * 86400
    n = 0
    for snap in runs_dir.glob("*/protected_snapshot"):
        if keep is not None and snap.parent == keep:
            continue
        try:
            if snap.stat().st_mtime < cutoff:
                shutil.rmtree(snap)
                n += 1
        except OSError:
            continue
    return n


class Snapshot:
    def __init__(self, run_dir: Path, root: Path = PROJECT_ROOT):
        self.root = root
        self.dir = run_dir / "protected_snapshot"
        self.manifest: dict[str, str] = {}

    def take(self) -> None:
        if self.dir.exists():
            shutil.rmtree(self.dir)
        for p in protected_files(self.root):
            rel = p.relative_to(self.root).as_posix()
            dst = self.dir / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dst)
            self.manifest[rel] = _sha(p)
        (self.dir.parent / "protected_manifest.json").write_text(json.dumps(self.manifest, indent=1), encoding="utf-8")
        prune_snapshots(self.dir.parent.parent, keep=self.dir.parent)

    def verify_and_restore(self, quarantine_dir: Path | None = None) -> IntegrityReport:
        rep = IntegrityReport()
        for rel, digest in self.manifest.items():
            p = self.root / rel
            if not p.exists() or _sha(p) != digest:
                p.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(self.dir / rel, p)
                rep.restored.append(rel)
        quarantine_dir = quarantine_dir or self.dir.parent / "quarantine"
        for p in protected_files(self.root):
            rel = p.relative_to(self.root).as_posix()
            if rel not in self.manifest:
                dst = quarantine_dir / f"{rel}.{int(time.time())}"
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), dst)
                rep.quarantined.append(rel)
        return rep


# Records that commands write during a run, so they cannot be hash-restored like code: every row that existed
# before the run must still be there, unchanged, afterwards (trial counts, confirmations, ledger events).
APPEND_ONLY = {
    "state/hypotheses.sqlite": {"screens": "id", "confirmations": "seq"},
    "state/registry.sqlite": {"gate_calls": "id"},
    "state/discovery.sqlite": {"events": "id"},
    # moomoo equity domain (2026-12-15): its own trial counts and confirmations
    "state/eq_hypotheses.sqlite": {"screens": "id", "confirmations": "seq"},
    "state/eq_registry.sqlite": {"gate_calls": "id"},
    "state/eq_paper.sqlite": {"fills": "id"},
    # MT5 domain (2026-12-18): the FX gate's trial counts
    "state/fx_registry.sqlite": {"gate_calls": "id"},
    # GOLD EA lane (2026-12-20): tester runs, the one gate call per version, results, forward records, taints,
    # approvals, and the human's Discord comments with the research runs' answers
    "state/fx/gold/registry.sqlite": {"tester_runs": "id", "gate_calls": "id", "gate_results": "id",
                                      "forward_events": "id", "forward_slots": "id", "taints": "id",
                                      "approvals": "id"},
    "state/fx/gold/comments.sqlite": {"comments": "id", "answers": "id"},
    # Nikkei 225 lane (2026-12-27): every measured idea and every look at the sealed years
    "state/jp225/registry.sqlite": {"trials": "id", "seals": "id"},
    # major currencies lane (2026-12-28): the same
    "state/majors/registry.sqlite": {"trials": "id", "seals": "id"},
}


class RecordGuard:
    def __init__(self, root: Path = PROJECT_ROOT, spec: dict | None = None):
        self.root = root
        self.spec = spec or APPEND_ONLY
        self.snap: dict[tuple[str, str], dict] = {}

    def take(self) -> None:
        for rel, tables in self.spec.items():
            p = self.root / rel
            if not p.exists():
                continue
            con = sqlite3.connect(p, timeout=60)
            try:
                for table, key in tables.items():
                    ddl = con.execute("select sql from sqlite_master where type = 'table' and name = ?",
                                      (table,)).fetchone()
                    if ddl is None:
                        continue
                    cur = con.execute(f"select * from {table}")
                    cols = [d[0] for d in cur.description]
                    k = cols.index(key)
                    self.snap[(rel, table)] = {"ddl": ddl[0], "cols": cols, "rows": {r[k]: r for r in cur}, "k": k}
            finally:
                con.close()

    def verify_and_restore(self) -> list[str]:
        """Put back rows that were deleted or changed (rows added during the run stay). Returns messages."""
        out = []
        for (rel, table), s in self.snap.items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            con = sqlite3.connect(p, timeout=60)
            try:
                con.execute(s["ddl"].replace("CREATE TABLE ", "CREATE TABLE IF NOT EXISTS ", 1)
                            .replace("create table ", "create table if not exists ", 1)
                            if "if not exists" not in s["ddl"].lower() else s["ddl"])
                cols = s["cols"]
                now = {r[s["k"]]: r for r in con.execute(f"select {', '.join(cols)} from {table}")}
                bad = [r for key, r in s["rows"].items() if now.get(key) != r]
                if bad:
                    ph = ", ".join("?" * len(cols))
                    con.executemany(f"insert or replace into {table} ({', '.join(cols)}) values ({ph})", bad)
                    con.commit()
                    out.append(f"{rel}:{table}: {len(bad)} rows restored")
            finally:
                con.close()
        return out
