"""The live account by renewal (human decision 2026-12-29, 「更新制」): having passed the forward demo once is no promise
for good. A live version goes on running on the forward demo, and every `renew_every_days` business days since it went
live the last `renew_weeks` weeks there are added up. Below 0 it leaves the real account for the bench: its demo goes
on, and it is looked at on the same days. Above 0 again the human is asked whether it goes back (本番に戻す), without a
new gate. The machine takes out, only a human puts in.

What it is worth (wiki/fx_gold/prereg_20261229_quick_rotation.md): an insurance against edges that end, no extra
profit. Every other way off the live account (live.decide_live, the trial, a human) stays as it was and is final.

A look is read off the demo's trades that closed before its day, once the forward host has run on that day: the EA logs
a trade that closed while its terminal was down only after its next start. One that fell on a day without the PC is made
up for. Its record in forward_events carries that day (`look`):

  live_renewed   it stays on the live account        live_benched   it left for the bench
  bench_ready    above 0 on the bench: asked         bench_waits    not above 0 on the bench: no question (any more)
"""
from __future__ import annotations

import json
from datetime import date, timedelta

import pandas as pd

from .registry import GoldRegistry

LOOKS = ("live_renewed", "live_benched", "bench_ready", "bench_waits")
ON_BENCH = ("bench", "bench ready")               # statuses of GoldRegistry.status
WHY = "定期点検で、"                              # how the reason of a stop by a look begins


def look_days(entered: date, today: date, every: int) -> tuple[date | None, date]:
    """(the newest look day up to today, None before the first; the one after it): every `every` business days from the
    server day the version went live."""
    from .tester import weekdays

    n = len(weekdays(entered, today))                       # business days before today
    past = n // every * every
    day = _nth(entered, past) if past else None
    if day is not None and day > today:                     # today is a weekend: the look is on Monday
        past -= every
        day = _nth(entered, past) if past else None
    return day, _nth(entered, past + every)


def _nth(start: date, n: int) -> date:
    """The business day before which n business days since start lie."""
    from .tester import weekdays

    days = weekdays(start, start + timedelta(days=2 * n + 14))
    return days[n]


def demo_sum(demo: pd.DataFrame, before: date, lv: dict) -> dict:
    """{weeks, closes, r} of one version's demo trades (with a known risk) over the weeks before a day: `renew_weeks`,
    and `renew_long_weeks` when those hold fewer than `renew_min_closes` closes."""
    out = {"weeks": 0, "closes": 0, "r": 0.0}
    for weeks in (int(lv["renew_weeks"]), int(lv["renew_long_weeks"])):
        end = pd.Timestamp(before)
        t = demo[(demo["close_time"] < end) & (demo["close_time"] >= end - pd.Timedelta(weeks=weeks))] \
            if len(demo) else demo
        out = {"weeks": weeks, "closes": int(len(t)), "r": float(t["r"].sum()) if len(t) else 0.0}
        if out["closes"] >= int(lv["renew_min_closes"]):
            break
    return out


def sum_text(s: dict) -> str:
    return f"デモの直近 {s['weeks']} 週が {s['r']:+.1f}R（決済 {s['closes']} 回）"


def went_live(events: list) -> float | None:
    """When the version last went live (UTC s); None: never."""
    return next((float(e["ts"]) for e in reversed(events) if e["event"] == "live_entered"), None)


def open_look(events: list, today: date, g: dict) -> date | None:
    """The newest look day that has no record yet."""
    from .forward import server_date

    ts = went_live(events)
    day = None if ts is None else look_days(server_date(ts, g["server_time"]), today, int(g["live"]["renew_every_days"]))[0]
    done = {json.loads(e["detail_json"] or "{}").get("look") for e in events if e["event"] in LOOKS}
    return None if day is None or day.isoformat() in done else day


def look(events: list, demo: pd.DataFrame, today: date, g: dict, read_to: date | None) -> dict | None:
    """The version's looks: {day, due, next, weeks, closes, r, enough}. day: the newest look day (None before the
    first), due: it has no record yet and can be made now. read_to: the newest day on which the forward host was
    seen at work (forward.demo_read_to), None while it is down; the figures are those of that look when it is due, else of now. events: its
    forward_events; demo: its own trades on the forward demo that count. None: it never went live."""
    from .forward import server_date

    lv, ts = g["live"], went_live(events)
    if ts is None:
        return None
    day, after = look_days(server_date(ts, g["server_time"]), today, int(lv["renew_every_days"]))
    # a version that went live made trades on the demo first: a log without one was not read, and says nothing
    due = open_look(events, today, g) is not None and len(demo) > 0 and read_to is not None and read_to >= day
    s = demo_sum(demo, day if due else today + timedelta(days=1), lv)
    return {"day": day, "due": due, "next": after, **s, "enough": s["closes"] >= int(lv["renew_min_closes"])}


def verdict(x: dict | None) -> str | None:
    """Why the look sends a live version to the bench; None: it stays, or there is no look now. Too few closes even in
    the longer time say nothing: it stays, under the other limits."""
    if x is None or not x["due"] or not x["enough"] or x["r"] >= 0:
        return None
    return f"{WHY}{sum_text(x)}でした"


def _record(reg: GoldRegistry, name: str, version: str, event: str, x: dict, why: str) -> str:
    reg.forward_event(name, version, event, {"why": why, "look": x["day"].isoformat(), "next": x["next"].isoformat(),
                                             **{k: x[k] for k in ("weeks", "closes", "r")}})
    return f"{name} v{version}: {event} ({why})"


def keep(reg: GoldRegistry, row: dict) -> str | None:
    """Record the look that a live version (a row of live.judge_live) passed."""
    x = row["renewal"]
    if x is None or not x["due"]:
        return None
    why = sum_text(x) if x["enough"] else f"決済が {x['closes']} 回だけなので、判定せずに続けます"
    return _record(reg, row["name"], row["version"], "live_renewed", x, why)


def bench(reg: GoldRegistry, row: dict) -> str:
    """Record that a live version left for the bench at this look."""
    return _record(reg, row["name"], row["version"], "live_benched", row["renewal"], row["why"])


def stopped_by_look(rows: list[dict], stops: list[dict]) -> None:
    """The ops service stops a version within minutes, the worker records the look later. When the figures have changed
    in between (a trade was excluded, a late row), the stop decides: recorded as staying, the version would be live but
    stopped for good. rows: live.judge_live's, changed in place; stops: of the control file."""
    why = {int(s["magic"]): s["why"] for s in stops if str(s.get("why") or "").startswith(WHY)}
    for r in rows:
        if r["why"] is None and r["renewal"] and r["renewal"]["due"] and r["magic"] in why:
            r["why"], r["bench"] = why[r["magic"]], True


def judge_bench(reg: GoldRegistry, demo: pd.DataFrame, today: date, g: dict, read_to: date | None) -> list[str]:
    """The looks at the versions on the bench. demo: the forward demo's trades that count. One that never came back in
    `gold.forward.max_days` leaves the demo, like a version that never became a candidate."""
    from .forward import server_date
    from .live import known_risk

    out, longest = [], int(g["forward"]["max_days"])
    for magic, (name, version) in sorted(reg.slots().items()):
        if reg.status(name, version) not in ON_BENCH:
            continue
        events = reg.forward_events(name, version)
        mine = known_risk(demo[demo["magic"].astype("int64") == magic]) if len(demo) else demo
        x = look(events, mine, today, g, read_to)
        if x is None or not x["due"]:
            continue
        since = next(e["ts"] for e in reversed(events) if e["event"] == "live_benched")
        good = x["enough"] and x["r"] > 0
        if not good and (today - server_date(float(since), g["server_time"])).days >= longest:
            why = f"控えに回って {longest} 日たっても、本番に戻りませんでした（{sum_text(x)}）"
            reg.forward_event(name, version, "removed", {"why": why})
            out.append(f"{name} v{version}: removed ({why})")
            continue
        out.append(_record(reg, name, version, "bench_ready" if good else "bench_waits", x, sum_text(x)))
    return out
