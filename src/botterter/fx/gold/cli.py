"""`botterter fx gold <action> [arg]`: the GOLD EA lane's commands (human decision 2026-12-20).

  lint <module>        lint a strategies/gold/*.mqh file (version, grid)
  compile <module>     compile it in the tester terminal (no tester run, no budget)
  test <module>        one exploration run (--params k=v,.. --from --to); research sessions: end cut, budgets
  gate <module>        queue the one gate run of this file version
  status               every module file and version: lint, tests used, gate, forward
  worker               (operating PC, every 15 min) taints, gate jobs, forward host, daily forward evaluation
  import <job>         take in a manual gate job's logs
  probe                which days of the tester's history have real ticks
  profile              reports/fx_gold/profile.md
  screen               (2026-12-23) the daily machine screen of triggers x filters x exits now (fx/gold/screen.py)
  forward              the forward host and evaluation now (--force: evaluate again today)
  replace <old>:<new>  (2026-12-24) a human's decision: the waiting module <new> replaces <old> in the forward host
  exclude <position>[,<position>]  (2026-12-24) a human's decision: forward trades that the kill switch closed do not
                       count in the forward record (fx/gold/excluded.py)
  short add <module> | end <name> --why <text> | status   (2026-12-29) the short lane of the demo: the one check of a
                       strategies/gold_short/ module, its end, what runs there (fx/gold/short.py)
  live                 (2026-12-22) build GoldHostLive into the live terminal now (also with no module: the first
                       setup), evaluate the live versions and show the live status
  live --rehearse      (2026-12-24, before money is deposited) every forward version in the live terminal, logged in
                       to a demo account; --params live_week_loss_pct=0.1 tries out a limit; --off ends it
  done <key>           (2026-12-26) what the app lists under PC での作業待ち (an answer of the human, a proposal of the fixer)
                       is carried out, or needs nothing; without a key: the list
  resume               lift the live kill switch and the live host's halts (Discord 再開 does the same)
  restart-live         close the live MT5 gracefully and start it again (the task behind MT5 を再起動 on Discord)
  comments             rewrite reports/fx_gold/comments.md
  kill [--off] [--live]  the kill switch file every GOLD EA on this PC reads (Common\\Files\\botterter_gold_kill);
                       --live: only the live host (botterter_gold_kill_live)
  history [status | download | import]   the Dukascopy tick history of the custom symbol (plan 1, fx/gold/history.py):
                       coverage; fetch missing days now (--budget-min); import downloaded days into the tester
"""
from __future__ import annotations

import json
import logging
import time
from datetime import date
from pathlib import Path

from ...config import PROJECT_ROOT
from ...fsutil import read_json, write_json
from .gate import (GoldRefused, import_manual, request_gate, research_lock_held, research_session, run_gate_jobs,
                   run_test, scan_taints, today)
from .mql import LintError, load_module
from .registry import GoldRegistry
from .control import KILL_ALL_FILE
from .settings import common_files, load_gold_settings, paths
from .tester import Launcher

log = logging.getLogger(__name__)
ACTIONS = ("lint", "compile", "test", "gate", "status", "worker", "import", "probe", "profile", "forward", "replace",
           "exclude", "live", "resume", "restart-live", "comments", "kill", "history", "screen", "done",
           "bundle", "short")
OPERATING_ONLY = ("worker", "import", "probe", "forward", "replace", "exclude", "live", "resume", "restart-live",
                  "kill", "done", "bundle", "short")


def _need(arg: str | None, usage: str) -> str:
    if not arg:
        raise SystemExit(f"usage: botterter fx gold {usage}")
    return arg


def lint_text(path: str, root: Path | None = None) -> str:
    try:
        m = load_module(path, root, allow_template=Path(path).name.startswith("_"))
    except LintError as e:
        return "LINT FAILED\n" + "\n".join(f"- {p}" for p in e.problems)
    return (f"OK {m.name} v{m.version} ({m.timeframe}, {m.family}, class {m.class_name})\n"
            f"grid {len(m.grid())}: " + "; ".join(json.dumps(p, sort_keys=True) for p in m.grid()))


def status_text(root: Path | None = None, g: dict | None = None) -> str:
    p = paths(root)
    lines = ["# GOLD modules", "", "| file | version | lint | tests | status |", "|---|---|---|---:|---|"]
    with GoldRegistry(root=root) as reg:
        for f in sorted(p.strategies.glob("gold_*.mqh")):
            try:
                m = load_module(f, root)
                lines.append(f"| {f.name} | {m.version} | ok | {reg.count_tests(version=m.version)} | "
                             f"{reg.status(m.name, m.version)} |")
            except LintError as e:
                lines.append(f"| {f.name} | - | {len(e.problems)} problems | - | - |")
        others = {(r["name"], r["version"]) for r in reg.gate_calls_since(0)}
        if others:
            lines += ["", "## Gate calls", "", "| module | version | status |", "|---|---|---|"]
            lines += [f"| {n} | {v} | {reg.status(n, v)} |" for n, v in sorted(others)]
        jobs = reg.jobs(("queued", "running", "manual"))
        if jobs:
            lines += ["", "## Open gate jobs", ""]
            for j in jobs:
                st = json.loads(j["state_json"] or "{}")
                lines.append(f"- job {j['id']} {j['name']} v{j['version']}: {j['status']}, "
                             f"{len(st.get('done', []))}/{len(st.get('run_ids', [])) or '?'} points"
                             + (f" ({st['manual_reason']})" if st.get("manual_reason") else ""))
        back = reg.jobs("returned")
        if back:      # only the kind of defect: the evidence is for the human (agent/redteam.py)
            lines += ["", "## Returned before the gate (red team)", ""]
            for j in back:
                st = json.loads(j["state_json"] or "{}")
                lines.append(f"- {j['name']} v{j['version']}: {st['redteam']['category']}"
                             + (", final" if "resent" in st else ", may be sent once more when that is fixed"))
    if g is not None:
        from .gate import research_run_id

        run = research_run_id()
        if run:
            with GoldRegistry(root=root) as reg:
                lines += ["", f"this research run: {reg.count_tests(research_run=run)} of "
                              f"{g['budget']['tests_per_run']} tests used"]
    return "\n".join(lines) + "\n"


def probe_text(cfg: dict, g: dict, root: Path | None = None) -> str:
    """One ProbeOnly run of the template over the whole tester history: real-tick days per year."""
    from .tester import RunSpec, Tester, weekdays

    m = load_module(paths(root).strategies / "_template.mqh", root, allow_template=True)
    start, end = date.fromisoformat(str(g["tester"]["history_from"])), today()
    spec = RunSpec("probe", m, m.defaults(), start, end)
    res = Tester(cfg, g, root).run(spec, lock_wait_s=600)
    with GoldRegistry(root=root) as reg:
        reg.record_run(res.record())
    if res.status != "done":
        return f"probe {spec.run_id}: {res.status} {res.message}"
    # A day counts only from the broker's first real tick (tester journal): before it MT5 replays ticks generated
    # from M1 bars, as many per day as real ones, so the tick count alone cannot tell them apart.
    real_from = res.real_from
    good = {d.date() for d, n in zip(res.daily["day"], res.daily["ticks"])
            if n >= int(g["tester"]["min_ticks_per_day"]) and real_from is not None and d.date() >= real_from}
    lines = [f"probe {spec.run_id}: {start} .. {end}, days with >= {g['tester']['min_ticks_per_day']} ticks on or "
             f"after the broker's first real tick",
             f"the tester journal says {g['symbol']} real ticks begin {real_from}" if real_from else
             f"the tester journal reports no real ticks for {g['symbol']}: every day below is generated from M1 bars",
             "", "| year | trading days | real-tick days | share |", "|---|---:|---:|---:|"]
    by: dict[int, list[date]] = {}
    for d in weekdays(start, end):
        by.setdefault(d.year, []).append(d)
    for y, days in sorted(by.items()):
        n = sum(1 for d in days if d in good)
        lines.append(f"| {y} | {len(days)} | {n} | {n / len(days):.0%} |")
    first = min(good) if good else None
    lines += ["", f"first real-tick day: {first or 'none'}; set gold.tester.history_from to the first month with "
                  "~100 % real-tick days (the gate needs >= " f"{g['gate']['min_tick_quality']:.0%})"]
    return "\n".join(lines)


def taint_step(g: dict, root: Path | None = None) -> list[str]:
    """The worker's journal scan, unless another process may be between starting a tester run and recording it.
    2026-12-21 auto-fix: `fx gold test` records its run only after the tester finishes, so a scan during the run
    (test t202612210412478b5d, started 13:12:47 JST, scanned 13:15:47) tainted a recorded test. The scan now waits
    while the tester lock is fresh (same stale age as TesterLock) or a gold research run holds its lock; the journal
    keeps the lines, so a really unrecorded run is still tainted at the next scan."""
    from .tester import tester_busy

    if research_lock_held(root):
        return ["a gold research run is going on: the journal scan waits"]
    if tester_busy(g, root):
        return ["the tester is in use (tester.lock): the journal scan waits"]
    return scan_taints(g, root)


def calendar_step(cfg: dict) -> list[str]:
    """FAILED (the ops service posts it) while the releases the tester would get are shifted (2026-12-23)."""
    from .tester import CalendarWrong, release_calendar

    try:
        release_calendar(cfg, None)
    except CalendarWrong as e:
        return [f"FAILED {e}; tester runs wait until it is right"]
    return []


def early_close_step(root: Path | None = None) -> list[str]:
    """FAILED (posted by the ops service) from December on while next year's early closes are not in the table."""
    from .settings import early_close_gap, load_gold_limits

    why = early_close_gap(load_gold_limits(root), date.today())
    return [f"FAILED {why}"] if why else []


TESTER_OPEN_ALERT_H = 2.0


def tester_open_step(g: dict, root: Path | None = None, launcher: Launcher | None = None,
                     now_s: float | None = None) -> list[str]:
    """FAILED (the ops service posts it) once the tester terminal has been open for TESTER_OPEN_ALERT_H hours without a
    test. Every gate job, research test and M1 update waits for it and says so nowhere else (2026-12-25). It is not
    closed here: a human may be using it."""
    from .tester import tester_busy

    term, mark = Path(g["tester"]["terminal"]), paths(root).state / "tester_open.json"
    if tester_busy(g, root):
        return []
    if not term.exists() or not (launcher or Launcher()).running(term):
        mark.unlink(missing_ok=True)
        return []
    now = time.time() if now_s is None else now_s
    since = read_json(mark).get("since")
    if since is None:
        write_json(mark, {"since": now})
    hours = (now - float(since or now)) / 3600
    if hours < TESTER_OPEN_ALERT_H:
        return [f"open without a test for {hours:.1f} h: the gate, the tests and the M1 bars wait"]
    return [f"FAILED テスト用の MT5（{term.parent}）が {hours:.0f} 時間、テストなしで開いたままです。閉じるまで、ゲート・"
            "研究のテスト・1 分足の更新は待ちます。使っていなければ、PC でその窓を閉じてください"]


SCREEN_TIMEOUT_S = 1800


def screen_step(root: Path | None = None, today: date | None = None, runner=None) -> list[str]:
    """Once a day (2026-12-23): `fx gold screen` in a child process (its memory goes with it), not during a gold
    research run. One try a day: state/fx/gold/screen_last.json keeps the day, so a failure is posted once."""
    from ...child import failure, last_json, run_child

    day = today or date.today()
    P = paths(root)
    mark = P.state / "screen_last.json"
    try:
        if json.loads(mark.read_text(encoding="utf-8")).get("day") == str(day):
            return []
    except (OSError, ValueError):
        pass
    if research_lock_held(root):
        return ["a gold research run is going on: the screen waits"]
    rc, tail = (runner or run_child)(["fx", "gold", "screen"], SCREEN_TIMEOUT_S, "fx_gold_screen", P.root / "logs")
    info = last_json(tail) if rc == 0 else None
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.write_text(json.dumps({"day": str(day), "ok": info is not None}), encoding="utf-8")
    if info is None:
        return [f"FAILED {failure('the screen', rc, SCREEN_TIMEOUT_S, tail)}"]
    return [f"{info['combos']} combinations, {info['beat90']} beat 90 % of the placebo (chance ~{info['chance90']}), "
            f"{info['shortlist']} leads -> {info.get('report')}"]


def worker(cfg: dict, g: dict, root: Path | None = None) -> list[str]:
    from .comments import render
    from .forward import check_host_loaded, evaluate_forward, grade_passes, update_host
    from .live import ensure_live_terminal, ensure_other_terminals, evaluate_live, update_live_host

    out: list[str] = []
    from .history import worker_step
    from . import old_years, short
    from .m1 import update as m1_update
    from .xm_ticks import worker_step as keep_xm_ticks

    # the real account first: a gate run takes 40 min to hours
    for what, fn in (("live terminal", lambda: [ensure_live_terminal(g, root)]),
                     ("live eval", lambda: evaluate_live(g, root)),
                     ("live host", lambda: [update_live_host(g, root)]),
                     ("terminals", lambda: ensure_other_terminals(cfg, g)),
                     ("calendar", lambda: calendar_step(cfg)), ("early closes", lambda: early_close_step(root)),
                     ("tester terminal", lambda: tester_open_step(g, root)),
                     ("taints", lambda: taint_step(g, root)), ("history", lambda: worker_step(cfg, g, root)),
                     ("m1 bars", lambda: [m1_update(cfg, g, root=root)]),
                     ("xm ticks", lambda: keep_xm_ticks(cfg, g, root)),
                     ("old bars", lambda: old_years.fetch(cfg, g, root)),
                     ("gate", lambda: run_gate_jobs(cfg, g, root)),
                     ("evidence", lambda: grade_passes(g, root)),       # before the host: its slots follow the tier
                     ("short", lambda: short.step(g, root)),            # before the host: what ended leaves it
                     ("host", lambda: [update_host(cfg, g, root)]),
                     ("host load", lambda: [check_host_loaded(cfg, g, root)]),
                     ("forward", lambda: evaluate_forward(cfg, g, root)),
                     ("comments", lambda: [str(render(root))]),
                     ("screen", lambda: screen_step(root)),
                     ("old years", lambda: old_years.check_passes(cfg, g, root))):      # last: a minute a version
        try:
            out += [f"{what}: {x}" for x in fn()]
        except Exception as e:  # noqa: BLE001 - one failing step must not stop the others
            log.exception("gold worker step %s failed", what)
            out.append(f"{what}: FAILED {e!r}")
    p = paths(root).worker_status
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"ts": time.time(), "lines": out}, indent=1), encoding="utf-8")
    return out


def _rehearsal_limits(text: str | None) -> dict:
    out = {}
    for part in (text or "").split(","):
        if part.strip():
            k, _, v = part.partition("=")
            out[k.strip()] = float(v)
    return out


def run(args, cfg: dict) -> None:
    action = args.arg
    if action not in ACTIONS:
        raise SystemExit("usage: botterter fx gold <" + " | ".join(ACTIONS) + "> [module | job]")
    if action in OPERATING_ONLY and research_session():
        raise SystemExit(f"`fx gold {action}` is for the operating PC's services and the human, not research sessions")
    g = load_gold_settings(cfg)
    arg2 = getattr(args, "arg2", None)
    root = PROJECT_ROOT
    try:
        if action == "lint":
            print(lint_text(_need(arg2, "lint strategies/gold/<name>.mqh"), root))
        elif action == "compile":
            from .tester import RunSpec, Tester
            m = load_module(_need(arg2, "compile strategies/gold/<name>.mqh"), root)
            res = Tester(cfg, g, root).run(RunSpec("test", m, m.defaults(), today(), today()), lock_wait_s=600,
                                           compile_only=True)
            print(f"{m.name} v{m.version}: {res.status} {res.message}")
        elif action == "test":
            _res, text = run_test(_need(arg2, "test strategies/gold/<name>.mqh [--params k=v,..] [--from] [--to]"),
                                  getattr(args, "params", None), getattr(args, "from_date", None),
                                  getattr(args, "to_date", None), cfg, g, root)
            print(text, end="")
        elif action == "gate":
            jid = request_gate(_need(arg2, "gate strategies/gold/<name>.mqh"), g, root)
            print(f"queued as gate job {jid}: the worker runs it on the operating PC (every 15 min); the result goes "
                  "to the GOLD Discord channel and reports/fx_gold/gate/")
        elif action == "status":
            print(status_text(root, g), end="")
        elif action == "worker":
            print("\n".join(worker(cfg, g, root)))
        elif action == "import":
            print(import_manual(int(_need(arg2, "import <job id>")), cfg, g, root))
        elif action == "probe":
            print(probe_text(cfg, g, root))
        elif action == "profile":
            from .profile import build
            print(build(cfg, g, root=root))
        elif action == "forward":
            from .forward import check_host_loaded, evaluate_forward, update_host
            print(update_host(cfg, g, root))
            print("\n".join(evaluate_forward(cfg, g, root, force=bool(getattr(args, "force", False)))) or
                  "forward evaluated")
        elif action == "replace":
            from .forward import replace_version
            print(replace_version(_need(arg2, "replace <old module>:<new module>"), root))
        elif action == "exclude":
            from .excluded import exclude
            print(exclude(_need(arg2, "exclude <position id>[,<position id>...]"), g, root))
        elif action == "short":
            from . import short
            sub, what = arg2 or "status", getattr(args, "arg3", None)
            if sub == "add":
                print(short.add(_need(what, "short add strategies/gold_short/<name>.mqh"), cfg, g, root))
            elif sub == "end":
                print(short.end(_need(what, "short end <name> --why <text>"), getattr(args, "why", None) or "", root))
            elif sub == "status":
                print(short.status_text(g, root), end="")
            else:
                raise SystemExit("usage: botterter fx gold short <add <module> | end <name> --why <text> | status>")
        elif action == "bundle":
            from .bundle import status_text as bundle_text
            print(bundle_text(g, root), end="")
        elif action == "done":
            from ...ops.gold_app.asks import close_work, waiting_work
            waiting = [] if arg2 else [f"{w['key']}: {w['title']} | {w['text']}" for w in waiting_work(root)]
            print(close_work(root, arg2) if arg2 else "\n".join(waiting) or "nothing is waiting")
        elif action == "live" and getattr(args, "rehearse", False):
            from .rehearse import end, start
            if getattr(args, "off", False):
                print(end(g, root, force=bool(getattr(args, "force", False))))
            else:
                print(start(g, root, _rehearsal_limits(getattr(args, "params", None))))
        elif action == "live":
            from .live import evaluate_live, status_text as live_status_text, update_live_host
            print(update_live_host(g, root, force=True))
            print("\n".join(evaluate_live(g, root)) or "live evaluated: every version stays")
            print(live_status_text(g, root), end="")
        elif action == "resume":
            from .control import RESUME, log_op
            from .live import resume_live
            print("\n".join(resume_live(g, "cli")))
            log_op(RESUME, "再開（PC から）", "cli", root)
        elif action == "restart-live":
            from .live import restart_by_request
            print(restart_by_request(g, root))
        elif action == "comments":
            from .comments import open_comments, render
            print(f"{render(root)}: {len(open_comments(root))} open")
        elif action == "screen":
            from .screen import main as screen_main
            print(screen_main(cfg, g, root, arg2))
        elif action == "history":
            from . import history as H
            sub = arg2 or "status"
            if sub not in ("status", "download", "import"):
                raise SystemExit("usage: botterter fx gold history [status | download | import]")
            if sub != "status" and research_session():
                raise SystemExit("`fx gold history download / import` is for the operating PC, not research sessions")
            if sub == "download":
                bm = getattr(args, "budget_min", None)
                print(H.download(g, root, budget_files=10 ** 9, budget_s=float(bm) * 60 if bm else None))
            elif sub == "import":
                print(H.import_days(cfg, g, root, max_days=10 ** 6, lock_wait_s=600))
            print(H.status_text(g, root), end="")
        elif action == "kill" and getattr(args, "live", False):
            from .control import KILL, RESUME, log_op
            from .live import kill_live
            off = bool(getattr(args, "off", False))
            p = kill_live(g, not off, "cli")
            log_op(RESUME if off else KILL, "全停止を解除（PC から）" if off else "本番を全停止（PC から）", "cli", root)
            print(f"live kill switch {'off' if off else 'ON'}: {p}" + (
                "" if off else " (the live host closes its positions and stops within seconds; the demo keeps going)"))
        elif action == "kill":
            p = common_files(g) / KILL_ALL_FILE
            if getattr(args, "off", False):
                p.unlink(missing_ok=True)
                print(f"kill switch off ({p} removed)")
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(f"botterter fx gold kill {time.strftime('%Y-%m-%d %H:%M:%S')}\n", encoding="utf-8")
                print(f"kill switch ON: {p} (every GOLD EA on this PC closes its positions and stops within seconds)")
    except (GoldRefused, LintError, ValueError) as e:
        msg = "\n".join(f"- {p}" for p in e.problems) if isinstance(e, LintError) else str(e)
        raise SystemExit(f"refused: {msg}") from None
