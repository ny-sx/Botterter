"""Commit the repository after each agent run, so every hypothesis, strategy file, wiki change and verdict
can be traced and diffed later. No-op when git or the repository is missing.

Only the paths agents may write are committed (2026-12-09, review): `git add -A` used to sweep the human's
uncommitted work in src/ (and anything else lying around) into agent commits. The staged diff is scanned for
secret-looking text first; on a hit nothing is committed and the paths are unstaged again."""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
from pathlib import Path

from ..config import PROJECT_ROOT

log = logging.getLogger(__name__)
FALLBACK = Path(r"C:\Program Files\Git\cmd\git.exe")

# CLAUDE.md: agents write only to these (plus the append-only run / review logs that .gitignore lets through)
AGENT_PATHS = ("hypotheses", "strategies", "wiki", "reports", "config/scanners.yaml",
               "state/agent_runs.jsonl", "state/reviews.jsonl")

# Text that looks like a credential. Deliberately not "any 0x + 64 hex": transaction hashes look like that and
# appear in reports. A private key would arrive as an assignment (KEY=...), a PEM block or a known token shape.
SECRET_PATTERNS = [
    re.compile(r"(?i)(private[_ ]?key|api[_ ]?key|secret|token|password|passwd)\w*[\"']?\s*[:=]\s*[\"']?"
               r"(0x)?[A-Za-z0-9_\-+/.]{24,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\b[MNO][A-Za-z\d_\-]{23,27}\.[A-Za-z\d_\-]{6}\.[A-Za-z\d_\-]{27,}\b"),   # Discord bot token
    re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}"),                                        # Anthropic API key
    re.compile(r"\b(ghp|gho|github_pat)_[A-Za-z0-9_]{30,}"),                            # GitHub token
    re.compile(r"discord(app)?\.com/api/webhooks/\d+/[A-Za-z0-9_\-]{30,}"),             # Discord webhook
]


def git_exe() -> str | None:
    found = shutil.which("git")
    if found:
        return found
    return str(FALLBACK) if FALLBACK.exists() else None


def find_secrets(diff_text: str) -> list[str]:
    """'<file>: <pattern>' for every added line of a unified diff that matches a secret pattern (values are
    never returned, so the hit can be logged)."""
    hits, current = [], "?"
    for line in diff_text.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else line[4:]
            continue
        if not line.startswith("+"):
            continue
        for i, p in enumerate(SECRET_PATTERNS):
            if p.search(line):
                hits.append(f"{current}: pattern #{i}")
                break
    return hits


def _existing(paths, root: Path, git: str) -> list[str]:
    """Pathspecs git will accept: present on disk or tracked (a deleted tracked file must still be committed)."""
    out = []
    for p in paths:
        if (root / p).exists():
            out.append(p)
            continue
        r = subprocess.run([git, "ls-files", "--", p], cwd=root, capture_output=True, timeout=60)
        if r.stdout.strip():
            out.append(p)
    return out


def commit_all(message: str, root: Path = PROJECT_ROOT, paths=AGENT_PATHS) -> str | None:
    """Stage and commit the agent-writable paths only. Returns the short hash, or None if nothing was
    committed (no changes, a secret-looking line, or an error)."""
    git = git_exe()
    if not git or not (root / ".git").exists():
        return None
    try:
        spec = _existing(paths, root, git)
        if not spec:
            return None
        subprocess.run([git, "add", "-A", "--", *spec], cwd=root, check=True, capture_output=True, timeout=120)
        if subprocess.run([git, "diff", "--cached", "--quiet", "--", *spec], cwd=root,
                          capture_output=True, timeout=120).returncode == 0:
            return None                                   # nothing changed in the agent paths
        diff = subprocess.run([git, "diff", "--cached", "-U0", "--no-color", "--", *spec], cwd=root,
                              capture_output=True, timeout=120).stdout.decode("utf-8", "replace")
        hits = find_secrets(diff)
        if hits:
            subprocess.run([git, "reset", "-q", "--", *spec], cwd=root, capture_output=True, timeout=120)
            log.error("git commit REFUSED: secret-looking text in %s. Nothing was committed; check and clean "
                      "these files by hand.", "; ".join(sorted(set(hits)))[:1000])
            return None
        # --only: commit exactly these paths, leaving anything the human staged elsewhere untouched
        r = subprocess.run([git, "commit", "-q", "--only", "-m", message, "--", *spec], cwd=root,
                           capture_output=True, timeout=120)
        if r.returncode != 0:
            out = (r.stdout + r.stderr).decode("utf-8", "replace").strip()
            if "nothing to commit" not in out and "no changes added" not in out:
                log.warning("git commit failed: %s", out[:500])
            return None
        h = subprocess.run([git, "rev-parse", "--short", "HEAD"], cwd=root, capture_output=True, timeout=30)
        return h.stdout.decode().strip() or None
    except Exception:
        log.exception("git commit failed")
        return None
