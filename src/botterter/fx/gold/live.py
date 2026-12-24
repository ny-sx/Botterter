"""Live lane of the GOLD EA lane (human decision 2026-12-22): the real account is managed automatically.

Before (2026-12-20) a human copied each `build-live` into the real terminal. Now:

  - A human sets up a portable MT5 for the real KIWAMI account once (`gold.live.terminal`, e.g. C:/MT5/xm_gold_live),
    started with /portable (else its data is in AppData and it never sees the build: nothing is built then and the
    ops service alerts), logs in, runs `botterter fx gold live` (it builds GoldHostLive, also with no module yet),
    attaches GoldHostLive to one GOLD# chart (any timeframe) and switches algo trading on. Nothing else on that
    account. A balance of 0 at the start is fine: the stops measure from the first balance after the deposit.
  - A forward version that met the live-candidate rule is asked on the GOLD approvals channel (本番に昇格 / 見送り,
    admins only, journaled in secrets/ by the ops service). The worker (every 15 min) then rebuilds GoldHostLive with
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
    (`live_trial_passed`). During the trial the host skips trades risking more than live_trial_max_risk_pct.
  - Here, once per server day: a live version whose drawdown in R passes remove_dd_mult x the gate's, or whose
    e(far below the backtest) reaches remove_e_short, is retired (`live_retired`; the next build drops it). A version
    removed from the forward demo leaves the live build too. A human can retire one on Discord.
  - `kill_live` (botterter_gold_kill_live: the live host closes everything and trades nothing while it exists) and
    `resume_live` (removes it and the halt files; the halts measure again from the resume): Discord or the CLI.
"""
from __future__ import annotations

import json
import logging
import subprocess
import time
from pathlib import Path
from typing import Callable

import pandas as pd

from ...child import background_window, fast_cores
from .forward import (_dd_r, _e_short, _gate_summary, _magic_of, build_hash, host_trades, install_host_sources,
                      render_host, server_date)
from .gate import GoldRefused, research_lock_held, research_session
from .mql import load_pinned
from .registry import GoldRegistry
from .settings import common_files, paths
from .tester import LOG_DIR, CompileError, Launcher, TesterUnavailable, compile_expert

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


def read_statuses(g: dict, kind: str | None = "live") -> list[dict]:
    """Every status_<login>.txt the host EAs write (kind live / forward), newest first."""
    d = host_dir(g)
    rows = []
    for p in sorted(d.glob("status_*.txt")) if d.exists() else []:
        try:
            s = parse_status(p.read_text(encoding="utf-8", errors="replace"))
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


def live_kill_path(g: dict) -> Path:
    return common_files(g) / KILL_LIVE_FILE


def kill_live(g: dict, on: bool, who: str = "cli") -> Path:
    p = live_kill_path(g)
    if on:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f"botterter gold live kill by {who} {time.strftime('%Y-%m-%d %H:%M:%S')}\n", encoding="utf-8")
    else:
        p.unlink(missing_ok=True)
    return p


def halts(g: dict) -> list[dict]:
    """The live hosts' halt files: login, reason, file."""
    d = host_dir(g)
    out = []
    for p in sorted(d.glob("halt_*.txt")) if d.exists() else []:
        try:
            reason = p.read_text(encoding="utf-8", errors="replace").strip().replace("\t", " at ")
        except OSError:
            reason = "?"
        out.append({"login": p.stem.split("_", 1)[1], "reason": reason, "file": str(p)})
    return out


def resume_live(g: dict, who: str = "cli") -> list[str]:
    """Lift the live kill file and every halt: the live hosts measure their start balance, peak and the week / month
    from now on (the start and peak files are removed, resume_<login>.txt = 0 asks the host to stamp the time)."""
    d = host_dir(g)
    out = []
    p = live_kill_path(g)
    if p.exists():
        p.unlink()
        out.append("live kill switch off")
    logins = {h["login"] for h in halts(g)} | {s["login"] for s in read_statuses(g, "live") if s.get("login")}
    for login in sorted(logins):
        h = d / f"halt_{login}.txt"
        if h.exists():
            out.append(f"halt of {login} lifted ({h.read_text(encoding='utf-8', errors='replace').strip()})")
            h.unlink()
        for f in (d / f"host_{login}_start.txt", d / f"peak_{login}.txt"):
            f.unlink(missing_ok=True)
        d.mkdir(parents=True, exist_ok=True)
        (d / f"resume_{login}.txt").write_text("0\n", encoding="utf-8")
    log.info("gold live resumed by %s: %s", who, out)
    return out or ["nothing was stopped"]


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
    if not g.get("terminals_autostart", True):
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
    sp = live_state_path(root)
    if not sp.exists():
        return "none", "no live build yet"
    st = json.loads(sp.read_text(encoding="utf-8"))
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
def live_state_path(root: Path | None = None) -> Path:
    return paths(root).state / "host_live.json"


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


def update_live_host(cfg: dict, g: dict, root: Path | None = None, launcher: Launcher | None = None,
                     now_s: float | None = None, force: bool = False,
                     restarter: Callable[[Path], str] | None = None,
                     portable: Callable[[Path], list[int]] | None = None) -> str:
    """Rebuild GoldHostLive in the live terminal when the set of approved versions changed (force: also when the
    host does not exist yet, with no module). Nothing is built while the live terminal runs without /portable."""
    if research_session():
        raise GoldRefused("the live host is never built in research sessions")
    term = live_terminal(g)
    if term is None:
        return "no gold.live.terminal configured (the live account is not set up)"
    if research_lock_held(root):
        return "a gold research run is going on: the live host waits"
    with GoldRegistry(root=root) as reg:
        entries = plan_live(reg, root)
        sp = live_state_path(root)
        prev = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else None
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
        bh = build_hash(entries, root)
        if prev is not None and prev.get("build_hash") == bh:
            if waiting:
                return (f"{len(waiting)} approved module(s) wait until the live host is flat: "
                        + ", ".join(f"{e['name']} v{e['version']}" for e in waiting))
            return f"live host up to date ({len(entries)} modules, build {bh})"
        build_id = f"live-{bh}"
        text = render_host(entries, build_id, "live", root)
        install_host_sources(entries, term / "MQL5", root)
        try:
            compile_expert(text, LIVE_EXPERT, _live_g(g, term), launcher or Launcher(), bh)
        except CompileError as e:
            return "FAILED the live host does not compile (the old build keeps running): " + "; ".join(e.errors[:5])
        except TesterUnavailable as e:
            return f"FAILED the live host was not compiled (the old build keeps running, tried again every run): {e}"
        new_keys = {(e["name"], e["version"]) for e in entries}
        for e in entries:
            if (e["name"], e["version"]) not in prev_keys:
                reg.forward_event(e["name"], e["version"], "live_entered",
                                  {"magic": e["magic"], "params": e["params"], "build": build_id})
        for name, version in sorted(prev_keys - new_keys):
            if not any(r["event"] == "live_retired" for r in reg.forward_events(name, version)):
                reg.forward_event(name, version, "live_retired",
                                  {"why": f"no longer approved for live (status {reg.status(name, version)})"})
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


def check_trials(g: dict, root: Path | None = None, now_s: float | None = None) -> list[str]:
    """Every worker cycle: a module whose live trial failed (the live host already stopped it) is retired, so the next
    build drops it; one that finished its trial gets a `live_trial_passed` record (once)."""
    s = live_status(g)
    age = status_age_min(s, now_s)
    if s is None or age is None or age > float(g["live"]["stale_min"]):
        return []
    trials = parse_trials(s)
    out = []
    with GoldRegistry(root=root) as reg:
        for magic, (name, version) in sorted(reg.slots().items()):
            t = trials.get(magic)
            if t is None or reg.status(name, version) != "live":
                continue
            evs = {e["event"] for e in reg.forward_events(name, version)}
            if t["state"] == "failed":
                why = (f"live trial failed: {t['net']:+,.0f} in its first {t['closes']} live closes (budget "
                       f"-{t['limit']:,.0f})")
                reg.forward_event(name, version, "live_retired", {"why": why, **t})
                out.append(f"{name} v{version}: live_retired ({why})")
            elif t["state"] == "passed" and "live_trial_passed" not in evs:
                reg.forward_event(name, version, "live_trial_passed", t)
                out.append(f"{name} v{version}: live trial passed ({t['closes']} closes, {t['net']:+,.0f})")
    return out


# ------------------------------------------------------------------ the daily live evaluation
def live_eval_path(root: Path | None = None) -> Path:
    return paths(root).state / "live_eval.json"


def evaluate_live(g: dict, root: Path | None = None, now_s: float | None = None, force: bool = False,
                  trades: pd.DataFrame | None = None) -> list[str]:
    """Once per server day: each live version on its live trades (the host's log, builds live-*), retired when it
    falls far below its backtest (the forward removal rules) or left the forward demo."""
    if research_lock_held(root):
        return ["a gold research run is going on: the live evaluation waits"]
    rule = g.get("server_time", "ny_close")
    now_s = time.time() if now_s is None else now_s
    trial = check_trials(g, root, now_s)              # every cycle, not once a day: the host already stopped it
    today_srv = server_date(now_s, rule)
    sp = live_eval_path(root)
    st = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
    if not force and st.get("day") == today_srv.isoformat():
        return trial
    fw = g["forward"]
    trades = host_trades(g, "live-") if trades is None else trades
    out, rows = [], []
    with GoldRegistry(root=root) as reg:
        for magic, (name, version) in sorted(reg.slots().items()):
            evs = reg.forward_events(name, version)
            entered = [e for e in evs if e["event"] == "live_entered"]
            if not entered or any(e["event"] == "live_retired" for e in evs):
                continue
            status = reg.status(name, version)
            if status != "live":
                reg.forward_event(name, version, "live_retired", {"why": f"status {status} (the forward demo)"})
                out.append(f"{name} v{version}: live_retired (status {status})")
                continue
            d0 = server_date(entered[0]["ts"], rule)
            tt = trades[trades["magic"].astype("int64") == magic] if len(trades) else trades
            if len(tt):
                tt = tt[(tt["close_time"].dt.date >= d0) & (tt["close_time"].dt.date < today_srv)]
            rt = tt[pd.to_numeric(tt["risk_money"], errors="coerce").fillna(0.0) > 0] \
                if len(tt) and "risk_money" in tt.columns else tt               # no risk known: no R (as in forward.py)
            r_days = [(int(len(v)), float(v["r"].sum())) for _, v in rt.groupby(rt["close_time"].dt.normalize())] \
                if len(rt) else []
            summ = _gate_summary(reg, name, version)
            dd_r = _dd_r(rt.sort_values("close_time")["r"].to_numpy(dtype=float)) if len(rt) else 0.0
            e_short = _e_short(r_days, summ.get("avg_r_per_trade"), summ.get("sd_r_per_trade"))
            row = {"name": name, "version": version, "magic": magic, "since": d0.isoformat(),
                   "trades": int(len(tt)), "net": float(tt["net"].sum()) if len(tt) else 0.0,
                   "r": float(rt["r"].sum()) if len(rt) else 0.0, "dd_r": dd_r, "e_short": e_short,
                   "gate_dd_r": summ.get("oos_max_dd_r")}
            rows.append(row)
            why = None
            gdd = row["gate_dd_r"]
            if gdd is not None and gdd < 0 and dd_r < float(fw["remove_dd_mult"]) * gdd:
                why = f"live drawdown {dd_r:+.1f} R beyond {fw['remove_dd_mult']:g} x the gate's {gdd:+.1f} R"
            elif e_short >= float(fw["remove_e_short"]):
                why = f"live e(far below the backtest) {e_short:.1f} >= {fw['remove_e_short']:g}"
            if why:
                reg.forward_event(name, version, "live_retired",
                                  {"why": why, **{k: row[k] for k in ("trades", "net", "r", "dd_r", "e_short")}})
                out.append(f"{name} v{version}: live_retired ({why})")
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps({"day": today_srv.isoformat(), "ts": time.time(), "rows": rows}, indent=1,
                             default=float), encoding="utf-8")
    return trial + out


def retire_by_human(name: str, version: str, user_id, root: Path | None = None) -> str:
    """A human's このモジュールを外す on Discord: recorded now, dropped by the next build. 'retired', else why not."""
    with GoldRegistry(root=root) as reg:
        st = reg.status(name, version)
        if st not in LIVE_STATUSES:
            return f"already {st}" if st == "retired" else st
        reg.forward_event(name, version, "live_retired", {"why": f"retired on Discord by {user_id}"})
        return "retired"


# ------------------------------------------------------------------ status text (CLI)
def status_text(g: dict, root: Path | None = None, now_s: float | None = None) -> str:
    lines = []
    sp = live_state_path(root)
    prev = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else None
    lines.append(f"live terminal: {live_terminal(g) or '(not configured)'}")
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
                     f"calendar {'ok' if s.get('news_ok') == '1' else 'NOT READ (no entries)'}")
    if live_kill_path(g).exists():
        lines.append(f"LIVE KILL SWITCH ON ({live_kill_path(g)})")
    for h in halts(g):
        lines.append(f"HALTED {h['login']}: {h['reason']}")
    trials = parse_trials(s)
    with GoldRegistry(root=root) as reg:
        slots = {v: k for k, v in reg.slots().items()}
        for a in reg.approved():
            t = trials.get(slots.get((a["name"], a["version"]), -1))
            tt = (f", trial {t['state']} ({t['closes']} closes, {t['net']:+,.0f}, budget -{t['limit']:,.0f})"
                  if t else "")
            lines.append(f"  approved {a['name']} v{a['version']}: {reg.status(a['name'], a['version'])}{tt}")
    return "\n".join(lines) + "\n"
