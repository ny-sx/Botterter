"""Discovery funnel: how many ideas enter each stage per week, how many survive, and how long it takes.

Stages: ledger events (scanner hits, wallet_follow, confirmed hypotheses) -> ledger promotions; hypotheses
explored -> confirmation attempts -> confirmed; gate runs -> paper; paper -> live (transitions).
Counts only; it never reads outcomes the research agent must not see (unpromoted ledger results, confirm tables).
"""
from __future__ import annotations

import sqlite3
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from ..config import PROJECT_ROOT

WEEK = 7 * 86400


def _week(ts_s: float) -> str:
    y, w, _ = datetime.fromtimestamp(ts_s, tz=timezone.utc).isocalendar()
    return f"{y}-W{w:02d}"


def _rows(path: Path, sql: str) -> list[tuple]:
    if not path.exists():
        return []
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        return con.execute(sql).fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        con.close()


def funnel(root: Path = PROJECT_ROOT, weeks: int = 8, now: float | None = None) -> dict:
    now = now or time.time()
    st = root / "state"
    since = now - weeks * WEEK
    per: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    for ts_ms, scanner, source in _rows(st / "discovery.sqlite", "select ts, scanner, source from events"):
        if ts_ms / 1000 >= since and source != "seed":
            kind = "events_hyp" if scanner.startswith("hyp:") else (
                "events_wallet" if scanner == "wallet_follow" else "events_scanner")
            per[_week(ts_ms / 1000)][kind] += 1
    for ts, change in _rows(st / "discovery.sqlite", "select ts, change from lead_log"):
        t = ts / 1000 if ts > 1e11 else ts
        if t >= since and change == "promoted":
            per[_week(t)]["ledger_promoted"] += 1

    first_explore: dict[str, float] = {}
    for ts, name, mode in _rows(st / "hypotheses.sqlite", "select ts, name, mode from screens order by id"):
        if mode == "explore":
            first_explore.setdefault(name, ts)
            if ts >= since:
                per[_week(ts)]["explorations"] += 1
    new_names = [n for n, t in first_explore.items() if t >= since]
    for n in new_names:
        per[_week(first_explore[n])]["new_hypotheses"] += 1
    conf4 = (_rows(st / "hypotheses.sqlite", "select ts, name, passed, tier from confirmations order by seq")
             or [(ts, n, p, None) for ts, n, p in _rows(st / "hypotheses.sqlite",
                                                          "select ts, name, passed from confirmations order by seq")])
    conf = [(ts, n, p) for ts, n, p, _ in conf4]
    pilot_total = sum(1 for *_, tier in conf4 if tier == "pilot")
    # fixed-bar attempts (2026-12-15): their recorded threshold is the fixed bar (e-LOND bars were 36, 112, ...)
    from .screen import confirm_fixed_e

    try:
        fx = confirm_fixed_e(root)
    except Exception:           # a root without config (tests)
        fx = None
    fixed_attempts = sum(1 for (t,) in _rows(st / "hypotheses.sqlite", "select threshold from confirmations")
                         if fx and abs(float(t) - fx) < 1e-9)
    days_to_confirm = []
    for ts, name, passed, tier in conf4:
        if ts >= since:
            per[_week(ts)]["confirm_attempts"] += 1
            per[_week(ts)]["confirmed"] += int(bool(passed))
            per[_week(ts)]["pilot_lane"] += int(tier == "pilot")
        if passed and name in first_explore:
            days_to_confirm.append((ts - first_explore[name]) / 86400)

    for ts, mode in _rows(st / "registry.sqlite", "select ts, mode from gate_calls"):
        if ts >= since and mode == "record":
            per[_week(ts)]["gate_runs"] += 1
    for ts, frm, to in _rows(st / "registry.sqlite", "select ts, from_status, to_status from transitions"):
        if ts >= since:
            if to == "paper":
                per[_week(ts)]["to_paper"] += 1
            elif to in ("live_small", "live") and frm == "paper":
                per[_week(ts)]["to_live"] += 1

    import json as _json

    hyps_per_run = []
    runs_log = st / "agent_runs.jsonl"
    for line in (runs_log.read_text(encoding="utf-8").splitlines() if runs_log.exists() else []):
        try:
            r = _json.loads(line)
        except ValueError:
            continue
        t0 = float(r.get("started") or 0)
        if t0 >= since:
            w = _week(t0)
            per[w]["agent_runs"] += 1
            per[w]["agent_cost_c"] += int(round(100 * float(r.get("cost_usd_equiv") or 0)))
    runs_total = sum(v.get("agent_runs", 0) for v in per.values())
    new_total = sum(v.get("new_hypotheses", 0) for v in per.values())
    if runs_total:
        hyps_per_run.append(new_total / runs_total)

    # forward evidence (2026-12-12 review): counts and days only, never outcomes
    fwd: dict = {"markouts_by_horizon": dict(_rows(st / "discovery.sqlite",
                                                   "select horizon, count(*) from markouts where status = 'done' "
                                                   "group by 1 order by 1"))}
    try:
        ps = _json.loads((st / "paper_summary.json").read_text(encoding="utf-8"))
        fwd["paper"] = [{"strategy": x["strategy"], "days": round(float(x.get("days") or 0), 1),
                         "rebalances": int(x.get("rebalances") or 0)} for x in ps.get("strategies", [])]
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        fwd["paper"] = []
    try:
        es = _json.loads((st / "event_paper_summary.json").read_text(encoding="utf-8"))
        fwd["event_bots"] = {k: {"closed": v.get("closed", 0), "open": v.get("open", 0),
                                 "skipped": sum((v.get("skipped") or {}).values())}
                             for k, v in (es.get("bots") or {}).items()}
    except (FileNotFoundError, ValueError, TypeError):
        fwd["event_bots"] = {}

    fam: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    fam_of = dict(_rows(st / "hypotheses.sqlite", "select name, family from screens"))
    for _, name, passed in conf:
        f = fam_of.get(name, "?")
        fam[f][0] += 1
        fam[f][1] += int(bool(passed))
    return {"weeks": {w: dict(v) for w, v in sorted(per.items())}, "families": {k: tuple(v) for k, v in fam.items()},
            "median_days_to_confirm": (sorted(days_to_confirm)[len(days_to_confirm) // 2]
                                       if days_to_confirm else None),
            "hypotheses_total": len(first_explore), "confirm_attempts_total": len(conf),
            "confirmed_total": sum(int(bool(p)) for _, _, p in conf), "pilot_lane_total": pilot_total,
            "pilot_lane_attempts": len(conf) - sum(int(bool(p)) for _, _, p in conf) - fixed_attempts,
            "fixed_bar": fx, "fixed_attempts": fixed_attempts,
            "hypotheses_per_run": hyps_per_run[0] if hyps_per_run else None, "forward": fwd}


COLUMNS = [("events_scanner", "scanner hits"), ("events_wallet", "wallet_follow"), ("events_hyp", "hyp events"),
           ("ledger_promoted", "ledger promoted"), ("new_hypotheses", "new hyps"), ("explorations", "explores"),
           ("confirm_attempts", "confirm tries"), ("confirmed", "confirmed"), ("pilot_lane", "pilot lane"),
           ("gate_runs", "gate runs"),
           ("to_paper", "-> paper"), ("to_live", "-> live"), ("agent_runs", "agent runs"),
           ("agent_cost_c", "agent $ (cents)")]


def render(f: dict) -> str:
    lines = ["# Discovery funnel", "",
             f"_updated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC; counts only (no hidden outcomes)._", "",
             "| week | " + " | ".join(c[1] for c in COLUMNS) + " |",
             "|---|" + "---|" * len(COLUMNS)]
    for w, v in f["weeks"].items():
        lines.append(f"| {w} | " + " | ".join(str(v.get(c[0], 0)) for c in COLUMNS) + " |")
    lines += ["", f"- hypotheses explored (all time): {f['hypotheses_total']}; confirmation attempts: "
                  f"{f['confirm_attempts_total']}; confirmed: {f['confirmed_total']}; pilot lane only: "
                  f"{f.get('pilot_lane_total', 0)} (expected false pilot-lane passes <= "
                  f"{f.get('pilot_lane_attempts', 0) / 10:.1f}: attempts that missed the strict bar / 10)"
              + (f"; fixed-bar attempts (e >= {f['fixed_bar']:.3g}, since 2026-12-15): {f['fixed_attempts']} "
                 f"(expected false passes <= {f['fixed_attempts'] / f['fixed_bar']:.2f})" if f.get("fixed_bar") else ""),
              f"- new hypotheses per agent run (last weeks): "
              f"{'n/a' if f.get('hypotheses_per_run') is None else round(f['hypotheses_per_run'], 1)}",
              f"- median days from first exploration to confirmation: "
              f"{'n/a' if f['median_days_to_confirm'] is None else round(f['median_days_to_confirm'], 1)}"]
    if f["families"]:
        lines += ["- confirmation hit rate by family: " + ", ".join(
            f"{k} {p}/{n}" for k, (n, p) in sorted(f["families"].items()))]
    fw = f.get("forward") or {}
    if fw:
        mk = fw.get("markouts_by_horizon") or {}
        lines += ["", "## Forward evidence (counts only)", "",
                  f"- forward ledger markouts resolved: {sum(mk.values())} ("
                  + ", ".join(f"{h}m {n}" for h, n in sorted(mk.items())) + ")",
                  "- paper: " + (", ".join(f"{p['strategy']} {p['days']}d / {p['rebalances']} rebalances"
                                           for p in fw.get("paper") or []) or "none"),
                  "- event bots (paper): " + (", ".join(f"{k} closed {v['closed']} / open {v['open']} / skipped "
                                                        f"{v['skipped']}" for k, v in sorted(
                                                            (fw.get("event_bots") or {}).items())) or "none")]
    return "\n".join(lines) + "\n"


def write_funnel(root: Path = PROJECT_ROOT) -> Path:
    out = root / "reports" / "funnel.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(funnel(root)), encoding="utf-8")
    return out
