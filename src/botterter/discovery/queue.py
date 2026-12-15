"""Confirmation queue (2026-12-09, external review round 2): which hypotheses may spend a confirmation, decided by
a fixed rule instead of the research agent's judgement.

Every confirmation raises the e-LOND bar for all later ones (attempt #1 needs e >= ~36, #5 ~500, #10 ~1500), so only
hypotheses that explored strongly AT THEIR PRE-REGISTERED (horizon, side) qualify. The rule is the one the research
prompt already used (config/settings.yaml `discovery.queue`, never looser):

  event   t_day >= 3, mean net >= +5 bps, median net > 0, every year positive, >= 55 % of coins positive,
          >= 300 events on >= 20 coins (FAMILY listing_event: >= 50 events on >= 15 coins, notices are rare);
          horizons >= 1 h also need same-age excess t >= 3 (2026-12-15, human decision: the raw net t alone lets
          alt bleed qualify; rows explored before the excess existed must be explored again)
  cross   t_day >= 3, mean and median net > 0, Sharpe >= 1, every year positive, >= 100 periods with >= 10 names,
          both legs positive (not one leg alone)
  REGIME  "every year positive" becomes "every year since REGIME['since'] positive" (human decision 2026-12-09)
  blocked names in `discovery.queue.blocked` (leads dropped for a reason the numbers do not show, e.g. a placebo
          that does as well) are never eligible, whatever a new version explores to.
  held    names in `discovery.queue.held` (2026-12-12): a human decided not to spend a confirmation on them for now.
          A string reason, or {reason, until, gate}. Listed with their numbers, never eligible, not dropped. Past
          `until`: "held (expired)" until a human decides. gate: true -> "gate-direct" (below).
  gate-direct  (2026-12-12, review round 3) the rule passes but explore e < `discovery.queue.gate_below_e` (the
          pilot-lane bar), or a human held it with gate: true. A confirmation would almost surely fail and raise every
          later bar, so the hypothesis goes to the strategy gate instead (unconfirmed). Never eligible.
  gated   a strategy file says `hypothesis: <name> gate-direct`: the gate has seen the newest data of this idea, so
          it can no longer be confirmed cleanly. Never eligible.

Only the latest full-universe exploration of the file's CURRENT version counts. Files without CONFIRM (written
before pre-registration became mandatory) are listed with their best explored row marked post hoc: to be confirmed
they need a new version that pre-registers it, explored again.
`botterter screen --queue` prints the ranking and writes reports/confirm_queue.md; `--confirm-next` confirms the top
eligible entry. With `discovery.queue.enforce`, `--confirm` refuses anything that is not eligible.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from ..config import PROJECT_ROOT, Settings, load_settings
from .screen import (Hypothesis, HypothesisLedger, confirm_fixed_e, load_hypothesis, mechanism_problems,
                     regime_problems)

DEFAULTS = {
    "event": {"t_day": 3.0, "mean_net_bps": 5.0, "coins_pos": 0.55, "events": 300, "coins": 20, "t_excess": 3.0},
    "rare_event": {"events": 50, "coins": 15},
    "rare_families": ["listing_event"],
    "cross": {"t_day": 3.0, "sharpe": 1.0, "periods": 100, "names": 10},
}


@dataclass
class QueueItem:
    name: str
    version: str
    kind: str
    family: str
    horizon: int | None
    side: str | None
    pre_registered: bool
    post_hoc: bool                      # the (horizon, side) was chosen after some exploration was seen
    row: dict | None = None
    eligible: bool = False
    reasons: list[str] = field(default_factory=list)
    status: str = ""                    # eligible | ineligible | not explored | not pre-registered | confirmed

    @property
    def e(self) -> float:
        return float((self.row or {}).get("e") or 0.0)

    @property
    def t(self) -> float:
        v = (self.row or {}).get("t_day")
        return float(v) if v is not None and not _nan(v) else float("-inf")


def _nan(v) -> bool:
    try:
        return math.isnan(float(v))
    except (TypeError, ValueError):
        return True


def _cfg(s: Settings) -> dict:
    q = dict(DEFAULTS)
    for k, v in (s.get("discovery.queue", {}) or {}).items():
        q[k] = {**q[k], **v} if isinstance(q.get(k), dict) and isinstance(v, dict) else v
    return q


def _years_ok(row: dict, regime: dict | None) -> tuple[bool, str]:
    by_year = row.get("by_year")
    if regime:
        if not by_year:
            return False, "REGIME needs per-year results: explore this version again"
        y0 = pd.Timestamp(str(regime["since"])).year
        ys = {int(y): float(v) for y, v in by_year.items() if int(y) >= y0}
        if not ys:
            return False, f"no explored year since the regime start ({y0})"
        bad = [y for y, v in ys.items() if v <= 0]
        return (not bad), (f"regime years {sorted(ys)} positive" if not bad else f"regime year(s) {bad} not positive")
    a, b = str(row.get("years_pos", "0/0")).split("/")
    return a == b and int(b) > 0, f"years positive {a}/{b}"


def check_row(row: dict, kind: str, family: str, regime: dict | None, q: dict) -> list[str]:
    """Reasons the row fails the rule (empty = passes)."""
    bad = []

    def need(ok: bool, msg: str):
        if not ok:
            bad.append(msg)

    t = row.get("t_day")
    need(not _nan(t) and float(t) >= q[kind]["t_day"], f"t_day {float(t or 0):+.2f} < {q[kind]['t_day']}")
    ok, msg = _years_ok(row, regime)
    need(ok, msg)
    need(float(row.get("median_net") or 0) > 0, f"median net {float(row.get('median_net') or 0):+.1f} bps <= 0")
    if kind == "event":
        ev = q["event"] if family not in q["rare_families"] else {**q["event"], **q["rare_event"]}
        need(float(row.get("mean_net") or 0) >= ev["mean_net_bps"],
             f"mean net {float(row.get('mean_net') or 0):+.1f} bps < {ev['mean_net_bps']}")
        need(int(row.get("events") or 0) >= ev["events"], f"{int(row.get('events') or 0)} events < {ev['events']}")
        need(int(row.get("coins") or 0) >= ev["coins"], f"{int(row.get('coins') or 0)} coins < {ev['coins']}")
        if int(row.get("horizon") or 60) >= 60:     # the screen measures the excess only from 1 h on
            tx = row.get("t_excess")
            if _nan(tx):
                bad.append("no same-age excess t (explore this version again)")
            else:
                need(float(tx) >= ev["t_excess"], f"same-age excess t {float(tx):+.2f} < {ev['t_excess']}")
        cp = row.get("coins_pos")
        if not _nan(cp):                # n/a when no coin has >= 5 events (rare notices)
            need(float(cp) >= ev["coins_pos"], f"coins positive {float(cp):.0%} < {ev['coins_pos']:.0%}")
    else:
        c = q["cross"]
        need(float(row.get("mean_net") or 0) > 0, f"mean net {float(row.get('mean_net') or 0):+.1f} bps <= 0")
        sh = row.get("sharpe")
        need(not _nan(sh) and float(sh) >= c["sharpe"], f"Sharpe {float(sh or 0):+.2f} < {c['sharpe']}")
        need(int(row.get("events") or 0) >= c["periods"], f"{int(row.get('events') or 0)} periods < {c['periods']}")
        need(int(row.get("coins") or 0) >= c["names"], f"{int(row.get('coins') or 0)} names < {c['names']}")
        need(float(row.get("long_bps") or 0) > 0 and float(row.get("short_bps") or 0) > 0,
             f"one leg alone (long {float(row.get('long_bps') or 0):+.1f}, "
             f"short {float(row.get('short_bps') or 0):+.1f} bps)")
    return bad


def assess(hyp: Hypothesis, led: HypothesisLedger, s: Settings | None = None, gated: dict | None = None,
           now: datetime | None = None) -> QueueItem:
    s = s or load_settings()
    gated = gated if gated is not None else {}
    q = _cfg(s)
    mod = hyp.module
    kind = getattr(mod, "KIND", "event")
    spec = getattr(mod, "CONFIRM", None)
    pre = isinstance(spec, dict) and spec.get("side") in ("follow", "fade")
    regime = getattr(mod, "REGIME", None)
    item = QueueItem(hyp.name, hyp.version, kind, mod.FAMILY, int(spec["horizon"]) if pre else None,
                     spec.get("side") if pre else None, pre, led.other_versions_explored(hyp.name, hyp.version) > 0)
    if led.confirmed_before(hyp.name, hyp.version):
        item.status, item.reasons = "confirmed", ["this version was already confirmed"]
        return item
    blocked = (q.get("blocked") or {}).get(hyp.name)
    if blocked:                         # a lead dropped for a reason the numbers do not show (human-curated)
        item.status, item.reasons = "blocked", [f"dropped: {blocked}"]
        return item
    got = led.latest_explore(hyp.name, hyp.version)
    table = (got[1].get("table") or []) if got else []
    if pre:
        item.row = next((r for r in table if int(r.get("horizon", -1)) == item.horizon
                         and r.get("side") == item.side), None)
    elif table:
        item.row = max(table, key=lambda r: float(r.get("e") or 0))
        item.horizon, item.side, item.post_hoc = int(item.row["horizon"]), item.row["side"], True
    if not got:
        item.status, item.reasons = "not explored", ["the current version has no full-universe exploration"]
        return item
    if item.row is None:
        item.status, item.reasons = "ineligible", ["no events at the pre-registered (horizon, side)"]
        return item
    reasons = check_row(item.row, kind, mod.FAMILY, regime if isinstance(regime, dict) else None, q)
    if not pre:
        reasons.insert(0, "CONFIRM not pre-registered (shown: best explored row, post hoc)")
    reasons += mechanism_problems(mod) + regime_problems(mod)
    if hyp.name in gated:               # a strategy already took it to the gate: no clean confirmation is left
        item.status = "gated"
        item.reasons = [f"sent to the gate as strategy {gated[hyp.name]} (unconfirmed): never confirmed"] + reasons
        return item
    held = (q.get("held") or {}).get(hyp.name)
    if held:                            # a human decision (2026-12-12)
        h = held if isinstance(held, dict) else {"reason": str(held)}
        until = h.get("until")
        if h.get("gate"):
            item.status = "gate-direct"
            item.reasons = [f"human: write one strategy and gate it, no confirmation: {h.get('reason', '')}"] + reasons
        elif until and pd.Timestamp(str(until), tz="UTC") < pd.Timestamp(now or datetime.now(timezone.utc)):
            item.status = "held (expired)"
            item.reasons = [f"hold expired {until}: a human decides (gate, drop or extend): {h.get('reason', '')}"]
            item.reasons += reasons
        else:
            item.status = "held"
            item.reasons = [f"held by human{f' until {until}' if until else ''}: {h.get('reason', '')}"] + reasons
        return item
    gate_e = q.get("gate_below_e")
    if not reasons and gate_e is not None and item.e < float(gate_e):
        item.status = "gate-direct"
        item.reasons = [f"explore e {item.e:.3g} < {float(gate_e):g}: a confirmation would almost surely fail; "
                        "write one strategy and gate it instead (unconfirmed)"]
        return item
    item.reasons = reasons
    item.eligible = not reasons
    item.status = "eligible" if item.eligible else ("not pre-registered" if not pre else "ineligible")
    return item


def gated_hypotheses(root: Path = PROJECT_ROOT) -> dict[str, str]:
    """{hypothesis: strategy} for strategy files that declare `hypothesis: <name> gate-direct` in their source."""
    out = {}
    for f in sorted((root / "strategies").glob("*.py")):
        try:
            text = f.read_text(encoding="utf-8")
        except OSError:
            continue
        for m in re.finditer(r"hypothesis:\s*([A-Za-z0-9_]+)\s+gate-direct", text):
            out.setdefault(m.group(1), f.stem)
    return out


def build_queue(root: Path = PROJECT_ROOT, led: HypothesisLedger | None = None,
                s: Settings | None = None, now: datetime | None = None) -> list[QueueItem]:
    led = led or HypothesisLedger()
    s = s or load_settings(root)
    gated = gated_hypotheses(root)
    items = []
    for f in sorted((root / "hypotheses").glob("*.py")):
        if f.name.startswith("_"):
            continue
        try:
            items.append(assess(load_hypothesis(f, root), led, s, gated, now))
        except Exception as e:                       # a broken file is listed, never confirmed
            items.append(QueueItem(f.stem, "?", "?", "?", None, None, False, False, status="ineligible",
                                   reasons=[f"cannot load: {type(e).__name__}: {e}"[:200]]))
    order = {"eligible": 0, "gate-direct": 1, "held (expired)": 2, "held": 3, "gated": 4, "ineligible": 5,
             "not pre-registered": 6, "not explored": 7, "blocked": 8, "confirmed": 9}
    items.sort(key=lambda i: (order.get(i.status, 9), -i.e, -i.t))
    return items


def render(items: list[QueueItem], next_threshold: tuple[int, float] | None = None) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    n_ok = sum(i.eligible for i in items)
    lines = [f"# Confirmation queue ({now})", "",
             f"{n_ok} eligible of {len(items)} hypothesis files. Eligible entries are confirmed top first "
             "(`botterter screen --confirm-next`); nothing else may spend a confirmation.",
             "`gate-direct` entries are never confirmed: implement one as a strategy (docstring line "
             "`hypothesis: <name> gate-direct (unconfirmed)`) and gate it. `held (expired)` waits for a human."]
    if next_threshold:
        lines.append(f"Next confirmation is attempt #{next_threshold[0]}: it needs e >= {next_threshold[1]:.3g}.")
    lines += ["", "| # | hypothesis | status | horizon / side | explore e | t_day | mean / median net bps | years | "
              "why not |", "|---|---|---|---|---|---|---|---|---|"]
    for k, i in enumerate(items, 1):
        r = i.row or {}
        hs = f"{i.horizon}m {i.side}" if i.horizon else "-"
        if i.post_hoc and i.horizon:
            hs += " (post hoc)"
        lines.append(f"| {k} | {i.name} | {i.status} | {hs} | {i.e:.3g} | "
                     f"{'' if math.isinf(i.t) else f'{i.t:+.2f}'} | "
                     f"{float(r.get('mean_net') or 0):+.0f} / {float(r.get('median_net') or 0):+.0f} | "
                     f"{r.get('years_pos', '-')} | {'; '.join(i.reasons)[:220]} |")
    return "\n".join(lines) + "\n"


def write_queue(root: Path = PROJECT_ROOT, led: HypothesisLedger | None = None) -> tuple[list[QueueItem], Path]:
    led = led or HypothesisLedger()
    s = load_settings(root)
    items = build_queue(root, led, s)
    out = root / "reports" / "confirm_queue.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(items, led.next_threshold(float(s.get("discovery.screen_alpha", 0.10)),
                                                    confirm_fixed_e(root))),
                   encoding="utf-8")
    return items, out
