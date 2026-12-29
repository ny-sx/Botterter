"""The AI trader's records are encrypted on disk (2026-12-29): they show the newest days, which research must not see.

The unattended runs work under the same Windows user, so no file right can keep them out. Encrypted, a direct read, a
search, a script or a data view finds only cipher text, in the folder and in any copy of it; and this module, the one
way back to the text, refuses inside such a run. It stops every accidental look, not somebody who sets out to get
around it: the key lies beside the records."""
from __future__ import annotations

import base64
import os
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from ...data.query import research_cutoff_ms


def refuse_inside_research() -> None:
    """Every research, reviewer and fixer session has the cutoff in its environment (agent/research.research_env)."""
    if research_cutoff_ms() is not None or os.environ.get("BOTTERTER_AUTOFIX"):
        raise PermissionError("the AI trader's records show the newest days: never inside a research, reviewer or fixer run")


def _key(folder: Path, create: bool) -> bytes:
    f = folder / "key"
    if not f.exists():
        if not create:
            raise ValueError(f"{f} is missing: the records beside it cannot be read")
        folder.mkdir(parents=True, exist_ok=True)
        with open(f, "xb") as out:
            out.write(AESGCM.generate_key(256))
            out.flush()
            os.fsync(out.fileno())
    return f.read_bytes()


def seal(folder: Path, text: str, new: bool = False) -> bytes:
    """One line of cipher text. `new`: nothing was sealed in this folder before, so a key may be made."""
    refuse_inside_research()
    nonce = os.urandom(12)
    return base64.b64encode(nonce + AESGCM(_key(folder, new)).encrypt(nonce, text.encode("utf-8"), None))


def unseal(folder: Path, line: bytes) -> str:
    refuse_inside_research()
    try:
        raw = base64.b64decode(line, validate=True)
        return AESGCM(_key(folder, False)).decrypt(raw[:12], raw[12:], None).decode("utf-8")
    except InvalidTag:
        raise ValueError("changed, or sealed with another key") from None
