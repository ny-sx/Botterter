"""Equity (moomoo) notifications for the ops service, posted ONLY to the equity Discord channel (2026-12-15).

Human decision: equity reports are completely separate from HL. Every event here carries domain "moomoo"; the
Discord bot routes such events to DISCORD_CHANNEL_EQUITY and drops them (logged) when that channel is not set, so
nothing equity ever reaches an HL channel. Sources (read-only):
- state/eq_agent_runs.jsonl / eq_agent_skips.jsonl  equity research runs (`botterter agent run --domain eq`)
- data/eq_state.json                                 the daily data update (`botterter eq update`, task botterter-eq)
- state/eq_hypotheses.sqlite confirmations           equity confirmation verdicts
- state/eq_registry.sqlite runs                      equity gate results
- state/eq_discovery.jsonl                           daily factor sweep summaries and short-term lead alarms
"""
from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import time
from collections.abc import Callable
from pathlib import Path

from ..config import PROJECT_ROOT, Settings
from .alerts import Incidents

log = logging.getLogger(__name__)

DOMAIN = "moomoo"
STALE_DATA_H = 36


def _lines(p: Path) -> list[str]:
    return p.read_text(encoding="utf-8").splitlines() if p.exists() else []


def _max_id(db: Path, table: str, key: str) -> int:
    if not db.exists():
        return 0
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        if not con.execute("select 1 from sqlite_master where type='table' and name=?", (table,)).fetchone():
            return 0
        return int(con.execute(f"select coalesce(max({key}), 0) from {table}").fetchone()[0])
    finally:
        con.close()


async def post_agent_skips(watch, path: Path, label: str, words: Callable[[str], str] = str) -> None:
    """Post each new skipped research run of a domain (state/<domain>_agent_skips.jsonl) once. words: the reason for
    the human (the runner writes it for the log)."""
    lines = _lines(path)
    for line in lines[watch.state["skips_seen"]:]:
        try:
            k = json.loads(line)
        except json.JSONDecodeError:
            continue
        when = time.strftime("%m/%d %H:%M", time.localtime(k.get("scheduled", 0)))
        await watch.emit(f"⏭ {label} {when} の回をスキップしました（{words(k.get('reason', '?'))}）。")
    watch.state["skips_seen"] = len(lines)


def _rows_after(db: Path, sql: str, after: int) -> list[sqlite3.Row]:
    if not db.exists():
        return []
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        return con.execute(sql, (after,)).fetchall()
    except sqlite3.OperationalError:
        return []
    finally:
        con.close()


class EquityWatch:
    def __init__(self, settings: Settings, events: asyncio.Queue, root: Path = PROJECT_ROOT):
        self.s = settings
        self.events = events
        self.root = root
        self.failures = Incidents(lambda text: self.emit(text), hard_grace_s=600, settle_s=0,
                                  remind_s=86400)
        self.state_path = root / "state" / "eq_watch.json"
        try:
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            self.state = {}
        st = root / "state"
        # first start: begin after what already exists (no flood of old records)
        self.state.setdefault("runs_seen", len(_lines(st / "eq_agent_runs.jsonl")))
        self.state.setdefault("skips_seen", len(_lines(st / "eq_agent_skips.jsonl")))
        self.state.setdefault("confirm_seq", _max_id(st / "eq_hypotheses.sqlite", "confirmations", "seq"))
        self.state.setdefault("gate_run_id", _max_id(st / "eq_registry.sqlite", "runs", "id"))
        self.state.setdefault("data_update", self._data_state().get("last_update"))
        self.state.setdefault("alerted", {})
        self.state.setdefault("discovery_seen", len(_lines(st / "eq_discovery.jsonl")))

    def _save(self) -> None:
        self.state_path.write_text(json.dumps(self.state, indent=1), encoding="utf-8")

    def _data_state(self) -> dict:
        try:
            return json.loads((self.s.data_dir / "eq_state.json").read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    async def emit(self, text: str, file: str | None = None) -> None:
        ev = {"kind": "daily", "text": text, "domain": DOMAIN}
        if file:
            ev["file"] = file
        await self.events.put(ev)

    async def check_agent_runs(self) -> None:
        lines = _lines(self.root / "state" / "eq_agent_runs.jsonl")
        for line in lines[self.state["runs_seen"]:]:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            from ..agent.report import daily_report_path

            report = daily_report_path(r["started"], self.root / "reports" / "eq_daily")
            strat = ", ".join(f"`{s['name']}`→**{s['to']}**" for s in r.get("strategies", [])) or "なし"
            mins = (r["finished"] - r["started"]) / 60
            await self.emit(f"📓 株の研究エージェント run `{r['run_id']}` 完了（{mins:.1f}分）\n検証: {strat}",
                            file=str(report) if report.exists() else None)
            for w in r.get("warnings", []):
                await self.emit(f"⚠ 株 agent run {r['run_id']}: {w}")
            from ..agent.strategy_status import status_path

            try:      # strategy status after the 日報 (human request 2026-12-16): equity strategy channel
                text = status_path(r["started"], "eq", self.root).read_text(encoding="utf-8")
                await self.events.put({"kind": "strategy", "text": text, "domain": DOMAIN})
            except OSError:
                pass
        self.state["runs_seen"] = len(lines)

    async def check_agent_skips(self) -> None:
        await post_agent_skips(self, self.root / "state" / "eq_agent_skips.jsonl", "株の研究エージェント")

    async def check_data(self) -> None:
        d = self._data_state()
        last = d.get("last_update")
        if last and last != self.state.get("data_update"):
            self.state["data_update"] = last
            errs = d.get("last_errors") or []
            text = (f"📈 株データ更新 {last[:16].replace('T', ' ')} UTC: 行 {d.get('last_rows', {})}, "
                    f"エラー {d.get('last_error_count', 0)} 件")
            if errs:
                text += "\n" + "\n".join(f"- {e[:200]}" for e in errs[:3])
            await self.emit(text)
        if last:
            from datetime import datetime, timezone

            t = datetime.fromisoformat(last)
            t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
            age_h = (time.time() - t.timestamp()) / 3600
            key = "data_stale"
            if age_h > STALE_DATA_H and time.time() - self.state["alerted"].get(key, 0) > 12 * 3600:
                self.state["alerted"][key] = time.time()
                await self.emit(f"⚠ 株データが {age_h:.0f} 時間更新されていません。OpenD（ログイン状態）と "
                                f"タスク botterter-eq を確認してください（logs/eq.log）。")

    async def check_discovery(self) -> None:
        lines = _lines(self.root / "state" / "eq_discovery.jsonl")
        for ln in lines[int(self.state.get("discovery_seen", 0)):]:
            try:
                d = json.loads(ln)
            except json.JSONDecodeError:
                continue
            await self.emit(str(d.get("text", ""))[:1900])
        self.state["discovery_seen"] = len(lines)

    async def check_records(self) -> None:
        st = self.root / "state"
        for r in _rows_after(st / "eq_hypotheses.sqlite",
                             "select seq, name, horizon, side, e, passed, detail_json from confirmations "
                             "where seq > ? order by seq", self.state["confirm_seq"]):
            self.state["confirm_seq"] = r["seq"]
            det = json.loads(r["detail_json"] or "{}").get("confirm", {})
            await self.emit(f"🔬 株の仮説の確認 `{r['name']}` {r['horizon']}日 {r['side']}: "
                            f"**{'合格' if r['passed'] else '不合格'}**（e {r['e']:.2f} / 基準 20, "
                            f"net {det.get('net_bps', 0):+.1f} bps, t {det.get('t', 0):.2f}）")
        for r in _rows_after(st / "eq_registry.sqlite",
                             "select id, name, passed, oos_json, checks_json, report from runs where id > ? order by id",
                             self.state["gate_run_id"]):
            self.state["gate_run_id"] = r["id"]
            oos = json.loads(r["oos_json"] or "{}")
            failed = [k for k, v in json.loads(r["checks_json"] or "{}").items() if not v[0]]
            await self.emit(f"🧪 株のゲート `{r['name']}`: **{'PASS' if r['passed'] else 'FAIL'}**"
                            f"（alpha {oos.get('alpha_total', 0):+.3f}, alpha SR {oos.get('alpha_sharpe', 0):.2f}, "
                            f"beta {oos.get('beta', 0):.2f}）" + (f"\n不合格: {', '.join(failed)}" if failed else ""),
                            file=self._report(r["report"]))

    def _report(self, p: str | None) -> str | None:
        if not p:
            return None
        f = Path(p) if Path(p).is_absolute() else self.root / p
        return str(f) if f.exists() else None

    async def tick(self) -> None:
        for fn in (self.check_agent_runs, self.check_agent_skips, self.check_data, self.check_records,
                   self.check_discovery):
            try:
                await fn()
                await self.failures.ok(fn.__name__)
            except Exception as e:
                await self.failures.fail(fn.__name__, f"株 の定期チェック `{fn.__name__}`", e,
                                         "このチェックが出すはずの通知が届きません")
        self._save()

    async def run(self) -> None:
        while True:
            await self.tick()
            await asyncio.sleep(120)
