"""Is secrets/ still closed, and can only ops write the GOLD approvals journal? (2026-12-25, GOLD security check)

That day the interactive user, and with it the research agent, had full control of the folder and of secrets/runtime/
(the kill switch, the GOLD app's devices and PIN; not of botterter.env), and nothing had noticed.
The ops service (LocalSystem) asks scripts/check_secret_access.ps1 at its start and once a day. The human is told once
when an account appears that should not be there, again when the accounts change, and once when all is closed."""
from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from ..config import PROJECT_ROOT
from ..fx.gold.registry import JOURNAL_DIR
from .post_merge import _ps
from .protected import SECRETS_DIR

SCRIPT = PROJECT_ROOT / "scripts" / "check_secret_access.ps1"
EVERY_S = 86400
SHOWN = 5


def _quoted(p: Path) -> str:
    return "'" + str(p).replace("'", "''") + "'"


def open_access(secrets: Path = SECRETS_DIR, journal: Path = JOURNAL_DIR,
                run: Callable[[str], tuple[bool, str]] = _ps) -> list[tuple[str, str, str]]:
    """(path, who, rights) of everything that is open to others; [] = closed. RuntimeError when it cannot be read."""
    ok, out = run("Set-ExecutionPolicy -Scope Process Bypass -Force; "
                  f"& {_quoted(SCRIPT)} -Secrets {_quoted(secrets)} -Journal {_quoted(journal)}")
    if not ok:
        raise RuntimeError(f"the access of {secrets} cannot be checked: {out[-300:]}")
    found = []
    for line in out.splitlines():
        parts = line.strip().split("|")
        if len(parts) != 3:
            raise RuntimeError(f"unexpected answer of {SCRIPT.name}: {line[:200]}")
        found.append((parts[0], parts[1], parts[2]))
    return found


def key(found: list[tuple[str, str, str]]) -> list[str]:
    """What makes a finding a new one: the accounts and the missing folders, not each of the files in a folder."""
    return sorted({who or f"missing {path}" for path, who, _ in found})


def text(found: list[tuple[str, str, str]]) -> str:
    lines = [f"・`{path}` " + ("がありません" if rights == "missing" else f"→ {who}（{rights}）")
             for path, who, rights in found[:SHOWN]]
    if len(found) > SHOWN:
        lines.append(f"・ほか {len(found) - SHOWN} 件")
    return ("⚠ **秘密の情報か本番の承認の記録を守る設定が崩れています**\n" + "\n".join(lines) +
            "\n影響: 研究エージェントなど、この PC のほかのプログラムが、停止スイッチ、アプリの端末と暗証番号、承認の記録などに触れるおそれがあります。"
            "\n対処: 管理者の PowerShell で `powershell -ExecutionPolicy Bypass -File "
            f"{PROJECT_ROOT / 'scripts' / 'setup_secrets.ps1'}`。`secrets` をエクスプローラーで開いて「続行」を押すと、"
            "また開いてしまいます。")
