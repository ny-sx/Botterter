"""Secrets and safety state that the research agent cannot read or change.

Everything lives under secrets/, which scripts/setup_secrets.ps1 locks to SYSTEM + elevated Administrators.
The ops service (LocalSystem) reads and writes here. The agent (normal user, non-elevated) gets access denied.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from ..config import PROJECT_ROOT

SECRETS_DIR = PROJECT_ROOT / "secrets"
ENV_FILE = SECRETS_DIR / "botterter.env"
RUNTIME_DIR = SECRETS_DIR / "runtime"         # inherits the SYSTEM/Admins-only ACL
KILL_FILE = RUNTIME_DIR / "kill.json"


class SecretsUnavailable(RuntimeError):
    pass


def load_secrets(path: Path = ENV_FILE) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except PermissionError as e:
        raise SecretsUnavailable(f"no permission to read {path} (run as the service / elevated)") from e
    except FileNotFoundError as e:
        raise SecretsUnavailable(f"{path} missing (run scripts/setup_secrets.ps1)") from e
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


APPROVALS_FILE = RUNTIME_DIR / "approvals.jsonl"


def record_approval(strategy: str, decision: str, user_id: int) -> None:
    """Human decisions made on Discord. The registry (state/, writable by the agent's user) is NOT trusted
    on its own for live trading: the live runtime also requires a matching approval here."""
    APPROVALS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with APPROVALS_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time(), "strategy": strategy, "decision": decision, "user": user_id}) + "\n")


def approved_strategies() -> set[str]:
    try:
        lines = APPROVALS_FILE.read_text(encoding="utf-8").splitlines()
    except (FileNotFoundError, PermissionError):
        return set()
    latest: dict[str, str] = {}
    for line in lines:
        d = json.loads(line)
        latest[d["strategy"]] = d["decision"]
    return {k for k, v in latest.items() if v == "approve"}


class KillSwitch:
    """Global stop. While engaged, paper/live runtimes open no new positions (live: flatten everything)."""

    def __init__(self, path: Path = KILL_FILE):
        self.path = path

    def state(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {"engaged": False}
        except (PermissionError, json.JSONDecodeError):
            # cannot read the kill state = fail safe: behave as if engaged
            return {"engaged": True, "reason": "kill state unreadable (fail-safe)"}

    @property
    def engaged(self) -> bool:
        return bool(self.state().get("engaged"))

    def engage(self, reason: str, actor: str) -> None:
        _write_json(self.path, {"engaged": True, "reason": reason, "actor": actor, "ts": time.time()})

    def release(self, actor: str) -> None:
        _write_json(self.path, {"engaged": False, "released_by": actor, "ts": time.time()})
