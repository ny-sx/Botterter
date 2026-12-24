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

import contextlib
import ctypes
import json
import struct
import subprocess
import sys
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)      # Windows: no console window for the child


def background_window():
    """STARTUPINFO for a desktop program started unattended (the MT5 terminals, 2026-12-24): its window opens
    minimised and does not take the focus. Minimised, not hidden: a hidden terminal has no main window, and
    fx/gold/live.restart_terminal closes it through that window (checked 2026-12-24: a minimised one closes).
    None outside Windows."""
    if not hasattr(subprocess, "STARTUPINFO"):
        return None
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 7                                      # SW_SHOWMINNOACTIVE
    return si


def _core_masks(buf: bytes) -> dict[int, int]:
    """Efficiency class -> logical processor mask, from GetLogicalProcessorInformationEx(RelationProcessorCore)."""
    out: dict[int, int] = {}
    o = 0
    while o + 40 <= len(buf):
        size = struct.unpack_from("<I", buf, o + 4)[0]
        if size <= 0:
            break
        out[buf[o + 9]] = out.get(buf[o + 9], 0) | struct.unpack_from("<Q", buf, o + 32)[0]
        o += size
    return out


def _fast_mask() -> int | None:
    """The performance cores of a CPU with two kinds of cores; None on any other CPU or system."""
    if sys.platform != "win32":
        return None
    f = ctypes.WinDLL("kernel32").GetLogicalProcessorInformationEx
    n = ctypes.c_ulong(0)
    f(0, None, ctypes.byref(n))
    buf = ctypes.create_string_buffer(n.value)
    if not n.value or not f(0, buf, ctypes.byref(n)):
        return None
    masks = _core_masks(buf.raw[:n.value])
    return masks[max(masks)] if len(masks) > 1 else None


@contextlib.contextmanager
def fast_cores():
    """Start MT5 programs inside this: this process runs on the performance cores meanwhile, and a program started
    now inherits that for its whole life. terminal64.exe and MetaEditor64.exe (builds 6363, 6410) die at start with
    0x80000004 when they start on an efficiency core (i7-12700F, measured 2026-12-24: performance cores 19 of 19
    starts fine, efficiency cores or no choice 6 of 38). Does nothing where that cannot be set."""
    mask = _fast_mask()
    if mask is None:
        yield
        return
    k = ctypes.WinDLL("kernel32")
    k.GetCurrentProcess.restype = ctypes.c_void_p
    k.GetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    k.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    me, old, system = k.GetCurrentProcess(), ctypes.c_size_t(0), ctypes.c_size_t(0)
    changed = bool(k.GetProcessAffinityMask(me, ctypes.byref(old), ctypes.byref(system)) and old.value & mask
                   and k.SetProcessAffinityMask(me, old.value & mask))
    try:
        yield
    finally:
        if changed:
            k.SetProcessAffinityMask(me, old.value)


HIDDEN_LIMIT_S = (3 * 60 + 50) * 60                         # just below the 4 h limit of the scheduled tasks


def run_hidden(argv: list[str], log: Path, timeout_s: float = HIDDEN_LIMIT_S) -> int:
    """Run `python -m botterter <argv>` in a hidden console and return its exit code. For scheduled commands that
    start console programs (git, powershell, claude): from a console-less process each of those would open its own
    window, but they share the hidden console of this child. Output goes to `log` (overwritten). After timeout_s the
    child is killed (not the programs it started): the scheduled task's own limit may stop only this process, and the
    next run would then start beside the old one. (`conhost.exe --headless` was tried 2026-12-24: it returns 0 when
    the command fails.)"""
    exe = Path(sys.executable)
    if exe.name.lower() == "pythonw.exe":                   # pythonw never gets a console, not even a hidden one
        exe = exe.with_name("python.exe")
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "w", encoding="utf-8", errors="replace") as f:
        try:
            return subprocess.run([str(exe), *child_cmd(argv)[1:]], stdin=subprocess.DEVNULL, stdout=f,
                                  stderr=subprocess.STDOUT, timeout=timeout_s, creationflags=NO_WINDOW).returncode
        except subprocess.TimeoutExpired:          # subprocess.run has killed it
            f.write(f"\nstopped after {timeout_s / 60:.0f} min\n")
            return 1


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
