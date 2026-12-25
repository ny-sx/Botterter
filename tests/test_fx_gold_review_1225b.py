"""Fixes of the review of the whole GOLD EA lane of 2026-12-25 (wiki/markets/gold_ea.md): each test failed before its
fix."""
from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from botterter.fx.gold import cli as C
from botterter.fx.gold import gate as G
from botterter.fx.gold import m1 as M1
from botterter.fx.gold import tester as T
from botterter.fx.gold.settings import paths

from gold_helpers import FakeLauncher, gold_cfg, make_root, write_module


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


def _ms(*a) -> int:
    return int(datetime(*a, tzinfo=timezone.utc).timestamp() * 1000)


# ---------------------------------------------------------------- 1. the tester terminal must not stay open
class _PC:
    """A PC with the tester terminal. `starts` = what each start by botterter does: "ok" runs, "crash" ends at once
    (0x80000004), "update" ends at once too and MT5's updater opens the terminal again (seen 2026-12-20). `open` = the
    processes that run. The MetaTrader5 package opens a terminal of its own when none runs."""

    def __init__(self, *starts: str, answers: bool = True):
        self.starts, self.answers, self.open, self.n, self.asked = list(starts), answers, [], 0, []

    def popen(self, argv, **kw):
        self.n += 1
        pc, pid, how = self, 100 + self.n, self.starts.pop(0)
        if how == "update":
            pc.open.append(900 + self.n)
        elif how == "ok":
            pc.open.append(pid)

        class Proc:
            returncode = None if how == "ok" else 1

            def poll(self):
                return None if pid in pc.open else 1

            def terminate(self):
                pc.open.remove(pid)

            kill = terminate

            def wait(self, timeout=None):
                return 1
        return Proc()

    # the MetaTrader5 package
    TIMEFRAME_M1 = 1

    def initialize(self, path, portable, timeout):
        self.open = self.open or [990]
        self.asked.append(list(self.open))
        return self.answers

    def last_error(self):
        return (-10005, "IPC timeout")

    def symbol_select(self, *a):
        return True

    def copy_rates_range(self, *a):
        return None

    def shutdown(self):
        pass                       # it only disconnects

    # the Launcher
    def running(self, terminal):
        return bool(self.open)

    def close(self, terminal, wait_s=60.0):
        n, self.open = len(self.open), []
        return n

    def free_mb(self):
        return 10_000.0


@pytest.mark.parametrize("starts, answers", [(("ok",), True), (("update", "ok"), True), (("crash", "ok"), True),
                                             (("ok",), False), (("update", "crash", "update"), True)])
def test_no_tester_terminal_is_left_open_after_the_bars(tmp_path, root, monkeypatch, starts, answers):
    cfg, g = gold_cfg(tmp_path, root)
    pc = _PC(*starts, answers=answers)
    monkeypatch.setitem(sys.modules, "MetaTrader5", pc)
    monkeypatch.setattr(M1.subprocess, "Popen", pc.popen)
    monkeypatch.setattr(M1.time, "sleep", lambda s: None)
    monkeypatch.setattr(M1.tempfile, "mkdtemp", lambda prefix="": str(_new(tmp_path / "ini")))
    out = M1.update(cfg, g, data_dir=tmp_path / "data", root=root, now_ms=_ms(2026, 11, 20, 12), launcher=pc)
    assert pc.open == [], out                                    # else every later job waits for it for ever
    assert all(a == [100 + len(starts)] for a in pc.asked)       # read from our own start: only that one has MaxBars
    assert not (tmp_path / "ini").exists()
    assert ("not read" in out) == (not answers or starts[-1] != "ok"), out


def _new(p: Path) -> Path:
    p.mkdir()
    return p


class _Updates(FakeLauncher):
    """The first `updates` starts: MT5 puts in an update. Our process ends at once, and a terminal opens again."""
    updates = 1

    def run_terminal(self, terminal, ini, timeout_s):
        assert not self.open, "started next to an open terminal"
        if len(self.runs) < self.updates:
            self.runs.append(Path(ini))
            self.last_run_s, self.open = 1.0, [4711]
            return "ok"
        self.last_run_s = None
        return super().run_terminal(terminal, ini, timeout_s)


@pytest.mark.parametrize("updates, status", [(1, "done"), (2, T.NOT_RUN)])
def test_a_test_runs_after_mt5_updated_itself(tmp_path, root, monkeypatch, updates, status):
    monkeypatch.setattr(T, "RUN_RETRY_S", 0)
    monkeypatch.setattr(T.time, "sleep", lambda s: pytest.fail("waits for the terminal it opened itself") if s else None)
    cfg, g = gold_cfg(tmp_path, root)
    fl = _Updates(root, tmp_path / "common")
    fl.updates = updates
    res, _ = G.run_test(write_module(root), None, "2024-01-01", "2024-02-01", cfg, g, root,
                        tester=T.Tester(cfg, g, root, launcher=fl))
    assert res.status == status and len(fl.runs) == 2 and fl.open == []


def test_the_launcher_finds_and_ends_the_processes_of_one_terminal(monkeypatch):
    out = "22772\tC:\\MT5\\xm_gold_tester\\terminal64.exe\r\n31\tC:\\MT5\\xm_gold_live\\terminal64.exe\r\n" \
          "408\tc:\\mt5\\XM_gold_tester\\terminal64.exe\r\n7\t\r\n"
    lc, term = T.Launcher(), Path("C:/MT5/xm_gold_tester/terminal64.exe")
    with monkeypatch.context() as mp:
        mp.setattr(T.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=out))
        assert lc.pids(term) == [22772, 408] and lc.running(term)
        assert not lc.running(Path("C:/MT5/other/terminal64.exe"))
    procs = [subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"]) for _ in range(2)]
    monkeypatch.setattr(lc, "pids", lambda t: [p.pid for p in procs if p.poll() is None])
    assert lc.close(term, wait_s=30) == 2 and all(p.poll() is not None for p in procs)
    assert lc.close(term) == 0


def test_a_tester_terminal_left_open_is_told_after_two_hours(tmp_path, root):
    _, g = gold_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    t0 = 1_800_000_000.0

    def step(hours):
        return C.tester_open_step(g, root, fl, now_s=t0 + hours * 3600)
    assert step(0) == []
    fl.open = [4711]
    assert not step(0.5)[0].startswith("FAILED")
    assert not step(2.4)[0].startswith("FAILED")                 # 1.9 h after it was first seen
    assert step(2.6)[0].startswith("FAILED") and "MT5" in step(2.6)[0]
    fl.open = []
    assert step(3) == []
    fl.open = [4712]
    assert not step(3.2)[0].startswith("FAILED")                 # another window: counted from its own start
    lock = T.TesterLock(paths(root).tester_lock, 3600)
    assert lock.acquire()
    try:
        assert step(9) == []                                     # a test is running in it
    finally:
        lock.release()
