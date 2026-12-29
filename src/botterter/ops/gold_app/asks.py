"""What the app shows beside the questions for the human: the figures that a promotion is weighed by, the independent
review, the name of an automatic fix, and what was decided but still has to be done at the PC."""
from __future__ import annotations

import json
import logging
import time
from datetime import datetime
from pathlib import Path

from ...agent import fixer
from ...agent.report import JST
from ...fx.gold import forward as F
from ...fx.gold import live as L
from ...fx.gold import old_years
from ...fx.gold.registry import GoldRegistry
from ...fx.gold.settings import load_gold_limits
from ..autofix_watch import APP_DOMAINS, DOMAIN_JA

log = logging.getLogger(__name__)
VERDICT_JA = {"ok": "指摘なし", "concern": "懸念あり", "reject": "却下", "error": "読み取れず"}
# nobody noted before this day what was done, so what was decided earlier is not listed (2026-12-26, JST)
WORK_FROM = datetime(2026, 12, 25, tzinfo=JST).timestamp()


def review(base: Path, name: str, version: str) -> dict | None:
    """The last independent review of a version (agent/review.py: another AI looks for what is wrong with it)."""
    of = [r for r in fixer._read_jsonl(base / "state" / "reviews.jsonl")            # it passes over a broken line
          if r.get("domain") == "gold" and r.get("name") == f"{name}@{version}"]
    if not of:
        return None
    r = of[-1]
    return {"verdict": r.get("verdict"), "verdict_ja": VERDICT_JA.get(r.get("verdict"), "読み取れず"),
            "summary": r.get("summary") or "", "ts": r.get("started"),
            "issues": [{k: str(i.get(k) or "") for k in ("severity", "title", "evidence")}
                       for i in r.get("issues") or [] if isinstance(i, dict)]}


def years_before(reg: GoldRegistry, name: str, version: str) -> str | None:
    """How a version that passed did in 2018 to 2023, in words; None: it has no such test and gets none."""
    r = reg.gate_result(name, version)
    if r is None or not r["passed"]:
        return None
    fig = old_years.of(reg, name, version)
    if fig is None and reg.status(name, version) not in (*F.ACTIVE, "waiting"):
        return None
    return old_years.text_ja(fig).strip()


def promotion(reg: GoldRegistry, g: dict, root: Path | None, name: str, version: str) -> dict | None:
    """What a promotion would mean at this moment, worked out like the post that asks for it (gold_watch._live_fit_text,
    _same_trades_text). reg: the real books, also in a rehearsal, as for the decision itself. None: not measured; the
    question can be answered without it."""
    try:
        limits, t = load_gold_limits(root), F.host_trades(g)
        balance = float((L.live_status(g) or {}).get("balance") or 0) or float(g["tester"]["deposit"])
        slots = reg.slots()
        magic = {nv: m for m, nv in slots.items()}.get((name, version))
        return {"fit": L.live_fit(t[t["magic"] == magic] if len(t) else t, balance, limits), "balance": balance,
                "per_trade_pct": float(limits["risk_per_trade_pct"]), "max": int(g["live"]["max_modules"]),
                "live": sum(reg.status(*nv) in L.LIVE_STATUSES for nv in slots.values()),
                "same": [{**s, "live": s["status"] in L.LIVE_STATUSES} for s in
                         F.same_as(reg, g, name, version, ("candidate", *L.LIVE_STATUSES))]}
    except Exception:                   # noqa: BLE001 - as in the post
        log.exception("gold app: a promotion was not measured")
        return None


def lane_ja(domains: list[str] | None) -> str | None:
    """Whose research a question comes from, where it is not (only) GOLD's own."""
    other = [DOMAIN_JA[d] for d in domains or [] if d in APP_DOMAINS and d != "gold"]
    return "・".join(other) or None


def fix_title(base: Path, fid: str, pin: dict) -> str:
    """An automatic fix by its day and what it repairs: the number says nothing, and the time in it is UTC."""
    ts = pin.get("posted_at")
    at = datetime.fromtimestamp(ts, JST) if ts else None
    day = f"{at.month}/{at.day} の自動修正" if at else "自動修正"
    found = [p for p in fixer._read_jsonl(base / "state" / "autofix" / "proposals.jsonl") if p.get("id") == fid]
    done = [str(i["title"]) for i in (found[-1].get("items") or [] if found else [])
            if i.get("kind") == "bug" and i.get("fixed") and i.get("title")]
    if not done:
        return day
    return f"{day}「{done[0]}」" + (f"ほか {len(done) - 1} 件" if len(done) > 1 else "")


# ------------------------------------------------------------------ PC での作業待ち
def _work(base: Path) -> list[dict]:
    """Answers and proposals that somebody at the PC has to look at, done or not: {kind, key, title, text, ts, lane};
    lane: whose research asked, where it was not GOLD's."""
    folder = base / "state" / "autofix"
    out = [{"kind": "decision", "key": f"decision/{k}", "title": fixer.decision_stem(v), "text": f"答え: {v['answer']}",
            "ts": float(v.get("closed_at") or 0), "lane": lane_ja(v.get("domains"))}
           for k, v in fixer.load_decisions(folder / "decisions.json")["items"].items()
           if not APP_DOMAINS.isdisjoint(v.get("domains") or []) and v.get("status") == "resolved" and v.get("answer")]
    for p in fixer._read_jsonl(folder / "proposals.jsonl"):
        if p.get("domain") in APP_DOMAINS:
            out += [{"kind": "proposal", "key": f"{p['id']}:{n}", "title": str(i.get("title") or ""),
                     "text": str(i.get("summary") or ""), "ts": float(p.get("finished") or p.get("started") or 0),
                     "lane": lane_ja([p["domain"]])}
                    for n, i in enumerate(p.get("items") or [], 1) if i.get("kind") == "protected"]
    return out


def waiting_work(base: Path) -> list[dict]:
    """What still waits for work at the PC, the newest first. Whether an answer needs any, the code cannot tell: a
    session at the PC closes it (`botterter fx gold done <key>`). An answer that was changed later is open again."""
    done = {}
    for o in fixer._read_jsonl(base / "state" / "autofix" / "outcomes.jsonl"):
        if o.get("type") == "done":
            done[o.get("key")] = max(float(o.get("ts") or 0), done.get(o.get("key"), 0.0))
    return sorted((w for w in _work(base) if w["ts"] >= WORK_FROM and done.get(w["key"], 0.0) <= w["ts"]),
                  key=lambda w: -w["ts"])


def close_work(base: Path, key: str, now_s: float | None = None) -> str:
    """Note that the work is done, or that none was needed. outcomes.jsonl is read by type: others pass over it."""
    keys = [w["key"] for w in waiting_work(base)]
    if key not in keys:
        return f"{key} is not waiting" + (f" (waiting: {', '.join(keys)})" if keys else " (nothing is)")
    with (base / "state" / "autofix" / "outcomes.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": time.time() if now_s is None else now_s, "type": "done", "key": key}) + "\n")
    return f"done: {key}"
