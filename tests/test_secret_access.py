"""secrets/ and the GOLD approvals journal stay closed to the normal user (2026-12-25, GOLD security check)."""
import asyncio
import subprocess
import sys
from pathlib import Path

import pytest

from botterter.config import PROJECT_ROOT, load_settings
from botterter.fx.gold import registry as R
from botterter.fx.gold.registry import GoldRegistry
from botterter.ops import app as A
from botterter.ops import secret_access as SA
from botterter.ops.post_merge import _ps

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


# ---------------------------------------------------------------- the journal
def _real(tmp_path, monkeypatch):
    """A registry whose root counts as the real project."""
    monkeypatch.setattr(R, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(R, "JOURNAL_DIR", tmp_path / "ProgramData" / "botterter")
    return GoldRegistry(root=tmp_path)


def test_the_real_journal_is_where_the_worker_can_read_it(tmp_path, monkeypatch):
    assert "secrets" not in R.JOURNAL_DIR.parts and PROJECT_ROOT not in R.JOURNAL_DIR.parents
    with _real(tmp_path, monkeypatch) as reg:
        R.JOURNAL_DIR.mkdir(parents=True)
        reg.approve("gold_x", "v1", "approve", 42, "h")
        assert (R.JOURNAL_DIR / "gold_approvals.jsonl").exists() and not (tmp_path / "secrets").exists()
        assert [r["name"] for r in reg.approved()] == ["gold_x"]


def test_no_decision_is_recorded_without_the_protected_folder(tmp_path, monkeypatch):
    with _real(tmp_path, monkeypatch) as reg:
        with pytest.raises(RuntimeError, match="setup_secrets"):
            reg.approve("gold_x", "v1", "approve", 42, "h")
        assert not R.JOURNAL_DIR.exists() and reg.max_id("approvals") == 0


def test_a_rehearsal_keeps_its_own_journal(tmp_path):
    with GoldRegistry(root=tmp_path) as reg:
        assert reg.journal_path == tmp_path / "secrets" / "gold_approvals.jsonl"


# ---------------------------------------------------------------- who can get at them
def test_the_answer_of_the_script_is_read_and_a_failure_is_not_a_pass():
    out = "C:\\s|PC\\me|FullControl\nC:\\j||missing"
    assert SA.open_access(run=lambda s: (True, out)) == [("C:\\s", "PC\\me", "FullControl"), ("C:\\j", "", "missing")]
    assert SA.open_access(run=lambda s: (True, "")) == []
    for bad in ((False, "denied"), (True, "something else")):
        with pytest.raises(RuntimeError):
            SA.open_access(run=lambda s, bad=bad: bad)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows access lists")
def test_the_script_finds_other_accounts_and_missing_folders(tmp_path):
    secrets, journal = tmp_path / "it's secret", tmp_path / "journal"
    secrets.mkdir()
    (secrets / "a.env").write_text("x", encoding="utf-8")
    users = "*S-1-5-32-545"
    subprocess.run(["icacls", str(secrets), "/grant", f"{users}:(OI)(CI)R"], check=True, capture_output=True)
    found = SA.open_access(secrets, journal)
    assert (str(journal), "", "missing") in found
    assert {p for p, _, _ in found} == {str(secrets), str(secrets / "a.env"), str(journal)}
    assert any("Read" in rights for _, _, rights in found)

    # the journal may be read by others, not written
    journal.mkdir()
    subprocess.run(["icacls", str(journal), "/inheritance:r", "/grant:r", f"{users}:(OI)(CI)RX",
                    "*S-1-5-32-544:(OI)(CI)F"], check=True, capture_output=True)
    assert [x for x in SA.open_access(secrets, journal) if x[0] == str(journal) and x[2] != "owner"] == []
    subprocess.run(["icacls", str(journal), "/grant:r", f"{users}:(OI)(CI)M"], check=True, capture_output=True)
    assert [x for x in SA.open_access(secrets, journal) if x[0] == str(journal) and "Modify" in x[2]]


@pytest.mark.skipif(sys.platform != "win32", reason="Windows access lists")
def test_a_file_that_goes_away_during_the_check_is_no_fault_but_an_unreadable_one_is(tmp_path):
    secrets, journal = tmp_path / "secrets", tmp_path / "journal"
    secrets.mkdir()
    journal.mkdir()
    (secrets / "gone.tmp").write_text("x", encoding="utf-8")

    def run(script: str) -> tuple[bool, str]:
        return _ps("function Get-Acl($LiteralPath) { if ($LiteralPath -like '*gone.tmp') { "
                   "Remove-Item -LiteralPath $LiteralPath; throw 'denied' }; if ($LiteralPath -like '*locked.env') { "
                   "throw 'denied' }; Microsoft.PowerShell.Security\\Get-Acl -LiteralPath $LiteralPath }; " + script)

    SA.open_access(secrets, journal, run)
    assert not (secrets / "gone.tmp").exists()
    (secrets / "locked.env").write_text("x", encoding="utf-8")
    with pytest.raises(RuntimeError, match="denied"):
        SA.open_access(secrets, journal, run)


# ---------------------------------------------------------------- the human hears of it once
def test_an_opened_folder_is_told_once_and_so_is_its_end(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "PROJECT_ROOT", tmp_path)
    (tmp_path / "state").mkdir()
    found = [("C:\\s", "PC\\me", "FullControl"), ("C:\\s\\a.env", "PC\\me", "FullControl")]
    monkeypatch.setattr(SA, "open_access", lambda: list(found))
    s = load_settings()

    def look() -> list[dict]:
        """A start of ops (the check runs at once), with what was told kept on disk."""
        m = A.Monitor(s, asyncio.Queue(), None)
        asyncio.run(m.check_secret_access())
        asyncio.run(m.check_secret_access())          # a minute later: not again
        m._save()
        return [m.events.get_nowait() for _ in range(m.events.qsize())]

    first = look()
    assert len(first) == 1 and first[0]["once"] and first[0]["domain"] == "gold"
    assert "PC\\me" in first[0]["text"] and "setup_secrets.ps1" in first[0]["text"]
    found.append(("C:\\s\\b.env", "PC\\me", "FullControl"))
    assert look() == []                                # the same account on one more file
    found.append(("C:\\s", "Everyone", "Read"))
    assert "Everyone" in look()[0]["text"]
    found.clear()
    assert look()[0]["text"].startswith("✅") and look() == []


# ---------------------------------------------------------------- the scripts
def test_the_setup_replaces_the_whole_list_and_checks_it():
    ps = (SCRIPTS / "setup_secrets.ps1").read_text(encoding="utf-8")
    assert "SetAccessRuleProtection($true, $false)" in ps and "SetAccessControl($acl)" in ps
    assert "check_secret_access.ps1" in ps and 'Join-Path $env:ProgramData "botterter"' in ps
    ops = (SCRIPTS / "install_ops_service.ps1").read_text(encoding="utf-8")
    assert "$env:ProgramFiles" in ops and "\nnssm " not in ops
