"""Per-bot continue / shrink / retire decisions for live strategies (deterministic, outside the LLM).

Hourly:
  1. Hard stop   bot P&L <= -(per_bot_loss_budget_pct x base)                 -> retire + flatten now
  2. Degradation z = (realized return - expected) / (sigma sqrt(hours)) vs the gate's OOS stats
                 z < z_breach (lower 2.5%) after min_hours                     -> size x half_mult + warn
                 still below after persist_hours                               -> retire + flatten
                 back above                                                    -> restore size
Daily:
  3. Cost drift  live avg slippage > slip_ratio x paper avg slippage           -> warn
Weekly:
  4. Re-validation  gate on the latest 200 days fails                          -> Discord buttons (human decides)
                    (the gate runs in the signal worker, ops/signals.py; this reads its result file)
Decided with the operator on 2026-12-07.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import time
from dataclasses import dataclass
from pathlib import Path

import yaml

from ..config import PROJECT_ROOT
from ..pipeline.registry import Registry
from .paper import HOUR, PaperLedger
from .protected import RUNTIME_DIR, record_approval

log = logging.getLogger(__name__)
HOURS_PER_YEAR = 24 * 365


@dataclass
class MonitorConfig:
    z_breach: float = -1.96
    min_hours: float = 48
    persist_hours: float = 72
    half_mult: float = 0.5
    slip_ratio: float = 2.0
    min_fills_for_slip: int = 20
    reval_days: float = 7

    @classmethod
    def load(cls) -> MonitorConfig:
        d = yaml.safe_load((PROJECT_ROOT / "config" / "risk_limits.yaml").read_text(encoding="utf-8"))
        m = d.get("live_monitor", {}) or {}
        return cls(**{k: type(getattr(cls, k))(v) for k, v in m.items() if hasattr(cls, k)})


def expected_hourly(oos: dict) -> tuple[float, float] | None:
    """(mean, sd) of hourly return implied by the gate's OOS stats (1h strategies)."""
    try:
        mu = math.log1p(float(oos["total_return"])) / float(oos["bars"])
        sd = float(oos["ann_vol"]) / math.sqrt(HOURS_PER_YEAR)
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None
    return (mu, sd) if sd > 0 else None


def degradation_z(pnl_usd: float, capital: float, hours: float, mu_h: float, sd_h: float) -> float:
    """How many standard deviations the realized return sits below/above what the backtest implies."""
    if capital <= 0 or hours <= 0:
        return 0.0
    realized = math.log1p(max(pnl_usd / capital, -0.999))
    return (realized - hours * mu_h) / (sd_h * math.sqrt(hours))


def decide(z: float, hours: float, state: dict, cfg: MonitorConfig, now: float) -> str:
    """'ok' | 'shrink' | 'restore' | 'retire' | 'hold' given the bot's current degradation z and state."""
    if hours < cfg.min_hours:
        return "ok"
    below = z < cfg.z_breach
    warned = state.get("warn_since")
    if below and warned is None:
        return "shrink"
    if below and now - warned >= cfg.persist_hours * 3600:
        return "retire"
    if below:
        return "hold"
    return "restore" if warned is not None else "ok"


class LiveMonitor:
    def __init__(self, runtime, cfg: MonitorConfig | None = None, state_path: Path | None = None):
        self.rt = runtime
        self.cfg = cfg or MonitorConfig.load()
        self.state_path = state_path or RUNTIME_DIR / "live_monitor.json"
        try:
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.state = {}
        runtime.monitor = self

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=1), encoding="utf-8")

    def multiplier(self, name: str) -> float:
        return float(self.state.get(name, {}).get("mult", 1.0))

    @staticmethod
    def _latest_oos(name: str) -> dict | None:
        row = Registry().db.execute("select oos_json from runs where name = ? and passed = 1 order by ts desc limit 1",
                                    (name,)).fetchone()
        return json.loads(row[0]) if row else None

    @staticmethod
    def _paper_slip(name: str) -> float | None:
        p = RUNTIME_DIR / "paper.sqlite"
        if not p.exists():
            return None
        st = PaperLedger(p).stats(name)
        return st.get("avg_slip_bps") if st else None

    async def retire(self, name: str, reason: str) -> None:
        reg = Registry()
        row = reg.get(name)
        if row is not None and row["status"] in ("live_small", "live"):
            reg.transition(name, "retired", "monitor", reason)
        record_approval(name, "retire", 0)            # revoke: the live runtime stops trading it
        self.state.setdefault(name, {})["retired"] = time.time()
        self._save()
        self._wiki_note(name, f"自動退役: {reason}")
        await self.rt.emit("alert", f"🪦 **{name} を退役させました**: {reason}\nポジションを決済します。"
                                    f"次の研究エージェントの回で wiki に事後検証を書きます。")
        await self.rebalance_now()

    async def rebalance_now(self) -> None:
        hour = (int(time.time() * 1000)) // HOUR * HOUR - HOUR
        try:
            await self.rt.cycle(hour)
        except Exception as e:
            log.exception("rebalance after monitor action failed")
            await self.rt.emit("alert", f"monitor rebalance failed: {type(e).__name__}: {e}")

    @staticmethod
    def _wiki_note(name: str, text: str) -> None:
        for sub in ("edges", "failed"):
            p = PROJECT_ROOT / "wiki" / sub / f"{name}.md"
            if p.exists():
                with p.open("a", encoding="utf-8") as f:
                    f.write(f"\n- {time.strftime('%Y-%m-%d')}: {text}（live monitor が自動記録）\n")
                return

    async def end_pilot(self, name: str, reason: str) -> None:
        """Stop a pilot: revoke it (paper keeps running; the strategy can still earn the full approval) and close
        its live positions."""
        record_approval(name, "pilot_stop", 0)
        self.state.setdefault(name, {})["pilot_ended"] = time.time()
        self._save()
        self._wiki_note(name, f"パイロット停止: {reason}")
        await self.rt.emit("alert", f"🧪 **{name} のパイロットを停止しました**: {reason}\n"
                                    f"本番のポジションを決済します。ペーパー運用は続けます。")
        await self.rebalance_now()

    @staticmethod
    def _paper_short(name: str) -> str | None:
        """Reason to stop a pilot if paper is significantly below its backtest (same e-test as the approval)."""
        p = RUNTIME_DIR / "paper.sqlite"
        if not p.exists():
            return None
        st = PaperLedger(p).stats(name)
        if not st:
            return None
        from .app import gate_config, paper_sequential
        from .live import strategy_gate_oos

        seq = paper_sequential(st, expected_hourly(strategy_gate_oos(name) or {}))
        need = 1.0 / float(gate_config().get("paper_seq_alpha", 0.05))
        if seq and seq["e_short"] >= need:
            return f"ペーパー運用がバックテストを有意に下回った（e={seq['e_short']:.3g}、{seq['days']}日）"
        return None

    async def check_pilot(self, name: str, st: dict, s: dict, now: float) -> None:
        L = self.rt.risk.limits
        pnl = st["equity"] - st["capital"]
        budget = L.pilot_budget_usd()
        if pnl <= -budget:
            return await self.end_pilot(name, f"損失 ${-pnl:,.2f} がパイロットの損失予算 ${budget:,.2f} に到達")
        why = self._paper_short(name)
        if why:
            return await self.end_pilot(name, why)
        self._check_slippage(name, st, s, now)

    def _check_slippage(self, name: str, st: dict, s: dict, now: float) -> None:
        if now - s.get("last_slip_check", 0) >= 86400 and st["fills"] >= self.cfg.min_fills_for_slip:
            s["last_slip_check"] = now
            ref = self._paper_slip(name)
            live_slip = st["avg_slip_bps"] or 0.0
            if ref is not None and live_slip > self.cfg.slip_ratio * max(ref, 1.0):
                s["slip_alert"] = (f"⚠ **{name}** の実際のスリッページ {live_slip:+.2f} bps が、ペーパー運用の "
                                   f"{ref:+.2f} bps の{self.cfg.slip_ratio:.0f}倍を超えています。コスト前提が崩れている可能性があります。")

    async def check(self, now: float | None = None) -> None:
        now = now or time.time()
        L = self.rt.risk.limits
        piloted = self.rt.pilot_names() if hasattr(self.rt, "pilot_names") else set()
        for row in self.rt.eligible():
            name = row["name"]
            st = self.rt.ledger.stats(name)
            if not st:
                continue
            s = self.state.setdefault(name, {"mult": 1.0, "warn_since": None})
            if name in piloted and row["status"] == "paper":
                s["phase"] = "pilot"
                await self.check_pilot(name, st, s, now)
                await self._flush_slip_alert(s)
                continue
            if s.get("phase") == "pilot":
                # promoted from pilot to full size: judge the full-size bot from here, not the pilot's history
                s.update(phase="full", base_pnl=st["equity"] - st["capital"], base_t=now, base_fills=st["fills"])
            pnl = st["equity"] - st["capital"] - s.get("base_pnl", 0.0)
            hours = (now - s.get("base_t", st["started"])) / 3600
            if s.get("base_t"):
                st = {**st, "capital": getattr(self.rt, "_capital", {}).get(name) or st["capital"]}
            # 1. hard stop at the bot's loss budget
            budget = L.base() * L.per_bot_loss_budget_pct / 100 if L.per_bot_loss_budget_pct > 0 else st["capital"] * 0.2
            if pnl <= -budget:
                await self.retire(name, f"損失 ${-pnl:,.2f} が bot の損失予算 ${budget:,.2f} に到達")
                continue
            # 2. degradation vs the backtest
            exp = expected_hourly(self._latest_oos(name) or {})
            if exp is not None:
                z = degradation_z(pnl, st["capital"], hours, *exp)
                s["last_z"], s["last_check"] = z, now
                action = decide(z, hours, s, self.cfg, now)
                if action == "shrink":
                    s["warn_since"], s["mult"] = now, self.cfg.half_mult
                    self._save()
                    await self.rt.emit("alert", f"⚠ **{name}** の成績が想定の下位2.5%を下回りました"
                                                f"（z={z:.2f}、{hours / 24:.1f}日で ${pnl:+,.2f}）。建玉を半分にします。"
                                                f"{self.cfg.persist_hours / 24:.0f}日後も下回っていれば退役します。")
                    await self.rebalance_now()
                elif action == "retire":
                    await self.retire(name, f"成績が{self.cfg.persist_hours / 24:.0f}日間、想定の下位2.5%を下回り続けた"
                                            f"（z={z:.2f}）")
                    continue
                elif action == "restore":
                    s["warn_since"], s["mult"] = None, 1.0
                    self._save()
                    await self.rt.emit("alert", f"✅ **{name}** の成績が想定範囲に戻りました（z={z:.2f}）。建玉を元に戻します。")
                    await self.rebalance_now()
            # 3. cost drift (once a day)
            self._check_slippage(name, st, s, now)
            await self._flush_slip_alert(s)
            # 4. weekly re-validation (human decides): new result from the signal worker?
            r = self._reval_result(name)
            if r is not None and r.get("ts", 0) > s.get("last_reval", 0):
                s["last_reval"] = r["ts"]
                self._save()
                await self.report_revalidation(name, r)
            elif now - max(s.get("last_reval", 0), st["started"]) > (self.cfg.reval_days + 2) * 86400:
                if now - s.get("reval_stale_alert", 0) > 86400:
                    s["reval_stale_alert"] = now
                    await self.rt.emit("alert", f"⚠ {name}: 週次再検証の結果が {self.cfg.reval_days + 2:.0f} 日以上ありません"
                                                f"（botterter-signals サービスを確認してください）")
        self._save()

    async def _flush_slip_alert(self, s: dict) -> None:
        msg = s.pop("slip_alert", None)
        if msg:
            await self.rt.emit("alert", msg)

    @staticmethod
    def _reval_result(name: str) -> dict | None:
        from .signals import REVAL_DIR

        try:
            return json.loads((REVAL_DIR / f"{name}.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return None

    async def report_revalidation(self, name: str, r: dict) -> None:
        if r["passed"]:
            await self.rt.emit("daily", f"🔁 {name} 週次再検証: 合格（OOS {r['oos_return']:+.2%}, DSR {r['dsr']:.2f}）")
        else:
            await self.rt.emit("review", f"🔁 **{name} 週次再検証: 不合格**（{', '.join(r['failed_checks'])}；"
                                         f"OOS {r['oos_return']:+.2%}, DSR {r['dsr']:.2f}）\n"
                                         f"最新データではエッジを確認できません。続けますか？（判断するまでは今のサイズで続けます）",
                               strategy=name)

    async def run(self) -> None:
        while True:
            await asyncio.sleep((20 * 60 - time.time() % 3600) % 3600 or 3600)   # next HH:20, after the HH:13 live cycle
            try:
                if self.rt._connect():
                    await self.check()
            except Exception as e:
                log.exception("live monitor failed")
                await self.rt.emit("alert", f"live monitor error: {type(e).__name__}: {e}")
