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
    conf = _rows(st / "hypotheses.sqlite", "select ts, name, passed from confirmations order by seq")
    days_to_confirm = []
    for ts, name, passed in conf:
        if ts >= since:
            per[_week(ts)]["confirm_attempts"] += 1
            per[_week(ts)]["confirmed"] += int(bool(passed))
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
            "confirmed_total": sum(int(bool(p)) for _, _, p in conf)}


COLUMNS = [("events_scanner", "scanner hits"), ("events_wallet", "wallet_follow"), ("events_hyp", "hyp events"),
           ("ledger_promoted", "ledger promoted"), ("new_hypotheses", "new hyps"), ("explorations", "explores"),
           ("confirm_attempts", "confirm tries"), ("confirmed", "confirmed"), ("gate_runs", "gate runs"),
           ("to_paper", "-> paper"), ("to_live", "-> live")]


def render(f: dict) -> str:
    lines = ["# Discovery funnel", "",
             f"_updated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC; counts only (no hidden outcomes)._", "",
             "| week | " + " | ".join(c[1] for c in COLUMNS) + " |",
             "|---|" + "---|" * len(COLUMNS)]
    for w, v in f["weeks"].items():
        lines.append(f"| {w} | " + " | ".join(str(v.get(c[0], 0)) for c in COLUMNS) + " |")
    lines += ["", f"- hypotheses explored (all time): {f['hypotheses_total']}; confirmation attempts: "
                  f"{f['confirm_attempts_total']}; confirmed: {f['confirmed_total']}",
              f"- median days from first exploration to confirmation: "
              f"{'n/a' if f['median_days_to_confirm'] is None else round(f['median_days_to_confirm'], 1)}"]
    if f["families"]:
        lines += ["- confirmation hit rate by family: " + ", ".join(
            f"{k} {p}/{n}" for k, (n, p) in sorted(f["families"].items()))]
    return "\n".join(lines) + "\n"


def write_funnel(root: Path = PROJECT_ROOT) -> Path:
    out = root / "reports" / "funnel.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(funnel(root)), encoding="utf-8")
    return out
