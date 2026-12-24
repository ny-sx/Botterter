"""Operating-PC memory work (2026-12-20): measurement (memstat) and the behaviour-neutral slimming."""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import time

import pytest

from botterter import memstat


@pytest.mark.skipif(sys.platform != "win32", reason="GetProcessMemoryInfo is Windows only")
def test_memstat_snapshot_positive():
    s = memstat.snapshot()
    assert set(s) == {"ws_mb", "ws_peak_mb", "private_mb", "private_peak_mb"}
    assert all(v > 0 for v in s.values())
    assert s["ws_peak_mb"] >= s["ws_mb"] and s["private_peak_mb"] >= s["private_mb"]
    assert "private" in memstat.fmt(s)


def test_memstat_off_windows(monkeypatch):
    monkeypatch.setattr(memstat.sys, "platform", "linux")
    assert memstat.snapshot() == {}
    assert memstat.fmt({}) == "n/a"


@pytest.mark.skipif(sys.platform != "win32", reason="GetProcessMemoryInfo is Windows only")
def test_memstat_job_logs_before_after(caplog):
    log = logging.getLogger("test.memstat")
    with caplog.at_level(logging.INFO, logger="test.memstat"):
        with memstat.job(log, "unit"):
            _ = bytearray(8 * 1024 * 1024)
    assert any("mem unit: before" in r.getMessage() and "| after" in r.getMessage() for r in caplog.records)


def test_collector_status_carries_mem(tmp_path):
    from botterter.collectors.status import Status

    st = Status(tmp_path / "_status.json")
    st.dump(mem=memstat.snapshot(), buffered=3)
    d = json.loads((tmp_path / "_status.json").read_text(encoding="utf-8"))
    assert "mem" in d and d["buffered"] == 3


# ------------------------------------------------------------------ stage B: resident thread caps
def _run_py(code: str, env_extra: dict | None = None, drop: tuple = ()) -> str:
    import os
    import subprocess

    env = {k: v for k, v in os.environ.items() if k not in drop}
    env.update(env_extra or {})
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=120,
                          check=True).stdout.strip()


def test_importing_cli_loads_no_numpy_pandas_duckdb():
    out = _run_py("import sys, botterter.cli; print(sorted(m for m in ('numpy', 'pandas', 'duckdb', 'pyarrow') "
                  "if m in sys.modules))")
    assert out == "[]"


@pytest.mark.parametrize("argv, resident", [
    (["collect"], True), (["signals"], True), (["ops"], True), (["scan"], True),
    (["fx", "bridge", "xm_std_demo"], True), (["fx", "collect"], True), (["fx", "engine", "--lane", "lab"], True),
    (["backtest", "strategies/x.py"], False), (["screen", "--status"], False), (["fx", "sweep"], False),
    (["fx", "backtest", "strategies/fx/x.py"], False), (["eq", "update"], False), (["bulk"], False),
    (["compact"], False), (["agent", "run"], False)])
def test_resident_env_only_for_resident_commands(monkeypatch, argv, resident):
    import os

    from botterter import cli
    from botterter.data.query import DUCKDB_THREADS_ENV

    assert set(cli.RESIDENT_ENV) == {"OPENBLAS_NUM_THREADS", DUCKDB_THREADS_ENV}
    for k in cli.RESIDENT_ENV:
        monkeypatch.delenv(k, raising=False)
    seen = {}

    def fake(args):
        seen.update({k: os.environ.get(k) for k in cli.RESIDENT_ENV})

    for name in ("cmd_collect", "cmd_signals", "cmd_ops", "cmd_scan", "cmd_backtest", "cmd_screen", "cmd_fx", "cmd_eq",
                 "cmd_bulk", "cmd_compact", "cmd_agent"):
        monkeypatch.setattr(cli, name, fake)
    cli.main(argv)
    if resident:
        assert seen == cli.RESIDENT_ENV
    else:
        assert seen == {k: None for k in cli.RESIDENT_ENV}


def test_resident_env_keeps_a_value_set_by_hand(monkeypatch):
    import argparse
    import os

    from botterter import cli

    monkeypatch.setenv("OPENBLAS_NUM_THREADS", "2")
    monkeypatch.delenv("BOTTERTER_DUCKDB_THREADS", raising=False)
    cli._resident_env(argparse.Namespace(cmd="signals"))
    assert os.environ["OPENBLAS_NUM_THREADS"] == "2" and os.environ["BOTTERTER_DUCKDB_THREADS"] == "4"


def test_duck_is_plain_connect_without_env(monkeypatch):
    import duckdb

    from botterter.data.query import DUCKDB_THREADS_ENV, duck

    q = "select current_setting('threads')"
    monkeypatch.delenv(DUCKDB_THREADS_ENV, raising=False)
    default = duckdb.connect().execute(q).fetchone()[0]
    assert duck().execute(q).fetchone()[0] == default
    monkeypatch.setenv(DUCKDB_THREADS_ENV, "not a number")
    assert duck().execute(q).fetchone()[0] == default
    monkeypatch.setenv(DUCKDB_THREADS_ENV, "2")
    assert duck().execute(q).fetchone()[0] == 2


def test_no_raw_duckdb_connect_in_src():
    import re
    from pathlib import Path

    src = Path(__file__).resolve().parents[1] / "src" / "botterter"
    hits = [f"{p.relative_to(src)}" for p in src.rglob("*.py")
            if re.search(r"duckdb\.connect\(", p.read_text(encoding="utf-8")) and p.name != "query.py"]
    assert hits == []


@pytest.mark.skipif(sys.platform != "win32", reason="GetProcessMemoryInfo is Windows only")
def test_one_blas_thread_cuts_import_commit():
    import os

    if (os.cpu_count() or 1) < 4:
        pytest.skip("few cores: OpenBLAS reserves little either way")
    code = ("import numpy, pandas, pyarrow, duckdb; from botterter.memstat import snapshot; "
            "print(snapshot()['private_mb'])")
    default = float(_run_py(code, drop=("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS")))
    one = float(_run_py(code, {"OPENBLAS_NUM_THREADS": "1"}, drop=("OMP_NUM_THREADS",)))
    assert one < default - 5 * (os.cpu_count() - 1)       # ~27 MB per extra thread measured; 5 MB is a safe floor


def test_windowless_stdio_goes_to_err_log(tmp_path, monkeypatch):
    import argparse

    from botterter import cli, logging_setup

    monkeypatch.setattr(logging_setup, "CONSOLE", True)
    monkeypatch.setattr(sys, "stderr", None)
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(cli, "load_settings", lambda: type("S", (), {"log_dir": tmp_path})())
    cli._windowless_stdio(argparse.Namespace(cmd="fx", action="engine", arg=None, lane="lab"))
    try:
        assert sys.stderr is sys.stdout and not logging_setup.CONSOLE
        print("traceback here", file=sys.stderr)
    finally:
        sys.stderr.close()
    assert (tmp_path / "fx_engine_lab.err.log").read_text(encoding="utf-8").strip() == "traceback here"
    assert cli._log_name(argparse.Namespace(cmd="fx", action="bridge", arg="xm_std_demo", lane="main")) == \
        "fx_bridge_xm_std_demo"


# ------------------------------------------------------------------ child processes
def test_run_child_runs_python_m_botterter(tmp_path):
    from botterter.child import last_json, run_child

    rc, tail = run_child(["--help"], 120, "help_child", tmp_path)
    assert rc == 0 and "usage: botterter" in tail
    assert (tmp_path / "help_child.out.log").exists()
    assert last_json('log line\n{"a": 1}\n2026 x') == {"a": 1} and last_json("no json") is None


def test_run_hidden_keeps_the_exit_code_and_the_output(tmp_path):
    from botterter.child import run_hidden

    log = tmp_path / "logs" / "x.console.log"
    assert run_hidden(["--help"], log) == 0 and "usage: botterter" in log.read_text(encoding="utf-8")
    assert run_hidden(["no-such-command"], log) == 2 and "no-such-command" in log.read_text(encoding="utf-8")


def test_run_hidden_stops_a_child_that_hangs(tmp_path, monkeypatch):
    from botterter import child

    code = f"import os, time; open(r'{tmp_path / 'pid'}', 'w').write(str(os.getpid())); time.sleep(60)"
    monkeypatch.setattr(child, "child_cmd", lambda argv: [sys.executable, "-c", code])
    t0 = time.time()
    assert child.run_hidden(["fx", "gold", "worker"], tmp_path / "a.log", timeout_s=3) == 1
    assert time.time() - t0 < 30 and "stopped after" in (tmp_path / "a.log").read_text(encoding="utf-8")
    pid = (tmp_path / "pid").read_text()                       # the interpreter itself, not only the venv's launcher
    if sys.platform == "win32":
        time.sleep(1)
        assert pid not in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True,
                                         text=True).stdout
    assert child.HIDDEN_LIMIT_S < 4 * 3600                     # below the scheduled tasks' own limit


def test_run_hidden_never_uses_pythonw(tmp_path, monkeypatch):
    from botterter import child

    seen = {}
    monkeypatch.setattr(child.sys, "executable", str(tmp_path / "pythonw.exe"))
    monkeypatch.setattr(child.subprocess, "run", lambda cmd, **kw: seen.update(cmd=cmd, kw=kw) or
                        type("R", (), {"returncode": 7})())
    assert child.run_hidden(["fx", "gold", "worker"], tmp_path / "a.log") == 7
    assert seen["cmd"] == [str(tmp_path / "python.exe"), "-m", "botterter", "fx", "gold", "worker"]
    assert seen["kw"]["creationflags"] == child.NO_WINDOW


@pytest.mark.parametrize("argv,hidden", [(["fx", "gold", "worker"], True),
                                         (["agent", "run", "--domain", "gold"], True),
                                         (["agent", "history"], False), (["fx", "collect"], False)])
@pytest.mark.parametrize("console", [True, False])
def test_only_windowless_scheduled_commands_run_hidden(tmp_path, monkeypatch, argv, hidden, console):
    from botterter import child, cli, logging_setup

    ran, direct = [], []
    monkeypatch.setattr(logging_setup, "CONSOLE", True)
    monkeypatch.setattr(cli, "_resident_env", lambda args: None)
    monkeypatch.setattr(cli, "load_settings", lambda: type("S", (), {"log_dir": tmp_path})())
    monkeypatch.setattr(child, "run_hidden", lambda a, log: ran.append(a) or 3)
    for name in ("cmd_fx", "cmd_agent"):
        monkeypatch.setattr(cli, name, lambda args: direct.append(args.cmd))
    if not console:
        monkeypatch.setattr(sys, "stdout", None)
        monkeypatch.setattr(sys, "stderr", None)
    if hidden and not console:
        with pytest.raises(SystemExit) as e:
            cli.main(argv)
        assert e.value.code == 3 and ran == [argv] and direct == []
    else:
        cli.main(argv)
        assert ran == [] and direct == [argv[0]]
    if not console:
        sys.stderr.close()


def test_background_window_is_minimised_without_focus():
    from botterter.child import background_window

    si = background_window()
    if sys.platform == "win32":
        assert si.wShowWindow == 7 and si.dwFlags & 1
    else:
        assert si is None


def test_core_masks_and_fast_cores_are_restored(monkeypatch):
    import struct
    import subprocess

    from botterter import child

    def core(eff, mask):
        return struct.pack("<IIBB20xHQ8x", 0, 48, 1, eff, 1, mask)

    assert child._core_masks(core(1, 0b11) + core(1, 0b1100) + core(0, 0b10000)) == {1: 0b1111, 0: 0b10000}
    if sys.platform != "win32":
        assert child._fast_mask() is None
        return

    def mine():
        import ctypes

        k = ctypes.WinDLL("kernel32")
        k.GetCurrentProcess.restype = ctypes.c_void_p
        a, b = ctypes.c_size_t(0), ctypes.c_size_t(0)
        assert k.GetProcessAffinityMask(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(a), ctypes.byref(b))
        return a.value

    before = mine()
    low = before & -before                                   # one allowed processor stands for the performance cores
    monkeypatch.setattr(child, "_fast_mask", lambda: low)
    code = ("import ctypes; k = ctypes.WinDLL('kernel32'); k.GetCurrentProcess.restype = ctypes.c_void_p; "
            "a, b = ctypes.c_size_t(0), ctypes.c_size_t(0); "
            "k.GetProcessAffinityMask(ctypes.c_void_p(k.GetCurrentProcess()), ctypes.byref(a), ctypes.byref(b)); "
            "print(a.value)")
    with pytest.raises(RuntimeError):
        with child.fast_cores():
            assert mine() == low
            out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout
            raise RuntimeError
    assert int(out) == low and mine() == before              # inherited by the program, restored here
    monkeypatch.setattr(child, "_fast_mask", lambda: None)
    with child.fast_cores():
        assert mine() == before


def test_run_child_timeout_kills(tmp_path, monkeypatch):
    from botterter import child

    monkeypatch.setattr(child, "child_cmd", lambda argv: [sys.executable, "-c", "import time; time.sleep(30)"])
    rc, _ = child.run_child([], 0.5, "sleep_child", tmp_path)
    assert rc is None
    assert "timed out after" in child.failure("x", None, 600, "")


class _Settings:
    def __init__(self, tmp_path, extra: dict | None = None):
        self.log_dir = tmp_path / "logs"
        self.data_dir = tmp_path / "data"
        self._d = extra or {}

    def get(self, key, default=None):
        return self._d.get(key, default)


def _reval_env(tmp_path, monkeypatch, hl_due, eq_due, child_result):
    from botterter import child
    from botterter.ops import eq_monitor
    from botterter.ops import signals as S
    from botterter.equity import signals as ES

    monkeypatch.setattr(S, "REVAL_DIR", tmp_path / "rv")
    monkeypatch.setattr(eq_monitor, "EQ_REVAL_DIR", tmp_path / "rv_eq")
    monkeypatch.setattr(S, "revalidate_names_due", lambda settings, now=None: list(hl_due))
    monkeypatch.setattr(ES, "revalidate_names_due", lambda **kw: list(eq_due))
    calls = []

    def fake_run_child(argv, timeout, log_name, log_dir):
        calls.append((argv, log_name))
        return child_result() if callable(child_result) else child_result

    monkeypatch.setattr(child, "run_child", fake_run_child)
    return S, calls


def test_worker_starts_no_child_when_nothing_is_due(tmp_path, monkeypatch):
    S, calls = _reval_env(tmp_path, monkeypatch, [], [], (0, ""))
    S._revalidation(_Settings(tmp_path))
    assert calls == []


def test_worker_revalidation_child_success_writes_nothing_itself(tmp_path, monkeypatch):
    S, calls = _reval_env(tmp_path, monkeypatch, ["hl_a"], ["eq_b"], (0, '{"hl": ["hl_a"], "eq": ["eq_b"], "mem": {}}'))
    S._revalidation(_Settings(tmp_path))
    assert calls == [(["signals", "--revalidate"], "signals_child_reval")]
    assert not (tmp_path / "rv").exists() and not (tmp_path / "rv_eq").exists()


@pytest.mark.parametrize("rc, why", [(1, "exited with code 1: MemoryError"), (None, "timed out after 360 min: MemoryError")])
def test_worker_child_failure_leaves_the_exception_record(tmp_path, monkeypatch, rc, why):
    S, calls = _reval_env(tmp_path, monkeypatch, ["hl_a", "hl_done"], ["eq_b"], (rc, "Traceback (...)\nMemoryError\n"))
    import time

    (tmp_path / "rv").mkdir()
    done = {"name": "hl_done", "passed": True, "ts": time.time() + 5}        # the child finished this one
    (tmp_path / "rv" / "hl_done.json").write_text(json.dumps(done), encoding="utf-8")
    S._revalidation(_Settings(tmp_path))
    a = json.loads((tmp_path / "rv" / "hl_a.json").read_text(encoding="utf-8"))
    assert a["passed"] is False and a["failed_checks"] == [f"error: ChildProcessError: revalidation child {why}"]
    assert set(a) == {"name", "passed", "failed_checks", "oos_return", "dsr", "ts", "rules"}
    assert json.loads((tmp_path / "rv" / "hl_done.json").read_text(encoding="utf-8")) == done
    b = json.loads((tmp_path / "rv_eq" / "eq_b.json").read_text(encoding="utf-8"))
    assert b["passed"] is False and b["name"] == "eq_b" and b["failed_checks"][0].startswith("error: ChildProcessError")
    # the record makes them not due for a week: no hourly retry
    from botterter.equity.signals import reval_ts
    assert reval_ts("eq_b") > 0 and S._reval_ts(tmp_path / "rv" / "hl_a.json") > 0


def test_worker_equity_signals_child_and_stamp(tmp_path, monkeypatch):
    from botterter import child
    from botterter.equity import signals as ES
    from botterter.ops import signals as S

    stamp = {"v": None}
    monkeypatch.setattr(ES, "due_stamp", lambda settings, state: stamp["v"])
    res = {"r": (0, '{"result": {"s1": "ok 2026-12-18 (3 names)"}, "mem": {}}')}
    calls = []
    monkeypatch.setattr(child, "run_child", lambda argv, t, name, d: (calls.append(argv), res["r"])[1])
    state: dict = {}
    S._equity_signals(_Settings(tmp_path), state)
    assert calls == [] and state == {}
    stamp["v"] = "2026-12-19 21:00|None"
    res["r"] = (1, "boom")
    S._equity_signals(_Settings(tmp_path), state)
    assert calls == [["signals", "--eq-run", "2026-12-19 21:00|None"]] and state == {}    # retried, as before
    res["r"] = (0, '{"result": {"s1": "ok"}, "mem": {}}')
    S._equity_signals(_Settings(tmp_path), state)
    assert state == {"eq_data_update": "2026-12-19 21:00|None"}


def test_revalidate_child_runs_both_parts_even_if_one_fails(monkeypatch):
    from botterter.equity import signals as ES
    from botterter.ops import signals as S

    def hl_boom(settings, now=None):
        raise RuntimeError("registry broken")

    monkeypatch.setattr(S, "revalidate_due", hl_boom)
    monkeypatch.setattr(ES, "revalidate_due", lambda: [{"name": "e1", "passed": True}])
    out = S.revalidate_child(object())
    assert out["hl"] == [] and out["eq"] == ["e1"] and "mem" in out


def test_signals_child_flags_exist():
    import subprocess

    out = subprocess.run([sys.executable, "-m", "botterter", "signals", "--help"], capture_output=True, text=True,
                         timeout=120).stdout
    assert "--once" in out and "--revalidate" not in out          # internal flags stay out of the help


def test_collector_compaction_runs_beside_the_flushes(tmp_path, monkeypatch):
    import asyncio
    import time as _time
    from datetime import datetime, timezone

    from botterter import child
    from botterter.collectors import runner
    from botterter.collectors.status import Status

    class FixedDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 21, 1, 0, tzinfo=timezone.utc)

    monkeypatch.setattr(runner, "datetime", FixedDT)
    calls = []

    def slow_compact(argv, timeout, log_name, log_dir):        # runs in a thread, like the real child wait
        calls.append(argv)
        _time.sleep(0.6)
        return 0, "2026 ... INFO compacted\ncompacted 3 partitions\n"

    monkeypatch.setattr(child, "run_child", slow_compact)

    class Sink:
        written: dict = {}
        flushes = 0

        async def flush(self):
            Sink.flushes += 1
            return 0

        def buffered(self):
            return 0

    app = runner.CollectorApp.__new__(runner.CollectorApp)
    app.s = _Settings(tmp_path, {"collect.flush_seconds": 0.05, "collect.status_seconds": 1000})
    app.sink = Sink()
    app.status = Status(tmp_path / "_status.json")
    app.universe = type("U", (), {"version": 1, "coins": []})()
    app._compacted_for, app._compact_task = None, None

    async def go():
        t = asyncio.create_task(app.housekeeping_loop())
        await asyncio.sleep(0.4)                              # compaction still running
        during = Sink.flushes
        await asyncio.sleep(0.6)
        t.cancel()
        return during

    during = asyncio.run(go())
    assert calls == [["compact"]]                             # once a day, not every loop
    assert during >= 4                                        # flushes went on while the child ran
    c = app.status.components["compact"]
    assert c.rows == 3 and c.errors == 0


def test_collector_compaction_child_failure_is_a_status_error(tmp_path, monkeypatch):
    import asyncio

    from botterter import child
    from botterter.collectors import runner
    from botterter.collectors.status import Status

    monkeypatch.setattr(child, "run_child", lambda *a: (2, "duckdb.OutOfMemoryException: ..."))
    app = runner.CollectorApp.__new__(runner.CollectorApp)
    app.s = _Settings(tmp_path)
    app.status = Status(tmp_path / "_status.json")
    asyncio.run(app.compact_child())
    c = app.status.components["compact"]
    assert c.errors == 1 and "compaction child exited with code 2" in c.last_error


# ------------------------------------------------------------------ Bybit markets
def test_bybit_loads_linear_markets_only():
    from botterter.adapters.ccxt_ref import CcxtRefAdapter

    by = CcxtRefAdapter("bybit")
    fm = by.ex.options["fetchMarkets"]
    assert fm["types"] == ["linear"] and by.ex.options["defaultType"] == "swap"
    assert "options" in fm and "loadAllOptions" in fm                  # merged with ccxt's defaults, not replaced


# ------------------------------------------------------------------ lab evaluation
def _old_daily(con, rule):
    """fx/lab.evaluate's daily series before 2026-12-20 (reference)."""
    import numpy as np
    import pandas as pd

    from botterter.fx.lab import DAY_MS
    from botterter.fx.servertime import utc_to_server_ms

    hourly = con.execute("select name, version, ts / 3600000, sum(ret) from shadow group by 1, 2, 3").fetchall()
    by: dict = {}
    for n, v, h, r in hourly:
        by.setdefault((n, v), []).append((int(h) * 3_600_000, float(r or 0.0)))
    out = {}
    for key, pts in by.items():
        ts = np.array([p[0] for p in pts], dtype="int64")
        day = utc_to_server_ms(ts, rule) // DAY_MS
        out[key] = pd.Series([p[1] for p in pts]).groupby(day).sum().sort_index().to_numpy(dtype=float)
    return out


def test_lab_daily_returns_identical_to_before(tmp_path):
    import sqlite3

    import numpy as np

    from botterter.discovery.estats import self_scaled_e
    from botterter.fx import lab as L
    from botterter.fx.engine import Ledger

    led = Ledger(tmp_path / "engine.sqlite")
    rng = np.random.default_rng(7)
    H = 3_600_000
    t0 = 1_772_323_200_000            # 2026-03-01 00:00 UTC: both US DST switches (03-08, 11-01) in the range
    rows = []
    for k, (name, per_hour, hours) in enumerate([("m5_a", 12, 6000), ("h1_b", 1, 8000), ("m15_c", 4, 3000),
                                                 ("h4_d", 1, 400)]):
        for version in ("v1", "v2"):
            start = t0 + k * 37 * H + (500 * H if version == "v2" else 0)
            for h in range(hours):
                for j in range(per_hour):
                    rows.append((start + h * H + j * 300_000, name, version, float(rng.normal(0, 1e-3)), 0, 0))
    rng.shuffle(rows)                  # rowid order unlike the time order
    led.con.executemany("insert into shadow values (?, ?, ?, ?, ?, ?)", rows)
    for name in ("m5_a", "h1_b", "m15_c", "h4_d", "empty"):
        for version in ("v1", "v2"):
            led.con.execute("insert into strategies (name, version, status, started_ms, start_equity, trades) values "
                            "(?, ?, 'active', ?, 1e6, 40)", (name, version, t0))
    led.con.commit()
    for rule in ("ny_close", "eet", "fixed:+2"):
        old, new = _old_daily(led.con, rule), L.daily_returns(led.con, rule)
        assert old.keys() == new.keys()
        for key in old:
            assert np.array_equal(old[key], new[key]), (rule, key)
            assert self_scaled_e(old[key]) == self_scaled_e(new[key])
    cfg = {"server_time": "ny_close", "lab": {"eval_min_days": 20, "eval_min_trades": 30, "eval_e_alarm": 20,
                                              "eval_fdr_alpha": 0.1, "strategy_leverage": 0.5}}
    ev = L.evaluate(led.con, cfg, now_ms=t0)
    by = {(r["name"], r["version"]): r for r in ev["rows"]}
    ref = _old_daily(led.con, "ny_close")
    for key, d in ref.items():
        assert by[key]["days"] == len(d) and by[key]["e"] == self_scaled_e(d)
    assert by[("empty", "v1")]["days"] == 0 and by[("empty", "v1")]["e"] == 1.0
    led.close()


# ------------------------------------------------------------------ auto-fix restarts of the FX tasks
def test_post_merge_reads_both_fx_task_forms():
    from botterter.ops.post_merge import fx_task_command

    venv = r"C:\dev\Botterter\.venv\Scripts"
    assert fx_task_command(venv + r"\botterterw.exe", "fx bridge xm_std_demo") == "fx bridge xm_std_demo"
    assert fx_task_command(venv + r"\botterter.exe", "fx engine --lane lab ") == "fx engine --lane lab"
    assert fx_task_command("powershell.exe", "-NoProfile -WindowStyle Hidden -Command & '" + venv +
                           r"\botterter.exe' fx collect") == "fx collect"
    assert fx_task_command("powershell.exe", "-Command something else") is None
    assert fx_task_command(venv + r"\botterterw.exe", "") is None
