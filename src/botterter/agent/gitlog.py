"""Commit the repository after each agent run, so every hypothesis, strategy file, wiki change and verdict
can be traced and diffed later. No-op when git or the repository is missing."""
from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path

from ..config import PROJECT_ROOT

log = logging.getLogger(__name__)
FALLBACK = Path(r"C:\Program Files\Git\cmd\git.exe")


def git_exe() -> str | None:
    found = shutil.which("git")
    if found:
        return found
    return str(FALLBACK) if FALLBACK.exists() else None


def commit_all(message: str, root: Path = PROJECT_ROOT) -> str | None:
    """git add -A && git commit. Returns the short hash, or None if nothing was committed."""
    git = git_exe()
    if not git or not (root / ".git").exists():
        return None
    try:
        subprocess.run([git, "add", "-A"], cwd=root, check=True, capture_output=True, timeout=120)
        r = subprocess.run([git, "commit", "-q", "-m", message], cwd=root, capture_output=True, timeout=120)
        if r.returncode != 0:   # nothing to commit, or an error worth logging
            out = (r.stdout + r.stderr).decode("utf-8", "replace").strip()
            if "nothing to commit" not in out:
                log.warning("git commit failed: %s", out[:500])
            return None
        h = subprocess.run([git, "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, timeout=30)
        return h.stdout.decode().strip() or None
    except Exception:
        log.exception("git commit failed")
        return None
