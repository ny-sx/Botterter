"""Ops service: paper runtime + monitors + Discord, in one process (NSSM service botterter-ops, LocalSystem)."""
from __future__ import annotations

import asyncio
import json
import logging
import time

import pandas as pd
import yaml

from ..config import PROJECT_ROOT, Settings
from ..pipeline.registry import Registry
from .paper import PaperLedger, PaperRuntime
from .protected import KillSwitch, SecretsUnavailable, load_secrets

log = logging.getLogger(__name__)


def paper_ready(name: str, st: dict, gate: dict) -> tuple[bool, list[str]]:
    """Paper is the only real out-of-sample test. Ready for an approval request only when it ran long enough,
    with enough independent rebalances, without falling below what the backtest implies, the latest
    independent review is not a reject, and the passing gate run was judged under the current rules."""
    from ..agent.review import latest_review
    from ..backtest.gate import rules_hash
    from .live import strategy_gate_oos
    from .live_monitor import degradation_z, expected_hourly

    why = []
    if st["days"] < float(gate.get("paper_min_days", 21)):
        why.append(f"paper {st['days']:.1f}d < {gate.get('paper_min_days', 21)}d")
    if st.get("rebalances", 0) < int(gate.get("paper_min_rebalances", 7)):
        why.append(f"rebalances {st.get('rebalances', 0)} < {gate.get('paper_min_rebalances', 7)}")
    oos = strategy_gate_oos(name) or {}
    exp = expected_hourly(oos)
    if exp is not None:
        z = degradation_z(st["equity"] - st["capital"], st["capital"], st["days"] * 24, *exp)
        if z < float(gate.get("paper_min_z", -1.0)):
            why.append(f"paper z {z:.2f} < {gate.get('paper_min_z', -1.0)} vs backtest")
    rv = latest_review(name)
    if rv is not None and rv.get("verdict") == "reject":
        why.append("latest independent review is reject")
    if oos.get("rules") and oos["rules"] != rules_hash():
        why.append("passing gate run was judged under older rules: re-run the gate")
    return not why, why


def paper_evidence_text(name: str, st: dict, gate: dict) -> str:
    from .live import strategy_gate_oos
    from .live_monitor import degradation_z, expected_hourly

    exp = expected_hourly(strategy_gate_oos(name) or {})
    z = degradation_z(st["equity"] - st["capital"], st["capital"], st["days"] * 24, *exp) if exp else float("nan")
    ms = st.get("maker_share")
    return (f"paper の証拠: {st.get('rebalances', 0)} 回の独立したリバランス、バックテスト比 z={z:+.2f}"
            + (f"、メイカー約定率 {ms:.0%}" if ms is not None else ""))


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

    async def check_signal_worker(self) -> None:
        """The signal worker (separate low-privilege service) must refresh state/signals/_worker.json hourly."""
        if not any(r["status"] in ("paper", "live_small", "live") for r in Registry().list()):
            return
        from .signals import SIGNAL_DIR

        p = SIGNAL_DIR / "_worker.json"
        try:
            age = time.time() - json.loads(p.read_text(encoding="utf-8"))["updated"]
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            age = float("inf")
        if age > 2 * 3600:
            await self.alert_once("signals_stale", f"⚠ signal worker not updating ({age / 3600:.1f}h). "
                                                   f"Paper/live get no targets. Check the botterter-signals service.", 3600)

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
            ready, _ = paper_ready(r["name"], st, gate)
            if ready and r["name"] not in self.state["approval_requested"]:
                self.state["approval_requested"].append(r["name"])
                dep = await asyncio.to_thread(self.deployability_text, r)
                await self.emit("approval", "\n".join([self.approval_text(r, st, risk),
                                                       paper_evidence_text(r["name"], st, gate), dep,
                                                       self.review_text(r["name"])]), strategy=r["name"])

    @staticmethod
    def deployability_text(r) -> str:
        """From the signal worker's latest weights (numbers only: this process never runs strategy code)."""
        from .live import RiskLimits, deployability, fit_to_scale, strategy_data_confidence, strategy_oos_max_dd
        from .signals import SIGNAL_DIR

        L = RiskLimits.load()
        dd = strategy_oos_max_dd(r["name"])
        full = L.bot_capital(dd)
        conf = strategy_data_confidence(r["name"]) if L.data_confidence_sizing else 1.0
        try:
            d = json.loads((SIGNAL_DIR / f"{r['name']}.json").read_text(encoding="utf-8"))
            w = pd.Series(d.get("weights") or {}, dtype=float)
        except (FileNotFoundError, json.JSONDecodeError):
            return "デプロイ可能性: 計算できず（シグナルファイルなし）"
        if w.empty:
            return "デプロイ可能性: 計算できず（直近シグナルが空）"
        floor = max(conf, L.min_data_confidence)
        w2, cap, note = fit_to_scale(w, full, floor, L)
        kept, frac = deployability(w2, cap, L.min_order_usd, L.round_up_ratio)
        verdict = "✅ 取引可能" if frac >= L.min_deployable else "❌ **このままでは本番で取引されません**"
        worst = full * max(abs(dd or 0), L.min_dd_assumed) * L.dd_stress_factor
        return (f"本番サイズ: bot資金 ${full:,.0f}（損失予算 {L.per_bot_loss_budget_pct:.0f}% = 想定最悪 ${worst:,.0f}、"
                f"バックテストDD {abs(dd or 0):.1%} × {L.dd_stress_factor}、データ確信度 {conf:.0%} → {note or 'size 100%'}）\n"
                f"デプロイ可能性: {int((w != 0).sum())} 銘柄中 {len(kept)} 銘柄が最小注文 ${L.min_order_usd:.0f} 以上、"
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
            for fn in (self.check_collector, self.check_signal_worker, self.check_agent_runs, self.check_paper):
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
