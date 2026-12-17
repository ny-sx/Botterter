"""Secrets and safety state that the research agent cannot read or change.

Everything lives under secrets/, which scripts/setup_secrets.ps1 locks to SYSTEM + elevated Administrators.
The ops service (LocalSystem) reads and writes here. The agent (normal user, non-elevated) gets access denied.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from ..fsutil import replace_atomic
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
    replace_atomic(tmp, path)


APPROVALS_FILE = RUNTIME_DIR / "approvals.jsonl"


def record_approval(strategy: str, decision: str, user_id: int, code_hash: str | None = None,
                    params: dict | None = None, path: Path | None = None) -> None:
    """Human decisions made on Discord. The registry (state/, writable by the agent's user) is NOT trusted
    on its own for live trading: the live runtime also requires a matching approval here.

    An approval pins the exact strategy code (sha256 of the file) and parameters the human saw. If the file or the
    params change later (the research agent can edit strategies/ and the registry), the approval no longer
    matches and the live runtime stops trading that strategy until it is re-approved."""
    path = path or APPROVALS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    rec = {"ts": time.time(), "strategy": strategy, "decision": decision, "user": user_id}
    if code_hash is not None:
        rec["code_hash"] = code_hash
    if params is not None:
        rec["params"] = params
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")


def approvals(path: Path | None = None) -> dict[str, dict]:
    """strategy -> its latest approval record, only for strategies whose latest decision is 'approve'."""
    try:
        lines = (path or APPROVALS_FILE).read_text(encoding="utf-8").splitlines()
    except (FileNotFoundError, PermissionError):
        return {}
    latest: dict[str, dict] = {}
    for line in lines:
        if not line.strip():
            continue
        d = json.loads(line)
        latest[d["strategy"]] = d
    return {k: v for k, v in latest.items() if v.get("decision") == "approve"}


def pilots(path: Path | None = None) -> dict[str, dict]:
    """strategy -> its latest record, only for strategies whose latest decision is 'pilot' (decided 2026-12-08):
    a paper strategy the human allowed to trade live at pilot size in parallel with paper. A later 'approve'
    (full size), 'reject', 'retire' or 'pilot_stop' supersedes it."""
    try:
        lines = (path or APPROVALS_FILE).read_text(encoding="utf-8").splitlines()
    except (FileNotFoundError, PermissionError):
        return {}
    latest: dict[str, dict] = {}
    for line in lines:
        if line.strip():
            d = json.loads(line)
            latest[d["strategy"]] = d
    return {k: v for k, v in latest.items() if v.get("decision") == "pilot"}


FAST_PREFIX = "event:"


def fast_approvals(path: Path | None = None) -> dict[str, dict]:
    """Fast-lane bots (2026-12-15): bot name -> its latest record under key 'event:<bot>', only when that decision is
    'fast_approve'. A later 'fast_stop' / 'fast_decline' supersedes it. The record pins the scanner fingerprint
    (code_hash) and the bot + lane limits (params) the human saw."""
    try:
        lines = (path or APPROVALS_FILE).read_text(encoding="utf-8").splitlines()
    except (FileNotFoundError, PermissionError):
        return {}
    latest: dict[str, dict] = {}
    for line in lines:
        if line.strip():
            d = json.loads(line)
            if str(d.get("strategy", "")).startswith(FAST_PREFIX):
                latest[d["strategy"][len(FAST_PREFIX):]] = d
    return {k: v for k, v in latest.items() if v.get("decision") == "fast_approve"}


def approved_strategies() -> set[str]:
    return set(approvals())


def approval_matches(approval: dict | None, code_hash: str, params: dict) -> str | None:
    """None if this code + params is what the human approved, else the reason it is not."""
    if approval is None:
        return "not approved"
    if not approval.get("code_hash"):
        return "approval has no code hash (recorded before 2026-12-07): re-approve on Discord"
    if approval["code_hash"] != code_hash:
        return f"code changed since approval ({approval['code_hash']} -> {code_hash}): re-approve on Discord"
    if approval.get("params") is not None and approval["params"] != params:
        return f"params changed since approval ({approval['params']} -> {params}): re-approve on Discord"
    return None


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


# ---- moomoo / US equities (stage 3/4, 2026-12-15) ------------------------------------------------------------------
EQ_KILL_FILE = RUNTIME_DIR / "eq_kill.json"             # /eq_kill: the equity runtime flattens the app's positions
EQ_RUNTIME_FILE = RUNTIME_DIR / "eq_runtime.json"       # stopped strategies, peaks, asked approvals (agent cannot edit)
EQ_LIVE_LEDGER = RUNTIME_DIR / "eq_live.sqlite"         # REAL fills (the SIMULATE ledger is state/eq_paper.sqlite)
EQ_PREFIX = "eq:"
EQ_RUN_DECISIONS = ("eq_pilot", "eq_full")


def eq_approvals(path: Path | None = None) -> dict[str, dict]:
    """equity strategy -> its latest record under 'eq:<name>', only when that decision is eq_pilot (live_small) or
    eq_full (live). A later eq_stop / eq_decline supersedes it. The record pins code_hash and params."""
    try:
        lines = (path or APPROVALS_FILE).read_text(encoding="utf-8").splitlines()
    except (FileNotFoundError, PermissionError):
        return {}
    latest: dict[str, dict] = {}
    for line in lines:
        if line.strip():
            d = json.loads(line)
            if str(d.get("strategy", "")).startswith(EQ_PREFIX):
                latest[d["strategy"][len(EQ_PREFIX):]] = d
    return {k: v for k, v in latest.items() if v.get("decision") in EQ_RUN_DECISIONS}
