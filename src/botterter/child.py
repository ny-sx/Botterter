"""Short-lived child processes for the heavy jobs of resident processes (2026-12-20, operating-PC memory work).

A Python process on Windows seldom gives memory back to the system once a job has raised it: the weekly re-gates and
the equity signals (a panel since 2015, ML models) left the signal worker that much larger for good, and the daily
compaction did the same to the collector. Those jobs now run as `python -m botterter <args>`: the same interpreter,
environment (so the resident thread caps, cli.RESIDENT_ENV), working directory and account, and their memory goes
with the child. What they compute and write is unchanged.

The child's console output goes to logs/<log_name>.out.log, overwritten on every run (the subcommand writes its own
log file as well); its tail comes back to the caller for error messages.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)      # Windows: no console window for the child


def child_cmd(argv: list[str]) -> list[str]:
    return [sys.executable, "-m", "botterter", *argv]


def _tail(path: Path, n: int = 4000) -> str:
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            f.seek(max(0, f.tell() - n))
            return f.read().decode("utf-8", errors="replace")
    except OSError:
        return ""


def run_child(argv: list[str], timeout_s: float, log_name: str, log_dir: Path) -> tuple[int | None, str]:
    """Run `python -m botterter <argv>` and wait for it: (exit code, or None when it was killed at timeout_s; the tail
    of its console output)."""
    out = Path(log_dir) / f"{log_name}.out.log"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", errors="replace") as f:
        try:
            rc = subprocess.run(child_cmd(argv), stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                                timeout=timeout_s, creationflags=NO_WINDOW).returncode
        except subprocess.TimeoutExpired:          # subprocess.run has killed it
            rc = None
    return rc, _tail(out)


def last_json(tail: str) -> dict | None:
    """The last line of a child's output that is a JSON object (the child prints its result last)."""
    for line in reversed(tail.splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict):
                return d
    return None


def failure(what: str, rc: int | None, timeout_s: float, tail: str) -> str:
    """One-line reason for a failed child: exit code or timeout, and its last output line."""
    lines = [ln.strip() for ln in tail.splitlines() if ln.strip()]
    how = f"timed out after {timeout_s / 60:.0f} min" if rc is None else f"exited with code {rc}"
    return f"{what} {how}" + (f": {lines[-1][:200]}" if lines else "")
