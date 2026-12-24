"""MT5 / XM notifications for the ops service (2026-12-18), posted ONLY to the FX Discord channels.

Like the equity watch: every event here carries domain "mt5"; the Discord bot routes it to DISCORD_CHANNEL_FX (and
strategy status to DISCORD_CHANNEL_FX_STRATEGY) and drops it (logged) when that channel is not set, so nothing FX
reaches an HL or equity channel. Sources (read-only):
- state/fx_agent_runs.jsonl / fx_agent_skips.jsonl  FX research runs (`botterter agent run --domain fx`)
- state/fx_registry.sqlite runs                     FX gate results (`botterter fx backtest`)
- state/fx/engine_status.json                       the demo engine (`botterter fx engine`): account stop, calendar
                                                    off, strategies disabled, the engine not writing its status
- state/fx/lab/engine_status.json, lab_eval.json    the demo lab (`botterter fx engine --lane lab`, fx/lab.py): the
                                                    same engine alerts, labelled 実験室, and each lab alarm once per
                                                    strategy version
- reports/fx_factors.md                             the daily rule sweep (`botterter fx sweep`): its lead count
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from pathlib import Path

from ..config import PROJECT_ROOT, Settings
from .alerts import Incidents
from .equity_watch import _lines, _max_id, _rows_after, post_agent_skips

log = logging.getLogger(__name__)

DOMAIN = "mt5"
ENGINE_STALE_MIN = 30          # the engine writes its status every cycle (seconds); older = it is not running
REALERT_S = 12 * 3600


class FxWatch:
    def __init__(self, settings: Settings, events: asyncio.Queue, root: Path = PROJECT_ROOT):
        self.s = settings
        self.events = events
        self.root = root
        self.failures = Incidents(lambda text: self.emit(text, kind="alert", once=True), hard_grace_s=600, settle_s=0,
                                  remind_s=86400)
        self.state_path = root / "state" / "fx_watch.json"
        try:
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            self.state = {}
        st = root / "state"
        # first start: begin after what already exists (no flood of old records)
        self.state.setdefault("runs_seen", len(_lines(st / "fx_agent_runs.jsonl")))
        self.state.setdefault("skips_seen", len(_lines(st / "fx_agent_skips.jsonl")))
        self.state.setdefault("gate_run_id", _max_id(st / "fx_registry.sqlite", "runs", "id"))
        self.state.setdefault("sweep_mtime", self._sweep_mtime())
        self.state.setdefault("alerted", {})
        self.state.setdefault("calendar", None)
        self.state.setdefault("disabled", sorted(self._disabled(self._engine())))
        self.state.setdefault("lab_disabled", sorted(self._disabled(self._engine("lab"))))
        self.state.setdefault("lab_alarms", sorted(self._lab_alarms()))
        self.state.setdefault("lab_calendar", None)

    def _save(self) -> None:
        self.state_path.write_text(json.dumps(self.state, indent=1), encoding="utf-8")

    def _engine(self, lane: str = "main") -> dict:
        d = self.root / "state" / "fx" / ("lab" if lane == "lab" else "")
        try:
            return json.loads((d / "engine_status.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {}

    def _lab_eval(self) -> dict:
        try:
            return json.loads((self.root / "state" / "fx" / "lab" / "lab_eval.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {}

    def _lab_alarms(self) -> set[str]:
        return {f"{r['name']}@{r['version']}" for r in self._lab_eval().get("rows") or [] if r.get("alarm")}

    def _sweep_mtime(self) -> float | None:
        p = self.root / "reports" / "fx_factors.md"
        return p.stat().st_mtime if p.exists() else None

    @staticmethod
    def _disabled(st: dict) -> set[str]:
        return {f"{n}@{b.get('version')}" for n, b in (st.get("books") or {}).items() if b.get("status") == "disabled"}

    async def emit(self, text: str, file: str | None = None, kind: str = "daily", **extra) -> None:
        ev = {"kind": kind, "text": text, "domain": DOMAIN, **extra}
        if file:
            ev["file"] = file
        await self.events.put(ev)

    async def _once(self, key: str, text: str) -> None:
        """An alert at most every REALERT_S per key."""
        if time.time() - float(self.state["alerted"].get(key, 0)) > REALERT_S:
            self.state["alerted"][key] = time.time()
            await self.emit(text, kind="alert", once=True)

    async def check_agent_runs(self) -> None:
        lines = _lines(self.root / "state" / "fx_agent_runs.jsonl")
        for line in lines[self.state["runs_seen"]:]:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            from ..agent.report import daily_report_path

            report = daily_report_path(r["started"], self.root / "reports" / "fx_daily")
            strat = ", ".join(f"`{s['name']}`→**{s['to']}**" for s in r.get("strategies", [])) or "なし"
            mins = (r["finished"] - r["started"]) / 60
            await self.emit(f"📓 FX の研究エージェント run `{r['run_id']}` 完了（{mins:.1f}分）\n検証: {strat}",
                            file=str(report) if report.exists() else None)
            for w in r.get("warnings", []):
                await self.emit(f"⚠ FX agent run {r['run_id']}: {w}")
            from ..agent.strategy_status import status_path

            try:      # strategy status after the 日報: the FX strategy channel
                text = status_path(r["started"], "fx", self.root).read_text(encoding="utf-8")
                await self.emit(text, kind="strategy")
            except OSError:
                pass
        self.state["runs_seen"] = len(lines)

    async def check_agent_skips(self) -> None:
        await post_agent_skips(self, self.root / "state" / "fx_agent_skips.jsonl", "FX の研究エージェント")

    async def check_gate(self) -> None:
        for r in _rows_after(self.root / "state" / "fx_registry.sqlite",
                             "select id, name, passed, oos_json, dsr_json, checks_json, report from runs "
                             "where id > ? order by id", self.state["gate_run_id"]):
            self.state["gate_run_id"] = r["id"]
            oos = json.loads(r["oos_json"] or "{}")
            dsr = json.loads(r["dsr_json"] or "{}")
            failed = [k for k, v in json.loads(r["checks_json"] or "{}").items() if not v[0]]
            await self.emit(f"🧪 FX のゲート `{r['name']}`: **{'PASS' if r['passed'] else 'FAIL'}**"
                            f"（OOS {oos.get('total_return', 0):+.1%}（レバレッジなし）, SR {oos.get('sharpe', 0):.2f}, "
                            f"DSR {dsr.get('dsr', 0):.3f}, holdout {oos.get('holdout_return', 0):+.1%}）"
                            + (f"\n不合格: {', '.join(failed)}" if failed else
                               "\n→ デモ口座のエンジンがこの版をゲートの Sharpe で取引します"),
                            file=self._report(r["report"]))

    def _report(self, p: str | None) -> str | None:
        if not p:
            return None
        f = Path(p) if Path(p).is_absolute() else self.root / p
        return str(f) if f.exists() else None

    async def check_engine(self, lane: str = "main") -> None:
        lab = lane == "lab"
        st = self._engine(lane)
        if not st:
            return                                  # never started: nothing to watch yet
        who = "FX 実験室（デモ口座 2）" if lab else "FX デモ口座"
        task = "botterter-fx-engine-lab" if lab else "botterter-fx-engine"
        flag = " --lane lab" if lab else ""
        pre = "lab_" if lab else ""
        age_min = (time.time() * 1000 - float(st.get("ts") or 0)) / 60_000
        if age_min > ENGINE_STALE_MIN:
            await self._once(f"{pre}engine_stale",
                             f"⚠ {who}のエンジンの状態が {age_min:.0f} 分更新されていません。タスク {task} とブリッジ"
                             f"（MT5 端末）を確認してください（logs/fx_engine{'_lab' if lab else ''}.log）。")
        if st.get("stopped"):
            await self._once(f"{pre}account_stop",
                             f"🛑 {who}が口座停止ラインに達し、全ポジションを閉じました。新規の建玉は止まっています"
                             f"（再開は `botterter fx engine{flag} --resume`）。")
        cal = (st.get("calendar") or {}).get("state")
        if cal != self.state.get(f"{pre}calendar"):
            prev, self.state[f"{pre}calendar"] = self.state.get(f"{pre}calendar"), cal
            if cal != "on" and cal is not None:
                await self.emit(f"⚠ {who}: 経済指標カレンダーが「{cal}」です: 指標発表前のポジション整理が止まって"
                                "います。MT5 端末のサービス BotterterCalendar を確認してください。", kind="alert")
            elif cal == "on" and prev not in (None, "on"):
                await self.emit(f"✅ {who}: 経済指標カレンダーが復旧しました（指標発表前のポジション整理が再開）。")
        dis = self._disabled(st)
        new = sorted(dis - set(self.state.get(f"{pre}disabled") or []))
        books = st.get("books") or {}
        if lab and new:                             # the lab runs many drafts: one message per check
            await self.emit(f"⏸ {who}で停止した戦略 {len(new)} 本: " + "、".join(
                f"`{k.split('@', 1)[0]}`（{(books.get(k.split('@', 1)[0]) or {}).get('reason') or '?'}）"
                for k in new))
        for key in ([] if lab else new):
            n = key.split("@", 1)[0]
            b = books.get(n) or {}
            await self.emit(f"⏸ FX 戦略 `{n}`（v{b.get('version')}）を停止しました: {b.get('reason') or '?'}",
                            kind="alert")
        self.state[f"{pre}disabled"] = sorted(dis)

    async def check_lab(self) -> None:
        """The lab engine's alerts and the lab's alarms (fx/lab.py): each alarm once per strategy version; the human
        decides what follows."""
        await self.check_engine("lab")
        seen = set(self.state.get("lab_alarms") or [])
        for r in self._lab_eval().get("rows") or []:
            key = f"{r['name']}@{r['version']}"
            if not r.get("alarm") or key in seen:
                continue
            seen.add(key)
            if r.get("lab_only"):
                step = ("e-BH も通過: 本番想定の口座へ移すか（config/fx.yaml lab.promoted）をご判断ください"
                        if r.get("survives_bh") else
                        "e-BH は未通過: M5〜M30 の昇格には e-BH の通過が要るので、実験室で続けます")
            else:
                step = ("H1〜D1: FX ゲートにかけるかをご判断ください（lab/ のファイルは変更せずに strategies/fx/ へ移して"
                        "からゲートへ）")
            await self.emit(f"🔬 FX 実験室のアラーム: `{r['name']}`（v{r['version']}, {r.get('tf')}）"
                            f" e = {r['e']:.1f}、{r['days']} 日、{r['trades']} 取引、累積 {r['cum_ret']:+.1%}"
                            f"（レバレッジなし、スワップ除く）、最大DD {r['max_dd']:.1%}\n→ {step}",
                            file=str(self.root / "reports" / "fx_lab.md"), kind="alert")
        self.state["lab_alarms"] = sorted(seen)

    async def check_sweep(self) -> None:
        m = self._sweep_mtime()
        if m is None or m == self.state.get("sweep_mtime"):
            return
        self.state["sweep_mtime"] = m
        text = (self.root / "reports" / "fx_factors.md").read_text(encoding="utf-8")
        hit = re.search(r"## Leads \((\d+)\)", text)
        await self.emit(f"📊 FX のルール総当たりを更新しました: リード {hit.group(1) if hit else '?'} 件"
                        "（候補であって証拠ではありません。戦略にしてゲートで判定します）",
                        file=str(self.root / "reports" / "fx_factors.md"))

    async def tick(self) -> None:
        for fn in (self.check_agent_runs, self.check_agent_skips, self.check_gate, self.check_engine,
                   self.check_lab, self.check_sweep):
            try:
                await fn()
                await self.failures.ok(fn.__name__)
            except Exception as e:
                await self.failures.fail(fn.__name__, f"FX の定期チェック `{fn.__name__}`", e,
                                         "このチェックが出すはずの通知が届きません")
        self._save()

    async def run(self) -> None:
        while True:
            await self.tick()
            await asyncio.sleep(120)
