"""GOLD EA lane notifications for the ops service (2026-12-20), posted ONLY to the GOLD Discord channels.

Every event carries domain "gold": the Discord bot routes it to DISCORD_CHANNEL_GOLD (strategy status to
DISCORD_CHANNEL_GOLD_STRATEGY) and drops it (logged) when that channel is not set. Sources (read-only):
- state/gold_agent_runs.jsonl / gold_agent_skips.jsonl   GOLD research runs (`botterter agent run --domain gold`);
                                                         each 日報 post carries its run id, so a reply to it is linked
                                                         to that run (fx/gold/comments.py)
- state/fx/gold/registry.sqlite gate_results             gate results (the worker)
- gate_jobs with status manual                           a tester run the worker could not do: the request to the human
- forward_events                                         entered / alarm (live candidate: buttons) / removed
- taints                                                 tester runs botterter did not record
- state/fx/gold/worker_status.json                       the worker not running
- tester_runs with kind test                             every research tester run (`fx gold test`), to
                                                         DISCORD_CHANNEL_GOLD_BACKTEST (human request 2026-12-20)
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

from ..config import PROJECT_ROOT, Settings
from .equity_watch import _lines, _max_id, _rows_after, post_agent_skips

log = logging.getLogger(__name__)

DOMAIN = "gold"
WORKER_STALE_MIN = 60          # the worker runs every 15 min
REALERT_S = 12 * 3600


def test_text(r) -> str:
    """One research tester run (a tester_runs row of kind test) for the backtest channel."""
    res = json.loads(r["result_json"] or "{}")
    st = res.get("stats") or {}
    who = f"研究 `{r['research_run']}`" if r["research_run"] else "手動"
    lines = [f"🧪 GOLD バックテスト `{r['name']}` v{r['version']}（{who}）",
             f"期間 {r['from_date']} 〜 {r['to_date']}、銘柄 {res.get('symbol') or '?'}、"
             f"パラメータ {r['params_json'] or '{}'}"]
    if r["status"] != "done":
        lines.append(f"結果: **{r['status']}** {res.get('message') or ''}".rstrip())
        return "\n".join(lines)
    parts = [f"取引 {r['trades'] or 0} 回", f"損益 {float(r['net'] or 0):+,.0f} 円（{float(r['net_r'] or 0):+.1f} R）"]
    if st.get("pf") is not None:
        parts.append(f"PF {st['pf']:.2f}")
    if st.get("win_rate") is not None:
        parts.append(f"勝率 {st['win_rate']:.0%}")
    if st.get("max_dd") is not None:
        parts.append(f"最大 DD {float(st['max_dd']):,.0f} 円")
    if r["quality"] is not None:
        parts.append(f"実ティック {float(r['quality']):.0%}")
    lines.append("、".join(parts))
    if res.get("mismatch"):
        lines.append(f"⚠ 照合: {res['mismatch']}")
    return "\n".join(lines)


class GoldWatch:
    def __init__(self, settings: Settings, events: asyncio.Queue, root: Path = PROJECT_ROOT):
        self.s = settings
        self.events = events
        self.root = root
        self.db = root / "state" / "fx" / "gold" / "registry.sqlite"
        self.state_path = root / "state" / "gold_watch.json"
        try:
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            self.state = {}
        st = root / "state"
        self.state.setdefault("runs_seen", len(_lines(st / "gold_agent_runs.jsonl")))
        self.state.setdefault("skips_seen", len(_lines(st / "gold_agent_skips.jsonl")))
        self.state.setdefault("gate_id", _max_id(self.db, "gate_results", "id"))
        self.state.setdefault("forward_id", _max_id(self.db, "forward_events", "id"))
        self.state.setdefault("taint_id", _max_id(self.db, "taints", "id"))
        self.state.setdefault("test_id", _max_id(self.db, "tester_runs", "id"))
        self.state.setdefault("manual_seen", [])
        self.state.setdefault("alerted", {})

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=1), encoding="utf-8")

    async def emit(self, text: str, file: str | None = None, kind: str = "daily", **extra) -> None:
        ev = {"kind": kind, "text": text, "domain": DOMAIN, **extra}
        if file:
            ev["file"] = file
        await self.events.put(ev)

    async def _once(self, key: str, text: str) -> None:
        if time.time() - float(self.state["alerted"].get(key, 0)) > REALERT_S:
            self.state["alerted"][key] = time.time()
            await self.emit(text, kind="alert")

    def _file(self, p: str | None) -> str | None:
        if not p:
            return None
        f = Path(p) if Path(p).is_absolute() else self.root / p
        return str(f) if f.exists() else None

    async def check_agent_runs(self) -> None:
        lines = _lines(self.root / "state" / "gold_agent_runs.jsonl")
        for line in lines[self.state["runs_seen"]:]:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            from ..agent.report import daily_report_path

            report = daily_report_path(r["started"], self.root / "reports" / "fx_gold" / "daily")
            sent = ", ".join(f"`{s['name']}` v{s.get('version', '?')}" for s in r.get("strategies", [])) or "なし"
            mins = (r["finished"] - r["started"]) / 60
            tests = (r.get("candidates_touched") or {}).get("gold_tests", 0)
            await self.emit(f"📓 GOLD の研究 `{r['run_id']}` 完了（{mins:.1f}分）\n探索テスト {tests} 回、ゲート依頼: {sent}\n"
                            "この投稿に返信すると、その内容は次の GOLD 研究が読んで答えます。",
                            file=str(report) if report.exists() else None, run_id=r["run_id"])
            for w in r.get("warnings", []):
                await self.emit(f"⚠ GOLD research {r['run_id']}: {w}", run_id=r["run_id"])
            from ..agent.strategy_status import status_path

            try:
                text = status_path(r["started"], "gold", self.root).read_text(encoding="utf-8")
                await self.emit(text, kind="strategy")
            except OSError:
                pass
        self.state["runs_seen"] = len(lines)

    async def check_agent_skips(self) -> None:
        await post_agent_skips(self, self.root / "state" / "gold_agent_skips.jsonl", "GOLD の研究")

    async def check_gate(self) -> None:
        for r in _rows_after(self.db, "select * from gate_results where id > ? order by id", self.state["gate_id"]):
            self.state["gate_id"] = r["id"]
            s = json.loads(r["summary_json"] or "{}")
            failed = [k for k, v in json.loads(r["checks_json"] or "{}").items() if not v[0]]
            nums = (f"（検証期間 {s.get('oos_net', 0):+,.0f} 円・{s.get('oos_trades', 0)} 回、DSR {s.get('dsr', 0):.3f}、"
                    f"最終確認期間 {s.get('holdout_net', 0):+,.0f} 円・{s.get('holdout_trades', 0)} 回）") if s else ""
            await self.emit(f"🧪 GOLD のゲート `{r['name']}` v{r['version']}: **{'PASS' if r['passed'] else 'FAIL'}**"
                            + nums + (f"\n不合格: {', '.join(failed)}" if failed else
                                      "\n→ フォワード用ホスト EA（KIWAMI デモ）に組み込みます。独立レビューは次の GOLD 研究で行います"),
                            file=self._file(r["report"]))

    async def check_manual(self) -> None:
        for j in _rows_after(self.db, "select * from gate_jobs where status = 'manual' and id > ? order by id", 0):
            if j["id"] in self.state["manual_seen"]:
                continue
            self.state["manual_seen"].append(j["id"])
            st = json.loads(j["state_json"] or "{}")
            d = Path(st.get("manual_dir") or "")
            await self.emit(f"🙏 GOLD のバックテストを手動でお願いします: `{j['name']}` v{j['version']}（ジョブ {j['id']}）\n"
                            f"理由: {st.get('manual_reason', '?')}\n運用 PC の `{d}` に EA・.set・手順（README.md）があります。"
                            f"終わったら `botterter fx gold import {j['id']}`。",
                            file=self._file(str(d / "README.md")) if st.get("manual_dir") else None)

    async def check_forward(self) -> None:
        for r in _rows_after(self.db, "select * from forward_events where id > ? order by id",
                             self.state["forward_id"]):
            self.state["forward_id"] = r["id"]
            d = json.loads(r["detail_json"] or "{}")
            key = f"{r['name']}@{r['version']}"
            if r["event"] == "entered":
                await self.emit(f"▶ GOLD `{r['name']}` v{r['version']} をフォワード用ホストに組み込みました"
                                f"（magic {d.get('magic')}、ビルド {d.get('build')}）")
            elif r["event"] == "alarm":
                await self.emit(f"🔔 GOLD `{r['name']}` v{r['version']} がフォワードで本番候補の条件を満たしました: "
                                f"{d.get('why', '')}\n本番候補にしますか？（承認しても実口座への搭載は人間が行います。"
                                "botterter は実注文しません）", kind="gold_candidate", strategy=key)
            elif r["event"] == "removed":
                await self.emit(f"⏹ GOLD `{r['name']}` v{r['version']} をフォワードから外します: "
                                f"{d.get('why') or d.get('reason', '')}")

    async def check_taints(self) -> None:
        for r in _rows_after(self.db, "select * from taints where id > ? order by id", self.state["taint_id"]):
            self.state["taint_id"] = r["id"]
            await self.emit(f"🚫 GOLD `{r['name']}` v{r['version']} は無効になりました（ゲート不可）: {r['reason']}",
                            kind="alert")

    async def check_tests(self) -> None:
        for r in _rows_after(self.db, "select * from tester_runs where id > ? order by id", self.state["test_id"]):
            self.state["test_id"] = r["id"]
            if r["kind"] != "test":
                continue
            await self.emit(test_text(r), kind="backtest",
                            file=self._file(f"reports/fx_gold/tests/{r['name']}_{r['run_id']}.md"))

    async def check_worker(self) -> None:
        p = self.root / "state" / "fx" / "gold" / "worker_status.json"
        try:
            st = json.loads(p.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return                      # not installed yet
        age = (time.time() - float(st.get("ts", 0))) / 60
        if age > WORKER_STALE_MIN:
            await self._once("worker", f"⚠ GOLD のワーカーが {age:.0f} 分動いていません（タスク botterter-fx-gold-worker）")
        failed = [x for x in st.get("lines", []) if "FAILED" in x]
        if failed:
            await self._once("worker_failed:" + failed[0][:80], "⚠ GOLD のワーカー: " + "; ".join(failed)[:1500])

    async def tick(self) -> None:
        for fn in (self.check_agent_runs, self.check_agent_skips, self.check_gate, self.check_manual,
                   self.check_forward, self.check_taints, self.check_tests, self.check_worker):
            try:
                await fn()
            except Exception:
                log.exception("gold watch %s failed", fn.__name__)
        self._save()

    async def run(self) -> None:
        while True:
            await self.tick()
            await asyncio.sleep(120)
