"""Live lane of the GOLD EA lane (human decision 2026-12-22): the real account is managed automatically.

  - A human sets up a portable MT5 for the real KIWAMI account once (`gold.live.terminal`, e.g. C:/MT5/xm_gold_live),
    started with /portable (else its data is in AppData and it never sees the build: nothing is built then and the
    ops service alerts), logs in, runs `botterter fx gold live` (it builds GoldHostLive, also with no module yet),
    attaches GoldHostLive to one GOLD# chart (any timeframe) and switches algo trading on. Nothing else on that
    account. A balance of 0 at the start is fine: the stops measure from the first balance after the deposit.
  - A forward version that met the live-candidate rule is asked on the GOLD approvals channel (本番に昇格 / 見送り,
    admins only, journaled by the ops service: registry.JOURNAL_DIR). The worker (every 15 min) then rebuilds
    GoldHostLive with
    every approved version (BOTTERTER_GOLD_LIVE, the gate's parameters, the forward magic) into the live terminal's
    MQL5 and recompiles it. A running terminal does not reload an EA botterter recompiled (found on the forward
    terminal 2026-12-22), so the worker then restarts the live terminal gracefully (`gold.live.restart`): MT5 reopens
    its charts with their EAs from the new .ex5. The ops service alerts when the status file does not show the new
    build within LOAD_GRACE_MIN. A build that adds a module waits until the live host holds no position (its status
    file); one that only removes modules goes ahead (the host closes positions of magics it no longer owns).
  - Python never sends an order and never connects to the real account (no bridge): it builds, compiles and reads
    the host's own files in Common\\Files\\botterter_gold (status_<login>.txt, host_<login>.csv).

Stops:
  - In the EA (Framework.mqh, config/fx_gold_risk_limits.yaml): per trade, open risk, module / account per day, the
    release windows (major releases wider, a calendar it cannot read blocks entries), and on the live account the
    week / month / peak-drawdown / start-balance halts (halt_<login>.txt: only a human lifts it).
  - The live trial (human decision 2026-12-22, live_trial_* in the limits): a module's first live_trial_trades closes
    on the live account; a loss of live_trial_loss_pct of the balance in them makes the host stop it at once, and
    `check_trials` (every worker cycle, from the status file's trial=) retires it; a finished trial is recorded once
    (`live_trial_passed`).
  - Here (human decision 2026-12-24, 標準; before: 2 x the gate's drawdown, once a day): `decide_live` on each live
    version's closed live trades, from the first one: its R falls from its best by 1.5 x the gate's largest drawdown
    (at most 15 R; since 2026-12-25, human decision, at most 25 R for a version whose trades vary by 1.5 R or more),
    or is negative at the 60th close and every 20 closes after, or e(far below the backtest) reaches
    remove_e_short, or the version left the forward demo. The ops service checks every 2 min and stops the module on the
    live host at once (`stop_due`, control.py: closed, no new trade); the worker records `live_retired` and the next
    build drops it. Back only through the gate. A human's このモジュールを外す on Discord does the same.
  - The renewal (human decision 2026-12-29, renewal.py): every 20 business days the version's last 13 weeks on the
    forward demo; below 0 R it is stopped the same way, but goes to the bench (`live_benched`), from where a human can
    put it back without a new gate.
  - `kill_live` (botterter_gold_kill_live: the live host closes everything and trades nothing while it exists) and
    `resume_live` (removes it and the halt files; the halts measure again from the resume): Discord or the CLI.
  - What else a human operates from Discord (no new trades, a time without positions): control.py.

Before money is deposited all of this is rehearsed on a demo account (rehearse.py): the same code, with books of its
own (`registry`, `live_state_path`).
"""
from __future__ import annotations

import hashlib
import json
import logging
import subprocess
import time
from datetime import date
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from ...child import background_window, fast_cores
from . import rehearse as RH
from . import renewal as RN
from .excluded import excluded_positions, without
from .forward import (STATUS_JA, _dd_r, _e_short, _gate_summary, _magic_of, build_hash, demo_read_to, entry_cost,
                      host_trades, install_host_sources, live_risk, render_host, server_date)
from .gate import GoldRefused, research_lock_held, research_session
from .mql import load_pinned
from .old_years import gate_log
from .registry import GoldRegistry
from .settings import common_files, paths
from .tester import LOG_DIR, CompileError, Launcher, TesterUnavailable, compile_expert, grouped

log = logging.getLogger(__name__)
LIVE_EXPERT = "GoldHostLive"
KILL_LIVE_FILE = "botterter_gold_kill_live"
LIVE_STATUSES = ("approved", "live")
LOAD_GRACE_MIN = 15          # the live host should show a new build in its status file by then
CLOSE_WAIT_S = 90
START_CHECK_S = 8.0
# 2026-12-24: terminal64.exe crashes at start at times (Windows: 0x80000004, any way it is started; dozens of times in
# 3 days, cause unknown): a start is checked and tried START_TRIES times, START_RETRY_S apart
START_TRIES = 3
START_RETRY_S = 30.0
# (later the same day) the cause: a start on an efficiency core; child.fast_cores avoids it, the tries stay as a net


# ------------------------------------------------------------------ files of the live host
def live_terminal(g: dict) -> Path | None:
    t = (g.get("live") or {}).get("terminal")
    return Path(t).parent if t else None


def host_dir(g: dict) -> Path:
    return common_files(g) / LOG_DIR


def parse_status(text: str) -> dict:
    out = {}
    for line in text.splitlines():
        k, sep, v = line.partition("=")
        if sep:
            out[k.strip()] = v.strip()
    return out


def _read_status(p: Path, tries: int = 6) -> str:
    """The EA moves a new file into place every few seconds, and Windows refuses to open it at that moment. Without
    another try the live account looked dead for one check (2026-12-25; the app looks every 15 s)."""
    for left in range(tries - 1, -1, -1):
        try:
            return p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            if not left:
                raise
            time.sleep(0.02)


def read_statuses(g: dict, kind: str | None = "live") -> list[dict]:
    """Every status_<login>.txt the host EAs write (kind live / forward), newest first."""
    d = host_dir(g)
    rows = []
    for p in sorted(d.glob("status_*.txt")) if d.exists() else []:
        try:
            s = parse_status(_read_status(p))
        except OSError:
            continue
        if s.get("end") != "1" or (kind and s.get("kind") != kind):
            continue
        s["file"] = str(p)
        rows.append(s)
    return sorted(rows, key=lambda s: float(s.get("ts_utc") or 0), reverse=True)


def live_status(g: dict) -> dict | None:
    rows = read_statuses(g, "live")
    return rows[0] if rows else None


def status_age_min(s: dict | None, now_s: float | None = None) -> float | None:
    if not s or not s.get("ts_utc"):
        return None
    return ((time.time() if now_s is None else now_s) - float(s["ts_utc"])) / 60


def _left_alone(g: dict) -> set[str]:
    """The real account's login in a rehearsal: its halts and baselines wait there untouched."""
    rows = read_statuses(g, "live")
    if not rows or not rows[0].get("build", "").startswith("rehearse-"):
        return set()
    return {s["login"] for s in rows if s.get("trade_mode") == "real" and s.get("login")}


def live_kill_path(g: dict) -> Path:
    return common_files(g) / KILL_LIVE_FILE


def kill_live(g: dict, on: bool, who: str = "cli") -> Path:
    p = live_kill_path(g)
    if on:
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():                   # its time is since when the EA stands still (ops/gold_holds.py stopped_at)
            p.write_text(f"botterter gold live kill by {who} {time.strftime('%Y-%m-%d %H:%M:%S')}\n", encoding="utf-8")
    else:
        p.unlink(missing_ok=True)
    return p


def halts(g: dict) -> list[dict]:
    """The live hosts' halt files: login, reason, file."""
    d, alone = host_dir(g), _left_alone(g)
    out = []
    for p in sorted(d.glob("halt_*.txt")) if d.exists() else []:
        if p.stem.split("_", 1)[1] in alone:
            continue
        try:
            reason = p.read_text(encoding="utf-8", errors="replace").strip().replace("\t", " at ")
        except OSError:
            reason = "?"
        out.append({"login": p.stem.split("_", 1)[1], "reason": reason, "file": str(p)})
    for s in read_statuses(g, "live"):       # (2026-12-26) one whose file could not be written, or was deleted by hand:
        login = s.get("login")               # the EA keeps it until a 再開 (Framework.mqh CheckKill)
        if s.get("killed") == "1" and s.get("halt") and login not in alone | {h["login"] for h in out} and \
                resumed_at(g, login) < float(s.get("server_time") or 0):
            out.append({"login": login, "reason": s["halt"], "file": None})
    return out


def resume_live(g: dict, who: str = "cli") -> list[str]:
    """Lift the live kill file and every halt: the live hosts measure their start balance, peak and the week / month
    from now on (the start and peak files are removed, resume_<login>.txt = 0 asks the host to stamp the time).

    What stops the host goes last (2026-12-25): it looks every 5 s, and one that started again before its baselines were
    gone kept the old start balance and peak in memory. After a withdrawal it would have halted again at once."""
    d = host_dir(g)
    d.mkdir(parents=True, exist_ok=True)
    out = []
    logins = {h["login"] for h in halts(g)} | {s["login"] for s in read_statuses(g, "live") if s.get("login")}
    logins = sorted(logins - _left_alone(g))
    for login in logins:
        for f in (d / f"host_{login}_start.txt", d / f"peak_{login}.txt"):
            f.unlink(missing_ok=True)
        (d / f"resume_{login}.txt").write_text("0\n", encoding="utf-8")
    for login in logins:
        h = d / f"halt_{login}.txt"
        if h.exists():
            out.append(f"halt of {login} lifted ({h.read_text(encoding='utf-8', errors='replace').strip()})")
            h.unlink()
    p = live_kill_path(g)
    if p.exists():
        p.unlink()
        out.append("live kill switch off")
    log.info("gold live resumed by %s: %s", who, out)
    return out or ["nothing was stopped"]


def resumed_at(g: dict, login: str | None) -> float:
    """The server time (s) from which this account's EA counts the week, the month, the peak and the start: the last
    再開. 0 = never resumed, inf = asked for and not stamped by the EA yet."""
    try:
        v = float((host_dir(g) / f"resume_{login}.txt").read_text(encoding="utf-8").strip() or 0)
    except (OSError, ValueError):
        return 0.0
    return v or float("inf")


# ------------------------------------------------------------------ restarting the live terminal
def _ps(cmd: str, timeout_s: float = 60) -> str:
    r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", cmd], capture_output=True,
                       text=True, timeout=timeout_s)
    return r.stdout


def terminal_pids(exe: Path) -> list[int]:
    """The processes running this terminal64.exe (by full path: the tester and forward terminals are others)."""
    p = str(Path(exe).resolve()).replace("'", "''")
    out = _ps("Get-CimInstance Win32_Process -Filter \"Name='terminal64.exe'\" | "
              f"Where-Object {{ $_.ExecutablePath -and ((Resolve-Path $_.ExecutablePath).Path -eq '{p}') }} | "
              "ForEach-Object { $_.ProcessId }")
    return [int(x) for x in out.split() if x.strip().isdigit()]


def nonportable_pids(term: Path) -> list[int]:
    """The live terminal's processes started without /portable (found 2026-12-22: the human's first start had none).
    Such a terminal keeps its data in AppData\\Roaming\\MetaQuotes\\Terminal\\<hash>, so it never sees the host
    compiled into <term>\\MQL5, and the restart (/portable) would open the portable data, logged out."""
    p = str((Path(term) / "terminal64.exe").resolve()).replace("'", "''")
    out = _ps("Get-CimInstance Win32_Process -Filter \"Name='terminal64.exe'\" | "
              f"Where-Object {{ $_.ExecutablePath -and ((Resolve-Path $_.ExecutablePath).Path -eq '{p}') }} | "
              "ForEach-Object { \"$($_.ProcessId)`t$($_.CommandLine)\" }")
    bad = []
    for line in out.splitlines():
        pid, _, cmd = line.strip().partition("\t")
        if pid.isdigit() and "/portable" not in cmd.lower().split():
            bad.append(int(pid))
    return bad


def restart_terminal(term: Path, close_wait_s: float = CLOSE_WAIT_S, label: str = "live") -> str:
    """Close the terminal the way its window's close button does (it saves its charts, no force) and start it
    again (portable): its charts come back with their EAs, loaded from the current .ex5. label: live / forward."""
    exe = Path(term) / "terminal64.exe"
    pids = terminal_pids(exe)
    for pid in pids:
        _ps(f"$p = Get-Process -Id {pid} -ErrorAction SilentlyContinue; if ($p) {{ [void]$p.CloseMainWindow() }}")
    t0 = time.time()
    while pids and time.time() - t0 < close_wait_s:
        time.sleep(3)
        pids = terminal_pids(exe)
    if pids:
        return f"FAILED the {label} terminal did not close within {close_wait_s:.0f} s (pid {pids}): not restarted"
    if _start_checked(term, start_terminal, terminal_pids):
        return f"{label} terminal restarted"
    return f"FAILED the {label} terminal was started {START_TRIES} times and does not run ({exe} /portable)"


def restart_path(root: Path | None = None) -> Path:
    return paths(root).state / "live_restart.json"


def read_restart(root: Path | None = None) -> dict | None:
    try:
        return json.loads(restart_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def restart_by_request(g: dict, root: Path | None = None, restarter: Callable[[Path], str] | None = None) -> str:
    """`fx gold restart-live` (human decision 2026-12-24): MT5 を再起動 on Discord. The ops service cannot start a desktop
    program in the user's session, so it starts the user's on-demand task botterter-gold-live-restart, which runs this;
    the result goes back in state/fx/gold/live_restart.json. Open positions keep their stop loss and take profit on XM's
    server, and the host takes them over again when it is back."""
    p = restart_path(root)
    rec: dict = {"started": time.time(), "done": False}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec), encoding="utf-8")
    term = live_terminal(g)
    try:
        text = (restarter or restart_terminal)(term) if term else "FAILED no gold.live.terminal configured"
    except Exception as e:  # noqa: BLE001 - the human on Discord must hear it
        log.exception("gold live: the restart failed")
        text = f"FAILED {e!r}"
    rec.update(done=True, finished=time.time(), ok=not text.startswith("FAILED"), text=text)
    p.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return text


def _start_checked(term: Path, starter: Callable[[Path], None], pids: Callable[[Path], list[int]]) -> bool:
    """Start the terminal and check it still runs START_CHECK_S later; START_TRIES tries, START_RETRY_S apart."""
    exe = Path(term) / "terminal64.exe"
    for i in range(START_TRIES):
        if i:
            time.sleep(START_RETRY_S)
        starter(term)
        time.sleep(START_CHECK_S)
        if pids(exe):
            return True
    return False


def start_terminal(term: Path) -> None:
    """Start a portable terminal detached from the worker (its charts come back with their EAs), minimised."""
    exe = Path(term) / "terminal64.exe"
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    with fast_cores():
        subprocess.Popen([str(exe), "/portable"], cwd=str(term), creationflags=flags, close_fds=True,
                         startupinfo=background_window())


def ensure_live_terminal(g: dict, root: Path | None = None, starter: Callable[[Path], None] | None = None,
                         pids: Callable[[Path], list[int]] | None = None) -> str:
    """(2026-12-23, human request) the live terminal has no bridge task that starts it: after a reboot / logon or a
    crash the worker starts it again (/portable), once the live host was built (the human's first setup is done).
    gold.live.autostart: false keeps it closed (the kill switch is the way to stop trading)."""
    term = live_terminal(g)
    if term is None:
        return "no gold.live.terminal configured"
    if not (g.get("live") or {}).get("autostart", True):
        return "live terminal autostart off (gold.live.autostart)"
    if research_session():
        return "the live terminal is never started from research sessions"
    if not live_state_path(root).exists():
        return "the live host was never built: the live terminal is not started"
    exe = term / "terminal64.exe"
    if not exe.exists():
        return f"the live terminal is not installed ({term})"
    running = (pids or terminal_pids)(exe)
    if running:
        return f"the live terminal runs (pid {', '.join(map(str, running))})"
    if not _start_checked(term, starter or start_terminal, pids or terminal_pids):
        log.warning("gold live: the live terminal was started %d times and does not run", START_TRIES)
        return (f"FAILED the live terminal was not running and was started {START_TRIES} times, but it does not run "
                f"({exe} /portable): start it by hand")
    log.warning("gold live: the live terminal was not running; started %s /portable", exe)
    return f"NOTICE the live terminal was not running (reboot, logon or a crash): started it ({exe} /portable)"


def other_terminals(cfg: dict, g: dict) -> list[tuple[str, Path]]:
    """(label, folder) of the terminals the GOLD lane needs besides the live one: the forward host's and every
    collecting bridge's (the collector's terminal writes the economic calendar the gate's tester reads)."""
    from .forward import forward_terminal

    out: list[tuple[str, Path]] = []
    fwd = forward_terminal(cfg, g)
    if fwd is not None:
        out.append(("forward", fwd))
    for name, b in (cfg.get("bridges") or {}).items():
        if b.get("collect", True) and b.get("terminal"):
            folder = Path(b["terminal"]).parent
            if all(folder != f for _, f in out):
                out.append((f"{name} (collector, calendar)", folder))
    return out


def ensure_other_terminals(cfg: dict, g: dict, starter: Callable[[Path], None] | None = None,
                           pids: Callable[[Path], list[int]] | None = None) -> list[str]:
    """(2026-12-24, human OK) the forward and the collector's terminal crash at times (0x80000004) and their bridges
    cannot start them again: the worker starts a terminal that does not run (checked, START_TRIES tries).
    gold.terminals_autostart: false turns this off. Never from research sessions."""
    if not g["terminals_autostart"]:
        return ["terminal autostart off (gold.terminals_autostart)"]
    if research_session():
        return ["terminals are never started from research sessions"]
    out = []
    for label, term in other_terminals(cfg, g):
        exe = Path(term) / "terminal64.exe"
        if not exe.exists():
            out.append(f"the {label} terminal is not installed ({term})")
            continue
        running = (pids or terminal_pids)(exe)
        if running:
            out.append(f"the {label} terminal runs (pid {', '.join(map(str, running))})")
        elif _start_checked(term, starter or start_terminal, pids or terminal_pids):
            log.warning("gold: the %s terminal was not running; started %s /portable", label, exe)
            out.append(f"NOTICE the {label} terminal was not running (a crash, reboot or logon): started it "
                       f"({exe} /portable)")
        else:
            out.append(f"FAILED the {label} terminal was not running and was started {START_TRIES} times, but it "
                       f"does not run ({exe} /portable): start it by hand")
    return out


def load_state(g: dict, root: Path | None = None, now_s: float | None = None) -> tuple[str, str]:
    """('ok' | 'waiting' | 'failed' | 'none', text): does the live host run the newest build?"""
    st = live_state(root)
    if st is None:
        return "none", "no live build yet"
    want = str(st.get("build_id"))
    s = live_status(g)
    age = status_age_min(s, now_s)
    if s is not None and age is not None and age <= float(g["live"]["stale_min"]) and s.get("build") == want:
        return "ok", f"the live host runs {want}"
    built = ((time.time() if now_s is None else now_s) - float(st.get("ts", 0))) / 60
    got = s.get("build") if s else None
    if built < LOAD_GRACE_MIN:
        return "waiting", f"waiting for the live host to load {want} (built {built:.0f} min ago)"
    return "failed", f"the live host runs {got or 'nothing'}, not {want} (built {built:.0f} min ago)"


# ------------------------------------------------------------------ the live build
def registry(root: Path | None = None) -> GoldRegistry:
    """The registry the live host follows: in a rehearsal a copy of it."""
    return GoldRegistry(root=RH.books(root))


def live_state_path(root: Path | None = None) -> Path:
    return paths(RH.books(root)).state / "host_live.json"


def live_state(root: Path | None = None) -> dict | None:
    """The newest live build: {build_id, build_hash, ts, modules}; None before the first."""
    try:
        return json.loads(live_state_path(root).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def plan_live(reg: GoldRegistry, root: Path | None = None) -> list[dict]:
    """Every journaled approval whose version is still approved / live, as host entries."""
    entries = []
    for a in reg.approved():
        name, version = a["name"], a["version"]
        if reg.status(name, version) not in LIVE_STATUSES:
            continue
        m = load_pinned(name, version, root)
        if a["module_hash"] and a["module_hash"] != m.sha256:
            raise GoldRefused(f"{name} v{version}: the approved hash does not match the pinned file")
        summ = _gate_summary(reg, name, version)
        entries.append({"name": name, "version": version, "module": m, "params": summ.get("params") or m.defaults(),
                        "magic": _magic_of(reg, name, version)})
    return entries


def _live_g(g: dict, term: Path) -> dict:
    meta = (g.get("live") or {}).get("metaeditor") or str(term / "MetaEditor64.exe")
    return {**g, "tester": {**g["tester"], "terminal": str(term / "terminal64.exe"), "metaeditor": meta}}


def update_live_host(g: dict, root: Path | None = None, launcher: Launcher | None = None,
                     now_s: float | None = None, force: bool = False,
                     restarter: Callable[[Path], str] | None = None,
                     portable: Callable[[Path], list[int]] | None = None) -> str:
    """Rebuild GoldHostLive in the live terminal when the set of approved versions changed (force: also when the
    host does not exist yet, with no module). Nothing is built while the live terminal runs without /portable, or
    while another process builds."""
    with RH.alone(root) as ok:
        if not ok:
            return "another process builds the live host: this one waits for the next cycle"
        return build_host(g, root, launcher, now_s, force, restarter, portable)


def build_host(g: dict, root: Path | None = None, launcher: Launcher | None = None, now_s: float | None = None,
               force: bool = False, restarter: Callable[[Path], str] | None = None,
               portable: Callable[[Path], list[int]] | None = None) -> str:
    """update_live_host for a caller that holds rehearse.alone."""
    if research_session():
        raise GoldRefused("the live host is never built in research sessions")
    term = live_terminal(g)
    if term is None:
        return "no gold.live.terminal configured (the live account is not set up)"
    if research_lock_held(root):
        return "a gold research run is going on: the live host waits"
    with registry(root) as reg:
        entries = plan_live(reg, root)
        sp, prev = live_state_path(root), live_state(root)
        if prev is not None and load_state(g, root, now_s)[0] == "ok":
            from .control import forget_stops        # control.py imports this module

            try:                                     # the running build no longer has them: these stops are done
                forget_stops(g, {int(m["magic"]) for m in prev["modules"]})
            except (OSError, RuntimeError) as e:
                log.warning("gold live: old stops stay in the control file: %r", e)
        if prev is None and not entries and not force:
            return "no approved GOLD module yet (`botterter fx gold live` builds the empty host for the first setup)"
        if not (term / "terminal64.exe").exists() and not (term / "MQL5").exists():
            return f"the live terminal is not installed ({term})"
        try:
            bad = (portable or nonportable_pids)(term)
        except Exception as e:  # noqa: BLE001 - a failed process query must not stop the build
            bad = []
            log.warning("gold live: the /portable check failed: %r", e)
        if bad:      # the ops service alerts on its own (check_live): this line is not a worker failure
            return (f"the live terminal runs without /portable (pid {', '.join(map(str, bad))}): it would not see "
                    f"the host built into {term / 'MQL5'}; the live host waits until it is started as "
                    f"\"{term / 'terminal64.exe'}\" /portable")
        prev_keys = {(m["name"], m["version"]) for m in (prev or {}).get("modules", [])}
        adding = [e for e in entries if (e["name"], e["version"]) not in prev_keys]
        waiting = []
        if adding and prev is not None:
            st = live_status(g)
            age = status_age_min(st, now_s)
            busy = st is not None and age is not None and age <= float(g["live"]["stale_min"]) \
                and int(st.get("positions") or 0) > 0
            if busy:      # a reload with open positions is avoided: new modules wait until the host is flat
                waiting = adding
                entries = [e for e in entries if (e["name"], e["version"]) in prev_keys]
        prefix, limits = RH.prefix(root), RH.limits(root)
        kind, bh = prefix.rstrip("-"), build_hash(entries, root)
        if kind != "live":
            bh = hashlib.sha256(f"{kind} {bh} {limits[1]}".encode()).hexdigest()[:12]
        if prev is not None and prev.get("build_hash") == bh:
            if waiting:
                return (f"{len(waiting)} approved module(s) wait until the live host is flat: "
                        + ", ".join(f"{e['name']} v{e['version']}" for e in waiting))
            return f"live host up to date ({len(entries)} modules, build {bh})"
        build_id = f"{prefix}{bh}"
        text = render_host(entries, build_id, kind, root)
        install_host_sources(entries, term / "MQL5", root, limits)
        try:
            compile_expert(text, LIVE_EXPERT, _live_g(g, term), launcher or Launcher(), bh)
        except CompileError as e:
            return "FAILED the live host does not compile (the old build keeps running): " + "; ".join(e.errors[:5])
        except TesterUnavailable as e:
            return f"FAILED the live host was not compiled (the old build keeps running, tried again every run): {e}"
        new_keys = {(e["name"], e["version"]) for e in entries}
        # the end of a research run removes the records written meanwhile, and with host_live.json written nothing would
        # write them again: a module without its live_entered is never judged for the removal (2026-12-25). A rehearsal
        # has books of its own.
        if kind == "live" and new_keys != prev_keys and research_lock_held(root):
            return "a gold research run began while the live host was compiled: it is built and recorded after the run"
        for e in entries:
            if (e["name"], e["version"]) not in prev_keys:
                reg.forward_event(e["name"], e["version"], "live_entered",
                                  {"magic": e["magic"], "params": e["params"], "build": build_id})
        for name, version in sorted(prev_keys - new_keys):
            if reg.on_live(name, version):
                st = reg.status(name, version)
                reg.forward_event(name, version, "live_retired",
                                  {"why": f"本番の対象ではなくなりました（{STATUS_JA.get(st, st)}）", "status": st})
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps({"build_hash": bh, "build_id": build_id, "ts": time.time(),
                                  "modules": [{k: e[k] for k in ("name", "version", "magic", "params")}
                                              for e in entries]}, indent=1), encoding="utf-8")
        msg = f"live host {build_id} compiled with {len(entries)} modules"
        if waiting:
            msg += f" ({len(waiting)} more wait until the host is flat)"
    if g["live"]["restart"]:
        try:
            msg += "; " + (restarter or restart_terminal)(term)
        except Exception as e:  # noqa: BLE001 - the build stands; the ops service alerts when it is not loaded
            msg += f"; FAILED the live terminal was not restarted: {e!r}"
    return msg


# ------------------------------------------------------------------ the live trial (human decision 2026-12-22)
def parse_trials(s: dict | None) -> dict[int, dict]:
    """magic -> {closes, net, limit, state} from the status file's trial= (state trial | passed | failed)."""
    out = {}
    for part in ((s or {}).get("trial") or "").split(";"):
        f = part.split(":")
        if len(f) != 5 or not f[0].isdigit():
            continue
        try:
            out[int(f[0])] = {"closes": int(f[1]), "net": float(f[2]), "limit": float(f[3]), "state": f[4]}
        except ValueError:
            continue
    return out


def trial_failed_text(t: dict) -> str:
    return f"試用期間の損失が枠に達しました（決済 {t['closes']} 回で {t['net']:+,.0f} 円、枠 -{t['limit']:,.0f} 円）"


def check_trials(g: dict, root: Path | None = None, now_s: float | None = None) -> list[str]:
    """Every worker cycle: a module whose live trial failed (the live host already stopped it) is retired, so the next
    build drops it; one that finished its trial gets a `live_trial_passed` record (once)."""
    s = live_status(g)
    age = status_age_min(s, now_s)
    if s is None or age is None or age > float(g["live"]["stale_min"]):
        return []
    trials = parse_trials(s)
    out = []
    with registry(root) as reg:
        for magic, (name, version) in sorted(reg.slots().items()):
            t = trials.get(magic)
            if t is None or reg.status(name, version) != "live":
                continue
            evs = {e["event"] for e in reg.forward_events(name, version)}
            if t["state"] == "failed":
                why = trial_failed_text(t)
                reg.forward_event(name, version, "live_retired", {"why": why, **t})
                out.append(f"{name} v{version}: live_retired ({why})")
            elif t["state"] == "passed" and "live_trial_passed" not in evs:
                reg.forward_event(name, version, "live_trial_passed", t)
                out.append(f"{name} v{version}: live trial passed ({t['closes']} closes, {t['net']:+,.0f})")
    return out


# ------------------------------------------------------------------ does it still earn its place? (2026-12-24)
Z80 = 1.2816                     # 80 % of a normal distribution lie within +- this many standard deviations
PAIR = pd.Timedelta(minutes=2)   # the live and the demo entry of one signal
# closes by a human ("other": by hand, the phone) or by a limit of one of the two accounts: such a pair says nothing
# about prices and fills
NOT_THE_MODULE = ("kill", "halt", "manual_window", "removed", "trial_loss", "account_daily_loss", "account_stop",
                  "other", "stop_out")


def removal_limit(gate_dd_r: float | None, sd_r: float | None, g: dict) -> float:
    """How far (R, positive) a version may fall from its best on the live account. sd_r: the standard deviation of its
    trades in the gate run. (human decision 2026-12-25) the cap is wider for one whose trades vary much: gold_slow_pool
    (2.1 R) fell by 19.5 R in its own gate test, so 15 R would take it out of live although it earns as tested."""
    lv = g["live"]
    cap = float(lv["remove_dd_max_r"])
    if gate_dd_r is None or gate_dd_r >= 0:
        return cap                       # nothing known of its drawdown: the strict cap, whatever its trades do
    if sd_r is not None and sd_r >= float(lv["remove_wide_sd_r"]):
        cap = float(lv["remove_wide_max_r"])
    return min(cap, float(lv["remove_dd_mult"]) * -float(gate_dd_r))


def decide_live(row: dict, g: dict) -> str | None:
    """Why this version must leave the live account (None = it stays). Pre-registered (human decision 2026-12-24) and
    read off the sequence of its closed trades, so it does not matter when or how often it is asked. The app tells the
    rule in words: ops/gold_live_report.py removal_ja."""
    lv = g["live"]
    if row["status"] != "live":
        return f"フォワードデモから外れました（{STATUS_JA.get(row['status'], row['status'])}）"
    if (row.get("trial") or {}).get("state") == "failed":        # the host stopped it by itself already
        return trial_failed_text(row["trial"])
    limit = row["limit_r"]
    if -row["dd_r"] >= limit:
        return f"通算の R が最高点から {-row['dd_r']:.1f}R 下がり、外す基準の {limit:.1f}R に達しました"
    total = np.cumsum(row["rs"])
    for n in range(int(lv["remove_check_from"]), len(total) + 1, int(lv["remove_check_every"])):
        if total[n - 1] < 0:
            return (f"{n} 回決済した時点の通算が {total[n - 1]:+.1f}R です（{lv['remove_check_from']} 回目と、その後 "
                    f"{lv['remove_check_every']} 回ごとに、マイナスなら外します）")
    if row["e_short"] >= float(g["forward"]["remove_e_short"]):
        return f"バックテストを大きく下回っています（e = {row['e_short']:.0f}、基準 {g['forward']['remove_e_short']:g}）"
    return None


def demo_gap(live: pd.DataFrame, demo: pd.DataFrame) -> tuple[int, float | None]:
    """(pairs, mean R of the live trades minus the demo's) over the same signals: a live version keeps running on the
    forward demo with the same magic, so what differs is the real account's prices and fills."""
    if not len(live) or not len(demo):
        return 0, None
    a, b = (x.loc[x["signal_time"].notna(), ["signal_time", "side", "r", "close_reason"]].sort_values("signal_time")
            for x in (live, demo))
    m = pd.merge_asof(a, b, on="signal_time", by="side", tolerance=PAIR, direction="nearest").dropna()
    m = m[~m["close_reason_x"].isin(NOT_THE_MODULE) & ~m["close_reason_y"].isin(NOT_THE_MODULE)]
    return len(m), float((m["r_x"] - m["r_y"]).mean()) if len(m) else None


def _own(t: pd.DataFrame, magic: int, d0) -> pd.DataFrame:
    """One version's trades since the server day d0, in the order they closed."""
    if not len(t):
        return t
    return t[(t["magic"].astype("int64") == magic) & (t["close_time"].dt.date >= d0)].sort_values("close_time",
                                                                                                  kind="stable")


def known_risk(t: pd.DataFrame) -> pd.DataFrame:
    """The trades that have an R (a position adopted with its stop already in profit has none)."""
    return t[pd.to_numeric(t["risk_money"], errors="coerce").fillna(0.0) > 0] if len(t) else t


def _fall_now(rs: list[float]) -> float:
    """R below the best so far (<= 0, the start counts): what is left of `removal_limit` is counted from here, while the
    rule itself judges the deepest fall (dd_r)."""
    c = np.cumsum(np.r_[0.0, rs])
    return float(c[-1] - c.max())


def _trial_left(t: dict | None, magic: int, s: dict | None) -> float | None:
    """What a version may still lose in its trial (JPY), its open trade counted (Framework.mqh JudgeTrial). None: it is
    in none, or the EA does not know the balance yet."""
    from .control import open_positions             # control.py imports this module

    if t is None or t["state"] != "trial" or t["limit"] <= 0:
        return None
    return t["limit"] + t["net"] + sum(p["profit"] for p in open_positions(s) if p["magic"] == magic)


def judge_live(g: dict, root: Path | None = None, now_s: float | None = None, trades: pd.DataFrame | None = None,
               demo: pd.DataFrame | None = None, status: dict | None = None) -> list[dict]:
    """One row per version on the live account, on its closed live trades so far (the host's log, the live builds'),
    with `why` it must leave (decide_live). Reads only."""
    rule = g["server_time"]
    now_s = time.time() if now_s is None else now_s
    today = server_date(now_s, rule)
    trades = host_trades(g, RH.prefix(root)) if trades is None else trades
    demo = host_trades(g) if demo is None else demo
    s = live_status(g) if status is None else status
    trials = parse_trials(s)
    read_to = demo_read_to(g, now_s)
    rows = []
    with registry(root) as reg:
        counted = without(demo, excluded_positions(reg))
        for magic, (name, version) in sorted(reg.slots().items()):
            evs = reg.forward_events(name, version)
            entered = [e for e in evs if e["event"] == "live_entered"]
            if not reg.on_live(name, version):
                continue
            # from its first entry on, also after a time on the bench: coming back gives no new room for losses
            d0 = server_date(entered[0]["ts"], rule)
            tt = _own(trades, magic, d0)
            rt = known_risk(tt)
            rs = [float(x) for x in rt["r"]] if len(rt) else []
            full = rt[rt["close_time"].dt.date < today] if len(rt) else rt      # complete days: the e-value's batches
            r_days = [(int(len(v)), float(v["r"].sum())) for _, v in full.groupby(full["close_time"].dt.normalize())] \
                if len(full) else []
            summ = _gate_summary(reg, name, version)
            avg, sd = summ.get("avg_r_per_trade"), summ.get("sd_r_per_trade")
            pairs, gap = demo_gap(rt, known_risk(_own(demo, magic, d0)))
            row = {"name": name, "version": version, "magic": magic, "status": reg.status(name, version),
                   "since": d0.isoformat(), "trades": int(len(tt)), "net": float(tt["net"].sum()) if len(tt) else 0.0,
                   "wins": int((tt["net"] > 0).sum()) if len(tt) else 0, "rs": rs, "r": float(np.sum(rs)),
                   "dd_r": _dd_r(np.asarray(rs)), "dd_now": _fall_now(rs), "gate_dd_r": summ.get("oos_max_dd_r"),
                   "limit_r": removal_limit(summ.get("oos_max_dd_r"), sd, g), "e_short": _e_short(r_days, avg, sd),
                   "expected_r": avg * len(rs) if avg is not None else None,
                   "band_r": Z80 * sd * len(rs) ** 0.5 if sd else None,
                   "cost_ratio": entry_cost(tt, summ)[1], "demo_pairs": pairs, "demo_gap_r": gap,
                   "trial": trials.get(magic), "trial_left": _trial_left(trials.get(magic), magic, s)}
            row["renewal"] = RN.look(evs, known_risk(_own(counted, magic, date.min)), today, g, read_to)
            row["why"] = decide_live(row, g)
            row["bench"] = row["why"] is None and RN.verdict(row["renewal"]) is not None     # else it leaves for good
            row["why"] = row["why"] or RN.verdict(row["renewal"])
            rows.append(row)
    return rows


def stop_due(g: dict, rows: list[dict]) -> list[dict]:
    """Stop the versions that must leave (judge_live rows) on the live host now; the ones that were not stopped yet.
    The ops service calls this every 2 min: the worker, which records it, can be busy with a gate run for hours."""
    from .control import read_control, stop_module       # control.py imports this module

    due = [r for r in rows if r["why"]]
    known = {int(s["magic"]) for s in read_control(g)["stops"]} if due else set()
    new = [r for r in due if r["magic"] not in known]
    for r in new:
        stop_module(g, r["magic"], r["name"], r["version"], r["why"])
        log.warning("gold live: %s v%s is stopped on the live host: %s", r["name"], r["version"], r["why"])
    return new


def evaluate_live(g: dict, root: Path | None = None, now_s: float | None = None,
                  trades: pd.DataFrame | None = None) -> list[str]:
    """Every worker cycle: the versions that must leave the live account are stopped there at once and get their
    `live_retired` record, so the next build drops them. During a gold research run they are only stopped (its end would
    remove the record: it is written after it)."""
    with RH.alone(root) as ok:          # the books must not change between the judgement and its record
        if not ok:
            return ["another process builds the live host: the live records wait for the next cycle"]
        return _evaluate(g, root, now_s, trades)


def _evaluate(g: dict, root: Path | None, now_s: float | None, trades: pd.DataFrame | None) -> list[str]:
    held = research_lock_held(root)
    out = [] if held else check_trials(g, root, now_s)
    from .control import read_control                    # control.py imports this module

    rows, unread = judge_live(g, root, now_s, trades), None
    try:
        RN.stopped_by_look(rows, read_control(g)["stops"])
    except OSError as e:                # whether a look was acted on is not known: none is recorded as passed now
        log.exception("gold live: the control file was not read")
        unread = f"FAILED the control file was not read: {e!r}: the looks that were passed wait for the next cycle"
    due = [r for r in rows if r["why"]]
    try:
        stop_due(g, rows)
    except Exception as e:  # noqa: BLE001 - the record and the next build still take it out
        log.exception("gold live: the control file was not written")
        out.append(f"FAILED {', '.join(r['name'] for r in due)}: not stopped on the live host yet: {e!r}")
    if held:
        return out + ["a gold research run is going on: the live records wait"] + [
            f"{r['name']} v{r['version']}: stopped, its record waits ({r['why']})" for r in due]
    with registry(root) as reg:
        out += [unread] if unread else [x for x in (RN.keep(reg, r) for r in rows if not r["why"]) if x]
        for r in due:
            if r["bench"]:
                out.append(RN.bench(reg, r))
                continue
            reg.forward_event(r["name"], r["version"], "live_retired",
                              {k: r[k] for k in ("why", "trades", "net", "r", "dd_r", "e_short")})
            out.append(f"{r['name']} v{r['version']}: live_retired ({r['why']})")
        now_s = time.time() if now_s is None else now_s
        out += RN.judge_bench(reg, without(host_trades(g), excluded_positions(reg)),
                              server_date(now_s, g["server_time"]), g, demo_read_to(g, now_s))
    return out


# ------------------------------------------------------------------ what a promotion means (2026-12-24)
# Halts of the whole account a year with this many live modules that all trade as backtested (ten forward modules on M1
# bars, the year to 2026-09-24 with its wild January to March, 300,000 JPY, the EA's lots and live_* limits;
# research/gold_live_min_lot_20261224.py)
HALTS_A_YEAR = {1: 0.3, 2: 1.0, 3: 2.1, 4: 3.9, 5: 5.3, 8: 9.0, 10: 11.0}


def halts_a_year(modules: int) -> float:
    return float(np.interp(modules, list(HALTS_A_YEAR), list(HALTS_A_YEAR.values())))


def live_fit(trades: pd.DataFrame, balance: float, lim: dict) -> dict | None:
    """What these trades (a host's log) would risk on a live account of this balance, with the EA's lots (Risk.mqh): n,
    the median and the largest risk of one trade in % of the balance, and the share that goes in with the minimum lot
    although that risks more than the risk per trade. None without trades."""
    t = live_risk(trades, balance, lim)
    risk = t.loc[t["live_traded"].astype(bool), "live_risk"].astype(float)
    if not len(risk):
        return None
    return {"n": len(risk), "risk_pct": float(risk.median()), "largest_pct": float(risk.max()),
            "above": float((risk > lim["risk_per_trade_pct"] * (1 + 1e-9)).mean())}


def by_side(reg: GoldRegistry, g: dict, name: str, version: str, root: Path | None = None) -> dict[str, dict]:
    """This version's buys and sells apart (2026-12-25, after an external review: to weigh, no condition): "gate", its
    chosen point before the holdout; "forward", the demo's trades its evaluation counts. {} for a part without trades."""
    r = reg.gate_result(name, version)
    magic = {nv: m for m, nv in reg.slots().items()}.get((name, version))
    t = without(host_trades(g), excluded_positions(reg))
    logs = {"gate": gate_log(reg, r, root) if r else [], "forward": known_risk(t[t["magic"] == magic]) if len(t) else t}
    return {k: grouped(v, "side") if len(v) else {} for k, v in logs.items()}


def retire_by_human(name: str, version: str, user_id, why: str, root: Path | None = None) -> str:
    """A human's このモジュールを外す: recorded now, dropped by the next build. 'retired', else why not."""
    with registry(root) as reg:
        st = reg.status(name, version)
        if st not in LIVE_STATUSES:
            return f"already {st}" if st == "retired" else st
        reg.retire(name, version, user_id, why)
        return "retired"


# ------------------------------------------------------------------ status text (CLI)
def status_text(g: dict, root: Path | None = None, now_s: float | None = None) -> str:
    lines = []
    prev = live_state(root)
    lines.append(f"live terminal: {live_terminal(g) or '(not configured)'}")
    if RH.running(root):
        lines.append("REHEARSAL on a demo account (`botterter fx gold live --rehearse --off` ends it)")
    if prev:
        lines.append(f"live build {prev['build_id']}: " + (", ".join(f"{m['name']} v{m['version']} #{m['magic']}"
                                                                    for m in prev["modules"]) or "no module"))
    else:
        lines.append("live build: none yet")
    lines.append("load: " + load_state(g, root, now_s)[1])
    s = live_status(g)
    if s is None:
        lines.append("live host status: none (GoldHostLive is not running on any chart)")
    else:
        age = status_age_min(s, now_s)
        lines.append(f"live host status ({age:.0f} min old): login {s.get('login')} {s.get('trade_mode')} "
                     f"{s.get('currency')}, build {s.get('build')}, balance {float(s.get('balance') or 0):,.0f}, "
                     f"equity {float(s.get('equity') or 0):,.0f}, positions {s.get('positions')}, "
                     f"algo trading {'on' if s.get('terminal_trade_allowed') == '1' and s.get('ea_trade_allowed') == '1' else 'OFF'}")
        lines.append(f"  week {float(s.get('week_net') or 0):+,.0f}, month {float(s.get('month_net') or 0):+,.0f}, "
                     f"peak {float(s.get('peak') or 0):,.0f}, killed {s.get('killed')}, halt {s.get('halt') or '-'}, "
                     f"calendar {'ok' if s.get('news_ok') == '1' else 'NOT READ (no entries)'}, "
                     f"risk in {s.get('currency')} {'NOT KNOWN (no entries)' if s.get('price_ok') == '0' else 'ok'}")
    if live_kill_path(g).exists():
        lines.append(f"LIVE KILL SWITCH ON ({live_kill_path(g)})")
    for h in halts(g):
        lines.append(f"HALTED {h['login']}: {h['reason']}")
    from .control import jst_text, read_control        # control.py imports this module

    ctl = read_control(g)
    if ctl["pause"]:
        lines.append("no new trades (新規だけ止める on Discord)")
    lines += [f"no position {jst_text(g, w['from'])} - {jst_text(g, w['to'])} JST {w['name']}" for w in ctl["windows"]]
    lines += [f"stopped until the next build: {x['name'] or x['magic']} ({x['why']})" for x in ctl["stops"]]
    trials = parse_trials(s)
    with registry(root) as reg:
        slots = {v: k for k, v in reg.slots().items()}
        for a in reg.approved():
            t = trials.get(slots.get((a["name"], a["version"]), -1))
            tt = (f", trial {t['state']} ({t['closes']} closes, {t['net']:+,.0f}, budget -{t['limit']:,.0f})"
                  if t else "")
            lines.append(f"  approved {a['name']} v{a['version']}: {reg.status(a['name'], a['version'])}{tt}")
    return "\n".join(lines) + "\n"
