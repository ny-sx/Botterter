"""This process's memory, for the resident processes' status files (2026-12-20, operating-PC memory work).

`snapshot()` returns the working set (physical memory in use now) and the private bytes (commit: what the process
has reserved against RAM + page file), each with its lifetime peak. The peaks show short spikes that a 5-minute
outside sampler (scripts/mem_watch.ps1) misses: compare a job's peak before and after it to see which job raised it.

Windows only (GetProcessMemoryInfo); elsewhere an empty dict. Never raises: a status file must not fail on it.
"""
from __future__ import annotations

import ctypes
import logging
import sys
from contextlib import contextmanager

MB = 1024 * 1024


def snapshot() -> dict[str, float]:
    """{ws_mb, ws_peak_mb, private_mb, private_peak_mb} of the current process, in MiB (1 decimal), or {}."""
    if sys.platform != "win32":
        return {}
    try:
        from ctypes import wintypes

        class PMC(ctypes.Structure):      # PROCESS_MEMORY_COUNTERS_EX
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
                        ("PrivateUsage", ctypes.c_size_t)]

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE
        fn = k32.K32GetProcessMemoryInfo
        fn.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        fn.restype = wintypes.BOOL
        c = PMC()
        c.cb = ctypes.sizeof(PMC)
        if not fn(k32.GetCurrentProcess(), ctypes.byref(c), c.cb):
            return {}
        return {"ws_mb": round(c.WorkingSetSize / MB, 1), "ws_peak_mb": round(c.PeakWorkingSetSize / MB, 1),
                "private_mb": round(c.PrivateUsage / MB, 1), "private_peak_mb": round(c.PeakPagefileUsage / MB, 1)}
    except Exception:  # noqa: BLE001 - measurement only
        return {}


def fmt(s: dict) -> str:
    if not s:
        return "n/a"
    return (f"ws {s['ws_mb']:.0f} MB (peak {s['ws_peak_mb']:.0f}), private {s['private_mb']:.0f} MB "
            f"(peak {s['private_peak_mb']:.0f})")


@contextmanager
def job(log: logging.Logger, name: str):
    """Log this process's memory before and after a job (the peaks say whether the job raised them)."""
    before = snapshot()
    try:
        yield
    finally:
        if before:
            log.info("mem %s: before %s | after %s", name, fmt(before), fmt(snapshot()))
