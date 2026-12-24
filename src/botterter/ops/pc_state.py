"""Is anybody logged on, and since when does the PC run? (human decision 2026-12-24: no automatic logon.)

MT5 and its worker run only in the user's session; the ops service also runs after a reboot that nobody has logged on
after. With these two answers it can say why the real account's EA is silent, and what helps.
"""
from __future__ import annotations

import ctypes
import logging
import sys
import time

log = logging.getLogger(__name__)
_WTS_USER_NAME = 5


def boot_time(now_s: float | None = None) -> float | None:
    """When Windows started (UTC s); None elsewhere. A shutdown with fast startup does not count as one."""
    if sys.platform != "win32":
        return None
    tick = ctypes.windll.kernel32.GetTickCount64
    tick.restype = ctypes.c_uint64
    return (time.time() if now_s is None else now_s) - tick() / 1000


def user_logged_on() -> bool | None:
    """True while any user has a session, a locked one too; None when Windows does not say."""
    if sys.platform != "win32":
        return None
    from ctypes import wintypes

    class Session(ctypes.Structure):
        _fields_ = [("id", wintypes.DWORD), ("name", wintypes.LPWSTR), ("state", ctypes.c_int)]

    wts = ctypes.WinDLL("wtsapi32", use_last_error=True)
    sessions, n = ctypes.POINTER(Session)(), wintypes.DWORD()
    if not wts.WTSEnumerateSessionsW(None, 0, 1, ctypes.byref(sessions), ctypes.byref(n)):
        log.warning("the sessions were not read: error %d", ctypes.get_last_error())
        return None
    try:
        for i in range(n.value):
            name, size = wintypes.LPWSTR(), wintypes.DWORD()
            if wts.WTSQuerySessionInformationW(None, sessions[i].id, _WTS_USER_NAME, ctypes.byref(name),
                                               ctypes.byref(size)):
                try:
                    if name.value:
                        return True
                finally:
                    wts.WTSFreeMemory(name)
        return False
    finally:
        wts.WTSFreeMemory(sessions)
