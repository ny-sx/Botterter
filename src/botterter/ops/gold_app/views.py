"""What each screen of the GOLD app shows, as JSON (human decision 2026-12-25).

Read from the lane's own records, with the functions behind the Discord posts, so that both always say the same.
Nothing in here writes or decides, and no terminal is asked. The result of a strategy on the forward demo is that of
now, from the host's own log like the total above it (2026-12-29, human request; before: of the morning's evaluation,
so the same screen had figures of two times); its business days, its t and the decision stay those of the morning.
Everything blocks: server.py calls it in a thread.

Times go out as UTC seconds (the pages show Japan time), days as the server's days (ISO). Texts keep their Markdown."""
from __future__ import annotations

import json
import re
import sqlite3
import time
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from ...agent import fixer
from ...agent.report import GOLD_STATUS_JA, daily_report_path, warnings_ja
from ...fx.gold import comments
from ...fx.gold import control as C
from ...fx.gold import forward as F
from ...fx.gold import live as L
from ...fx.gold import rehearse as RH
from ...fx.gold import short
from ...fx.gold.excluded import EVENT as EXCLUDED
from ...fx.gold.excluded import excluded_positions, without
from ...fx.gold.mql import LintError, parse_header
from ...fx.gold.registry import GoldRegistry
from ...fx.gold.renewal import ON_BENCH
from ...fx.gold.settings import load_gold_limits, paths
from ...fx.gold.summaries import FAMILY_JA, summary_line, written_details
from ...fx.gold.tester import trade_stats, weekdays
from .. import gold_faults as GF
from .. import gold_live_report as LR
from .. import gold_panel as P
from .. import gold_report as GR
from ..autofix_watch import APP_DOMAINS, AutofixStore
from . import asks, lanes, schedule

# フォワード: what the demo has to show something about. Live versions run on there too, to compare the fills
# (forward.ACTIVE), but the human looks for them in 戦略 (2026-12-25)
ON_DEMO = (("candidate", "本番候補（答えを待っています）", ("candidate",)),
           ("bench", "本番の控え（デモで点検中）", ON_BENCH), ("forward", "デモで確認中", ("forward",)),
           ("waiting", "デモの空き待ち", ("waiting",)))
# 戦略: how far a strategy has come, the furthest first: key, name of the filter, title, statuses (others: the last)
STAGES = (("live", "本番", "本番で稼働中", ("live", "approved")),
          ("bench", "控え", "本番の控え（デモで点検中）", ON_BENCH),
          ("candidate", "候補", "本番候補（答えを待っています）", ("candidate",)),
          ("forward", "フォワード", "フォワード（デモで確認中）", ("forward",)),
          ("next", "待ち", "ゲート・デモの空き待ち", ("waiting", "gate queued", "gate running", "gate manual")),
          ("test", "テスト", "探索テストだけ", ("not gated",)),
          ("out", "終了", "不合格・終了", ("gate failed", "gate returned", "removed", "retired", "declined",
                                            "tainted")))
TEST = [key for key, *_ in STAGES].index("test")
# what P.states says, by its icon: how serious it is
LEVEL = {"🛑": "stop", "⛔": "stop", "⚠": "fault", "⏸": "hold", "⏳": "hold", "💤": "rest", "ℹ": "info"}
MAX_TRADES = 300                # in one list
MAX_TESTS = 300
ANSWERED = ("approved", "live", "bench", "retired", "declined", "removed", "tainted")  # its question is over
AGENDA_H = 7 * 24
ASKED = ("candidate", "bench ready")               # a question about it waits for the human
EVENT_JA = {"entered": "デモに組み込み", "alarm": "本番候補の条件を満たした", "removed": "デモから外した",
            "live_entered": "本番に組み込み", "live_trial_passed": "本番の試用期間を終えた", "live_retired": "本番から外した",
            "live_renewed": "定期点検で本番を続けた", "live_benched": "本番から外して控えに回した",
            "bench_ready": "控えの点検でプラスに戻った", "bench_waits": "控えの点検（まだ戻れない）",
            EXCLUDED: "強制決済した取引を、フォワードの集計から外した"}


def _load(text: str | None) -> dict:
    return json.loads(text or "{}")


def _lines(p: Path) -> list[dict]:
    try:
        return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
    except FileNotFoundError:
        return []


def _when(run: sqlite3.Row) -> float | None:
    """The time of a tester run: one that was cut off has no end, and an older one of these no start either."""
    return run["finished"] or run["started"]


def _seconds(t: pd.Timestamp) -> float:
    """A time of the trade logs (server clock) as seconds of that clock."""
    return (t - pd.Timestamp(0)).total_seconds()


def _by_day(t: pd.DataFrame) -> list[list]:
    """The running total (JPY and R) after each day with a close: [day, JPY, R]."""
    d = t.groupby(t["close_time"].dt.strftime("%Y-%m-%d"))[["net", "r"]].sum().cumsum()
    return [[day, round(float(x.net), 2), round(float(x.r), 3)] for day, x in d.iterrows()]


def _groups(stats: dict, key: str) -> list[dict]:
    return [{"key": str(k), "trades": v["trades"], "net": v["net"], "r": v["r"]} for k, v in stats[key].items()]


def lead(text: str) -> str:
    """The first thing a 日報 says about its work: the first line of 今日の流れ, without Markdown."""
    m = re.search(r"^#+\s*今日の流れ\s*$", text, re.M)
    for line in (text[m.end():] if m else text).splitlines():
        line = re.sub(r"^\s*(?:[-*・]|\d+\.)\s*|\*\*|`", "", line).strip()
        if line and not line.startswith(("#", "|", "未回答のコメント")):
            return line
    return ""


class Views:
    def __init__(self, root: Path | None = None, settings: Callable[[], tuple[dict, dict]] = P.settings,
                 autofix: Path | None = None, clock: Callable[[], float] = time.time,
                 task: Callable[[], dict | None] | None = None):
        """All given by tests and the preview only; autofix: the folder of the pending fixes; task: what Windows says of
        the scheduled research (schedule.Schedule)."""
        self.root, self.settings, self.autofix, self.clock = root, settings, autofix, clock
        self.task = task or (schedule.Schedule() if root is None else lambda: None)
        self.lane_tasks = {x.key: schedule.Schedule(lane=x.key) if root is None else (lambda: None)
                           for x in lanes.LANES}
        self.base = paths(root).root

    # ---- 本番
    def live(self) -> dict:
        cfg, g = self.settings()
        snap = P.snapshot(cfg, g, self.root, self.clock(), AGENDA_H)
        s, now_srv = snap["status"], C.server_now(g, snap["now"])
        return {"now": snap["now"], "rehearsal": bool(snap["rehearsal"]), "age_min": snap["age_min"],
                "states": [{"level": LEVEL[i], "text": t} for i, t in P.states(snap)],
                "stopped": P.stopped(snap), "closed": snap["closed"], "opens": snap["opens"], "why": GF.why(snap),
                "restart": GF.restart_helps(snap), "lanes": GF.lanes(self.root),
                "account": self._account(snap) if s is not None and P.num(s, "balance") > 0 else None,
                "positions": [self._position(p, snap) for p in C.open_positions(s)],
                "position_count": C.position_count(s), "other_positions": int(P.num(s, "other_positions")),
                "modules": self._live_modules(g, P.live_rows(snap), snap["limits"], s, snap["trades"]),
                "waiting": [{"name": n, "version": v, "tag": snap["tags"][n, v]} for n, v in snap["waiting"]],
                "agenda": [{"kind": "release", "ts": w["ts"], "from": w["from"], "to": w["to"], "name": w["name"]}
                           for w in snap["releases"]],
                "rests": [{"key": f"{w['from']}-{w['to']}", "from": C.utc_of(g, w["from"]), "to": C.utc_of(g, w["to"]),
                           "name": w["name"], "on": w["from"] <= now_srv}
                          for w in snap["control"]["windows"] if w["to"] > now_srv],
                "paused": bool(snap["control"]["pause"]), "held": bool(P.held(g, snap["now"])),
                "day_until": P.day_stop(g, s, snap["limits"], snap["now"]),
                "next_day": C.next_day_utc_s(g, snap["now"]),
                "removable": [{"key": k, "name": n, "text": t} for k, n, t in P.module_options(snap)],
                "removal": LR.removal_ja(g, snap["limits"], bool(snap["rehearsal"])),
                "calendar": snap["calendar_at"] is not None, "health": P.health(snap) if s is not None else {}}

    @staticmethod
    def _account(snap: dict) -> dict:
        s, whole = snap["status"], P.allowance(snap["status"], snap["limits"])
        return {"balance": P.num(s, "balance"), "equity": P.num(s, "equity"), "nets": snap["nets"],
                "room": [{"name": k, "left": v, "whole": whole[k]} for k, v in P.room(s, snap["limits"]).items()],
                "counted": P.counted_from(snap["g"], s, snap["now"])}

    @staticmethod
    def _position(p: dict, snap: dict) -> dict:
        name, version = snap["slots"].get(p["magic"], (str(p["magic"]), ""))
        return {**p, "name": name, "version": version, "tag": snap["tags"].get((name, version), ""),
                "time": C.utc_of(snap["g"], p["time"])}

    def _live_modules(self, g: dict, rows: list[dict], limits: dict, s: dict | None,
                      trades: pd.DataFrame) -> list[dict]:
        full = self._full_today(g, limits, s, trades)
        return [{**self._live_module(r, limits), "day_full": r["magic"] in full} for r in rows]

    def _full_today(self, g: dict, limits: dict, s: dict | None, trades: pd.DataFrame) -> set[int]:
        """The magics that the EA lets open nothing more today, each for its own loss (Framework.mqh Work): what they
        lost since the server's midnight is over the limit, or an entry was refused for it. The EA keeps to it when the
        price comes back, and says so only once a signal came: a missing word does not mean that new trades are open.
        Not in judge_live: that takes modules off the account, and must not fail over a word on a page."""
        now, age = self.clock(), L.status_age_min(s, self.clock())
        base = P.num(s, "day_start_balance") if s else 0.0
        if age is None or age > float(g["live"]["stale_min"]) or base <= 0 or C.closed(g, s, limits, now):
            return set()
        day, lost = pd.Timestamp(F.server_date(now, g["server_time"])), {}
        if len(trades):
            t = trades[trades["close_time"] >= day]
            lost = {int(m): float(x) for m, x in t.groupby("magic")["net"].sum().items()}
        for p in C.open_positions(s):
            lost[p["magic"]] = lost.get(p["magic"], 0.0) + p["profit"]
        skips = F.host_skips(g, RH.prefix(self.root))
        refused = skips[(skips["reason"] == "module_loss") & (skips["time"] >= day)] if len(skips) else skips
        return {m for m, x in lost.items() if x < -base * limits["module_daily_loss_pct"] / 100} | {
            int(m) for m in refused["magic"]}

    @staticmethod
    def _live_module(r: dict, limits: dict) -> dict:
        trial = r["trial"] or {}
        return {**{k: r[k] for k in ("name", "version", "tag", "r", "net", "trades", "wins", "why", "limit_r", "since",
                                     "trial_left")},
                "left_r": r["limit_r"] + r["dd_now"], "expected": LR.expected_text(r) if r["trades"] else None,
                "look": Views._look(r["renewal"]), "trial": [trial["closes"], int(limits["live_trial_trades"])]
                if trial.get("state") == "trial" else None,
                "trial_limit": None if r["trial_left"] is None else trial["limit"]}

    @staticmethod
    def _look(x: dict | None) -> dict | None:
        """The next look of the renewal, and what the demo's last weeks add up to now (fx/gold/renewal.py)."""
        return x and {"next": x["next"].isoformat(), **{k: x[k] for k in ("weeks", "closes", "r", "enough")}}

    def _on_live(self, g: dict) -> dict[tuple[str, str], dict]:
        """The versions on the real account, in a rehearsal those on its demo account."""
        limits, s, t = RH.limits(self.root)[0], L.live_status(g), F.host_trades(g, RH.prefix(self.root))
        rows = P.tagged(L.judge_live(g, self.root, self.clock(), t, status=s))
        rows = P.live_rows({"rows": rows, "control": C.read_control(g)})
        return {(m["name"], m["version"]): m for m in self._live_modules(g, rows, limits, s, t)}

    def terms(self) -> dict:
        """The figures in 「ことばの意味」, from the settings that the rules themselves read."""
        g = self.settings()[1]
        fw, lim = F.rules_for(False, g["forward"]), RH.limits(self.root)[0]
        return {"min_unseen_t": fw["min_unseen_t"], "min_unseen_t_recent": fw["min_unseen_t_recent"],
                "trial_trades": lim["live_trial_trades"],
                "trial_loss_pct": lim["live_trial_loss_pct"], "tiers": {t: F.tier_needs(t, fw) for t in F.TIERS}}

    def todo(self) -> list[dict]:
        """What waits for the human's answer: {kind, key, title, text, options, ref}."""
        out = []
        with GoldRegistry(root=self.root) as reg:
            for name, version in reg.slots().values():
                if (st := reg.status(name, version)) in ASKED:
                    back = st == "bench ready"
                    out.append({"kind": "candidate", "key": f"{name}@{version}", "text": "", "options": [],
                                "title": f"{P.version_ja(name, version)}を"
                                         f"{'控えから本番に戻しますか？' if back else '本番に昇格しますか？'}",
                                "back": back, "ref": f"module/{name}@{version}"})
        for fid, pin in AutofixStore(self.autofix).load()["pins"].items():
            if pin.get("status") == "pending" and pin.get("domain") in APP_DOMAINS:
                out.append({"kind": "fix", "key": fid, "title": f"{asks.fix_title(self.base, fid, pin)}を取り込みますか？",
                            "note": "　".join(filter(None, (asks.lane_ja([pin["domain"]]), f"番号 {fid}"))), "options": [],
                            "text": "変えるファイル:\n" + "\n".join(f"- `{f}`" for f in pin["files"]), "ref": f"fix/{fid}"})
        return out + [self._decision(key, item) for key, item in self.decisions()["items"].items()
                      if not APP_DOMAINS.isdisjoint(item.get("domains") or []) and item.get("status", "open") == "open"]

    def decisions(self) -> dict:
        """The queue that an answer goes to as well (autofix_watch.close_decision)."""
        return fixer.load_decisions(None if self.root is None else self.base / "state" / "autofix" / "decisions.json")

    @staticmethod
    def _decision(key: str, item: dict) -> dict:
        return {"kind": "decision", "key": key, "title": fixer.decision_stem(item), "ref": f"decision/{key}",
                "text": item.get("detail") or "", "note": asks.lane_ja(item.get("domains")),
                "options": [fixer.option_label(i, o) for i, o in enumerate(fixer.decision_options(item))]}

    def question(self, ref: str | None) -> dict | None:
        """The question a post asked: an open one, or a decision with its answer, which can still be changed."""
        found = next((t for t in self.todo() if t["ref"] == ref), None)
        key = (ref or "").removeprefix("decision/")
        item = self.decisions()["items"].get(key) if found is None and key != ref else None
        if item is None or APP_DOMAINS.isdisjoint(item.get("domains") or []):
            return found
        return {**self._decision(key, item), "answer": fixer.decided_text(item)}

    def closed(self, ref: str) -> bool:
        """The records say that this question has its answer, wherever it was given. Only on proof: a file that is just
        being written reads as an empty queue, in which no question is open."""
        kind, _, key = ref.partition("/")
        if kind == "decision":
            return self.decisions()["items"].get(key, {}).get("status") in ("resolved", "dismissed")
        if kind == "fix":
            return AutofixStore(self.autofix).load()["pins"].get(key, {}).get("status") in ("merged", "discarded")
        with GoldRegistry(root=self.root) as reg:
            return kind == "module" and reg.status(*key.split("@", 1)) in ANSWERED

    # ---- 戦略, フォワード, バックテスト
    def _demo_log(self, g: dict) -> pd.DataFrame:
        """The closed trades of the forward demo that count: those that a human closed by force and left out of the
        record are in no figure here, as on Discord (forward.evaluate_versions)."""
        with GoldRegistry(root=self.root) as reg:
            return without(F.host_trades(g), excluded_positions(reg))

    def _demo_account(self, g: dict) -> dict:
        """What the demo's yen are measured by: the real account is another size."""
        return {"balance": float(g["forward"]["start_balance"]),
                "risk_pct": float(load_gold_limits(self.root)["forward_risk_per_trade_pct"])}

    def _demo_now(self, g: dict) -> dict[int, dict]:
        """magic -> its result on the forward demo up to now, and since the server's midnight, from the host's own log.
        closes: only what the live account would take, as the evaluation counts them (forward.live_risk)."""
        t = self._demo_log(g)
        if not len(t):
            return {}
        midnight, lim = pd.Timestamp(F.server_date(self.clock(), g["server_time"])), load_gold_limits(self.root)
        out = {}
        for magic, x in t.sort_values("close_time", kind="stable").groupby("magic"):
            late, fits = x[x["close_time"] >= midnight], F.live_risk(x, float(g["tester"]["deposit"]), lim)
            out[int(magic)] = {"r": LR.r_sum(x), "net": LR.money(x), "trades": len(x),
                               "closes": int(fits["live_traded"].astype(bool).sum()),
                               "dd_r": F._dd_r(L.known_risk(x)["r"].to_numpy(dtype=float)),
                               "today": {"trades": len(late), "net": LR.money(late)}}
        return out

    @staticmethod
    def _demo(r: dict, fw: dict, now: dict[int, dict]) -> dict:
        """A version on the forward demo: its result, and what it still needs before 本番に昇格 is asked. The result is
        that of the evaluation (r) for a version that left the demo, and when the log has no trade of it."""
        rules = F.rules_for(r["slow"], fw)
        need_closes, last = F.tier_needs(r.get("tier"), rules)[1], r.get("look_day")
        result = {"r": r["r"], "net": r["net"], "trades": r["closes"], "closes": r["live_closes"], "dd_r": r["dd_r"],
                  "today": {"trades": 0, "net": 0.0}}
        if not r["removed"]:
            result |= now.get(int(r["magic"]), {})
        return {**result, "since": r["entered"], "days": r["days"],
                "due_days": F.next_look(last, r.get("tier"), rules), "first": last is None,
                "need_closes": need_closes, "t": r["unseen_t"], "need_t": F.need_t(r, rules), "seen": bool(r.get("seen")),
                "gate_dd_r": r["gate_dd_r"], "warnings": F.warnings_ja(r, fw)}

    def _what(self, name: str) -> str:
        """What a module does, in a line."""
        return summary_line(name, self.root).removeprefix("📝 ")

    def _item(self, reg: GoldRegistry, name: str, version: str, fw: dict, rows: dict, now: dict) -> dict:
        st, res, row = reg.status(name, version), reg.gate_result(name, version), rows.get((name, version))
        s = _load(res["summary_json"]) if res else {}
        tier = row.get("tier") if row else \
            F.evidence_tier(s, F.rules_for(bool(s.get("slow")), fw)) if res and res["passed"] else None
        return {"name": name, "version": version, "status": st, "status_ja": GOLD_STATUS_JA.get(st, st), "tier": tier,
                "tier_ja": F.TIER_JA.get(tier), "slow": bool(s.get("slow")),
                "summary": self._what(name),
                "gate": {"passed": bool(res["passed"]), "ts": res["ts"], "net": s.get("holdout_net"),
                         "r": s.get("holdout_r")} if res else None,
                "demo": self._demo(row, fw, now) if row else None}

    def _gated(self, g: dict) -> list[dict]:
        """Every version that was sent to the gate."""
        fw, rows, now = g["forward"], F.last_rows(self.root), self._demo_now(g)
        with GoldRegistry(root=self.root) as reg:
            return [{**self._item(reg, c["name"], c["version"], fw, rows, now), "ts": c["ts"]}
                    for c in reg.gate_calls_since(0)]

    def strategies(self) -> dict:
        """戦略: every strategy once, with its version that has come furthest (its page names the others). Of versions
        that are only tested and those that are over, the last one that was sent or tested: a new version in its tests
        must not hide behind the failed gate of an old one, nor an end behind an older test."""
        _, g = self.settings()
        fw, rows, now, live = g["forward"], F.last_rows(self.root), self._demo_now(g), self._on_live(g)
        stage = {s: k for k, (_, _, _, of) in enumerate(STAGES) for s in of}
        found: list[list[dict]] = [[] for _ in STAGES]
        with GoldRegistry(root=self.root) as reg:
            seen: dict[str, dict[str, float]] = {}          # name -> version -> when it was last sent or tested
            tests: dict[str, list[sqlite3.Row]] = {}
            for c in reg.gate_calls_since(0):
                seen.setdefault(c["name"], {})[c["version"]] = c["ts"]
            for r in reg.runs(kind="test"):
                tests.setdefault(r["name"], []).append(r)
                at = seen.setdefault(r["name"], {})
                at[r["version"]] = max(at.get(r["version"], 0.0), _when(r) or 0.0)
            for name, at in seen.items():
                of = {v: stage.get(reg.status(name, v), len(STAGES) - 1) for v in at}
                version = min(at, key=lambda v: (min(of[v], TEST), -at[v], v))
                runs, item = tests.get(name, []), self._item(reg, name, version, fw, rows, now)
                found[of[version]].append({
                    **item, "ts": at[version], "live": live.get((name, version)), "tests": len(runs),
                    "last": {"net": runs[-1]["net"], "r": runs[-1]["net_r"]} if runs else None,
                    "end": self._end(reg, g, item) if STAGES[of[version]][0] == "out" else None})

        order = {"live": lambda i: -(i["live"] or {}).get("r", 0.0), "candidate": self._best_first,
                 "forward": self._best_first, "out": lambda i: -((i["end"] or {}).get("ts") or i["ts"])}
        return {"count": len(seen), "rehearsal": bool(RH.running(self.root)),
                "groups": [{"key": key, "name": name, "title": title,
                            "items": sorted(items, key=order.get(key, lambda i: -i["ts"]))}
                           for (key, name, title, _), items in zip(STAGES, found) if items]}

    @staticmethod
    def _end(reg: GoldRegistry, g: dict, i: dict) -> dict | None:
        """When a version was over, and its result where it ended: {ts, of, r, net}. None: tainted, no figure counts."""
        name, version = i["name"], i["version"]
        when = {e["event"]: e["ts"] for e in reg.forward_events(name, version)}
        demo = {"of": "デモの結果", "r": i["demo"]["r"], "net": i["demo"]["net"]} if i["demo"] else {}
        if i["status"] == "tainted":
            return None
        if "live_retired" in when:
            magic = {nv: m for m, nv in reg.slots().items()}.get((name, version))
            t = F.host_trades(g, "live-")                   # the real account's own, also during a rehearsal
            t = t[t["magic"].astype("int64") == magic] if len(t) and magic is not None else t[:0]
            return {"ts": when.get("live_retired"), "of": "本番の結果", "r": LR.r_sum(t), "net": LR.money(t)}
        if i["status"] == "removed":
            return {"ts": when.get("removed"), **demo}
        if i["status"] == "declined":
            a = reg.approval(name, version)
            return {"ts": a["ts"] if a else when.get("removed"), **demo}
        if i["status"] == "gate failed" and i["gate"]:
            return {"ts": i["gate"]["ts"], "of": "ゲートの最終確認", "r": i["gate"]["r"], "net": i["gate"]["net"]}
        return None

    @staticmethod
    def _best_first(i: dict) -> tuple:
        """Of the versions on the demo: the stronger evidence first, then the better result."""
        return F.TIERS.index(i["tier"] or "standard"), -(i["demo"] or {}).get("r", 0.0)

    def forward(self) -> dict:
        """フォワード: the versions the demo decides about, their closed trades together, and what each still needs."""
        _, g = self.settings()
        items, rows = self._gated(g), F.last_rows(self.root)
        groups = [{"key": k, "title": title,
                   "items": sorted((i for i in items if i["status"] in of), key=self._best_first)}
                  for k, title, of in ON_DEMO]
        on = {int(rows[i["name"], i["version"]]["magic"]) for x in groups for i in x["items"] if i["demo"]}
        t = self._demo_log(g)
        t = t[t["magic"].astype("int64").isin(on)] if len(t) else t
        late = t[t["close_time"] >= pd.Timestamp(F.server_date(self.clock(), g["server_time"]))] if len(t) else t
        return {"groups": [x for x in groups if x["items"]], "evaluated": self._evaluated(),
                "demo_account": self._demo_account(g),
                "host": next((x for x in GF.lanes(self.root) if x["name"] == GF.DEMO), None),
                "slots": [sum(i["status"] in F.IN_A_SLOT for i in items), int(g["forward"]["max_modules"])],
                "short": self._short(g), "rules": F.rules_ja(g),
                "curve": _by_day(t) if len(t) else [], "modules": len(on),
                "net": LR.money(t), "r": LR.r_sum(t), "trades": len(t),
                "today": {"trades": len(late), "net": LR.money(late)}}

    def _short(self, g: dict) -> dict | None:
        """The short lane of the demo (fx/gold/short.py); None before its first module."""
        o = short.overview(g, self.root, self.clock())
        return {**o, "judged": o["judged"] and short.pool_ja(o["judged"])} if o["items"] else None

    def backtests(self) -> dict:
        """バックテスト: the exploration tests and the gate's verdicts, the newest first."""
        _, g = self.settings()
        with GoldRegistry(root=self.root) as reg:
            runs = sorted(reg.runs(kind="test"), key=lambda r: -r["id"])
        shown = runs[:MAX_TESTS]
        what = {name: self._what(name) for name in {r["name"] for r in shown}}
        return {"count": len(runs),
                "tests": [{**self._test_row(r), "name": r["name"], "summary": what[r["name"]]} for r in shown],
                "gates": sorted(self._gated(g), key=lambda i: -((i["gate"] or {}).get("ts") or i["ts"] or 0))}

    def _evaluated(self) -> float | None:
        try:
            return _load(F.forward_state_path(self.root).read_text(encoding="utf-8")).get("ts")
        except (OSError, ValueError):
            return None

    def _header(self, name: str, version: str) -> dict:
        """What the module's own file says: the pinned one of a gated version, else the file of today."""
        at = paths(self.root)
        for p in (at.state / "modules" / f"{name}_{version}.mqh", at.strategies / f"{name}.mqh"):
            try:
                h = parse_header(p.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, LintError):
                continue
            return {"timeframe": h.get("TIMEFRAME"), "family": FAMILY_JA.get(h.get("FAMILY"), "その他"),
                    "overnight": bool(h.get("OVERNIGHT")), "seen": h.get("SEEN") is True,
                    "rationale": " ".join(str(h.get("RATIONALE") or "").split()),
                    "params": [{"name": k, "default": v.get("default"), "grid": v.get("grid")}
                               for k, v in (h.get("PARAMS") or {}).items() if isinstance(v, dict)]}
        return {}

    def module(self, key: str) -> dict | None:
        """key: name@version, or a name alone: its newest version."""
        name, _, version = key.partition("@")
        _, g = self.settings()
        with GoldRegistry(root=self.root) as reg:
            tests = [r for r in reg.runs(name) if r["kind"] == "test"]
            calls = [c for c in reg.gate_calls_since(0) if c["name"] == name]
            known = [c["version"] for c in calls] + [r["version"] for r in tests]
            if not version and known:
                version = known[len(calls) - 1] if calls else tests[-1]["version"]
            if version not in known:
                return None
            item = self._item(reg, name, version, g["forward"], F.last_rows(self.root), self._demo_now(g))
            res, evs = reg.gate_result(name, version), reg.forward_events(name, version)
            magic = {nv: m for m, nv in reg.slots().items()}.get((name, version))
            asked = next((c["ts"] for c in calls if c["version"] == version), None)
            approval = reg.approval(name, version)
            left_out = [x for x in excluded_positions(reg).values() if (x["name"], x["version"]) == (name, version)]
            old_years, ask = asks.years_before(reg, name, version), None
            if item["status"] in ASKED:
                ask = asks.promotion(reg, g, self.root, name, version)
        details = written_details(name, self.root)
        head = self._header(name, version)
        steps = [{"ts": asked, "text": "ゲートに送った"}] if asked else []
        if res:
            steps.append({"ts": res["ts"], "text": "ゲートに" + ("合格" if res["passed"] else "不合格")})
        if approval is not None:
            steps.append({"ts": approval["ts"], "text": "本番に昇格と回答" if approval["decision"] == "approve" else "見送りと回答"})
        for e in evs:
            if e["event"] in EVENT_JA:
                d = _load(e["detail_json"])
                why = d.get("why") or d.get("reason")
                steps.append({"ts": e["ts"], "text": EVENT_JA[e["event"]], "why": why and F.reason_ja(why)})
        return {**item, **head, "details": details, "rationale": None if details else head.get("rationale"),
                "live": self._on_live(g).get((name, version)), "rehearsal": bool(RH.running(self.root)),
                "evaluated": self._evaluated(), "demo_account": self._demo_account(g),
                "left_out": {"trades": len(left_out), "net": sum(float(x["net"]) for x in left_out)},
                "steps": sorted(steps, key=lambda x: x["ts"]), "old_years": old_years, "ask": ask,
                "review": asks.review(self.base, name, version),
                "question": self.question(f"module/{name}@{version}") if item["status"] in ASKED else None,
                "result": self._gate(res) if res else None, "demo_trades": self._demo_trades(g, magic),
                "tests": [self._test_row(r) for r in sorted(tests, key=lambda r: -r["id"])],
                "versions": [v for v in dict.fromkeys(reversed(known)) if v != version]}

    def _demo_trades(self, g: dict, magic: int | None) -> dict | None:
        t = self._demo_log(g)
        t = t[t["magic"].astype("int64") == magic] if len(t) and magic is not None else t[:0]
        return {"curve": _by_day(t), "trades": self._trades(g, t), "count": len(t)} if len(t) else None

    @staticmethod
    def _trades(g: dict, t: pd.DataFrame) -> list[dict]:
        """The newest first. r None: a position taken over with an unknown risk has no R (live.known_risk)."""
        t = t.sort_values("close_time", ascending=False, kind="stable").head(MAX_TRADES)
        return [{"name": x.module, "version": x.version, "side": GR.SIDE_JA.get(x.side, x.side), "lots": x.lots,
                 "net": x.net, "r": x.r if x.risk_money > 0 else None,
                 "open": x.open_price, "close": x.close_price, "opened": C.utc_of(g, _seconds(x.open_time)),
                 "closed": C.utc_of(g, _seconds(x.close_time)), "why": GR.REASON_JA.get(x.close_reason, x.close_reason)}
                for x in t.itertuples()]

    @staticmethod
    def _test_row(r: sqlite3.Row) -> dict:
        res = _load(r["result_json"])
        st = res.get("stats") or {}
        return {"id": r["id"], "version": r["version"], "ts": _when(r), "from": r["from_date"], "to": r["to_date"],
                "params": GR.params_text(r["params_json"]) if _load(r["params_json"]) else "",
                "status": r["status"], "trades": r["trades"],
                "why": None if r["status"] == "done" else GR.STATUS_JA.get(r["status"], r["status"]),
                "net": r["net"], "r": r["net_r"], "pf": st.get("pf"), "win_rate": st.get("win_rate"),
                "run": r["research_run"]}

    def _gate(self, r: sqlite3.Row) -> dict:
        """A gate's verdict with its reasons; the charts' figures when the walk-forward was reached."""
        need, shown, s = GR.split_checks(r)
        out = {"passed": bool(r["passed"]), "ts": r["ts"],
               "params": GR.params_text(s["params"]) if s.get("params") else "",
               "checks": [{"text": GR.check_text(k, m, s), "ok": ok, "used": used}
                          for used, rows in ((True, need), (False, shown)) for k, ok, m in rows],
               "window": s.get("window"), "holdout_start": s.get("holdout_start"), "folds": [], "curve": [], "grid": [],
               "walk": s.get("oos_net")}
        if not s.get("folds"):
            return out
        db = GR._connect(self.base)
        try:
            points = GR.gate_points(db, r)
        finally:
            db.close()
        deposit = float(s["deposit"])
        out["folds"] = [{"from": f["test_start"][:10], "to": f["test_end"][:10], "net": f["test_return"] * deposit,
                         "trades": f["test_trades"], "params": GR.params_text(f["params"]), "used": used}
                        for f, used in zip(s["folds"], GR.deciding_folds(s))]
        out["folds"].append({"from": s["holdout_start"], "to": s["window"][1], "net": s["holdout_net"], "final": True,
                             "trades": s["holdout_trades"], "params": out["params"], "used": True})
        out["grid"] = [{"params": GR.params_text(p), "net": sum(float(x["net"] or 0) for x in runs),
                        "trades": sum(int(x["trades"] or 0) for x in runs), "chosen": i == s["chosen"]}
                       for i, (p, runs) in enumerate(zip(s["grid"], points))] if len(points) > 1 and all(points) else []
        t = GR._trades(self.base, [x["run_id"] for x in points[s["chosen"]]]) if points else None
        if t is not None:
            out["curve"] = _by_day(t)
            out["stats"] = self._stats(t, deposit)
        return out

    @staticmethod
    def _stats(t: pd.DataFrame, deposit: float) -> dict:
        st = trade_stats(t, deposit)
        one = ("trades", "net", "net_r", "pf", "win_rate", "max_dd", "max_dd_r", "avg_hold_min")
        return {**{k: st[k] for k in one}, "months": _groups(st, "by_month"), "hours": _groups(st, "by_hour"),
                "sides": [{**x, "key": GR.SIDE_JA.get(x["key"], x["key"])} for x in _groups(st, "by_side")],
                "reasons": [{"key": GR.REASON_JA.get(k, k), "trades": v} for k, v in st["reasons"].items()]}

    def test(self, row_id: int) -> dict | None:
        """One research tester run."""
        db = GR._connect(self.base)
        try:
            r = db.execute("select * from tester_runs where id = ?", (row_id,)).fetchone()
        finally:
            db.close()
        if r is None:
            return None
        res = _load(r["result_json"])
        t = GR._trades(self.base, [r["run_id"]]) if r["status"] == "done" else None
        failed = "" if r["status"] == "done" else (f"{GR.STATUS_JA.get(r['status'], r['status'])}: "
                                                   f"{GR.message_ja(res.get('message') or '')}")
        return {**self._test_row(r), "name": r["name"],
                "summary": summary_line(r["name"], self.root).removeprefix("📝 "),
                "symbol": res.get("symbol"), "quality": r["quality"], "failed": failed, "mismatch": res.get("mismatch"),
                "curve": _by_day(t) if t is not None else [],
                "stats": self._stats(t, float(self.settings()[1]["tester"]["deposit"])) if t is not None else None}

    # ---- 研究
    def _runs(self, lane: str = "gold") -> list[dict]:
        return _lines(self.base / "state" / f"{lane}_agent_runs.jsonl")

    def _comments(self) -> list[dict]:
        """Every comment with its answers, the newest first."""
        db = comments.connect(self.root)
        try:
            rows = db.execute("select * from comments order by id desc").fetchall()
            answers = db.execute("select * from answers order by id").fetchall()
        finally:
            db.close()
        return [{"id": r["id"], "ts": r["ts"], "text": r["content"], "run_id": r["run_id"],
                 "images": len(json.loads(r["attachments_json"] or "[]")),
                 "answers": [{"run_id": a["run_id"], "ts": a["ts"], "text": a["summary"] or ""}
                             for a in answers if a["comment_id"] == r["id"]]} for r in rows]

    def reports(self) -> dict:
        said = self._comments()
        return {"reports": [{"run_id": r["run_id"], "ts": r["started"], "minutes": (r["finished"] - r["started"]) / 60,
                             "tests": (r.get("candidates_touched") or {}).get("gold_tests", 0),
                             "gates": [s["name"] for s in r.get("strategies") or []],
                             "lead": lead(r.get("summary") or ""), "warnings": len(r.get("warnings") or []),
                             "comments": sum(c["run_id"] == r["run_id"] for c in said)}
                            for r in reversed(self._runs())],
                "comments": said, "work": asks.waiting_work(self.base),
                "next": schedule.research(self.root, self.task(), self._runs(),
                                          _lines(self.base / "state" / "gold_agent_skips.jsonl")),
                "lanes": [self._lane(x) for x in lanes.LANES]}

    def _lane(self, lane: lanes.Lane) -> dict:
        """The research of the Nikkei or of the currencies: no gate, no comments (2026-12-29)."""
        runs, far = self._runs(lane.key), lanes.progress(lane, self.root)
        skips = _lines(self.base / "state" / f"{lane.key}_agent_skips.jsonl")
        over = far and far["stopped"]           # its task goes on starting, but no research does
        return {"key": lane.key, "name": lane.name, "progress": far,
                "next": None if over else schedule.research(self.root, self.lane_tasks[lane.key](), runs, skips, True),
                "reports": [{"run_id": f"{lane.key}-{r['run_id']}", "ts": r["started"],
                             "tests": (r.get("candidates_touched") or {}).get(f"{lane.key}_tests", 0),
                             "passed": sum(s["to"] != "test failed" for s in r.get("strategies") or []),
                             "lead": lead(r.get("summary") or ""), "warnings": len(r.get("warnings") or [])}
                            for r in reversed(runs)]}

    def report(self, run_id: str) -> dict | None:
        """run_id: that of a GOLD run, or `<lane>-<run>`."""
        lane, run_id = lanes.of(run_id) or (None, run_id)
        runs, pre = self._runs(lane.key if lane else "gold"), f"{lane.key}-" if lane else ""
        folder = self.base / "reports" / lane.key if lane else paths(self.root).reports
        i = next((i for i, r in enumerate(runs) if r["run_id"] == run_id), None)
        if i is None:
            return None
        r = runs[i]
        try:
            text = daily_report_path(r["started"], folder / "daily").read_text(encoding="utf-8")
        except FileNotFoundError:                                # as the runner would have written it
            text = "\n".join([*(["## ⚠ 要確認", *warnings_ja(r["warnings"]), ""] if r.get("warnings") else []),
                              r.get("summary") or ""])
        return {"run_id": pre + run_id, "lane": lane and {"key": lane.key, "name": lane.name}, "ts": r["started"],
                "minutes": (r["finished"] - r["started"]) / 60, "text": text,
                "comments": [] if lane else [c for c in self._comments()
                             if run_id in (c["run_id"], *(a["run_id"] for a in c["answers"]))],
                "older": pre + runs[i - 1]["run_id"] if i else None,
                "newer": pre + runs[i + 1]["run_id"] if i + 1 < len(runs) else None}

    # ---- 成績
    def results(self) -> dict:
        """The live account's days (all since its first trade or record), modules and trades; of the rehearsal while one
        runs."""
        (_, g), now = self.settings(), self.clock()
        t, booked = F.host_trades(g, RH.prefix(self.root)), {r["day"]: r for r in LR.read_days(self.root)}
        today = F.server_date(now, g["server_time"])
        first = min([date.fromisoformat(d) for d in booked] + ([t["close_time"].min().date()] if len(t) else []),
                    default=None)
        by = {str(d): x for d, x in t.groupby(t["close_time"].dt.date)} if len(t) else {}
        days = []
        for d in sorted({*map(str, weekdays(first, today + timedelta(days=1)) if first else []), *by, *booked}):
            x, b = by.get(d, t[:0]), booked.get(d, {})
            days.append({"day": d, "net": LR.money(x), "r": LR.r_sum(x), "trades": int(len(x)),
                         "wins": int((x["net"] > 0).sum()) if len(x) else 0,
                         "gain": float(x.loc[x["net"] > 0, "net"].sum()) if len(x) else 0.0,
                         "loss": float(x.loc[x["net"] < 0, "net"].sum()) if len(x) else 0.0,
                         "balance": b.get("balance"), "other": b.get("other", 0.0)})
        rows = L.judge_live(g, self.root, now, t)
        own = {r["magic"]: L._own(t, r["magic"], date.fromisoformat(r["since"])) for r in rows}
        gone = self._gone(t.drop(index=[k for x in own.values() for k in x.index]))
        tag = P.tags((r["name"], r["version"]) for r in (*rows, *gone))
        spans = {"今日": today, "今週": today - timedelta(days=today.weekday())}

        def row(r: dict, mine: pd.DataFrame) -> dict:
            late = {k: LR.between(mine, a, today) for k, a in spans.items()}
            return {**{k: r[k] for k in ("name", "version", "r", "net", "trades", "wins", "why")},
                    "tag": tag[r["name"], r["version"]],
                    "spans": {k: {"net": LR.money(x), "trades": len(x)} for k, x in late.items()}}
        modules = [{**row(r, own[r["magic"]]), "expected": LR.expected_text(r) if r["trades"] else None,
                    "cost": r["cost_ratio"], "demo_gap": r["demo_gap_r"]} for r in rows]
        return {"rehearsal": bool(RH.running(self.root)), "today": str(today), "days": days,
                "modules": sorted(modules, key=lambda m: -m["net"]),
                "gone": sorted(({**row(r, r["own"]), "ended": r["ended"]} for r in gone), key=lambda m: -m["net"]),
                "trades": self._trades(g, t) if len(t) else []}

    def _gone(self, t: pd.DataFrame) -> list[dict]:
        """t: the trades that no version on the account counts, by version: of those that were taken off it (`ended`)
        and, in a rehearsal, of an earlier one. Without them the list of the strategies does not add up to the total."""
        out = []
        with L.registry(self.root) as reg:
            for (_, name, version), x in t.groupby(["magic", "module", "version"]) if len(t) else ():
                events = reversed(reg.forward_events(name, version))
                end = next((e for e in events if e["event"] in ("live_retired", "live_benched")), None)
                why = _load(end["detail_json"]).get("why") if end else None
                out.append({"own": x, "name": name, "version": version, "net": LR.money(x), "r": LR.r_sum(x),
                            "trades": len(x), "wins": int((x["net"] > 0).sum()), "why": why and F.reason_ja(why),
                            "ended": end["ts"] if end else None})
        return out
