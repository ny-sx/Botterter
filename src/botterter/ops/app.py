"""Ops service: paper runtime + monitors + Discord, in one process (NSSM service botterter-ops, LocalSystem)."""
from __future__ import annotations

import asyncio
import json
import logging
import math
import time

import numpy as np
import pandas as pd
import yaml

from ..config import PROJECT_ROOT, Settings
from ..pipeline.registry import Registry
from .alerts import Incidents, clean_text, duration, explain, service_paused
from .paper import PaperLedger, PaperRuntime
from .post_merge import AT_PC, HARMLESS
from .protected import KillSwitch, SecretsUnavailable, load_secrets

log = logging.getLogger(__name__)


def gate_config() -> dict:
    return yaml.safe_load((PROJECT_ROOT / "config" / "gate.yaml").read_text(encoding="utf-8")) or {}


def pilot_ready(name: str, st: dict | None, gate: dict, active_pilots: int, max_pilots: int) -> tuple[bool, list[str]]:
    """A pilot (live at a small size, in parallel with paper; decided 2026-12-08) may be requested as soon as the
    strategy passed the gate under the current rules, its independent review is done and not a reject, the signal
    worker produced weights (paper has started), and paper is not already significantly below the backtest."""
    from ..agent.review import latest_review
    from ..backtest.gate import rules_hash
    from .live import strategy_gate_oos
    from .live_monitor import expected_hourly

    why = []
    oos = strategy_gate_oos(name) or {}
    if not oos:
        why.append("no passing gate run")
    elif oos.get("rules") and oos["rules"] != rules_hash():
        why.append("passing gate run was judged under older rules: re-run the gate")
    rv = latest_review(name)
    if rv is None:
        why.append("independent review not done yet")
    elif rv.get("verdict") in ("reject", "error"):
        why.append(f"latest independent review is {rv.get('verdict')}")
    if not st:
        why.append("paper has not started (no signal yet)")
    else:
        seq = paper_sequential(st, expected_hourly(oos))
        if seq and seq["e_short"] >= 1.0 / float(gate.get("paper_seq_alpha", 0.05)):
            why.append("paper is significantly below the backtest")
    if active_pilots >= max_pilots:
        why.append(f"{active_pilots} pilots already running (max {max_pilots})")
    return not why, why


def paper_ready(name: str, st: dict, gate: dict) -> tuple[bool, list[str]]:
    """Paper is the only real out-of-sample test. Ready for an approval request only when it ran long enough,
    with enough independent rebalances, without falling below what the backtest implies, the latest
    independent review is not a reject, and the passing gate run was judged under the current rules."""
    from ..agent.review import latest_review
    from ..backtest.gate import rules_hash
    from .live import strategy_gate_oos
    from .live_monitor import degradation_z, expected_hourly

    why = []
    oos = strategy_gate_oos(name) or {}
    exp = expected_hourly(oos)
    seq = paper_sequential(st, exp)
    need = 1.0 / float(gate.get("paper_seq_alpha", 0.05))
    early = bool(seq and seq["e_edge"] >= need and st["days"] >= float(gate.get("paper_seq_min_days", 7))
                 and st.get("rebalances", 0) >= int(gate.get("paper_seq_min_rebalances", 3)))
    if not early:
        if st["days"] < float(gate.get("paper_min_days", 21)):
            why.append(f"paper {st['days']:.1f}d < {gate.get('paper_min_days', 21)}d")
        if st.get("rebalances", 0) < int(gate.get("paper_min_rebalances", 7)):
            why.append(f"rebalances {st.get('rebalances', 0)} < {gate.get('paper_min_rebalances', 7)}")
    if seq and seq["e_short"] >= need:
        why.append(f"paper is significantly below the backtest (e={seq['e_short']:.3g} >= {need:.0f})")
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


def paper_sequential(st: dict, exp: tuple[float, float] | None) -> dict | None:
    """Anytime-valid paper evidence on complete UTC days, each day's return scaled by the backtest's daily
    volatility (inflated when paper is more volatile): e_edge against 'no edge' (mean daily return <= 0),
    e_short against 'as good as the backtest' (mean >= backtest mean). These are e-processes, so checking them
    every hour does not inflate false alarms. Strong strategies can be approved before paper_min_days; a paper
    run that falls significantly short of its backtest (costs, implementation, a dead edge) is caught early."""
    from ..discovery.estats import batch_evidence

    r = np.asarray(st.get("daily_log_returns") or [], dtype=float)
    if exp is None or len(r) == 0:
        return None
    mu_d, sd_d = 24 * exp[0], math.sqrt(24) * exp[1]
    se, zero = np.full(len(r), sd_d), np.zeros(len(r))
    return {"days": len(r), "e_edge": batch_evidence(r, zero, se).e_follow,
            "e_short": batch_evidence(mu_d - r, zero, se).e_follow}


def paper_evidence_text(name: str, st: dict, gate: dict) -> str:
    from .live import strategy_gate_oos
    from .live_monitor import degradation_z, expected_hourly

    exp = expected_hourly(strategy_gate_oos(name) or {})
    z = degradation_z(st["equity"] - st["capital"], st["capital"], st["days"] * 24, *exp) if exp else float("nan")
    ms = st.get("maker_share")
    seq = paper_sequential(st, exp)
    return (f"paper の証拠: {st.get('rebalances', 0)} 回の独立したリバランス、バックテスト比 z={z:+.2f}"
            + (f"、メイカー約定率 {ms:.0%}" if ms is not None else "")
            + (f"、逐次検定 e(エッジあり)={seq['e_edge']:.3g}・e(バックテスト未満)={seq['e_short']:.3g}"
               f"（{seq['days']}日）" if seq else ""))


def _fmt(x, spec: str, none: str = "?") -> str:
    return none if x is None else format(x, spec)


def discovery_messages(leads: dict, announced: set[str]) -> tuple[list[str], set[str]]:
    """Discord lines for forward-ledger promotions not announced yet, and for announced ones that faded.
    Returns (messages, the set of currently promoted hypothesis:side keys)."""
    msgs, current = [], set()
    for h in leads.get("promoted", []):
        key = f"{h['key']}:{h['side']}"
        current.add(key)
        if key not in announced:
            msgs.append(f"🔎 エッジ候補が昇格しました（フォワード台帳）: `{h['key']}` {h['side']} — "
                        f"e値 {_fmt(h.get('e_value'), '.0f')}、{h.get('n_events')}件 / {h.get('n_batches')}バッチ、"
                        f"コスト控除後の平均 {_fmt(h.get('mean_net_bps'), '+.1f')} bps"
                        f"（中央値 {_fmt(h.get('median_net_bps'), '+.1f')}）、勝率 {_fmt(h.get('hit_rate'), '.0%')}。"
                        f"次の研究エージェントの実行で戦略化を試みます。")
    for key in sorted(announced - current):
        msgs.append(f"🔎 エッジ候補 `{key}` の証拠が昇格ラインを下回りました（フォワード台帳）。")
    return msgs, current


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
        self.state.setdefault("pilot_requested", [])
        mon = settings.get("monitor", {}) or {}
        self.err_burst = int(mon.get("collector_error_burst", 3))          # new errors ...
        self.err_window_s = float(mon.get("collector_error_window_s", 600))  # ... within this window -> alert
        self.failures = Incidents(lambda text: self.emit("alert", text, once=True), hard_grace_s=600, settle_s=0,
                                  remind_s=86400)
        self._err_seen: dict[str, int] = {}
        self._err_hist: dict[str, list[float]] = {}
        self._access_checked: float | None = None          # check_secret_access: at the start, then once a day

    def _save(self) -> None:
        self.state_path.write_text(json.dumps(self.state, indent=1), encoding="utf-8")

    async def emit(self, kind: str, text: str, **extra) -> None:
        if kind == "alert":
            log.info("[alert] %s", text)
        await self.events.put({"kind": kind, "text": text, **extra})

    async def alert_once(self, key: str, text: str, every_s: float = 1800) -> None:
        last = self.state["alerted"].get(key, 0)
        if time.time() - last >= every_s:
            self.state["alerted"][key] = time.time()
            await self.emit("alert", text, once=True)

    async def service_state(self, key: str, service: str, label: str, age_s: float, stale_s: float, impact: str,
                            why: str = "") -> bool:
        """A resident service by the age of its status file; True while it is up. Told once per change (kept across
        ops restarts): stopped by itself, paused by the human (manual start: then silent), back. Broken: again daily."""
        told = self.state.setdefault("services", {}).get(key)
        now = time.time()
        if age_s <= stale_s:
            if told:
                self.state["services"].pop(key)
                await self.emit("alert", f"✅ {label}が動き始めました", once=True)
            return True
        state = "paused" if service_paused(service) else "down"
        if told and told["state"] == state and (state == "paused" or now - told["at"] < 86400):
            return False
        self.state["services"][key] = {"state": state, "at": now}
        if state == "paused":
            await self.emit("alert", f"⏸ {label}は停止中です（サービス {service} が手動起動の設定なので、意図した停止と"
                                     f"みなします）。再開するまで通知しません。\n影響: {impact}", once=True)
        else:
            lasted = f"{duration(age_s)}更新されていません" if math.isfinite(age_s) else "状態ファイルがありません"
            await self.emit("alert", f"⚠ {label}が止まっています（{lasted}{why}）。\n影響: {impact}\n"
                                     f"対処: 管理者の PowerShell で `Restart-Service {service}`。意図した停止なら、起動の種類を"
                                     "「手動」にすると通知しません。", once=True)
        return False

    @staticmethod
    def _agent_run_count() -> int:
        p = PROJECT_ROOT / "state" / "agent_runs.jsonl"
        return len(p.read_text(encoding="utf-8").splitlines()) if p.exists() else 0

    async def check_collector(self) -> None:
        p = self.s.data_dir / "_status.json"
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            age = time.time() - d["updated"]
        except (FileNotFoundError, KeyError):
            d, age = {}, float("inf")
        if d.get("stopped"):
            age = max(age, 301.0)               # a clean stop counts at once
        if not await self.service_state("collector", "botterter-collector", "市場データの収集", age, 300,
                                        "Hyperliquid などの市場データが溜まりません（GOLD EA には影響なし）"):
            return
        # alert on a burst (>= err_burst new errors within err_window_s), not on the cumulative counter: since
        # 2026-12-10, after 5 errors since start every single websocket reconnect used to raise an alert
        now = time.time()
        seen, hist = self._err_seen, self._err_hist
        for name, c in d["components"].items():
            n = int(c.get("errors", 0) or 0)
            prev = seen.get(name)
            seen[name] = n
            if prev is None or n <= prev:          # first look (after an ops restart) or collector restarted
                continue
            h = [t for t in hist.get(name, []) if now - t < self.err_window_s] + [now] * min(n - prev, 50)
            hist[name] = h
            if len(h) >= self.err_burst:
                await self.alert_once(f"err:{name}", f"⚠ 市場データの収集 `{name}` でエラーが続いています: {self.err_window_s / 60:.0f}分で "
                                                     f"{len(h)} 件（起動から {n} 件）。直近: "
                                                     f"{clean_text(c.get('last_error') or '不明')}\n自動で再接続を続けます。",
                                      6 * 3600)

    async def check_signal_worker(self) -> None:
        """The signal worker (separate low-privilege service) must refresh state/signals/_worker.json hourly."""
        from .signals import paper_only

        pinned = paper_only(self.s)
        if not any(r["status"] in ("paper", "live_small", "live") or r["name"] in pinned for r in Registry().list()):
            return
        from .signals import SIGNAL_DIR

        p = SIGNAL_DIR / "_worker.json"
        try:
            age = time.time() - json.loads(p.read_text(encoding="utf-8"))["updated"]
        except (FileNotFoundError, json.JSONDecodeError, KeyError):
            age = float("inf")
        await self.service_state("signals", "botterter-signals", "シグナル計算", age, 2 * 3600,
                                 "Hyperliquid の戦略（ペーパー・本番）に新しい目標が出ません（GOLD EA には影響なし）")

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
                await self.emit("alert", f"⚠ 研究エージェント `{r['run_id']}`: {w}")
            await self.emit_strategy_status(r["started"], "hl")
        self.state["agent_runs_seen"] = len(lines)

    async def emit_strategy_status(self, started: float, domain: str) -> None:
        """Post the run's strategy status (written by the research-run wrapper) after its 日報, as text only."""
        from ..agent.strategy_status import status_path

        p = status_path(started, domain)
        try:
            text = p.read_text(encoding="utf-8")
        except OSError:
            return
        ev = {"kind": "strategy", "text": text}
        if domain == "eq":
            ev["domain"] = "moomoo"
        await self.events.put(ev)

    async def check_agent_skips(self) -> None:
        """Scheduled research runs skipped because the operator was busy (cli.py writes agent_skips.jsonl)."""
        sp = PROJECT_ROOT / "state" / "agent_skips.jsonl"
        skips = sp.read_text(encoding="utf-8").splitlines() if sp.exists() else []
        seen = self.state.setdefault("agent_skips_seen", len(skips))
        for line in skips[seen:]:
            try:
                k = json.loads(line)
            except json.JSONDecodeError:
                continue
            when = time.strftime("%m/%d %H:%M", time.localtime(k.get("scheduled", 0)))
            await self.emit("daily", f"⏭ 研究エージェント {when} の回をスキップしました（{k.get('reason', '?')}）。"
                                     f"この回の日報はありません。次の定時に再実行します。")
        self.state["agent_skips_seen"] = len(skips)

    async def check_discovery(self) -> None:
        """Forward-ledger promotions (state/discovery/leads.json, rewritten by every `botterter scan`)."""
        p = PROJECT_ROOT / "state" / "discovery" / "leads.json"
        try:
            leads = json.loads(p.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return
        msgs, current = discovery_messages(leads, set(self.state.get("leads_announced", [])))
        for m in msgs:
            await self.emit("daily", m)
        self.state["leads_announced"] = sorted(current)

    async def check_factor_watch(self) -> None:
        """Factor-watch alarms (discovery/factor_watch.py events) and, once a day, the paper leads' lifecycle
        (discovery/hl_leads.lead_messages: qualified -> tell the human once; stale -> retire)."""
        from ..discovery.factor_watch import EVENTS_FILE, config
        from ..discovery.hl_leads import lead_messages

        try:
            lines = EVENTS_FILE.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            lines = []
        seen = int(self.state.get("factor_watch_seen", 0))
        for line in lines[seen:]:
            try:
                await self.emit("daily", json.loads(line)["text"])
            except (json.JSONDecodeError, KeyError):
                continue
        self.state["factor_watch_seen"] = len(lines)
        if time.time() - self.state.get("hl_leads_ts", 0) < 86400:
            return
        self.state["hl_leads_ts"] = time.time()
        told = self.state.setdefault("hl_leads_told", {})
        for m in await asyncio.to_thread(lead_messages, self.ledger.stats, Registry(), told, config(self.s)):
            await self.emit("daily", m)

    async def check_pilots(self, reg: Registry, gate: dict) -> None:
        """Ask once per strategy whether to start a pilot (live at a small size in parallel with paper)."""
        from .live import RiskLimits
        from .protected import pilots

        L = RiskLimits.load()
        if L.pilot_loss_budget_pct <= 0:
            return
        active = pilots()
        for r in reg.list():
            name = r["name"]
            if r["status"] != "paper" or name in active or name in self.state["pilot_requested"] \
                    or r["family"] == "hl_lead":           # factor-watch leads are paper only (discovery/hl_leads.py)
                continue
            st = self.ledger.stats(name)
            ok, _ = pilot_ready(name, st, gate, len(active), L.pilot_max_concurrent)
            if not ok:
                continue
            self.state["pilot_requested"].append(name)
            dep = await asyncio.to_thread(self.pilot_size_text, r)
            await self.emit("pilot", "\n".join([self.pilot_text(r, L), dep, self.review_text(name)]), strategy=name)

    @staticmethod
    def pilot_text(r, L) -> str:
        from .live import strategy_gate_oos

        o = strategy_gate_oos(r["name"]) or {}
        return (f"🧪 **パイロット承認依頼: `{r['name']}` を最小サイズで本番に出しますか？（ペーパー運用と並行）**\n"
                f"検証ゲート合格: OOS {o.get('total_return', 0):+.2%}, Sharpe {o.get('sharpe', 0):.2f}, "
                f"最大DD {o.get('max_drawdown', 0):.1%}, 取引 {o.get('trades', 0)}回, "
                f"データ確信度 {o.get('data_confidence', 0):.0%}\n"
                f"パイロットの損失予算: 口座の {L.pilot_loss_budget_pct:g}%（${L.pilot_budget_usd():,.2f}）。"
                f"到達、またはペーパーがバックテストを有意に下回ったら自動で停止・決済します。\n"
                f"通常サイズへの昇格は、ペーパーの条件（{gate_config().get('paper_min_days', 21)}日など）を満たしたときの"
                f"別の承認依頼で判断します。\nバックテスト: `{r['last_report']}`")

    @staticmethod
    def pilot_size_text(r) -> str:
        from .live import RiskLimits, pilot_fit, strategy_data_confidence, strategy_oos_max_dd
        from .signals import SIGNAL_DIR

        L = RiskLimits.load()
        full = L.bot_capital(strategy_oos_max_dd(r["name"]))
        conf = strategy_data_confidence(r["name"]) if L.data_confidence_sizing else 1.0
        scale = min(max(conf, L.min_data_confidence), L.pilot_scale())
        try:
            d = json.loads((SIGNAL_DIR / f"{r['name']}.json").read_text(encoding="utf-8"))
            w = pd.Series(d.get("weights") or {}, dtype=float)
        except (FileNotFoundError, json.JSONDecodeError):
            return "パイロットのサイズ: 計算できず（シグナルファイルなし）"
        if w.empty or not (w != 0).any():
            return f"パイロットのサイズ: 直近シグナルが空（ポジションが出たら bot資金 ${full * scale:,.0f} 相当で建てます）"
        fitted = pilot_fit(w, full, scale, L)
        if fitted is None:
            from .live import capital_needed

            need = capital_needed(w, strategy_oos_max_dd(r["name"]), conf, L, pilot=True)
            need_txt = (f"パイロットに必要な資金の目安: **${need:,.0f}**（今の設定 ${L.capital_usd:,.0f}。"
                        f"`config/risk_limits.yaml` の capital_usd と口座残高の両方が必要）" if need else
                        "現実的な資金では動かせません")
            return (f"パイロットのサイズ: ❌ **このままでは取引されません**（銘柄数が多く、最小注文 ${L.min_order_usd:.0f} を満たす"
                    f"最小サイズがパイロットの {L.pilot_max_scale_ratio:g} 倍を超えます）。{need_txt}")
        w2, cap, note = fitted
        gross = float(w2.abs().sum()) * cap
        return (f"パイロットのサイズ: 通常の bot資金 ${full:,.0f} の約 {scale:.0%}（{note}）→ "
                f"{int((w2 != 0).sum())} 銘柄、グロス約 ${gross:,.0f}")

    async def check_paper(self) -> None:
        risk = yaml.safe_load((PROJECT_ROOT / "config" / "risk_limits.yaml").read_text(encoding="utf-8"))
        gate = gate_config()
        reg = Registry()
        await self.check_pilots(reg, gate)
        for r in reg.list():
            if r["status"] != "paper" or r["family"] == "hl_lead":   # leads: check_leads (paper only, no approval)
                continue
            st = self.ledger.stats(r["name"])
            if not st:
                continue
            if st["max_drawdown"] < -risk["max_drawdown_pct"] / 100:
                await self.alert_once(f"paperdd:{r['name']}", f"⚠ ペーパー戦略 `{r['name']}` のドローダウン {st['max_drawdown']:.1%} が"
                                                              f"本番の上限（{risk['max_drawdown_pct']}%）を超えています", 24 * 3600)
            from .live import strategy_gate_oos
            from .live_monitor import expected_hourly

            seq = paper_sequential(st, expected_hourly(strategy_gate_oos(r["name"]) or {}))
            need = 1.0 / float(gate.get("paper_seq_alpha", 0.05))
            if seq and seq["e_short"] >= need:
                await self.alert_once(f"papershort:{r['name']}",
                                      f"⚠ paper {r['name']} はバックテストを有意に下回っています（e={seq['e_short']:.3g}、"
                                      f"{seq['days']}日）。コスト・実装・エッジ消滅を確認し、retire を検討してください。",
                                      24 * 3600)
            ready, _ = paper_ready(r["name"], st, gate)
            if ready and r["name"] not in self.state["approval_requested"]:
                self.state["approval_requested"].append(r["name"])
                dep = await asyncio.to_thread(self.deployability_text, r)
                await self.emit("approval", "\n".join([self.approval_text(r, st, risk),
                                                       paper_evidence_text(r["name"], st, gate),
                                                       self.pilot_live_text(r["name"]), dep,
                                                       self.review_text(r["name"])]), strategy=r["name"])

    @staticmethod
    def pilot_live_text(name: str) -> str:
        """The pilot's real-money results, if it ran one (shown in the full-size approval request)."""
        from .protected import RUNTIME_DIR

        p = RUNTIME_DIR / "live_books.sqlite"
        try:
            st = PaperLedger(p).stats(name) if p.exists() else {}
        except Exception:
            st = {}
        if not st:
            return "パイロット（本番・小サイズ）: 実績なし"
        return (f"パイロット（本番・小サイズ）: {st['days']:.1f}日で ${st['equity'] - st['capital']:+,.2f}"
                f"（約定 {st['fills']}回、実測スリッページ平均 {st['avg_slip_bps'] or 0:+.2f} bps、"
                f"手数料 ${st['fees']:.2f}）")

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
        if frac < L.min_deployable:
            from .live import capital_needed

            need = capital_needed(w, dd, conf, L, pilot=False)
            verdict += (f"（必要な資金の目安: **${need:,.0f}**、今の設定 ${L.capital_usd:,.0f}）" if need
                        else "（現実的な資金では動かせません）")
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
        return (f"🧾 **承認依頼: `{r['name']}` を通常サイズの本番（live_small）へ？**\n"
                f"paper {st['days']:.1f}日: リターン {st['return']:+.2%}, 最大DD {st['max_drawdown']:.1%}, "
                f"約定 {st['fills']}回, 実測スリッページ平均 {st['avg_slip_bps'] or 0:+.2f} bps, "
                f"手数料 ${st['fees']:.2f}, funding支払 ${st['funding_paid']:.2f}\n"
                f"口座全体: レバ上限 {risk['max_leverage']}x, 最高値から -{risk['max_drawdown_pct']}% / "
                f"1日 -{risk['daily_loss_pct']}% でキルスイッチ\n"
                f"バックテスト: `{r['last_report']}`")

    async def check_paper_only(self) -> None:
        """Pre-registered re-gate date of a paper-only exception (2026-12-12): tell the human once when it comes."""
        from .signals import paper_only_cfg

        today = time.strftime("%Y-%m-%d", time.gmtime())
        done = self.state.setdefault("regate_notified", [])
        for name, c in paper_only_cfg(self.s).items():
            on = str(c.get("regate_on") or "")
            if on and today >= on and name not in done:
                done.append(name)
                await self.emit("alert", f"📅 ペーパー限定の `{name}` は、今日が事前登録したゲート再判定の日です（{on}）。"
                                         f"次の研究で同じファイルを変更せずに1回だけ再判定します（`botterter backtest "
                                         f"strategies/{name}.py`）。合格なら通常のレビューとパイロットへ"
                                         f"（{c.get('capital_note', '')}）、不合格なら paper.human_paper_only から外してください。")

    async def check_backup(self) -> None:
        """Once a day: state/ (registries, GOLD approvals / gate / forward records, ledgers that are not in git) into
        C:/botterter_backup/<YYYYMMDD>/, the newest 14 days kept (human decision 2026-12-23; ops/backup.py). Here
        because this service runs without a logon."""
        if time.time() - self.state.get("backup_ts", 0) < 86400:
            return
        self.state["backup_ts"] = time.time()
        from .backup import backup_state

        what = "で、写せなかったファイルがあります"
        try:
            why = "; ".join((await asyncio.to_thread(backup_state))["failed"])[:1200]
        except Exception as e:  # noqa: BLE001 - the next day tries again; the human hears of it
            log.exception("state backup failed")
            what, why = "に失敗しました", explain(e)
        for where in ({}, {"domain": "gold"}) if why else ():     # the HL channels are not read now (2026-12-25)
            await self.emit("alert", f"⚠ 記録（state/）の毎日のバックアップ{what}。{HARMLESS}明日また自動で試します。"
                                     f"何日も続くときは、{AT_PC}。\n詳細: {why}", once=True, **where)

    async def check_tca(self) -> None:
        """Once a day: measured fills vs the cost model -> reports/tca.md (survey #8). Runs here because the paper and
        live ledgers are readable only by this (SYSTEM) service."""
        if time.time() - self.state.get("tca_ts", 0) < 86400:
            return
        self.state["tca_ts"] = time.time()
        from .tca import run as run_tca
        from .tca import run_eq

        try:
            await asyncio.to_thread(run_tca)
        except Exception as e:  # noqa: BLE001 - once a day: the next minute's success would hide it
            log.exception("tca failed")
            await self.alert_once("tca", f"⚠ 約定コストの日次集計（reports/tca.md）に失敗しました: {explain(e)}", 86400)
        finally:                    # the equity report (reports/eq_tca.md, since 2026-12-17) runs even if HL's fails
            await asyncio.to_thread(run_eq)

    async def check_hibernating(self) -> None:
        """Strategies the live monitor retired keep a paper book from their retirement on (signals.hibernating).
        When that post-retirement paper shows an edge again (e_edge >= 1 / paper_seq_alpha on complete days), ask
        the human once; reactivation is a human decision (re-gate, then the pilot path), never automatic."""
        from .live import strategy_gate_oos
        from .live_monitor import expected_hourly
        from .paper import HIBERNATE_SUFFIX
        from .signals import hibernating

        gate = gate_config()
        need = 1.0 / float(gate.get("paper_seq_alpha", 0.05))
        told = self.state.setdefault("hibernate_notified", [])
        for name, since in hibernating(self.s).items():
            st = self.ledger.stats(name + HIBERNATE_SUFFIX)
            if not st or name in told:
                continue
            seq = paper_sequential(st, expected_hourly(strategy_gate_oos(name) or {}))
            if seq and seq["e_edge"] >= need:
                told.append(name)
                await self.emit("review", f"🌱 退役中の **{name}** のペーパー運用（退役後 {seq['days']} 日）で、エッジが戻った"
                                          f"証拠が出ました（e={seq['e_edge']:.3g} ≥ {need:.0f}）。自動では再開しません。退役した"
                                          f"名前は gate を再実行できないため（registry が拒否）、再開するなら同じコードを新しい"
                                          f"名前のファイルにして gate に通し、パイロットからやり直します。",
                                strategy=name)

    async def check_secret_access(self) -> None:
        """secrets/ and the GOLD approvals journal are closed to other accounts (ops/secret_access.py)."""
        from . import secret_access as sa

        now = time.time()
        if self._access_checked is not None and now - self._access_checked < sa.EVERY_S:
            return
        found = await asyncio.to_thread(sa.open_access)
        self._access_checked = now
        told, new = self.state.get("secret_access", []), sa.key(found)
        if new == told:
            return
        self.state["secret_access"] = new
        await self.emit("alert", sa.text(found) if found else
                        "✅ 秘密の情報と本番の承認の記録は、ほかのプログラムから守られています。", once=True, domain="gold")

    async def run(self) -> None:
        while True:
            for fn in (self.check_collector, self.check_signal_worker, self.check_agent_runs, self.check_agent_skips,
                       self.check_discovery, self.check_factor_watch, self.check_paper, self.check_paper_only,
                       self.check_hibernating, self.check_tca, self.check_backup,
                       self.check_secret_access):
                try:
                    await fn()
                    await self.failures.ok(fn.__name__)
                except Exception as e:
                    await self.failures.fail(fn.__name__, f"ops の定期チェック `{fn.__name__}`", e,
                                             "このチェックが出すはずの通知が届きません")
            self._save()
            await asyncio.sleep(60)


# what stops while one of these is down: told in the GOLD channels and app as well, because nobody reads the HL channels
# while HL is stopped (2026-12-25)
GOLD_NEEDS = {"autofix_watch": "自動修正と質問の投稿、マージのあとの push と再起動は止まります",
              "discord": "Discord の通知とボタンは使えません",
              "monitor": "毎日のバックアップと、秘密の情報の見張りは止まります"}


GOLD_CHANNEL = ("jp225_watch", "majors_watch", "ai_trader_watch")      # these post with GOLD's, so their faults do too


async def supervise(name: str, factory, events: asyncio.Queue | None, base_delay: float = 30.0,
                    max_delay: float = 600.0, healthy_after: float = 3600.0) -> None:
    """Run `factory()` (a coroutine function) forever. If it raises or returns, alert and start it again after a
    backoff (30 s doubling to 10 min; reset once a run lasted an hour). One failing loop (paper, a monitor, live,
    Discord) no longer takes the whole ops process down with it (2026-12-09, review)."""
    delay = base_delay
    while True:
        t0 = time.monotonic()
        try:
            await factory()
            why = "が終了しました"
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.exception("ops task %s crashed", name)
            why = f"がエラーで止まりました: {explain(e)}"
        if time.monotonic() - t0 >= healthy_after:
            delay = base_delay
        text = f"⚠ ops の処理 `{name}` {why}"[:1500] + f"\n{delay:.0f} 秒後に自動で再起動します。"
        log.warning(text)
        if events is not None:
            await events.put({"kind": "alert", "text": text,
                              **({"domain": "moomoo"} if name.startswith("equity") else
                                 {"domain": "mt5"} if name.startswith("fx") else
                                 {"domain": "gold"} if name.startswith("gold") or name in GOLD_CHANNEL else {})})
            if name in GOLD_NEEDS:
                await events.put({"kind": "alert", "domain": "gold", "text":
                                  f"{text}\nそれまで、{GOLD_NEEDS[name]}。{HARMLESS}"})
        await asyncio.sleep(delay)
        delay = min(max_delay, delay * 2)


async def run_ops(settings: Settings) -> None:
    events: asyncio.Queue = asyncio.Queue()
    gold_app, bot_events = None, events                   # what Discord reads: with the app on, a queue behind the fan
    if settings.get("gold_app.enabled", False):           # the human's own GOLD app (human decision 2026-12-25)
        try:
            from .gold_app import GoldApp

            behind: asyncio.Queue = asyncio.Queue()
            gold_app = GoldApp(int(settings.get("gold_app.port", 8788)), behind)
            bot_events = behind
        except Exception as e:                            # noqa: BLE001 - every alert goes on without the app
            log.exception("the GOLD app does not start")
            events.put_nowait({"kind": "alert", "domain": "gold", "text":
                               f"⚠ GOLD アプリを起動できません: {explain(e)}\nDiscord の通知と操作は、今までどおり動いています。"})
    ledger = PaperLedger()
    paper = PaperRuntime(settings, events, ledger, KillSwitch())
    monitor = Monitor(settings, events, ledger)
    from .live import LiveRuntime

    from .live_monitor import LiveMonitor

    live = LiveRuntime(settings, events, limiter=paper.hl.limiter)   # one HL REST budget for this process
    live_monitor = LiveMonitor(live)
    from .venue_watch import VenueWatch

    venue_watch = VenueWatch(live)                        # survey #9: API wallet expiry, delistings, OI caps
    from .events import EventPaper

    event_paper = EventPaper(settings, events, paper._book, paper.kill)
    from .fastlane import FastLane

    fast = FastLane(settings, events, live)              # registers itself as live.fast (positions not the strategies')
    from .eq_runtime import EqRuntime
    from .equity_watch import EquityWatch

    equity_watch = EquityWatch(settings, events)          # moomoo: posts to the equity channel only
    eq_runtime = EqRuntime(settings, events)              # moomoo paper (SIMULATE) and approved live (REAL)
    if gold_app is not None:
        gold_app.actions.eq_busy = eq_runtime.busy
    from .fx_watch import FxWatch

    fx_watch = FxWatch(settings, events)                  # MT5 / XM: posts to the FX channels only (reads files)
    from .gold_watch import GoldWatch

    gold_watch = GoldWatch(settings, events)              # GOLD EA lane (2026-12-20): the GOLD channels only
    from .jp225_watch import Jp225Watch

    jp225_watch = Jp225Watch(events)                      # Nikkei 225 research (2026-12-27): posts with GOLD's
    from .majors_watch import MajorsWatch

    majors_watch = MajorsWatch(events)                    # major currencies research (2026-12-28): the same
    from .ai_trader_watch import AiTraderWatch

    ai_trader_watch = AiTraderWatch(events)               # the AI trader on paper (2026-12-29): only when it stands still
    from . import gold_panel
    from .autofix_watch import AutofixWatch

    restart = asyncio.Event()                             # 2026-12-20: set after a merge that changed ops' code
    autofix_watch = AutofixWatch(settings, events, eq_busy=eq_runtime.busy,   # 日報の懸念 -> fix branches (Merge on
                                 on_ops_restart=restart.set,                 # Discord), then push / restarts
                                 busy=gold_panel.busy,
                                 drained=lambda: events.empty() and bot_events.empty()
                                 and (gold_app is None or gold_app.notifier.idle()))
    tasks = {"paper": paper.run, "monitor": monitor.run, "live": live.run, "live_guard": live.guard,
             "live_monitor": live_monitor.run, "venue_watch": venue_watch.run, "event_paper": event_paper.run, "fast_lane": fast.run,
             "equity_watch": equity_watch.run, "equity_runtime": eq_runtime.run, "fx_watch": fx_watch.run,
             "gold_watch": gold_watch.run, "jp225_watch": jp225_watch.run, "majors_watch": majors_watch.run,
             "ai_trader_watch": ai_trader_watch.run,
             "autofix_watch": autofix_watch.run}
    if gold_app is not None:
        from .gold_app.fan import fan

        tasks |= {"gold_app_fan": lambda: fan(events, bot_events, gold_app.notifier.take),
                  "gold_app_push": gold_app.notifier.run, "gold_app": gold_app.run}
    try:
        secrets = load_secrets()
        if not secrets.get("DISCORD_BOT_TOKEN"):
            raise SecretsUnavailable("DISCORD_BOT_TOKEN empty")
        from .discord_bot import OpsBot

        gold_watch.heartbeat_url = secrets.get("HEALTHCHECK_URL_GOLD") or None
        gold_comments = {"on": True}

        async def discord_bot():
            # a fresh client per (re)start: a crashed discord.Client cannot be started again
            import discord

            bot = OpsBot(secrets, bot_events, gold_comments=gold_comments["on"])
            bot.gold_app = gold_app
            bot.live = live
            bot.fast = fast
            bot.eq = eq_runtime
            try:
                await bot.start(secrets["DISCORD_BOT_TOKEN"])
            except discord.PrivilegedIntentsRequired:
                # the GOLD comments need Message Content Intent (Developer Portal); without it run without them
                gold_comments["on"] = False
                await events.put({"kind": "alert", "domain": "gold",
                                  "text": "⚠ Discord の Message Content Intent がオフのため、GOLD チャンネルのコメントを"
                                          "読み取れません（Developer Portal → Bot でオンにしてください）。"})
                raise
            finally:
                if not bot.is_closed():
                    await bot.close()
        tasks["discord"] = discord_bot
    except SecretsUnavailable as e:
        log.warning("Discord disabled: %s — events will only be logged", e)

        async def drain():
            while True:
                ev = await bot_events.get()
                log.info("[%s%s] %s", ev.get("domain", "") + ":" if ev.get("domain") else "", ev["kind"], ev["text"])
        tasks["drain"] = drain
    main = asyncio.ensure_future(asyncio.gather(*(supervise(n, f, events) for n, f in tasks.items())))
    stop = asyncio.ensure_future(restart.wait())
    await asyncio.wait({main, stop}, return_when=asyncio.FIRST_COMPLETED)
    if not stop.done():
        stop.cancel()
        return await main
    # auto-fix restart: cancel every loop (finally blocks run, the Discord client closes), then exit for NSSM
    main.cancel()
    try:
        await main
    except BaseException:  # noqa: BLE001
        pass
    raise OpsRestart


class OpsRestart(Exception):
    """run_ops ended for a restart after an auto-fix merge (cmd_ops exits with post_merge.OPS_EXIT_CODE)."""
