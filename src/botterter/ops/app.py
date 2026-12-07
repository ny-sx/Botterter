"""Ops service: paper runtime + monitors + Discord, in one process (NSSM service botterter-ops, LocalSystem)."""
from __future__ import annotations

import asyncio
import json
import logging
import time

import yaml

from ..config import PROJECT_ROOT, Settings
from ..pipeline.registry import Registry
from .paper import PaperLedger, PaperRuntime
from .protected import KillSwitch, SecretsUnavailable, load_secrets

log = logging.getLogger(__name__)


class Monitor:
    """Watches files written by other processes and turns changes into Discord events."""

    def __init__(self, settings: Settings, events: asyncio.Queue, ledger: PaperLedger):
        self.s = settings
        self.events = events
        self.ledger = ledger
        self.state_path = PROJECT_ROOT / "state" / "ops_monitor.json"
        try:
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            self.state = {}
        self.state.setdefault("agent_runs_seen", self._agent_run_count())
        self.state.setdefault("alerted", {})
        self.state.setdefault("approval_requested", [])

    def _save(self) -> None:
        self.state_path.write_text(json.dumps(self.state, indent=1), encoding="utf-8")

    async def emit(self, kind: str, text: str, **extra) -> None:
        await self.events.put({"kind": kind, "text": text, **extra})

    async def alert_once(self, key: str, text: str, every_s: float = 1800) -> None:
        last = self.state["alerted"].get(key, 0)
        if time.time() - last >= every_s:
            self.state["alerted"][key] = time.time()
            await self.emit("alert", text)

    @staticmethod
    def _agent_run_count() -> int:
        p = PROJECT_ROOT / "state" / "agent_runs.jsonl"
        return len(p.read_text(encoding="utf-8").splitlines()) if p.exists() else 0

    async def check_collector(self) -> None:
        p = self.s.data_dir / "_status.json"
        if not p.exists():
            return await self.alert_once("collector_missing", "⚠ collector status file missing")
        d = json.loads(p.read_text(encoding="utf-8"))
        age = time.time() - d["updated"]
        if age > 300 or d.get("stopped"):
            await self.alert_once("collector_stale", f"⚠ collector not updating ({age:.0f}s). Check the botterter-collector service.")
        for name, c in d["components"].items():
            if c.get("last_error_at") and time.time() - c["last_error_at"] < 120 and c.get("errors", 0) >= 5:
                await self.alert_once(f"err:{name}", f"⚠ {name}: {c['errors']} errors, last: {c['last_error'][:300]}", 3600)

    async def check_agent_runs(self) -> None:
        p = PROJECT_ROOT / "state" / "agent_runs.jsonl"
        if not p.exists():
            return
        lines = p.read_text(encoding="utf-8").splitlines()
        for line in lines[self.state["agent_runs_seen"]:]:
            r = json.loads(line)
            strat = ", ".join(f"`{s['name']}`→**{s['to']}**" for s in r.get("strategies", [])) or "なし"
            mins = (r["finished"] - r["started"]) / 60
            from ..agent.report import daily_report_path

            report = daily_report_path(r["started"])
            if not report.exists():   # reports written before 2026-12-07 used YYYY-MM-DD.md
                report = PROJECT_ROOT / "reports" / "daily" / time.strftime("%Y-%m-%d.md", time.localtime(r["started"]))
            await self.emit("daily", f"📓 研究エージェント run `{r['run_id']}` 完了（{mins:.1f}分, API換算 ${r.get('cost_usd_equiv') or 0:.2f}）\n"
                                     f"検証: {strat}", file=str(report) if report.exists() else None)
            for w in r.get("warnings", []):
                await self.emit("alert", f"⚠ agent run {r['run_id']}: {w}")
        self.state["agent_runs_seen"] = len(lines)

    async def check_paper(self) -> None:
        risk = yaml.safe_load((PROJECT_ROOT / "config" / "risk_limits.yaml").read_text(encoding="utf-8"))
        gate = yaml.safe_load((PROJECT_ROOT / "config" / "gate.yaml").read_text(encoding="utf-8"))
        reg = Registry()
        for r in reg.list():
            if r["status"] != "paper":
                continue
            st = self.ledger.stats(r["name"])
            if not st:
                continue
            if st["max_drawdown"] < -risk["max_drawdown_pct"] / 100:
                await self.alert_once(f"paperdd:{r['name']}", f"⚠ paper {r['name']} drawdown {st['max_drawdown']:.1%} "
                                                              f"exceeds the live limit ({risk['max_drawdown_pct']}%)", 6 * 3600)
            ready = st["days"] >= gate.get("paper_min_days", 3) and st["fills"] >= 10
            if ready and r["name"] not in self.state["approval_requested"]:
                self.state["approval_requested"].append(r["name"])
                dep = await asyncio.to_thread(self.deployability_text, r)
                await self.emit("approval", self.approval_text(r, st, risk) + "\n" + dep + "\n" + self.review_text(r["name"]),
                                strategy=r["name"])

    @staticmethod
    def deployability_text(r) -> str:
        from .live import (RiskLimits, deployability, min_deployable_scale, strategy_data_confidence,
                           strategy_oos_max_dd)
        from .paper import HOUR, compute_signal

        L = RiskLimits.load()
        dd = strategy_oos_max_dd(r["name"])
        full = L.bot_capital(dd)
        conf = strategy_data_confidence(r["name"]) if L.data_confidence_sizing else 1.0
        hour = int(time.time() * 1000) // HOUR * HOUR - 2 * HOUR
        sig = compute_signal(r, hour, 30)
        if sig is None:
            return "デプロイ可能性: 計算できず（シグナルなし）"
        w = sig[0][sig[0] != 0]
        if conf < L.min_data_confidence:
            return f"データ確信度 {conf:.0%} < {L.min_data_confidence:.0%}: ❌ **データ不足のため本番では取引されません**"
        scale = min_deployable_scale(w, full, conf, L) if conf < 1 else 1.0
        cap = full * scale
        kept, frac = deployability(w, cap, L.min_order_usd, L.round_up_ratio)
        verdict = "✅ 取引可能" if frac >= L.min_deployable else "❌ **このままでは本番で取引されません**"
        worst = cap * max(abs(dd or 0), L.min_dd_assumed) * L.dd_stress_factor
        return (f"本番サイズ: bot資金 ${cap:,.0f}（損失予算 {L.per_bot_loss_budget_pct:.0f}% = 想定最悪 ${worst:,.0f}、"
                f"バックテストDD {abs(dd or 0):.1%} × {L.dd_stress_factor}、データ確信度 {conf:.0%} → サイズ {scale:.0%}）\n"
                f"デプロイ可能性: {len(w)} 銘柄中 {len(kept)} 銘柄が最小注文 ${L.min_order_usd:.0f} 以上、"
                f"目標グロスの {frac:.0%} を再現可能 → {verdict}")

    @staticmethod
    def review_text(name: str) -> str:
        from ..agent.review import latest_review

        rv = latest_review(name)
        if rv is None:
            return "独立レビュー: 未実施"
        mark = {"ok": "✅ 問題なし", "concern": "⚠ 懸念あり", "reject": "❌ 却下", "error": "？ 失敗"}.get(rv["verdict"], rv["verdict"])
        issues = "".join(f"\n　・[{i.get('severity')}] {i.get('title')}" for i in rv.get("issues", [])[:5])
        return f"独立レビュー: {mark} — {rv.get('summary', '')[:400]}{issues}\n（詳細: `{rv.get('file')}`）"

    @staticmethod
    def approval_text(r, st: dict, risk: dict) -> str:
        return (f"🧾 **承認依頼: `{r['name']}` を live_small へ？**\n"
                f"paper {st['days']:.1f}日: リターン {st['return']:+.2%}, 最大DD {st['max_drawdown']:.1%}, "
                f"約定 {st['fills']}回, 実測スリッページ平均 {st['avg_slip_bps'] or 0:+.2f} bps, "
                f"手数料 ${st['fees']:.2f}, funding支払 ${st['funding_paid']:.2f}\n"
                f"口座全体: レバ上限 {risk['max_leverage']}x, 最高値から -{risk['max_drawdown_pct']}% / "
                f"1日 -{risk['daily_loss_pct']}% でキルスイッチ\n"
                f"バックテスト: `{r['last_report']}`")

    async def run(self) -> None:
        while True:
            for fn in (self.check_collector, self.check_agent_runs, self.check_paper):
                try:
                    await fn()
                except Exception:
                    log.exception("monitor %s failed", fn.__name__)
            self._save()
            await asyncio.sleep(60)


async def run_ops(settings: Settings) -> None:
    events: asyncio.Queue = asyncio.Queue()
    ledger = PaperLedger()
    paper = PaperRuntime(settings, events, ledger, KillSwitch())
    monitor = Monitor(settings, events, ledger)
    from .live import LiveRuntime

    from .live_monitor import LiveMonitor

    live = LiveRuntime(settings, events)
    live_monitor = LiveMonitor(live)
    tasks = [paper.run(), monitor.run(), live.run(), live.guard(), live_monitor.run()]
    try:
        secrets = load_secrets()
        if not secrets.get("DISCORD_BOT_TOKEN"):
            raise SecretsUnavailable("DISCORD_BOT_TOKEN empty")
        from .discord_bot import OpsBot

        bot = OpsBot(secrets, events)
        bot.live = live
        tasks.append(bot.start(secrets["DISCORD_BOT_TOKEN"]))
    except SecretsUnavailable as e:
        log.warning("Discord disabled: %s — events will only be logged", e)

        async def drain():
            while True:
                ev = await events.get()
                log.info("[%s] %s", ev["kind"], ev["text"])
        tasks.append(drain())
    await asyncio.gather(*tasks)
