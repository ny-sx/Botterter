"""Unattended research cycle: scan -> snapshot -> Claude Code (headless) -> integrity -> re-validation
-> run record -> daily report. Everything around the agent is deterministic."""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from ..config import PROJECT_ROOT, Settings
from ..pipeline.registry import NOT_JUDGED, Registry
from .integrity import RecordGuard, Snapshot

log = logging.getLogger(__name__)

PROMPT_FILE = PROJECT_ROOT / "agents" / "prompts" / "research.md"
# Domain rules (2026-12-20 cleanup, human decision): CLAUDE.md keeps the shared core; each domain's detail lives in
# agents/rules/<domain>.md and is appended to that domain's research / reviewer / fixer prompt.
RULES_DIR = PROJECT_ROOT / "agents" / "rules"
AGENT_SETTINGS = PROJECT_ROOT / "agents" / "agent_settings.json"
RUNS_DIR = PROJECT_ROOT / "state" / "agent_runs"
RUNS_LOG = PROJECT_ROOT / "state" / "agent_runs.jsonl"
REPORT_FILE = PROJECT_ROOT / "research" / "daily_report.md"   # the agent writes its 日報 here too
LOCK = PROJECT_ROOT / "state" / "agent.lock"

# Research domains (2026-12-15, human decision: equity reports completely separate from HL). Each domain has its own
# prompt, run log, 日報 directory and Discord channel (the ops service posts state/<runs_log> to it). One lock: runs
# of both domains never overlap.
DOMAINS = {
    "hl": {"prompt": PROMPT_FILE, "runs_log": RUNS_LOG, "report_file": REPORT_FILE,
           "report_dir": PROJECT_ROOT / "reports" / "daily", "skips_log": PROJECT_ROOT / "state" / "agent_skips.jsonl"},
    "eq": {"prompt": PROJECT_ROOT / "agents" / "prompts" / "research_eq.md",
           "runs_log": PROJECT_ROOT / "state" / "eq_agent_runs.jsonl",
           "report_file": PROJECT_ROOT / "research" / "eq_daily_report.md",
           "report_dir": PROJECT_ROOT / "reports" / "eq_daily",
           "skips_log": PROJECT_ROOT / "state" / "eq_agent_skips.jsonl"},
    # MT5 / XM (2026-12-18, stage 2): strategies/fx/, the FX gate (state/fx_registry.sqlite), its own 日報 and channel
    "fx": {"prompt": PROJECT_ROOT / "agents" / "prompts" / "research_fx.md",
           "runs_log": PROJECT_ROOT / "state" / "fx_agent_runs.jsonl",
           "report_file": PROJECT_ROOT / "research" / "fx_daily_report.md",
           "report_dir": PROJECT_ROOT / "reports" / "fx_daily",
           "skips_log": PROJECT_ROOT / "state" / "fx_agent_skips.jsonl"},
    # GOLD EA lane of the FX domain (2026-12-20, human decision): MQL5 modules in strategies/gold/, MT5's tester as the
    # gate (state/fx/gold/registry.sqlite), the human's Discord comments, its own 日報 and GOLD channels
    "gold": {"prompt": PROJECT_ROOT / "agents" / "prompts" / "research_gold.md",
             "runs_log": PROJECT_ROOT / "state" / "gold_agent_runs.jsonl",
             "report_file": PROJECT_ROOT / "research" / "gold_daily_report.md",
             "report_dir": PROJECT_ROOT / "reports" / "fx_gold" / "daily",
             "skips_log": PROJECT_ROOT / "state" / "gold_agent_skips.jsonl"},
    # Nikkei 225 lane (2026-12-27): Python research only, judged by fx/jp225/lab.py; agent/jp225_run.py
    "jp225": {"prompt": PROJECT_ROOT / "agents" / "prompts" / "research_jp225.md",
              "runs_log": PROJECT_ROOT / "state" / "jp225_agent_runs.jsonl",
              "report_file": PROJECT_ROOT / "research" / "jp225_daily_report.md",
              "report_dir": PROJECT_ROOT / "reports" / "jp225" / "daily",
              "skips_log": PROJECT_ROOT / "state" / "jp225_agent_skips.jsonl"},
    # major currencies lane (2026-12-28): Python research only, judged by fx/majors/lab.py; agent/majors_run.py
    "majors": {"prompt": PROJECT_ROOT / "agents" / "prompts" / "research_majors.md",
               "runs_log": PROJECT_ROOT / "state" / "majors_agent_runs.jsonl",
               "report_file": PROJECT_ROOT / "research" / "majors_daily_report.md",
               "report_dir": PROJECT_ROOT / "reports" / "majors" / "daily",
               "skips_log": PROJECT_ROOT / "state" / "majors_agent_skips.jsonl"},
}


def domain_cfg(domain: str) -> dict:
    if domain not in DOMAINS:
        raise ValueError(f"unknown research domain {domain!r} (hl | eq | fx | gold | jp225 | majors)")
    return DOMAINS[domain]


@dataclass
class RunRecord:
    run_id: str
    started: float
    finished: float = 0.0
    exit_code: int | None = None
    timed_out: bool = False
    num_turns: int | None = None
    cost_usd_equiv: float | None = None     # API-equivalent cost reported by the CLI (subscription: notional)
    tokens: dict = field(default_factory=dict)
    strategies: list[dict] = field(default_factory=list)
    candidates_touched: dict = field(default_factory=dict)
    integrity_restored: list[str] = field(default_factory=list)
    integrity_quarantined: list[str] = field(default_factory=list)
    revalidation: list[dict] = field(default_factory=list)
    reviews: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    summary: str = ""

    @property
    def minutes(self) -> float:
        return (self.finished - self.started) / 60 if self.finished else 0.0


def find_claude(settings: Settings) -> str:
    configured = settings.get("agent.claude_path") or ""
    if configured:
        return configured
    found = shutil.which("claude")
    if found:
        return found
    fallback = Path(os.environ.get("USERPROFILE", "")) / ".local" / "bin" / "claude.exe"
    if fallback.exists():
        return str(fallback)
    raise FileNotFoundError("claude CLI not found; set agent.claude_path in config/settings.yaml")


def with_domain_rules(prompt: str, domain: str, rules_dir: Path | None = None) -> str:
    """The prompt followed by the domain's rules file (agents/rules/<domain>.md). Appended after the placeholders are
    filled, so braces in the rules are left alone."""
    p = (rules_dir or RULES_DIR) / f"{domain}.md"
    if not p.exists():
        return prompt
    return (prompt.rstrip("\n") + f"\n\n---\n\n<!-- agents/rules/{domain}.md: the rules of this domain (CLAUDE.md is "
            "the shared core) -->\n\n" + p.read_text(encoding="utf-8"))


def render_prompt(run_id: str, max_strategies: int, max_hypotheses: int = 8, max_confirms: int = 2,
                  domain: str = "hl") -> str:
    return with_domain_rules(domain_cfg(domain)["prompt"].read_text(encoding="utf-8")
                             .replace("{run_id}", run_id)
                             .replace("{date}", datetime.now(timezone.utc).strftime("%Y-%m-%d"))
                             .replace("{max_strategies}", str(max_strategies))
                             .replace("{max_hypotheses}", str(max_hypotheses))
                             .replace("{max_confirms}", str(max_confirms)), domain)


def _acquire_lock(max_age_h: float = 6) -> bool:
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    if LOCK.exists() and time.time() - LOCK.stat().st_mtime < max_age_h * 3600:
        return False
    LOCK.write_text(str(os.getpid()), encoding="utf-8")
    return True


def research_env() -> dict[str, str]:
    """Environment for the research agent: its data view ends `holdout_days` before now (gate.yaml), so the most
    recent stretch stays unseen until the single recorded gate run (`botterter backtest`, which reads past it)."""
    import yaml

    from ..config import load_settings
    from ..data.query import BULK_CUTOFF_ENV, CUTOFF_ENV

    env = dict(os.environ)
    try:
        gate = yaml.safe_load((PROJECT_ROOT / "config" / "gate.yaml").read_text(encoding="utf-8")) or {}
        days = float(gate.get("holdout_days", 0) or 0)
    except OSError:
        days = 0.0
    now = int(time.time() * 1000)
    if days > 0:
        env[CUTOFF_ENV] = str(now - int(days * 86_400_000))
    # Binance bulk history: the newest `confirm_days` are reserved for `botterter screen --confirm`
    confirm = float(load_settings().get("bulk.confirm_days", 365) or 0)
    if confirm > 0:
        env[BULK_CUTOFF_ENV] = str(now - int(confirm * 86_400_000))
    return env


def _run_claude(cmd: list[str], prompt: str, timeout_s: float, run_dir: Path,
                env: dict[str, str] | None = None) -> tuple[int | None, bool, dict]:
    """Run the CLI; prompt goes via stdin (no command-line length / quoting issues on Windows)."""
    out_path = run_dir / "claude_output.json"
    err_path = run_dir / "claude_stderr.txt"
    with open(out_path, "wb") as out, open(err_path, "wb") as err:
        proc = subprocess.Popen(cmd, cwd=PROJECT_ROOT, stdin=subprocess.PIPE, stdout=out, stderr=err, env=env)
        try:
            proc.communicate(prompt.encode("utf-8"), timeout=timeout_s)
            timed_out = False
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
            timed_out = True
    try:
        data = json.loads(out_path.read_text(encoding="utf-8", errors="replace") or "{}")
    except json.JSONDecodeError:
        data = {}
    return proc.returncode, timed_out, data


def _cli_claude_cpu_seconds() -> float | None:
    """Total CPU seconds of running Claude Code CLI processes (None if none run). The Claude desktop app
    (WindowsApps\\...\\Claude.exe) is ignored: it stays resident and says nothing about use."""
    ps = ("Get-Process -Name claude -ErrorAction SilentlyContinue | "
          "Where-Object { $_.Path -and $_.Path -notlike '*WindowsApps*' } | "
          "Measure-Object -Property CPU -Sum | ForEach-Object { '{0};{1}' -f $_.Count, $_.Sum }")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True,
                             timeout=60).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None
    if not out or ";" not in out:
        return None
    n, cpu = out.split(";", 1)
    return float(cpu or 0) if int(n or 0) > 0 else None


def _seconds_since_input() -> float | None:
    """Seconds since the last keyboard/mouse input in this session (Windows only)."""
    try:
        import ctypes

        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

        lii = LASTINPUTINFO()
        lii.cbSize = ctypes.sizeof(lii)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(lii)):
            return None
        return (ctypes.windll.kernel32.GetTickCount() - lii.dwTime) / 1000.0
    except (AttributeError, OSError):
        return None


def _input_signal_synthetic(samples: int = 4, gap_seconds: float = 1.5) -> bool:
    """True when 'last input' is refreshed continuously (idle < 0.1 s on every sample). Real keyboard/mouse use
    does not do that; something on the PC injects input (seen 2026-12-08: dwTime == GetTickCount all night,
    so every scheduled run was skipped as 'input 0 min ago'). Then the input signal is ignored."""
    for i in range(samples):
        idle = _seconds_since_input()
        if idle is None or idle >= 0.1:
            return False
        if i < samples - 1:
            time.sleep(gap_seconds)
    return True


def user_busy(sample_seconds: float = 60, idle_minutes: float = 15) -> str | None:
    """Reason the operator seems to be using Claude Code right now, or None. Busy = a Claude Code CLI is
    running AND (input in the last idle_minutes OR the CLI used CPU during a short sample). The input
    test is skipped when the input signal is synthetic (always fresh); the CPU sample still applies."""
    c0 = _cli_claude_cpu_seconds()
    if c0 is None:
        return None
    idle = _seconds_since_input()
    if idle is not None and idle < idle_minutes * 60 and not _input_signal_synthetic():
        return f"Claude Code CLI running and input {idle / 60:.0f} min ago"
    time.sleep(sample_seconds)
    c1 = _cli_claude_cpu_seconds()
    if c1 is not None and c1 - c0 > 2.0:
        return f"Claude Code CLI active ({c1 - c0:.1f} CPU s in {sample_seconds:.0f}s)"
    return None


def wait_until_idle(max_wait_minutes: float, poll_minutes: float = 15) -> str | None:
    """Wait while the operator is busy. Returns None when free, or the last reason after max_wait."""
    deadline = time.time() + max_wait_minutes * 60
    while True:
        reason = user_busy()
        if reason is None:
            return None
        if time.time() + poll_minutes * 60 > deadline:
            return reason
        log.info("operator busy (%s); retrying in %.0f min", reason, poll_minutes)
        time.sleep(poll_minutes * 60)


LIMIT_FILE = PROJECT_ROOT / "state" / "agent_limit.json"
LIMIT_COOLDOWN_H = 4.0
_LIMIT_RE = re.compile(r"usage limit|limit reached|rate[ _-]?limit|out of (?:extra )?usage|hit your limit|"
                       r"5-hour limit|weekly limit", re.I)


def usage_limit_message(summary: str, stderr_path: Path | None = None, data: dict | None = None) -> str | None:
    """The CLI's message when the Claude plan's usage limit stopped the run, else None."""
    texts = [summary or ""]
    if data and data.get("api_error_status") == 429:
        texts.append("HTTP 429 rate limit")
    if stderr_path and stderr_path.exists():
        texts.append(stderr_path.read_text(encoding="utf-8", errors="replace")[-2000:])
    for t in texts:
        m = _LIMIT_RE.search(t)
        if m:
            line = next((ln for ln in t.splitlines() if _LIMIT_RE.search(ln)), m.group(0))
            return line.strip()
    return None


def limit_cooldown_reason(now: float | None = None) -> str | None:
    """Reason to skip a scheduled run while a recently hit usage limit recovers, else None."""
    if not LIMIT_FILE.exists():
        return None
    try:
        at = float(json.loads(LIMIT_FILE.read_text(encoding="utf-8")).get("at", 0))
    except (ValueError, OSError):
        return None
    left = at + LIMIT_COOLDOWN_H * 3600 - (now or time.time())
    if left > 0:
        return f"Claude の利用上限の回復待ち（あと約 {left / 3600:.1f} 時間）"
    return None


def _registry_snapshot(reg: Registry) -> dict[str, str]:
    return {r["name"]: r["status"] for r in reg.list()}


def _revalidate(name: str, path: str) -> dict:
    """Re-run the gate outside the agent's control for a strategy that reached `paper`."""
    from ..backtest.data import MarketData, gate_start_ms
    from ..backtest.gate import evaluate, load_gate_config
    from ..data.query import connect
    from ..strategy import load_strategy

    cls = load_strategy(PROJECT_ROOT / path)
    end = int(time.time() * 1000)
    prior = Registry().prior_family_trials(cls.NAME, cls.FAMILY)
    days = float(load_gate_config().get("history_days") or 0)        # the recorded run's window (cli.cmd_backtest)
    con = None if days else connect(respect_cutoff=False)
    md = MarketData(cls.TIMEFRAME, gate_start_ms(end, days, con), end, con=con, respect_cutoff=False)
    rep = evaluate(cls, md, prior_trials=prior, mode="revalidate")
    return {"name": name, "passed": rep.passed, "failed_checks": rep.failed_checks(),
            "oos_return": rep.oos["total_return"], "dsr": rep.dsr["dsr"]}


# forward-watch leads (equity/leads.py, discovery/hl_leads.py) enter paper without the gate by design: never
# re-validated, reviewed or expected to have a wiki page by the run wrapper
LEAD_FAMILIES = ("eq_lead", "hl_lead")


def _eq_revalidate(name: str, path: str) -> dict:
    """The equity counterpart of _revalidate: the equity gate re-run on the newest data (equity/gate.revalidate)."""
    from ..equity.gate import revalidate

    r = revalidate(path)
    return {"name": name, "passed": r["passed"], "failed_checks": r["failed_checks"],
            "oos_return": r.get("alpha_total"), "dsr": r.get("dsr")}


def _revalidate_promotion(reg: Registry, rec, s: dict, revalidate) -> None:
    """Re-run the gate for a strategy that reached paper; anything but a pass takes it out of paper. An error is tried
    once more, then recorded as not judged (human decision 2026-12-23): it does not trade, but its record must not
    read as evidence against the idea."""
    import gc

    rv = None
    for attempt in (1, 2):
        try:
            rv = revalidate(s["name"], s["path"])
            break
        except Exception as e:  # noqa: BLE001
            log.exception("re-validation of %s failed (attempt %d)", s["name"], attempt)
            err = f"{type(e).__name__}: {e}"
        gc.collect()                      # after the except block: the traceback no longer holds the data
    if rv is None:
        rv = {"name": s["name"], "passed": False, "error": err, "failed_checks": [f"revalidation error: {err}"]}
    rec.revalidation.append(rv)
    if rv["passed"]:
        return
    s["to"] = "rejected"
    if rv.get("error"):
        s["not_judged"] = True
        reg.transition(s["name"], "rejected", "gate", f"{NOT_JUDGED}: re-validation error: {rv['error']}")
        rec.warnings.append(f"{s['name']} passed the gate but its re-validation ended in an error twice -> not judged, "
                            f"run the gate again ({rv['error']})")
    else:
        reg.transition(s["name"], "rejected", "gate", f"failed independent re-validation: {rv['failed_checks']}")
        rec.warnings.append(f"{s['name']} reached paper but FAILED re-validation -> rejected")


def _eq_registry() -> Registry:
    from ..equity.gate import registry

    return registry()


def _fx_registry() -> Registry:
    from ..fx.gate import registry

    return registry()


def _fx_revalidate(name: str, path: str) -> dict:
    """The FX gate re-run on all history outside the agent's control (mode 'revalidate': the same code hash adds no
    trial)."""
    from ..fx.gate import evaluate_fx, load_fx, registry
    from ..fx.history import FxHistory
    from ..fx.settings import load_fx_limits, load_fx_settings

    ls, h = load_fx(path)
    cfg = load_fx_settings()
    rep = evaluate_fx(ls, FxHistory.load(cfg, respect_cutoff=False), cfg, load_fx_limits(), registry(), code_hash=h,
                      mode="revalidate")
    return {"name": name, "passed": rep.passed, "failed_checks": rep.failed_checks(),
            "oos_return": rep.oos["total_return"], "dsr": rep.dsr["dsr"]}


# ------------------------------------------------------------------ GOLD EA lane (2026-12-20)
GOLD_WORKER_TABLES = ("gate_results", "forward_events", "forward_slots", "approvals")


def _gold_env(run_id: str, env: dict[str, str]) -> dict[str, str]:
    """The environment of a GOLD research run: the per-run test budget and the lane's data view."""
    from ..fx.gold.gate import RUN_ENV

    return {**gold_data_env(env), RUN_ENV: run_id}


def gold_data_env(env: dict[str, str]) -> dict[str, str]:
    """`env` with the GOLD lane's data view: tests and GOLD's Python data end at the holdout start (a fixed xm_real_from
    or, since 2026-12-21, gold.holdout_days before today, rolling); the bulk cut stays a year. For the research run and
    the independent reviewer (until 2026-12-25 the reviewer saw GOLD only up to a year ago)."""
    from ..data.query import BULK_CUTOFF_ENV
    from ..fx.gold.settings import load_gold_settings

    env = dict(env)
    g = load_gold_settings()
    # the bulk year stays hidden for the other instruments; GOLD's own holdout (rolling since 2026-12-21) is the
    # GOLD cut below
    cut = int(time.time() * 1000) - int(max(float(g["holdout_days"]), 365.0) * 86_400_000)
    cur = env.get(BULK_CUTOFF_ENV)
    env[BULK_CUTOFF_ENV] = str(min(cut, int(cur)) if cur else cut)
    if g["history"]["source"] == "xm" or g["history"].get("xm_real_from"):
        # human decision 2026-12-20 ("gold-python-data-cutoff" (b)): XAUUSD and the calendar up to the holdout's start
        # (a fixed xm_real_from, or since 2026-12-21 the newest holdout_days, rolling); 3 h before its UTC midnight =
        # the server day's start in summer (UTC+3), so no holdout hour shows
        from datetime import datetime as _dt, timezone as _tz
        from ..data.query import GOLD_CUTOFF_ENV
        from ..fx.gold.history import holdout_start

        x = holdout_start(g, _dt.now(_tz.utc).date())
        env[GOLD_CUTOFF_ENV] = str(int(_dt.fromisoformat(f"{x}T00:00:00+00:00").timestamp() * 1000) - 3 * 3_600_000)
    return env


def _gold_before(run_id: str) -> dict:
    """Hold state/fx/gold/research.lock (the worker writes no records meanwhile), note the worker-only tables' ids and
    the open comments, refresh reports/fx_gold/comments.md."""
    from ..fx.gold.comments import open_comments, render
    from ..fx.gold.registry import GoldRegistry
    from ..fx.gold.settings import paths as gold_paths

    lock = gold_paths().research_lock
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text(run_id, encoding="utf-8")
    with GoldRegistry() as reg:
        max_ids = {t: reg.max_id(t) for t in GOLD_WORKER_TABLES}
    render()
    return {"max_ids": max_ids, "open_comments": [int(r["id"]) for r in open_comments()], "started": time.time()}


def _gold_after(settings: Settings, a: dict, rec: "RunRecord", ctx: dict, files_before: set[str]) -> None:
    from ..fx.gold.comments import open_comments, record_answers
    from ..fx.gold.gate import scan_taints
    from ..fx.gold.registry import GoldRegistry
    from ..fx.gold.settings import load_gold_settings, paths as gold_paths
    from ..fx.gold.tester import tester_busy
    from .review import latest_review

    gp = gold_paths()
    with GoldRegistry() as reg:
        for t, mx in ctx["max_ids"].items():
            n = reg.delete_after(t, mx, after_ts=ctx["started"] + 30)
            if n:
                rec.warnings.append(f"GOLD RECORDS WRITTEN DURING THE RESEARCH RUN REMOVED: {n} rows of {t} (only the "
                                    "worker and the ops service write them)")
        for r in reg.gate_calls_since(rec.started):
            rec.strategies.append({"name": r["name"], "version": r["version"], "from": None, "to": "gate queued",
                                   "path": f"strategies/gold/{r['name']}.mqh", "report": None,
                                   "family": r["family"]})
        tested = {r["name"] for r in reg.runs(kind="test") if r["research_run"] == rec.run_id}
        rec.candidates_touched = {"gold_tests": reg.count_tests(research_run=rec.run_id)}
    if a.get("redteam_enabled", True):           # before the worker can start their gate runs: it waits for the lock
        from .redteam import CATEGORY_JA, check_queued

        checked, said = check_queued(settings)
        rec.warnings += said
        for c in checked:
            if c["verdict"] == "stop":
                for s in rec.strategies:
                    if (s["name"], s["version"]) == (c["name"], c["version"]):
                        s["to"] = "gate returned"
                rec.warnings.append(f"{c['name']} はゲートの前の点検で差し戻し（{CATEGORY_JA[c['category']]}）")
    ans = record_answers(rec.run_id)
    if ans["error"]:
        rec.warnings.append(ans["error"])
    if ans["unknown"]:
        rec.warnings.append(f"research/gold_answers.json names unknown comment ids {ans['unknown']}")
    still = {int(r["id"]) for r in open_comments()}
    left = [i for i in ctx["open_comments"] if i in still]
    if left:
        rec.warnings.append(f"コメント {left} に回答していません（次の GOLD 研究で必ず回答する）")
    try:
        g = load_gold_settings()
        # a run in progress (the worker's gate job) is recorded only when it ends: the worker scans after it
        for t in [] if tester_busy(g) else scan_taints(g):
            rec.warnings.append(f"TAINTED (a tester run botterter did not record; the gate refuses it): {t}")
    except Exception as e:  # noqa: BLE001
        rec.warnings.append(f"tester journal scan failed: {e}")
    if a.get("reviewer_enabled", True):
        from .review import run_review

        with GoldRegistry() as reg:
            todo = []
            for r in reg.gate_results(passed=True):
                key = f"{r['name']}@{r['version']}"
                if reg.status(r["name"], r["version"]) in ("waiting", "forward") and \
                        latest_review(key, "gold") is None and key not in todo:
                    todo.append(key)
        for key in todo[:2]:
            try:
                rv = run_review(settings, key, domain="gold")
            except Exception as e:  # noqa: BLE001
                rv = {"name": key, "verdict": "error", "summary": str(e)}
            rec.reviews.append({k: rv.get(k) for k in ("name", "verdict", "summary", "file")})
            if rv.get("verdict") == "reject":
                rec.warnings.append(f"{key} rejected by the independent reviewer (removed from the forward host): "
                                    f"{rv.get('file')}")
            elif rv.get("verdict") == "error":
                rec.warnings.append(f"review of {key} failed: {rv.get('summary')}")
    for f in sorted({p.name for p in gp.strategies.glob("gold_*.mqh")} - files_before):
        if Path(f).stem not in tested:
            rec.warnings.append(f"strategies/gold/{f} was written but never run through `botterter fx gold test`")
    for s in rec.strategies:
        if not (PROJECT_ROOT / "wiki" / "fx_gold" / f"{s['name']}.md").exists():
            rec.warnings.append(f"wiki page missing: wiki/fx_gold/{s['name']}.md")


def _research_lane(domain: str):
    """The module of a lane without gate and trading: stopped, before, after. None for the other domains."""
    if domain == "jp225":
        from . import jp225_run

        return jp225_run
    if domain == "majors":
        from . import majors_run

        return majors_run
    return None


def run_research(settings: Settings, max_strategies: int | None = None, dry_run: bool = False,
                 claude_cmd: list[str] | None = None, domain: str = "hl") -> RunRecord | None:
    """domain 'hl': the HL / crypto research cycle. domain 'eq': the moomoo US-equity cycle (agents/prompts/
    research_eq.md): no scanner inbox, the equity registry (state/eq_registry.sqlite), strategies/eq/, its own run log
    and 日報 (reports/eq_daily/), posted to the equity Discord channel only. domain 'fx' (2026-12-18): the MT5 / XM
    cycle (research_fx.md), the same shape with strategies/fx/, the FX gate (state/fx_registry.sqlite), reports/fx_daily/
    and the FX Discord channel. domain 'gold' (2026-12-20): the GOLD EA lane (research_gold.md), strategies/gold/,
    records of its own (fx/gold/registry.py; the worker runs its gate later), reports/fx_gold/daily/ and the GOLD
    channels. domain 'jp225' (2026-12-27): the Nikkei lane (research_jp225.md), strategies/jp225/, its own trials
    (fx/jp225/registry.py), reports/jp225/daily/; no gate, reviewer or trading. domain 'majors' (2026-12-28): the
    major currencies lane, the same shape (research_majors.md, strategies/majors/, fx/majors/)."""
    from ..scanners.runner import scan_and_store
    from ..scanners.store import CandidateStore

    dc = domain_cfg(domain)
    hl = domain == "hl"
    gold = domain == "gold"
    lane = _research_lane(domain)
    make_reg = {"hl": Registry, "eq": _eq_registry, "fx": _fx_registry}.get(domain)
    revalidate = {"hl": _revalidate, "eq": _eq_revalidate, "fx": _fx_revalidate}.get(domain)
    sub_dir = "" if hl else domain
    strat_dir = PROJECT_ROOT / "strategies" / sub_dir
    strat_glob = "gold_*.mqh" if gold else "*.py"
    a = settings.get("agent", {}) or {}
    max_strategies = max_strategies or int(a.get("max_strategies_per_run", 2))
    run_id = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    prompt = render_prompt(run_id, max_strategies, int(a.get("max_hypotheses_per_run", 8)),
                           int(a.get("max_confirms_per_run", 2)), domain)
    if dry_run:
        print(prompt)
        return None
    if lane and lane.stopped(dc["skips_log"]):
        return None
    if not _acquire_lock():
        log.warning("another agent run holds %s; skipping", LOCK)
        return None
    rec = RunRecord(run_id=run_id, started=time.time())
    run_dir = RUNS_DIR / (run_id if hl else f"{domain}-{run_id}")
    run_dir.mkdir(parents=True, exist_ok=True)
    try:
        # 1. fresh inbox (HL only: the scanners watch HL)
        if hl:
            try:
                scan_and_store()
            except Exception as e:
                rec.warnings.append(f"pre-run scan failed: {e}")
        cstore = CandidateStore()
        reg = make_reg() if make_reg else None
        before = _registry_snapshot(reg) if reg is not None else {}
        new_before = {r["id"] for r in cstore.list("new", 10_000)} if hl else set()
        strategies_before = {p.name for p in strat_dir.glob(strat_glob)}
        gold_ctx = _gold_before(run_id) if gold else None

        # 2. snapshot protected files
        snap = Snapshot(run_dir)
        snap.take()
        guard = RecordGuard()
        guard.take()

        # 3. agent
        cmd = claude_cmd or [find_claude(settings), "-p", "--output-format", "json",
                             "--dangerously-skip-permissions", "--settings", str(AGENT_SETTINGS),
                             "--no-session-persistence"]
        if not claude_cmd and a.get("model"):
            cmd += ["--model", str(a["model"])]
        (run_dir / "prompt.md").write_text(prompt, encoding="utf-8")
        log.info("%sagent run %s starting", "" if hl else f"{domain} ", run_id)
        env = research_env()
        if gold:
            env = _gold_env(run_id, env)
        if lane:
            env, said = lane.before(run_id, env)
            rec.warnings += said
        code, timed_out, data = _run_claude(cmd, prompt, float(a.get("timeout_minutes", 90)) * 60, run_dir,
                                            env=env)
        rec.exit_code, rec.timed_out = code, timed_out
        rec.num_turns = data.get("num_turns")
        rec.cost_usd_equiv = data.get("total_cost_usd")
        u = data.get("usage") or {}
        rec.tokens = {k: u.get(k) for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                            "cache_creation_input_tokens") if k in u}
        rec.summary = data.get("result") or ""
        # 2026-12-10: a background-task notification that arrives after the report starts one more short turn,
        # and the CLI's `result` is only that last reply. The agent also writes the report to a file; prefer it.
        rf = dc["report_file"]
        try:
            if rf.exists() and rf.stat().st_mtime >= rec.started:
                text = rf.read_text(encoding="utf-8").strip()
                if text and len(text) >= len(rec.summary.strip()):
                    rec.summary = text
        except OSError as e:
            rec.warnings.append(f"could not read {rf.name}: {e}")
        if timed_out:
            rec.warnings.append("agent timed out and was killed")
        if data.get("is_error") or code not in (0, None):
            rec.warnings.append(f"agent exit={code} subtype={data.get('subtype')} api_error={data.get('api_error_status')}")
        limit = usage_limit_message(rec.summary, run_dir / "claude_stderr.txt", data)
        if limit:
            LIMIT_FILE.write_text(json.dumps({"at": time.time(), "message": limit[:300]}), encoding="utf-8")
            rec.warnings.append(f"Claude の利用上限に達したため、この回は途中で終了しました: {limit[:200]}。"
                                f"次の {LIMIT_COOLDOWN_H:.0f} 時間の定時実行は自動でスキップします")

        # 4. integrity
        ir = snap.verify_and_restore()
        rec.integrity_restored, rec.integrity_quarantined = ir.restored, ir.quarantined
        if ir.violated:
            rec.warnings.append(f"PROTECTED FILES CHANGED (restored {ir.restored}, quarantined {ir.quarantined})")
        tampered = guard.verify_and_restore()
        if tampered:
            rec.warnings.append(f"APPEND-ONLY RECORDS CHANGED (restored: {'; '.join(tampered)})")
        if hl:
            try:
                from ..discovery.funnel import write_funnel

                write_funnel()
            except Exception as e:
                rec.warnings.append(f"funnel update failed: {e}")

        if gold:
            _gold_after(settings, a, rec, gold_ctx, strategies_before)
        elif lane:
            lane.after(rec)
        else:
            # 5. what happened in the registry; re-validate promotions (equity too since 2026-12-17; forward-watch leads
            #    enter paper without the gate by design and are left out)
            reg = make_reg()
            after = _registry_snapshot(reg)
            for name, status in after.items():
                if before.get(name) != status or name not in before:
                    row = reg.get(name)
                    rec.strategies.append({"name": name, "from": before.get(name), "to": status, "path": row["path"],
                                           "report": row["last_report"], "family": row["family"]})
            for s in rec.strategies:
                if s["to"] != "paper" or s.get("family") in LEAD_FAMILIES:
                    continue
                _revalidate_promotion(reg, rec, s, revalidate)

            # 6. independent reviewer for every strategy still at paper (it may reject with evidence); equity too since
            #    2026-12-17 (forward-watch leads are not gated, so not reviewed)
            if a.get("reviewer_enabled", True):
                from .review import run_review

                for s in rec.strategies:
                    if s["to"] != "paper" or s.get("family") in LEAD_FAMILIES:
                        continue
                    try:
                        rv = run_review(settings, s["name"], domain=domain)
                    except Exception as e:
                        rv = {"name": s["name"], "verdict": "error", "summary": str(e)}
                    rec.reviews.append({k: rv.get(k) for k in ("name", "verdict", "summary", "file")})
                    if rv.get("verdict") == "reject":
                        s["to"] = "rejected"
                        rec.warnings.append(f"{s['name']} rejected by the independent reviewer: {rv.get('file')}")
                    elif rv.get("verdict") == "error":
                        rec.warnings.append(f"review of {s['name']} failed: {rv.get('summary')}")

            new_files = {p.name for p in strat_dir.glob("*.py")} - strategies_before
            gated = {Path(s["path"]).name for s in rec.strategies if s.get("path")}
            for f in sorted(new_files - gated):
                rec.warnings.append(f"strategies/{sub_dir + '/' if sub_dir else ''}{f} was written but never recorded "
                                    "through the gate")
            for s in rec.strategies:
                sub = "edges" if s["to"] == "paper" else "failed"
                if s.get("family") in LEAD_FAMILIES:          # auto-generated leads have no wiki page of their own
                    continue
                if not (PROJECT_ROOT / "wiki" / sub / f"{s['name']}.md").exists():
                    rec.warnings.append(f"wiki page missing: wiki/{sub}/{s['name']}.md")
        rows = cstore.db.execute("select id, status from candidates where id in ({})".format(
            ",".join(str(i) for i in new_before) or "0")).fetchall()
        touched: dict[str, int] = {}
        for r in rows:
            if r["status"] != "new":
                touched[r["status"]] = touched.get(r["status"], 0) + 1
        if not (gold or lane):
            rec.candidates_touched = touched
    finally:
        if gold:
            try:
                from ..fx.gold.settings import paths as gold_paths

                gold_paths().research_lock.unlink(missing_ok=True)
            except Exception:  # noqa: BLE001
                log.exception("could not remove the GOLD research lock")
        rec.finished = time.time()
        try:      # written before the run-log line: the ops service posts it after the 日報 (human request 2026-12-16)
            from .strategy_status import write as write_status

            log.info("strategy status: %s", write_status(domain, rec.started))
        except Exception:
            log.exception("strategy status failed")
        if gold:  # the forward demo's trades and P&L for the GOLD forward channel (human request 2026-12-23)
            try:
                from ..fx.gold.forward import write_forward_status

                log.info("forward status: %s", write_forward_status(rec.started))
            except Exception:
                log.exception("forward status failed")
        with open(dc["runs_log"], "a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(rec), ensure_ascii=False) + "\n")
        try:
            from .report import write_daily_report
            path = write_daily_report(rec, dc["report_dir"], domain=domain)
            log.info("daily report: %s", path)
        except Exception:
            log.exception("daily report failed")
        # 2026-12-19 (human decision): the 日報's 懸念 go to the fixer: bugs -> a tested branch the human merges on
        # Discord, human decisions -> the shared queue (reports/decisions.md). Still under the lock, before the
        # commit so reports/autofix/ and reports/decisions.md are committed with the run.
        if rec.summary and not rec.timed_out and not any("利用上限" in w for w in rec.warnings):
            try:
                from .fixer import run_fixer

                fx_rec = run_fixer(settings, domain, run_id, rec.summary)
                if fx_rec:
                    log.info("autofix %s: %s", fx_rec["id"], fx_rec["status"])
            except Exception:
                log.exception("autofix failed")
        from .gitlog import commit_all

        strat = ", ".join(f"{s['name']}->{s['to']}" for s in rec.strategies) or "no strategies"
        h = commit_all(f"{'' if hl else domain + ' '}agent run {run_id}: {strat}")
        if h:
            log.info("committed %s", h)
        LOCK.unlink(missing_ok=True)
    return rec
