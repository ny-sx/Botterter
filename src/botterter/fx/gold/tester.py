"""MT5's strategy tester, driven by botterter (the GOLD EA lane, human decision 2026-12-20).

One portable terminal of its own (config gold.tester.terminal, a KIWAMI demo login) runs one job at a time:
  1. copy the framework (mql5/Include/Botterter/Gold/), the generated GoldRiskLimits.mqh, the module (pinned to its
     version) and the generated test wrapper into the terminal's MQL5 folder, checking every copy's hash;
  2. compile with MetaEditor (`/portable /compile: /inc: /log`): "Result: 0 errors" passes, a missing Result line is a
     failure of the tool (manual fallback), errors are the module's;
  3. write the release file (Common\\Files\\botterter_gold_news.tsv), the .set (MQL5\\Profiles\\Tester) and the ini
     ([Tester] Model=4 = every tick based on real ticks, ExecutionMode = the fixed delay in ms, ShutdownTerminal=1);
  4. start `terminal64.exe /portable /config:<ini>` and wait (timeout);
  5. move the framework's logs (Common\\Files\\botterter_gold\\<run>*.csv) to state/fx/gold/runs/<run>/, check the
     summary (run id, module version, framework and limits hashes) and reconcile the trade log with the tester's own
     numbers (TesterStatistics in the summary, the HTML report when its labels can be read).
Before starting: the tester lock (one job at a time), enough free memory, the tester terminal not already open.
The fixed delay (250 ms by default) is the same in every run: random delays do not reproduce.

Manual fallback: when the tester cannot run (not installed, MetaEditor gives no result, two timeouts in a row) a gate
job becomes `manual`: state/fx/gold/manual/<job>/ holds the wrapper, the module, the framework and one .set per run,
and the ops service asks on the GOLD Discord channel; the framework writes the same logs when a human runs the test,
and `botterter fx gold import <job>` takes them in.

Out-of-window runs: `scan_journal` reads the tester's journals ("testing of <expert> from .. to ..", then the inputs
with RunId) and reports every run of a GoldTest_ expert botterter did not record: that file version becomes tainted
(the gate refuses it).
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ...child import background_window, fast_cores
from ...fsutil import read_json, write_json
from .mql import FRAMEWORK_FILES, Module, framework_hash, module_file_name, render_test_wrapper, set_file_text, \
    test_expert_name
from .settings import common_files, limits_hash, load_gold_limits, paths, render_limits_mqh

log = logging.getLogger(__name__)
NEWS_FILE = "botterter_gold_news.tsv"
LOG_DIR = "botterter_gold"
DATE_FMT = "%Y.%m.%d"


class TesterError(RuntimeError):
    """The run failed for a reason in the module or its data (shown to the caller)."""


class TesterUnavailable(TesterError):
    """The tester itself cannot run here (not installed, the tool gave no result, timeouts): manual fallback."""


class TesterBusy(TesterError):
    """Another job holds the tester."""


class CalendarWrong(TesterBusy):
    """The release calendar's times are wrong: no run until they are right (nothing is recorded or counted)."""


class CompileError(TesterError):
    def __init__(self, errors: list[str], log_text: str):
        super().__init__("compile failed: " + "; ".join(errors[:5]))
        self.errors = errors
        self.log_text = log_text


REAL_TICKS = 4               # the ini's Model: every tick based on real ticks (1 = 1 minute OHLC, old_years.py)
NO_SUMMARY = "the framework wrote no summary"   # a failed run without results: not counted (decision 2026-12-21)
NOT_RUN = "not_run"          # the tester agent never started (memory pressure, 2026-12-20): not counted as a test
ABORTED = "aborted"          # the PC or the process stopped before the run was recorded (gate.scan_taints)
STARTED_FILE = "started.json"        # in the run's folder: the record it gets then
COMPILE_RETRY_S = 30
RUN_RETRY_S = 60
TERMINAL_CRASH_S = 30     # 2026-12-24: a tester terminal that ends this soon, without a summary and without one line
                          # in the tester's log, crashed at start (an EA that fails to start still logs its test)


def tester_errors(term_dir: Path, t0: float, t1: float) -> list[str]:
    """Error lines of the tester manager's log (`Tester/logs/YYYYMMDD.log`) between t0 and t1 (local clock), without
    their prefix. Only lines MT5 marks as errors (level != 0) or that say "error": never prices or test dates."""
    return [msg for level, msg in _tester_log(term_dir, t0, t1) if level not in ("", "0") or "error" in msg.lower()]


def _tester_log(term_dir: Path, t0: float, t1: float) -> list[tuple[str, str]]:
    """(level, message) of every line of the tester manager's log between t0 and t1 (local clock)."""
    out: list[tuple[str, str]] = []
    days = sorted({time.strftime("%Y%m%d", time.localtime(t)) for t in (t0, t1)})
    for day in days:
        p = Path(term_dir) / "Tester" / "logs" / f"{day}.log"
        if not p.exists():
            continue
        for line in read_text_any(p).splitlines():
            parts = line.split("\t")
            if len(parts) < 5:
                continue
            try:
                ts = time.mktime(time.strptime(f"{day} {parts[2][:8]}", "%Y%m%d %H:%M:%S"))
            except ValueError:
                continue
            if not (t0 - 2 <= ts <= t1 + 2):
                continue
            out.append((parts[1].strip(), "\t".join(parts[3:]).strip()))
    return out


# ------------------------------------------------------------------ the machine
class Launcher:
    """What touches the operating system. Tests pass a fake with the same methods."""

    def compile(self, metaeditor: Path, mq5: Path, inc: Path, log_path: Path, timeout_s: float) -> str:
        if not Path(metaeditor).exists():
            raise TesterUnavailable(f"MetaEditor not found: {metaeditor}")
        try:
            with fast_cores():
                r = subprocess.run([str(metaeditor), "/portable", f"/compile:{mq5}", f"/inc:{inc}",
                                    f"/log:{log_path}"], timeout=timeout_s, capture_output=True,
                                   startupinfo=background_window())
            self.last_rc = r.returncode
        except subprocess.TimeoutExpired:
            raise TesterUnavailable(f"MetaEditor did not finish within {timeout_s:.0f} s") from None
        except OSError as e:
            raise TesterUnavailable(f"MetaEditor could not start: {e}") from None
        for p in (Path(log_path), Path(mq5).with_suffix(".log")):
            if p.exists():
                return read_text_any(p)
        return ""

    def run_terminal(self, terminal: Path, ini: Path, timeout_s: float) -> str:
        """'ok' | 'timeout' (the process was killed)."""
        self.last_run_s = None
        if not Path(terminal).exists():
            raise TesterUnavailable(f"tester terminal not found: {terminal}")
        try:
            with fast_cores():
                proc = subprocess.Popen([str(terminal), "/portable", f"/config:{ini}"],
                                        startupinfo=background_window())
        except OSError as e:
            raise TesterUnavailable(f"the tester terminal could not start: {e}") from None
        t0 = time.time()
        try:
            proc.wait(timeout=timeout_s)
            self.last_run_s = time.time() - t0
            return "ok"
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            return "timeout"

    def pids(self, terminal: Path) -> list[int]:
        """The processes of this terminal64.exe (by path: every terminal on this PC has a folder of its own)."""
        target = str(Path(terminal)).replace("/", "\\").lower()
        ps = "Get-Process terminal64 -ErrorAction SilentlyContinue | ForEach-Object { \"$($_.Id)`t$($_.Path)\" }"
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                                 timeout=60).stdout
        except (OSError, subprocess.TimeoutExpired):
            return []
        rows = [line.strip().partition("\t") for line in out.splitlines()]
        return [int(pid) for pid, _, path in rows if pid.isdigit() and path.strip().lower() == target]

    def running(self, terminal: Path) -> bool:
        return bool(self.pids(terminal))

    def close(self, terminal: Path, wait_s: float = 60.0) -> int:
        """End every process of this terminal; how many there were. Only for the tester terminal, by a caller that holds
        the tester lock and saw it closed before its own start: whatever runs there now is that start's.

        (2026-12-25) It need not be the process we started. MT5 puts in an update at a start: it ends within a second,
        and its updater opens it again about 9 s later without our config (seen 2026-12-20). After a crash at start the
        MetaTrader5 package opens one of its own. Nobody closed such a terminal, and an open one holds up the gate, the
        research tests and the M1 bars."""
        found = self.pids(terminal)
        for pid in found:
            try:
                os.kill(pid, signal.SIGTERM)                 # Windows: TerminateProcess
            except OSError as e:
                log.warning("tester terminal %s (pid %s) was not ended: %s", terminal, pid, e)
        deadline = time.time() + wait_s
        while found and self.pids(terminal) and time.time() < deadline:
            time.sleep(1)
        if found:
            log.warning("closed the tester terminal that was still open (pid %s)", ", ".join(map(str, found)))
        return len(found)

    def free_mb(self) -> float:
        class MEMORYSTATUSEX(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        try:
            st = MEMORYSTATUSEX()
            st.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return float("inf")
            return st.ullAvailPhys / 1024 / 1024
        except (AttributeError, OSError):
            return float("inf")             # not Windows: no check


def read_text_any(p: Path) -> str:
    """MT5 writes logs and reports in UTF-16 LE (with a BOM), sometimes UTF-8."""
    raw = Path(p).read_bytes()
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"):
        return raw.decode("utf-16", errors="replace")
    if len(raw) > 1 and raw[1:2] == b"\x00":
        return raw.decode("utf-16-le", errors="replace")
    return raw.decode("utf-8-sig", errors="replace")


# ------------------------------------------------------------------ files in the terminal
def terminal_dir(g: dict) -> Path:
    return Path(g["tester"]["terminal"]).parent


def _sha(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _copy_checked(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    if _sha(src) != _sha(dst):
        raise TesterError(f"copy of {src.name} to {dst} does not match its source")


def _write_checked(text: str, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    data = text.encode("utf-8")
    dst.write_bytes(data)
    if hashlib.sha256(data).hexdigest() != _sha(dst):
        raise TesterError(f"{dst} was not written correctly")


def install_framework(mql5_dir: Path, root: Path | None = None) -> str:
    """The framework and GoldRiskLimits.mqh into <MQL5>/Include/Botterter/Gold/. Returns the limits hash."""
    src = paths(root).mql5 / "Include" / "Botterter" / "Gold"
    dst = Path(mql5_dir) / "Include" / "Botterter" / "Gold"
    for f in FRAMEWORK_FILES:
        _copy_checked(src / f, dst / f)
    lh = limits_hash(root)
    _write_checked(render_limits_mqh(load_gold_limits(root), lh), dst / "GoldRiskLimits.mqh")
    return lh


def install_module(m: Module, mql5_dir: Path) -> Path:
    dst = Path(mql5_dir) / "Include" / "Botterter" / "Gold" / "Modules" / module_file_name(m)
    _copy_checked(m.path, dst)
    if _sha(dst) != m.sha256:
        raise TesterError(f"{m.path.name} changed while it was copied")
    return dst


def parse_compile_log(text: str) -> tuple[bool | None, list[str]]:
    """(True, []) for 0 errors; (False, errors) for errors; (None, []) when there is no Result line."""
    m = re.search(r"Result:\s*(\d+)\s+errors?", text or "", re.I)
    if not m:
        return None, []
    n = int(m.group(1))
    errs = [ln.strip() for ln in (text or "").splitlines() if re.search(r"\berror\b", ln, re.I)
            and not ln.strip().lower().startswith("result")]
    return n == 0, errs


def compile_expert(text: str, expert: str, g: dict, launcher: Launcher, sources_hash: str) -> Path:
    """Write <MQL5>/Experts/Botterter/Gold/<expert>.mq5 and compile it unless the .ex5 of the same sources exists."""
    return compile_mq5(text, terminal_dir(g) / "MQL5" / "Experts" / "Botterter" / "Gold", expert, g, launcher,
                       sources_hash)


def compile_mq5(text: str, folder: Path, name: str, g: dict, launcher: Launcher, sources_hash: str) -> Path:
    """Write <folder>/<name>.mq5 (inside the terminal's MQL5) and compile it unless the same sources' .ex5 exists."""
    mql5 = terminal_dir(g) / "MQL5"
    mq5 = Path(folder) / f"{name}.mq5"
    ex5, stamp = mq5.with_suffix(".ex5"), mq5.with_suffix(".sources")
    if ex5.exists() and stamp.exists() and stamp.read_text(encoding="utf-8").strip() == sources_hash \
            and mq5.exists() and mq5.read_text(encoding="utf-8") == text:
        return ex5
    # the last good build stays until the new one is there (2026-12-23): a terminal that restarts after a failed compile
    # would otherwise have no EA at all. Put back on every failure (its .sources stamp still names it)
    keep = mq5.with_suffix(".ex5.keep")
    if ex5.exists():
        ex5.replace(keep)          # (a .keep without an .ex5 is left from a compile that was killed: put back below)
    try:
        out = _compile_new(text, mq5, ex5, mql5, g, launcher)
    except BaseException:
        if keep.exists():
            keep.replace(ex5)
        raise
    keep.unlink(missing_ok=True)
    stamp.write_text(sources_hash, encoding="utf-8")
    return out


def _compile_new(text: str, mq5: Path, ex5: Path, mql5: Path, g: dict, launcher: Launcher) -> Path:
    _write_checked(text, mq5)
    log_path = mq5.with_suffix(".compile.log")
    log_path.unlink(missing_ok=True)
    out = launcher.compile(Path(g["tester"]["metaeditor"]), mq5, mql5, log_path, 300)
    ok, errs = parse_compile_log(out)
    if ok is None:
        # 2026-12-20: under memory pressure MetaEditor sometimes exits (code 4) without writing anything; the same
        # source compiled fine minutes later. One more try after a pause, then the reason in plain words.
        time.sleep(COMPILE_RETRY_S)
        log_path.unlink(missing_ok=True)
        out = launcher.compile(Path(g["tester"]["metaeditor"]), mq5, mql5, log_path, 300)
        ok, errs = parse_compile_log(out)
    if ok is None:
        rc = getattr(launcher, "last_rc", None)
        raise TesterUnavailable(f"MetaEditor wrote no result for {mq5.name} twice (exit code {rc}, "
                                f"{launcher.free_mb():,.0f} MB of memory free; the PC was probably short of memory, "
                                "not a compile error): try again later")
    if not ok:
        raise CompileError(errs or ["(see the compile log)"], out)
    if not ex5.exists():
        raise TesterUnavailable(f"MetaEditor reported 0 errors but {ex5.name} is missing")
    return ex5


def ini_to_date(to_date: date) -> date:
    """The ini's ToDate for the window [from, to): one day earlier. Whether MT5 replays the ToDate day itself is not
    documented clearly; one day earlier never replays a day at or after `to` (in a research session, the holdout).
    If MT5 stops before the ToDate day, the window's last day is lost (tick_quality ignores it)."""
    return to_date - timedelta(days=1)


def ini_text(g: dict, expert_rel: str, set_name: str, timeframe: str, from_date: date, to_date: date,
             report_rel: str, symbol: str | None = None, model: int = REAL_TICKS, deposit: float | None = None) -> str:
    t = g["tester"]
    return "\n".join([
        "[Experts]", "AllowLiveTrading=0", "AllowDllImport=0", "Enabled=1", "",
        "[Tester]",
        f"Expert={expert_rel}",
        f"ExpertParameters={set_name}",
        f"Symbol={symbol or g['symbol']}",
        f"Period={timeframe}",
        "Optimization=0",
        f"Model={int(model)}",
        f"ExecutionMode={int(t['delay_ms'])}",
        f"FromDate={from_date.strftime(DATE_FMT)}",
        f"ToDate={ini_to_date(to_date).strftime(DATE_FMT)}",
        "ForwardMode=0",
        f"Deposit={int(deposit or t['deposit'])}",
        f"Currency={t['currency']}",
        "ProfitInPips=0",
        f"Leverage=1:{int(t['leverage'])}",
        "UseLocal=1", "UseRemote=0", "UseCloud=0", "Visual=0",
        f"Report={report_rel}",
        "ReplaceReport=1",
        "ShutdownTerminal=1", ""])


def write_set(mql5_dir: Path, name: str, text: str) -> Path:
    p = Path(mql5_dir) / "Profiles" / "Tester" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"\xff\xfe" + text.replace("\n", "\r\n").encode("utf-16-le"))
    return p


def release_calendar(cfg: dict, data_dir: Path | None) -> pd.DataFrame | None:
    """The calendar the tester's release file comes from (the lake's, or the first terminal's export), in UTC.
    Raises CalendarWrong when its times are shifted (found 2026-12-23: gate job 17's second point ran 2 h off)."""
    from ..calendar import HISTORY, CalendarOffsetError, anchors_ok, files_dir, read_tsv

    cal = None
    try:
        if data_dir is not None:
            p = Path(data_dir) / "fx_calendar" / "calendar.parquet"
            if p.exists():
                cal = pd.read_parquet(p)
        if cal is None:
            for name in cfg.get("bridges") or {}:
                cal = read_tsv(files_dir(cfg, name) / HISTORY, cfg["server_time"])
                if cal is not None and len(cal):
                    break
    except CalendarOffsetError as e:
        raise CalendarWrong(f"the release calendar is not usable: {e}") from None
    if cal is not None and len(cal) and anchors_ok(cal) is False:
        raise CalendarWrong("the release calendar is shifted: US payrolls / jobless claims are not at 08:30 New York")
    return cal


def write_news_file(common: Path, cfg: dict, data_dir: Path | None) -> int:
    """USD releases with each release's OWN server time (the calendar export uses the offset at export time for
    every row: fx/calendar.py read_tsv), so summer releases are not an hour off in the tester. In time order, with the
    event code (2026-12-22: the major releases' wider window)."""
    from ..servertime import utc_to_server_ms

    cal = release_calendar(cfg, data_dir)
    common.mkdir(parents=True, exist_ok=True)
    rows = ["time_server\tcurrency\timportance\tevent_code"]
    n = 0
    if cal is not None and len(cal):
        c = cal[(cal["currency"] == "USD") & (cal["time_mode"] == 0)].sort_values("ts")
        rule = (cfg.get("gold") or {}).get("server_time") or cfg["server_time"]      # the GOLD lane's clock
        srv = utc_to_server_ms(c["ts"].to_numpy(dtype="int64"), rule) // 1000
        codes = c["event_code"].fillna("").astype(str).to_numpy() if "event_code" in c else [""] * len(c)
        for t, imp, code in zip(srv, c["importance"].to_numpy(), codes):
            # the code decides the major releases' wider window (News.mqh, news_major_codes)
            rows.append(f"{int(t)}\tUSD\t{int(imp)}\t{code.replace(chr(9), ' ')}")
            n += 1
    tmp = common / (NEWS_FILE + ".tmp")
    tmp.write_text("\n".join(rows) + "\n", encoding="utf-8")
    os.replace(tmp, common / NEWS_FILE)
    return n


# ------------------------------------------------------------------ outputs
def new_run_id(kind: str) -> str:
    return f"{kind[0]}{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}{secrets.token_hex(2)}"


def output_files(common: Path, run_id: str) -> dict[str, Path]:
    d = Path(common) / LOG_DIR
    return {"trades": d / f"{run_id}.csv", "daily": d / f"{run_id}_daily.csv", "summary": d / f"{run_id}_summary.csv"}


def read_summary(p: Path) -> dict[str, str]:
    d = pd.read_csv(p, dtype=str, keep_default_na=False)
    return dict(zip(d["key"], d["value"]))


TRADE_COLS = ["run_id", "module", "version", "magic", "position_id", "side", "lots", "conviction", "signal_time",
              "signal_bid", "signal_ask", "open_time", "open_price", "sl", "tp", "sl_dist", "risk_money",
              "spread_cost", "close_time", "close_price", "close_reason", "profit", "commission", "swap", "net", "r",
              "hold_min"]


def read_trades(p: Path) -> pd.DataFrame:
    if not Path(p).exists():
        return pd.DataFrame(columns=TRADE_COLS)
    d = pd.read_csv(p, keep_default_na=False, na_values=[""])
    for c in ("signal_time", "open_time", "close_time"):
        if c in d:
            d[c] = pd.to_datetime(d[c], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    for c in ("lots", "conviction", "signal_bid", "signal_ask", "open_price", "sl", "tp", "sl_dist", "risk_money",
              "spread_cost", "close_price", "profit", "commission", "swap", "net", "r", "hold_min"):
        if c in d:
            d[c] = pd.to_numeric(d[c], errors="coerce")
    return d


def read_daily(p: Path) -> pd.DataFrame:
    if not Path(p).exists():
        return pd.DataFrame(columns=["day", "ticks"])
    d = pd.read_csv(p)
    d["day"] = pd.to_datetime(d["day"], format="%Y.%m.%d", errors="coerce")
    return d


def parse_html_report(p: Path) -> dict:
    """Total net profit and total trades from MT5's HTML report (labels in English; another terminal language
    leaves them None and the summary's TesterStatistics reconcile alone)."""
    if not Path(p).exists():
        return {"net": None, "trades": None, "parsed": False}
    text = re.sub(r"<[^>]+>", " ", read_text_any(p))
    text = re.sub(r"&nbsp;", " ", text)

    def num(label: str):
        m = re.search(label + r"\s*:?\s*(-?[\d\s]*\d(?:\.\d+)?)", text)
        return float(m.group(1).replace(" ", "")) if m else None

    net, trades = num("Total Net Profit"), num("Total Trades")
    return {"net": net, "trades": None if trades is None else int(trades), "parsed": net is not None}


def weekdays(from_d: date, to_d: date) -> list[date]:
    """Server days the GOLD market trades (Mon .. Fri, without 25 Dec and 1 Jan) in [from, to)."""
    out, d = [], from_d
    while d < to_d:
        if d.weekday() < 5 and not ((d.month, d.day) in ((12, 25), (1, 1))):
            out.append(d)
        d += timedelta(days=1)
    return out


def tick_quality(daily: pd.DataFrame, from_d: date, to_d: date, min_ticks: int, real_from: date | None) -> float:
    """Share of the window's trading days replayed from the broker's real ticks.

    The tick count alone cannot tell: before the broker's tick history starts, MT5 "every tick based on real ticks"
    silently replays ticks it generates from M1 bars, as many per day as real ones (XM GOLD#, 2026-12-20: 2025 median
    ~250k generated ticks a day vs ~350k real). Only days on or after `real_from` (the journal's "<symbol> : real
    ticks begin from" line of this run) count; None (no such line) means no proven real tick at all."""
    days = weekdays(from_d, ini_to_date(to_d))         # the ini's ToDate day may not be replayed
    if not days or daily.empty or real_from is None:
        return 0.0
    good = {d.date() for d, n in zip(daily["day"], daily["ticks"])
            if pd.notna(d) and n >= min_ticks and d.date() >= real_from}
    return sum(1 for d in days if d in good) / len(days)


def _dd(x: np.ndarray) -> float:
    if not len(x):
        return 0.0
    c = np.cumsum(x)
    return float((c - np.maximum.accumulate(np.r_[0.0, c])[1:]).min())


def grouped(t: pd.DataFrame, key) -> dict[str, dict]:
    """Trades, net (JPY) and R per value of `key` (a column or a series like t)."""
    return {str(k): {"trades": int(len(v)), "net": float(v["net"].sum()), "r": float(v["r"].sum())}
            for k, v in t.groupby(key)}


def trade_stats(t: pd.DataFrame, deposit: float) -> dict:
    """What `fx gold test` prints: trades, net (JPY and R), profit factor, max drawdown, win rate, average holding
    time, by year / month / entry hour (server clock) and by side (2026-12-25)."""
    if t.empty:
        return {"trades": 0, "net": 0.0, "net_r": 0.0, "pf": None, "max_dd": 0.0, "max_dd_r": 0.0,
                "max_dd_pct": 0.0, "win_rate": None, "avg_hold_min": None, "by_year": {}, "by_month": {},
                "by_hour": {}, "by_side": {}, "reasons": {}}
    t = t.sort_values("close_time")
    net = t["net"].to_numpy(dtype=float)
    r = t["r"].to_numpy(dtype=float)
    gp, gl = net[net > 0].sum(), -net[net < 0].sum()
    return {"trades": int(len(t)), "net": float(net.sum()), "net_r": float(np.nansum(r)),
            "pf": float(gp / gl) if gl > 0 else None, "max_dd": _dd(net), "max_dd_r": _dd(np.nan_to_num(r)),
            "max_dd_pct": _dd(net) / deposit if deposit else 0.0, "win_rate": float((net > 0).mean()),
            "avg_hold_min": float(t["hold_min"].mean()),
            "by_year": grouped(t, t["close_time"].dt.year), "by_side": grouped(t, "side"),
            "by_month": grouped(t, t["close_time"].dt.strftime("%Y-%m")),
            "by_hour": grouped(t, t["open_time"].dt.hour),
            "reasons": t["close_reason"].value_counts().to_dict()}


def daily_pnl(t: pd.DataFrame, from_d: date, to_d: date, deposit: float, col: str = "net") -> pd.Series:
    """Net per server day (by close time) / deposit on EVERY trading weekday in [from, to) (0 without a trade): the
    same index for every grid point (the walk-forward slices by position). A close on a day that is not in the index
    (a weekend or a holiday) counts on the next trading day."""
    idx = pd.DatetimeIndex([pd.Timestamp(d) for d in weekdays(from_d, to_d)])
    if t.empty or not len(idx):
        return pd.Series(0.0, index=idx)
    days = t["close_time"].dt.normalize().to_numpy()
    pos = np.searchsorted(idx.to_numpy(), days, side="left")
    ok = (days >= idx.to_numpy()[0]) & (pos < len(idx)) & (days < np.datetime64(pd.Timestamp(to_d)))
    s = pd.Series(t[col].to_numpy(dtype=float)[ok], index=idx[pos[ok]]).groupby(level=0).sum()
    return s.reindex(idx).fillna(0.0) / (deposit if col == "net" else 1.0)


def slippage(t: pd.DataFrame) -> pd.Series:
    """Entry fill vs the signal's mid, in price (positive = paid more than the mid)."""
    if t.empty:
        return pd.Series(dtype=float)
    mid = (t["signal_bid"] + t["signal_ask"]) / 2
    sign = np.where(t["side"] == "buy", 1.0, -1.0)
    return ((t["open_price"] - mid) * sign).dropna()


# ------------------------------------------------------------------ one run
@dataclass
class RunSpec:
    kind: str                         # test | gate | probe | old (old_years.py)
    module: Module
    params: dict[str, float]
    from_date: date
    to_date: date
    run_id: str = ""
    research_run: str | None = None
    job_id: int | None = None
    fixed_lots: float | None = None
    symbol: str | None = None         # None = gold.symbol (XM's GOLD#); the custom symbol for Dukascopy history
    model: int = REAL_TICKS
    deposit: float | None = None      # None = gold.tester.deposit

    def __post_init__(self):
        self.run_id = self.run_id or new_run_id(self.kind)


@dataclass
class RunResult:
    spec: RunSpec
    status: str                       # done | failed | timeout | compile_error | not_run | aborted
    trades: pd.DataFrame = field(default_factory=pd.DataFrame)
    daily: pd.DataFrame = field(default_factory=pd.DataFrame)
    summary: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)
    quality: float | None = None
    mismatch: str | None = None
    message: str = ""
    report_html: str | None = None
    run_dir: Path | None = None
    real_from: date | None = None     # first day of the broker's real ticks in this run (tester journal)
    started: float | None = None      # when the tester terminal was started for it

    def record(self) -> dict:
        s = self.spec
        return {"run_id": s.run_id, "kind": s.kind, "name": s.module.name, "version": s.module.version,
                "params_json": s.params, "from_date": s.from_date.isoformat(), "to_date": s.to_date.isoformat(),
                "research_run": s.research_run, "job_id": s.job_id, "started": self.started, "finished": time.time(),
                "status": self.status,
                "trades": int(self.stats.get("trades", 0)) if self.stats else None,
                "net": self.stats.get("net") if self.stats else None,
                "net_r": self.stats.get("net_r") if self.stats else None, "quality": self.quality,
                "result_json": {"message": self.message, "mismatch": self.mismatch, "summary": self.summary,
                                "report_html": self.report_html,
                                "real_ticks_from": self.real_from.isoformat() if self.real_from else None,
                                "symbol": s.symbol,
                                "stats": {k: v for k, v in (self.stats or {}).items()
                                          if k not in ("by_month",)}}}


LOCK_REFUSED_S = 2.0         # Windows refuses the name of a lock for a moment while its last holder deletes it


class TesterLock:
    def __init__(self, p: Path, stale_s: float):
        self.p, self.stale_s, self.held = p, stale_s, False

    def acquire(self, wait_s: float = 0.0, poll_s: float = 15.0) -> bool:
        deadline = time.time() + wait_s
        refused = time.monotonic() + LOCK_REFUSED_S
        self.p.parent.mkdir(parents=True, exist_ok=True)
        while True:
            try:
                fd = os.open(self.p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, json.dumps({"pid": os.getpid(), "ts": time.time()}).encode())
                os.close(fd)
                self.held = True
                return True
            except FileExistsError:
                try:
                    if time.time() - self.p.stat().st_mtime > self.stale_s:
                        self.p.unlink(missing_ok=True)
                        continue
                except FileNotFoundError:
                    continue
                except PermissionError:          # being deleted: the next try gets it or says why not
                    pass
            except PermissionError:
                if time.monotonic() > refused:   # not a lock that is being deleted
                    raise
                time.sleep(0.02)
                continue
            if time.time() + poll_s > deadline:
                return False
            time.sleep(poll_s)

    def release(self) -> None:
        if self.held:
            self.p.unlink(missing_ok=True)
            self.held = False


def lock_stale_s(g: dict) -> float:
    """After this long a tester lock is a leftover of a process that died."""
    return float((g.get("tester") or {}).get("timeout_min", 60)) * 60 * 2 + 1800


def tester_busy(g: dict, root: Path | None = None) -> bool:
    """A tester run is going on: the lock is held and not a leftover."""
    try:
        return time.time() - paths(root).tester_lock.stat().st_mtime < lock_stale_s(g)
    except FileNotFoundError:
        return False


class Tester:
    def __init__(self, cfg: dict, g: dict, root: Path | None = None, launcher: Launcher | None = None,
                 data_dir: Path | None = None):
        self.cfg, self.g = cfg, g
        self.root = Path(root) if root else paths().root
        self.p = paths(self.root)
        self.launcher = launcher or Launcher()
        self.data_dir = data_dir
        self.common = common_files(g)
        self.lock = TesterLock(self.p.tester_lock, lock_stale_s(g))

    @property
    def mql5(self) -> Path:
        return terminal_dir(self.g) / "MQL5"

    def available(self) -> str | None:
        """Why the tester cannot run here, or None."""
        t = self.g["tester"]
        for k in ("terminal", "metaeditor"):
            if not t.get(k) or not Path(t[k]).exists():
                return f"gold.tester.{k} not installed ({t.get(k)})"
        return None

    def prepare(self, m: Module) -> Path:
        """Framework + limits + module + wrapper in the terminal, compiled. Returns the .ex5."""
        why = self.available()
        if why:
            raise TesterUnavailable(why)
        lh = install_framework(self.mql5, self.root)
        install_module(m, self.mql5)
        fixed = float(self.g["tester"]["fixed_lots"])
        text = render_test_wrapper(m, fixed, self.root)
        src = hashlib.sha256((text + m.sha256 + framework_hash(self.root) + lh).encode()).hexdigest()
        return compile_expert(text, test_expert_name(m), self.g, self.launcher, src)

    def _wait_free(self, wait_s: float) -> None:
        t = self.g["tester"]
        deadline = time.time() + wait_s
        while self.launcher.running(Path(t["terminal"])):
            if time.time() > deadline:
                raise TesterBusy("the tester terminal is open (a human may be using it): try again later")
            time.sleep(30)
        free = self.launcher.free_mb()
        if free < float(t["min_free_mb"]):
            raise TesterBusy(f"only {free:,.0f} MB of memory free (< gold.tester.min_free_mb {t['min_free_mb']})")

    def run(self, spec: RunSpec, lock_wait_s: float = 0.0, compile_only: bool = False) -> RunResult:
        if not self.lock.acquire(lock_wait_s):
            raise TesterBusy("another tester job is running (state/fx/gold/tester.lock)")
        terminal = Path(self.g["tester"]["terminal"])
        try:
            if not compile_only:
                self._wait_free(600)          # MetaEditor fails silently when memory is short too (2026-12-20)
            try:
                self.prepare(spec.module)
            except CompileError as e:
                return RunResult(spec, "compile_error", message="\n".join(e.errors[:20]))
            if compile_only:
                return RunResult(spec, "compiled", message="0 errors")
            for retry in (True, False):
                self._wait_free(600)
                res = self._execute(spec)
                if res.status != NOT_RUN:
                    break
                # the tester agent never started: once more after a pause, in which MT5 may have opened itself again
                # (an update, Launcher.close): that terminal is ours too
                log.warning("tester run %s did not start (%s)%s", spec.run_id, res.message, "; one retry" * retry)
                time.sleep(RUN_RETRY_S)
                self.launcher.close(terminal)
            return res
        finally:
            self.lock.release()

    def _execute(self, spec: RunSpec) -> RunResult:
        g, m = self.g, spec.module
        releases = write_news_file(self.common, self.cfg, self.data_dir)
        files = output_files(self.common, spec.run_id)
        for f in files.values():
            f.unlink(missing_ok=True)
        fixed = float(spec.fixed_lots if spec.fixed_lots is not None else g["tester"]["fixed_lots"])
        set_name = f"botterter_{spec.run_id}.set"
        write_set(self.mql5, set_name, set_file_text(spec.params, spec.run_id, fixed, probe=spec.kind == "probe"))
        report_rel = f"reports\\gold_{spec.run_id}"
        (terminal_dir(g) / "reports").mkdir(parents=True, exist_ok=True)   # MT5 writes no report into a missing folder
        ini = self.p.runs / spec.run_id / "tester.ini"
        ini.parent.mkdir(parents=True, exist_ok=True)
        ini.write_text(ini_text(g, f"Botterter\\Gold\\{test_expert_name(m)}.ex5", set_name, m.timeframe,
                                spec.from_date, spec.to_date, report_rel, spec.symbol, spec.model, spec.deposit),
                       encoding="utf-8")
        t0 = time.time()
        cut_off = RunResult(spec, ABORTED, started=t0,
                            message="the PC or the process stopped before the run was recorded")
        write_json(ini.parent / STARTED_FILE, {**cut_off.record(), "finished": None})
        outcome = self.launcher.run_terminal(Path(g["tester"]["terminal"]), ini, float(g["tester"]["timeout_min"]) * 60)
        res = RunResult(spec, "done", run_dir=ini.parent, started=t0)
        if outcome == "timeout":
            res.status, res.message = "timeout", f"no result within {g['tester']['timeout_min']} min"
            return res
        log.info("tester run %s finished in %.0f s", spec.run_id, time.time() - t0)
        res = self.collect(spec, res)
        if res.status == "done" and spec.kind != "probe" and releases and res.summary.get("news_releases") == "0":
            res.status, res.message = "failed", "the EA read no release from the news file: the release rule was off"
            return res
        if res.status == "failed" and not output_files(self.common, spec.run_id)["summary"].exists() \
                and not (res.run_dir / output_files(self.common, spec.run_id)["summary"].name).exists():
            errs = tester_errors(terminal_dir(g), t0, time.time())
            ran_s = getattr(self.launcher, "last_run_s", None)
            if ran_s is not None and ran_s < TERMINAL_CRASH_S and not _tester_log(terminal_dir(g), t0, time.time()):
                res.status = NOT_RUN
                res.message = (f"the tester terminal ended after {ran_s:.0f} s without running the test (it crashes "
                               "at start at times, Windows 0x80000004). Not counted as a test")
            elif any("agent authorization error" in e for e in errs):
                res.status = NOT_RUN
                res.message = (f"the tester agent did not start ({errs[-1]}; {self.launcher.free_mb():,.0f} MB of "
                               "memory free: the PC was probably short of memory). Not counted as a test")
            elif errs:
                res.message += "; tester journal: " + " | ".join(errs[-3:])
        return res

    def collect(self, spec: RunSpec, res: RunResult | None = None) -> RunResult:
        """Move the framework's logs of spec.run_id to state/fx/gold/runs/<run>/ and check them."""
        res = res or RunResult(spec, "done", run_dir=self.p.runs / spec.run_id)
        res.run_dir = res.run_dir or self.p.runs / spec.run_id
        res.run_dir.mkdir(parents=True, exist_ok=True)
        files = output_files(self.common, spec.run_id)
        if not files["summary"].exists():
            res.status = "failed"
            res.message = (f"{NO_SUMMARY} (the EA did not start, or the tester stopped early: see "
                           "the tester's journal). Not counted as a test")
            return res
        for k, f in files.items():
            if f.exists():
                shutil.move(str(f), res.run_dir / f.name)
        html = terminal_dir(self.g) / "reports" / f"gold_{spec.run_id}.htm"
        if html.exists():
            shutil.copyfile(html, res.run_dir / html.name)
            res.report_html = str(html)
        res.summary = read_summary(res.run_dir / files["summary"].name)
        res.trades = read_trades(res.run_dir / files["trades"].name)
        res.daily = read_daily(res.run_dir / files["daily"].name)
        problems = self._check_summary(spec, res.summary)
        if problems:
            res.status, res.message = "failed", "; ".join(problems)
            return res
        res.stats = trade_stats(res.trades, float(spec.deposit or self.g["tester"]["deposit"]))
        res.real_from = run_real_from(self.g, spec, self.root)
        write_real_from(res.run_dir, res.real_from)
        res.quality = tick_quality(res.daily, spec.from_date, spec.to_date, int(self.g["tester"]["min_ticks_per_day"]),
                                   res.real_from)
        res.mismatch = reconcile(res.trades, res.summary, parse_html_report(res.run_dir / html.name)
                                 if (res.run_dir / html.name).exists() else {"parsed": False})
        return res

    def _check_summary(self, spec: RunSpec, s: dict) -> list[str]:
        out = []
        if s.get("end") != "1":
            out.append("the summary is incomplete")
        if s.get("run_id") != spec.run_id:
            out.append(f"summary of run {s.get('run_id')!r}, expected {spec.run_id!r}")
        if s.get("version") != spec.module.version:
            out.append(f"module version {s.get('version')!r} in the log, expected {spec.module.version}")
        bh = s.get("build_hash", "")
        if bh != f"{spec.module.version}/{framework_hash(self.root)}":
            out.append(f"build {bh!r} is not this module and framework")
        if s.get("limits_hash") != limits_hash(self.root):
            out.append("the risk limits in the build differ from config/fx_gold_risk_limits.yaml")
        return out


def reconcile(trades: pd.DataFrame, summary: dict, html: dict) -> str | None:
    """The trade log against the tester's own count and net profit. None when they agree."""
    n = len(trades)
    net = float(trades["net"].sum()) if n else 0.0
    probs = []
    try:
        tn, tt = float(summary.get("tester_net", "nan")), float(summary.get("tester_trades", "nan"))
    except ValueError:
        tn = tt = float("nan")
    tol = max(1.0, 0.005 * abs(net))
    if np.isfinite(tn) and abs(tn - net) > tol:
        probs.append(f"net {net:,.0f} in the log vs {tn:,.0f} by the tester")
    if np.isfinite(tt) and int(tt) != n:
        probs.append(f"{n} trades in the log vs {int(tt)} by the tester")
    if html.get("parsed"):
        if html.get("net") is not None and abs(html["net"] - net) > tol:
            probs.append(f"net {net:,.0f} in the log vs {html['net']:,.0f} in the HTML report")
        if html.get("trades") is not None and html["trades"] != n:
            probs.append(f"{n} trades in the log vs {html['trades']} in the HTML report")
    return "; ".join(probs) or None


# ------------------------------------------------------------------ manual fallback
def manual_package(t: Tester, m: Module, specs: list[RunSpec], job_id: int, reason: str) -> Path:
    """state/fx/gold/manual/<job>/: what a human needs to run the job's tests by hand."""
    d = t.p.manual / str(job_id)
    d.mkdir(parents=True, exist_ok=True)
    src = t.p.mql5 / "Include" / "Botterter" / "Gold"
    inc = d / "MQL5" / "Include" / "Botterter" / "Gold"
    for f in FRAMEWORK_FILES:
        _copy_checked(src / f, inc / f)
    lh = limits_hash(t.root)
    _write_checked(render_limits_mqh(load_gold_limits(t.root), lh), inc / "GoldRiskLimits.mqh")
    _copy_checked(m.path, inc / "Modules" / module_file_name(m))
    expert = test_expert_name(m)
    _write_checked(render_test_wrapper(m, float(t.g["tester"]["fixed_lots"]), t.root),
                   d / "MQL5" / "Experts" / "Botterter" / "Gold" / f"{expert}.mq5")
    tt = t.g["tester"]
    lines = [f"# 手動バックテストの依頼: {m.name} v{m.version}（ジョブ {job_id}）", "",
             f"自動で実行できなかった理由: {reason}", "",
             "1. このフォルダの `MQL5` の中身を、テスター用の端末のデータフォルダの `MQL5` に上書きコピーします。",
             f"2. MetaEditor で `Experts/Botterter/Gold/{expert}.mq5` をコンパイルします（エラー 0）。",
             "3. ストラテジーテスターで、次の設定で 1 回ずつ実行します（下の .set を「入力」タブで読み込む）:",
             f"   - エキスパート: `{expert}`、時間足 `{m.timeframe}`、銘柄は下の表の通り",
             "   - モデル: 「リアルティックに基づいた全ティック」",
             f"   - 遅延: {int(tt['delay_ms'])} ms（固定）、入金 {int(tt['deposit']):,} {tt['currency']}、"
             f"レバレッジ 1:{int(tt['leverage'])}", "",
             "| run | 銘柄 | 期間 | .set |", "|---|---|---|---|"]
    for s in specs:
        name = f"botterter_{s.run_id}.set"
        (d / name).write_bytes(b"\xff\xfe" + set_file_text(s.params, s.run_id, float(tt["fixed_lots"]))
                               .replace("\n", "\r\n").encode("utf-16-le"))
        lines.append(f"| `{s.run_id}` | `{s.symbol or t.g['symbol']}` | {s.from_date} .. {s.to_date} | `{name}` |")
    lines += ["", "4. 全部終わったら運用 PC で `botterter fx gold import " + str(job_id) + "` を実行します"
              "（フレームワークが Common\\Files\\botterter_gold に書いたログを取り込みます）。"]
    (d / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return d


# ------------------------------------------------------------------ journals
_TESTING = re.compile(r"testing of (?:Experts\\)?(?P<expert>\S+?)(?:\.ex5)? from (?P<frm>\d{4}\.\d{2}\.\d{2})"
                      r"[\s\d:]* to (?P<to>\d{4}\.\d{2}\.\d{2})")
_RUNID = re.compile(r"\bRunId=(\S+)")
_EXPERT = re.compile(r"GoldTest_(?P<name>gold_[a-z0-9_]+?)_(?P<version>[0-9a-f]{12})$")
_REAL = re.compile(r"\t(?P<sym>[^\t]+?)\s*:\s*real ticks begin from (?P<d>\d{4}\.\d{2}\.\d{2})")
REAL_FROM_FILE = "real_ticks_from.txt"


def real_ticks_from(term_dir: Path, run_id: str, symbol: str, cache: Path | None = None) -> date | None:
    """First day of `symbol`'s real ticks in run `run_id`, from the tester agent's journal ("GOLD# : real ticks begin
    from 2026.07.13 00:00:00" after the run's RunId input). None when the journal has no such line."""
    found = None
    for r in journal_runs(Path(term_dir), cache):
        if r["run_id"] == run_id and symbol in r["real_from"]:
            found = r["real_from"][symbol]
    return datetime.strptime(found, "%Y.%m.%d").date() if found else None


def run_real_from(g: dict, spec: RunSpec, root: Path | None = None) -> date | None:
    """First real-tick day of a run: the journal's line for the run's symbol; for the Dukascopy custom symbol, when
    the journal has no such line, the first day the import put into it (its ticks are all real)."""
    sym = spec.symbol or str(g["symbol"])
    d = real_ticks_from(terminal_dir(g), spec.run_id, sym, journal_cache(root))
    h = g.get("history") or {}
    if d is None and h.get("source") == "dukascopy" and sym == h.get("custom_symbol"):
        from .history import first_imported

        d = first_imported(root)
    return d


def write_real_from(run_dir: Path, d: date | None) -> None:
    (Path(run_dir) / REAL_FROM_FILE).write_text((d.isoformat() if d else "none") + "\n", encoding="utf-8")


def read_real_from(run_dir: Path) -> date | None:
    p = Path(run_dir) / REAL_FROM_FILE
    if not p.exists():
        return None
    s = p.read_text(encoding="utf-8").strip()
    return None if s in ("", "none") else date.fromisoformat(s)


def journal_cache(root: Path | None = None) -> Path:
    return paths(root).state / "journal_cache.json"


def journal_runs(term_dir: Path, cache: Path | None = None) -> list[dict]:
    """Every 'testing of ...' line in the tester's journals with the RunId input that follows it and the first day
    of real ticks per symbol the run reported (real_from: {symbol: 'YYYY.MM.DD'}).

    cache: what each file gave, by its size and time. MT5 keeps every journal (330 MB after six days), and the worker
    reads them every 15 minutes and after every run: only the files that changed are read (2026-12-25)."""
    logs = list((term_dir / "Tester" / "logs").glob("*.log")) + list(term_dir.glob("Tester/Agent-*/logs/*.log"))
    how = [x.pattern for x in (_TESTING, _RUNID, _REAL)]            # other patterns read the files again
    try:
        old = read_json(cache) if cache else {}
    except OSError:                                                 # another process is replacing it
        old = {}
    before = old.get("files", {}) if old.get("how") == how else {}
    files = {}
    for p in sorted(logs):
        was = before.get(str(p)) or {}
        try:
            st = p.stat()                                           # before the read: what is added then is read later
            seen = [st.st_size, st.st_mtime_ns]
            files[str(p)] = was if was.get("seen") == seen else {"seen": seen, "runs": _file_runs(read_text_any(p))}
        except OSError:
            continue
    if cache and files != before:
        try:
            write_json(cache, {"how": how, "files": files}, indent=None)
        except OSError as e:                                        # another process writes it, too
            log.info("journal cache not written: %r", e)
    return [{"file": Path(p).name, **r} for p, f in files.items() for r in f["runs"]]


def _file_runs(text: str) -> list[dict]:
    out, lines = [], text.splitlines()
    for i, line in enumerate(lines):
        m = _TESTING.search(line)
        if not m:
            continue
        expert = m.group("expert").replace("/", "\\").split("\\")[-1]
        run_id, real_from = None, {}
        for k, nxt in enumerate(lines[i + 1:]):
            if _TESTING.search(nxt):
                break
            r = _RUNID.search(nxt) if run_id is None and k < 80 else None
            if r:
                run_id = r.group(1)
            rt = _REAL.search(nxt)
            if rt:
                real_from.setdefault(rt.group("sym").strip(), rt.group("d"))
        out.append({"expert": expert, "from": m.group("frm"), "to": m.group("to"), "run_id": run_id,
                    "real_from": real_from})
    return out


def scan_journal(term_dir: Path, known_run_ids: set[str], cache: Path | None = None) -> list[dict]:
    """Runs of GoldTest_ experts that botterter did not record (name, version, run_id, from, to)."""
    out, seen = [], set()
    for r in journal_runs(Path(term_dir), cache):
        m = _EXPERT.search(r["expert"])
        if not m or (r["run_id"] and r["run_id"] in known_run_ids):
            continue
        key = (r["expert"], r["run_id"], r["from"], r["to"])
        if key in seen:
            continue
        seen.add(key)
        out.append({**r, "name": m.group("name"), "version": m.group("version")})
    return out
