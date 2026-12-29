"""GOLD EA lane notifications for the ops service (2026-12-20), posted ONLY to the GOLD Discord channels.

Every event carries domain "gold": the Discord bot routes it to DISCORD_CHANNEL_GOLD (strategy status to
DISCORD_CHANNEL_GOLD_STRATEGY) and drops it (logged) when that channel is not set. Sources (read-only):
- state/gold_agent_runs.jsonl / gold_agent_skips.jsonl   GOLD research runs (`botterter agent run --domain gold`);
                                                         each 日報 post carries its run id, so a reply to it is linked
                                                         to that run (fx/gold/comments.py)
- state/fx/gold/registry.sqlite gate_results             gate results (the worker)
- gate_jobs with status manual                           a tester run the worker could not do: the request to the human
- gate_jobs with status returned                         stopped by the red team before the gate (2026-12-29)
- forward_events                                         entered / alarm (live candidate: buttons) / removed
- taints                                                 tester runs botterter did not record
- state/fx/gold/worker_status.json                       the worker not running
- tester_runs with kind test                             every research tester run (`fx gold test`), to
                                                         DISCORD_CHANNEL_GOLD_BACKTEST (human request 2026-12-20)
- gate_results, gate_jobs with status manual            kind gate -> DISCORD_CHANNEL_GOLD_GATE when set, else the GOLD
                                                         channel (human request 2026-12-23)
  (2026-12-24, human request) both in Japanese with a chart and the details as files: ops/gold_report.py
- state/fx/gold/forward_status/<run>.md                  after each research run's 日報: the forward demo's trades and
                                                         P&L, to DISCORD_CHANNEL_GOLD_FORWARD (human request 2026-12-23)
- (2026-12-22, the live account, fx/gold/live.py; kind gold_live -> DISCORD_CHANNEL_GOLD_OPS when set, else the GOLD
  channel; what a human did there on Discord was answered there and is not told again)
  forward_events live_entered / live_retired           a version entered / left the live host (buttons)
  live_renewed / live_benched / bench_ready            the looks of the renewal (fx/gold/renewal.py); bench_ready asks
                                                         on the approvals channel (本番に戻す)
  short_entered / _looked / _ended / short_pool        (2026-12-29) the short lane of the demo (fx/gold/short.py)
  the removal rule (live.judge_live, 2026-12-24)       checked here every 2 minutes: the version is stopped on the live
                                                         host at once, the worker records it and rebuilds
  Common\\Files\\botterter_gold\\halt_<login>.txt        the live host halted itself (再開 button)
  Common\\Files\\botterter_gold_kill_live                 the live kill switch on / off
  Common\\Files\\botterter_gold\\status_<login>.txt      the live host not running, algo trading off, no
                                                         calendar, disconnected, a demo login, (2026-12-25)
                                                         no exchange rate for the loss at a stop, the day's loss
                                                         limit reached;
                                                         (2026-12-24) a position still open inside a release's or a
                                                         rest's window, the EA's calendar unlike the collected one
  its results (2026-12-24)                             after every server day, week and month, kind gold_result ->
                                                         DISCORD_CHANNEL_GOLD_RESULTS: ops/gold_live_report.py
- HEALTHCHECK_URL_GOLD (2026-12-24, human decision)      called every 2 minutes while the live EA answers and is
                                                         connected: healthchecks.io tells the human when that stops
                                                         (the PC, the network, ops or MT5 is down); also called in
                                                         XM's weekly maintenance (2026-12-26)
- config/fx.yaml, config/fx_gold_risk_limits.yaml        (2026-12-25) one that cannot be read; the checks go on with
                                                         the last settings that could be
The words of the faults, what helps against them and their end: ops/gold_watch_ja.py.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

from ..config import PROJECT_ROOT, Settings
from ..fsutil import write_json
from .alerts import Incidents, same_text_key
from .equity_watch import _lines, _max_id, _rows_after, post_agent_skips
from ..agent.report import daily_report_path, listed, warnings_ja
from ..fx.gold.summaries import summary_line
from .gold_report import SIDE_JA, gate_text, render_child, test_text
from .gold_watch_ja import (  # noqa: F401 - silence: for the GOLD app
    AT_PC, TOLD, broken_settings, day_limit_ja, silence, skipped_ja, why_down, why_silent, worker_ja)

log = logging.getLogger(__name__)

DOMAIN = "gold"
WORKER_STALE_MIN = 60          # the worker runs every 15 min
REALERT_S = 12 * 3600
WORKER_OVER_S = 25 * 60        # a failed worker step that then worked in two runs (15 min apart) is over
NEWS_CONFIRM_S = (60, 900)     # server seconds between two reads of news_ok=0 (price_ok=0) that confirm each other
OPEN_IN_WINDOW_S = 120         # closing before a release takes the EA seconds
CALENDAR_AHEAD_S = 5 * 86400   # the EA reads 7 days ahead
CALENDAR_GAP_S = 3600          # the two calendars' next windows start this far apart ...
CALENDAR_GAP_FOR_S = 1800      # ... for this long (both are read every 10 minutes)
CALENDAR_FRESH_S = 3600
HEARTBEAT_TIMEOUT_S = 10
CONN_LOST_S = 100              # seen in two checks: MT5 loses its connection for some seconds about once a day


def _evidence_text(d: dict) -> str:
    """The evidence behind a live candidate (forward.evaluate_versions), for the promotion question (2026-12-24)."""
    if d.get("unseen_t") is None:
        return ""
    what = "フォワードの取引だけで計算した強さは" if d.get("seen") else \
        "研究が見ていない取引（ゲートの最終確認期間とフォワード）の合計の強さは"
    why = "デモの取引や最新の相場を見て生まれた案なので、ゲートの最終確認期間は数えていません。" if d.get("seen") else ""
    return (f"\n{what} t = {float(d['unseen_t']):.1f} です。{why}"
            f"フォワードの {int(d.get('r_trades') or 0)} 回のうち {int(d.get('live_closes') or 0)} 回は本番でも取れる"
            f"取引で、その合計は {float(d.get('live_r') or 0):+.1f}R です。")


def ping(url: str) -> str:
    """One call of the heartbeat address (nothing but the call is sent); the answer's text."""
    try:
        with urllib.request.urlopen(url, timeout=HEARTBEAT_TIMEOUT_S) as r:
            return r.read(200).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return f"HTTP {e.code} {'not found' if e.code == 404 else ''}".strip()


class GoldWatch:
    heartbeat_url: str | None = None        # HEALTHCHECK_URL_GOLD, given by run_ops: the secrets are read there
    broken: dict | None = None              # the settings file that cannot be read now (check_settings)

    def __init__(self, settings: Settings, events: asyncio.Queue, root: Path = PROJECT_ROOT):
        self.s = settings
        self.events = events
        self.root = root
        self.failures = Incidents(lambda text: self.emit(text, kind="alert", once=True), hard_grace_s=600, settle_s=0,
                                  remind_s=86400)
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
        self.state.setdefault("returned_seen", [])
        self.state.setdefault("alerted", {})
        self.state.setdefault("halts_seen", {})
        self.state.setdefault("live_kill", None)
        self.state.setdefault("live_stopped", [])
        self.state.setdefault("rehearsal", None)

    def _save(self) -> None:
        write_json(self.state_path, self.state)         # as a whole: the GOLD app reads `alerted`

    async def emit(self, text: str, file: str | None = None, kind: str = "daily", **extra) -> None:
        """extra: more keys of the event, e.g. ref = the page of the GOLD app that a post is about."""
        if kind == "gold_live" and self.state["rehearsal"]:
            text = "🧪 リハーサル: " + text         # REHEARSAL of gold_app/text.py
        ev = {"kind": kind, "text": text, "domain": DOMAIN, **extra}
        if file:
            ev["file"] = file
        await self.events.put(ev)

    @staticmethod
    def _page(key: str) -> dict:
        """The page of the GOLD app that shows whether this fault still lasts."""
        page = "live" if key == "worker" else "forward" if key.startswith("fwd_") else None
        return {"ref": f"page/{page}"} if page else {}

    async def _once(self, key: str, text: str, kind: str = "alert") -> None:
        if time.time() - float(self.state["alerted"].get(key, 0)) > REALERT_S:
            self.state["alerted"][key] = time.time()
            await self.emit(text, kind=kind, once=True, **self._page(key))

    async def _over(self, key: str, text: str, kind: str = "alert") -> None:
        """What was told under this key is over: told once, too."""
        if self.state["alerted"].pop(key, None) is not None:
            await self.emit(text, kind=kind, once=True, **self._page(key))

    async def _tell(self, key: str, bad: bool, kind: str = "alert", **words) -> None:
        """A fault and its end in the words of TOLD, once each."""
        text, over = TOLD[key]
        if bad:
            await self._once(key, text.format(**words), kind=kind)
        else:
            await self._over(key, over, kind=kind)

    def _lasts(self, key: str, bad: bool, seconds: float) -> bool:
        """True while a fault has been there at every check for this long; one that was told holds until it is over."""
        since = self.state.setdefault("since", {})
        if not bad:
            since.pop(key, None)
            return False
        return key in self.state["alerted"] or time.time() - since.setdefault(key, time.time()) >= seconds

    def _news_unread(self, key: str, s: dict, closed: bool) -> bool:
        return self._confirmed(key, s, s.get("news_ok") != "1", closed)

    def _unpriced(self, key: str, s: dict, closed: bool) -> bool:
        """price_ok=0 (2026-12-25): the EA cannot turn the loss at a stop into the account's currency, so it opens
        nothing. A build from before that day has no such line."""
        return self._confirmed(key, s, s.get("price_ok") == "0", closed)

    def _confirmed(self, key: str, s: dict, bad: bool, closed: bool) -> bool:
        """`bad` in two reads 1-15 min apart on the server's clock (2026-12-24). The EA writes its status before its
        first calendar read (at the start, and at the first tick after a weekend) and before the terminal has the
        exchange rate, so one bad read is normal for ~30 s. The server's clock stands still while nothing quotes:
        nothing is confirmed then, and a jump (the reopening) starts over. Nor in the hour before gold opens, when it
        runs again with the currencies (closed; 2026-12-26): the EA reads at a tick of gold."""
        pending = self.state.setdefault("news_pending", {})
        if key in self.state["alerted"] and bad:
            return True                 # confirmed: it holds until a read works
        if not bad or closed:
            pending.pop(key, None)
            return False
        now = int(s.get("server_time") or 0)
        if now <= 0:
            return True                 # no clock to check it with: alert rather than stay silent
        gap = now - int(pending.get(key, 0))
        if gap < 0 or gap > NEWS_CONFIRM_S[1]:
            pending[key] = now
            return False
        return gap >= NEWS_CONFIRM_S[0]

    def _file(self, p: str | None) -> str | None:
        if not p:
            return None
        f = Path(p) if Path(p).is_absolute() else self.root / p
        return str(f) if f.exists() else None

    def _gate_file(self, r) -> str | None:
        """The full gate report (state/, holdout figures included); the one in reports/ leaves them out for research."""
        p = self.root / "state" / "fx" / "gold" / "gate_reports" / f"{r['name']}_{r['version']}.md"
        return str(p) if p.exists() else self._file(r["report"])

    async def check_agent_runs(self) -> None:
        lines = _lines(self.root / "state" / "gold_agent_runs.jsonl")
        for line in lines[self.state["runs_seen"]:]:
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            report = daily_report_path(r["started"], self.root / "reports" / "fx_gold" / "daily")
            sent = ", ".join(f"`{s['name']}` v{s.get('version', '?')}" for s in r.get("strategies", [])) or "なし"
            mins = (r["finished"] - r["started"]) / 60
            tests = (r.get("candidates_touched") or {}).get("gold_tests", 0)
            await self.emit(f"📓 GOLD の研究 `{r['run_id']}` 完了（{mins:.1f}分）\n探索テスト {tests} 回、ゲート依頼: {sent}\n"
                            "この投稿に返信すると、その内容は次の GOLD 研究が読んで答えます。",
                            file=str(report) if report.exists() else None, run_id=r["run_id"])
            if r.get("warnings"):               # one post: each of them rang the phone (2026-12-25)
                await self.emit("\n".join([f"⚠ GOLD の研究 `{r['run_id']}` の警告（{len(r['warnings'])} 件）",
                                           *warnings_ja(r["warnings"])]), run_id=r["run_id"])
            from ..agent.strategy_status import status_path

            try:
                text = status_path(r["started"], "gold", self.root).read_text(encoding="utf-8")
                await self.emit(text, kind="strategy")
            except OSError:
                pass
            from ..fx.gold.forward import forward_status_path

            try:      # the forward demo's trades and P&L (human request 2026-12-23): the GOLD forward channel or nowhere
                text = forward_status_path(r["started"], self.root).read_text(encoding="utf-8")
                await self.emit(text, kind="forward")
            except OSError:
                pass
        self.state["runs_seen"] = len(lines)

    async def check_agent_skips(self) -> None:
        await post_agent_skips(self, self.root / "state" / "gold_agent_skips.jsonl", "GOLD の研究", skipped_ja)

    async def check_gate(self) -> None:
        for r in _rows_after(self.db, "select * from gate_results where id > ? order by id", self.state["gate_id"]):
            self.state["gate_id"] = r["id"]
            extra = await self._pictures("gate", r["id"], r["checks_json"])
            await self.emit(gate_text(r, self.root), ref=f"module/{r['name']}@{r['version']}",
                            **{"file": self._gate_file(r), "kind": "gate", **extra})

    async def _pictures(self, kind: str, row_id: int, wanted) -> dict:
        """The chart and the Japanese details of a post (ops/gold_report.py, a child process). What could not be made
        is left out: the post goes out with the older English report instead."""
        if not wanted:
            return {}
        d = await asyncio.to_thread(render_child, kind, row_id, self.root)
        return {k: d[v] for k, v in (("image", "png"), ("file", "md")) if d.get(v)}

    async def check_manual(self) -> None:
        for j in _rows_after(self.db, "select * from gate_jobs where status = 'manual' and id > ? order by id", 0):
            if j["id"] in self.state["manual_seen"]:
                continue
            self.state["manual_seen"].append(j["id"])
            st = json.loads(j["state_json"] or "{}")
            d = Path(st.get("manual_dir") or "")
            await self.emit(f"🙏 GOLD のバックテストを手動でお願いします: `{j['name']}` v{j['version']}（ジョブ {j['id']}）\n"
                            "自動のテストがうまくいかないため、この版のゲートは待っています。急ぎません。本番にもデモにも影響しません。\n"
                            f"{AT_PC}: 運用 PC の `{d}` に EA・.set・手順（README.md）があります。終わったら "
                            f"`botterter fx gold import {j['id']}`。\n詳細（英語）: {st.get('manual_reason', '?')}",
                            file=self._file(str(d / "README.md")) if st.get("manual_dir") else None, kind="gate")

    async def check_returned(self) -> None:
        """A version the red team stopped before the gate (agent/redteam.py): the human gets the evidence, research runs
        only the kind of defect."""
        from ..agent.redteam import CATEGORY_JA

        for j in _rows_after(self.db, "select * from gate_jobs where status = 'returned' and id > ? order by id", 0):
            st = json.loads(j["state_json"] or "{}")
            rt = st["redteam"]
            key = f"{j['id']}:{rt.get('id')}"
            if key in self.state["returned_seen"]:
                continue
            self.state["returned_seen"].append(key)
            after = "2 回目なので、この版は終わりです。" if "resent" in st else \
                "研究 AI には理由の種類だけを伝えます。直せば、もう 1 回だけ出せます。"
            await self.emit(f"↩ GOLD `{j['name']}` v{j['version']} を、ゲートの前の点検で差し戻しました"
                            f"（{CATEGORY_JA[rt['category']]}）\n{rt['evidence']}\n{after}操作は要りません。",
                            kind="gate", ref=f"module/{j['name']}@{j['version']}")

    async def check_forward(self) -> None:
        for r in _rows_after(self.db, "select * from forward_events where id > ? order by id",
                             self.state["forward_id"]):
            self.state["forward_id"] = r["id"]
            await self._forward_event(r)

    async def _forward_event(self, r) -> None:
        from ..fx.gold.forward import TIER_JA, reason_ja
        from .gold_panel import BENCHED, from_where

        d = json.loads(r["detail_json"] or "{}")
        key, why = f"{r['name']}@{r['version']}", reason_ja(d.get("why") or d.get("reason") or "")
        if r["event"] == "entered":
            tier = f"{TIER_JA[d['tier']]}、" if d.get("tier") in TIER_JA else ""
            await self.emit(f"▶ GOLD `{r['name']}` v{r['version']} をフォワード用ホストに組み込みました"
                            f"（{tier}magic {d.get('magic')}、ビルド {d.get('build')}）\n"
                            f"{summary_line(r['name'], self.root)}", ref=f"module/{key}")
        elif r["event"] == "alarm":
            await self.emit(f"🔔 GOLD `{r['name']}` v{r['version']} がフォワードで本番候補の条件を満たしました: "
                            f"{why}\n本番口座に昇格しますか？（昇格すると GOLD ワーカーが本番ホスト EA に"
                            "自動で組み込みます。発注するのは EA で、損失上限・指標停止・停止ボタンが効きます。"
                            f"{self._trial_text()}）{_evidence_text(d)}{self._by_side_text(r['name'], r['version'])}"
                            f"{self._old_years_text(r['name'], r['version'])}"
                            f"{self._live_fit_text(r['name'], r['version'])}"
                            f"{self._same_trades_text(r['name'], r['version'])}",
                            kind="gold_candidate", strategy=key)
        elif r["event"] == "live_entered":
            await self.emit(f"🟢 GOLD `{r['name']}` v{r['version']} を本番ホスト EA に組み込みました（magic "
                            f"{d.get('magic')}、ビルド {d.get('build')}、設定 {json.dumps(d.get('params') or {})}）",
                            kind="gold_live", view="module", strategy=key)
        elif r["event"] == "live_trial_passed":
            await self.emit(f"✅ GOLD `{r['name']}` v{r['version']} が本番の試用期間を終えました（決済 "
                            f"{d.get('closes')} 回、{float(d.get('net') or 0):+,.0f} 円）。これからは通常のルールで動きます",
                            kind="gold_live", ref=f"module/{key}")
        elif r["event"] == "live_renewed":
            await self.emit(f"🔁 GOLD `{r['name']}` v{r['version']} は、定期点検で本番を続けます: {why}。次の点検は "
                            f"{d.get('next')} です", kind="gold_live", ref=f"module/{key}")
        elif r["event"] == "bench_ready":
            await self.emit(f"🔔 GOLD 控えの `{r['name']}` v{r['version']} が、定期点検でプラスに戻りました: {why}\n"
                            "本番に戻しますか？（ゲートからのやり直しは要りません。答えなければ控えのままで、次の点検は "
                            f"{d.get('next')} です。そこでマイナスなら、この質問は消えます）"
                            f"{self._live_fit_text(r['name'], r['version'])}"
                            f"{self._same_trades_text(r['name'], r['version'])}",
                            kind="gold_candidate", strategy=key, view="return")
        elif r["event"] in ("live_retired", "live_benched"):
            # told already: by the answer of the button, or by the removal rule below
            if not d.get("user_id") and key not in self.state["live_stopped"]:
                await self.emit(f"⏹ GOLD `{r['name']}` を{from_where(self.root)[0]}から外します: {why}"
                                "（本番ホストを作り直し、建玉が残っていれば閉じます）"
                                f"{'。' + BENCHED if r['event'] == 'live_benched' else ''}",
                                kind="gold_live", ref=f"module/{key}")
            if key in self.state["live_stopped"]:
                self.state["live_stopped"].remove(key)
        elif r["event"] == "removed":
            await self.emit(f"⏹ GOLD `{r['name']}` v{r['version']} をフォワードから外します: {why}",
                            ref=f"module/{key}")
        elif r["event"].startswith("short_"):
            await self._short_event(r, d)

    async def _short_event(self, r, d: dict) -> None:
        """The short lane of the demo (fx/gold/short.py). A module that did not pass its check is nothing to tell."""
        from ..fx.gold import short as SH
        from ..fx.gold.registry import GoldRegistry

        with GoldRegistry(root=self.root) as reg:
            words = SH._of(reg.forward_events(r["name"], r["version"]), SH.CHECKED) or {}
        name, page, text = f"GOLD 短期枠 `{r['name']}`", {"ref": "page/forward"}, None
        if r["event"] == SH.ENTERED:
            text = (f"▶ {name} をデモに組み込みました（本番には出ません）\n今だけの理由: {words.get('why_now')}\n"
                    f"終わる条件: {words.get('ends_when')}")
        elif r["event"] == SH.LOOKED:
            text = (f"🔁 {name} は、点検でデモを続けます: 入ってからの合計 {float(d['r']):+.1f}R（決済 {d['closes']} 回）。"
                    f"次の点検は {d['next']} です\n終わる条件: {words.get('ends_when')}\n"
                    "もう起きていたら、Claude に「終わらせて」と伝えてください")
        elif r["event"] == SH.ENDED:
            text = f"⏹ {name} を終わりにします: {d.get('why')}（デモから外します）"
        elif r["event"] == SH.JUDGED:
            text = (f"🏁 GOLD 短期枠のまとめての判定（{d['day']} まで）: {SH.pool_ja(d)}\n"
                    "本番には何も起きません。新しい案は、続け方を決めるまで入りません。Claude と相談してください")
        if text:
            await self.emit(text, **page)

    async def check_rehearsal(self) -> None:
        """A rehearsal of the real account began or ended (fx/gold/rehearse.py), and what happened to its modules."""
        from ..fx.gold import rehearse as RH
        from ..fx.gold.settings import paths

        mark, seen = RH.running(self.root), self.state["rehearsal"]
        if (mark or {}).get("started") != (seen or {}).get("started"):
            self.state["rehearsal"] = mark and {"started": mark["started"], "event_id": mark["events_from"]}
            # other books and another account: what was told of the old ones counts no more
            self.state["live_stopped"], self.state["halts_seen"] = [], {}
            self.state["alerted"] = {k: v for k, v in self.state["alerted"].items() if not k.startswith("live_")}
            await self.emit(
                f"デモ口座で、フォワード中の {mark['modules']} 本を本番と同じコードで動かします。本物の記録には残りません。"
                "終わるときは PC で `botterter fx gold live --rehearse --off`。" if mark else
                "🧪 GOLD 本番のリハーサルを終えました。本番ホストを作り直します。", kind="gold_live")
        if mark:
            for r in _rows_after(paths(RH.folder(self.root)).registry,
                                 "select * from forward_events where id > ? order by id",
                                 self.state["rehearsal"]["event_id"]):
                self.state["rehearsal"]["event_id"] = r["id"]
                if r["event"] != "live_entered":        # they came in with the rehearsal
                    await self._forward_event(r)

    async def check_taints(self) -> None:
        for r in _rows_after(self.db, "select * from taints where id > ? order by id", self.state["taint_id"]):
            self.state["taint_id"] = r["id"]
            await self.emit(f"🚫 GOLD `{r['name']}` v{r['version']} は無効になりました。記録のないテストが見つかったためです。"
                            "ゲートには出せません。フォワードのデモか本番の口座で動いていれば、そこからも外します。\n"
                            f"詳細（英語）: {r['reason']}", kind="alert", ref=f"module/{r['name']}@{r['version']}")

    async def check_tests(self) -> None:
        for r in _rows_after(self.db, "select * from tester_runs where id > ? order by id", self.state["test_id"]):
            self.state["test_id"] = r["id"]
            if r["kind"] != "test":
                continue
            extra = await self._pictures("test", r["id"], r["status"] == "done" and r["trades"])
            await self.emit(test_text(r, self.root), ref=f"test/{r['id']}",
                            **{"file": self._file(f"reports/fx_gold/tests/{r['name']}_{r['run_id']}.md"),
                               "kind": "backtest", **extra})

    async def check_worker(self) -> None:
        p = self.root / "state" / "fx" / "gold" / "worker_status.json"
        try:
            st = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:              # it is being written, or the write was cut off: only its age counts
            st = {"ts": p.stat().st_mtime}
        except OSError:
            return                      # not installed yet
        # the status is written at the end of a run, and one with gate points takes hours (a false alarm 2026-12-23)
        last = max(float(st.get("ts", 0)), _max_id(self.db, "gate_jobs", "updated"))
        age = (time.time() - last) / 60
        stale = age > WORKER_STALE_MIN
        if not stale or not self._tester_busy():
            await self._tell("worker", stale, age=age, why=why_down("worker", last) if stale else "")
        if "lines" not in st:
            return
        await self._worker_failures(float(st.get("ts", 0)), [x for x in st["lines"] if "FAILED" in x])
        run = f":{int(float(st.get('ts', 0)))}"          # each notice of this worker run once; older runs are forgotten
        self.state["alerted"] = {k: v for k, v in self.state["alerted"].items()
                                 if not k.startswith("worker_notice:") or k.endswith(run)}
        for x in st["lines"]:
            if "NOTICE" in x and "FAILED" not in x:      # e.g. the worker started the live terminal (2026-12-23)
                key = "worker_notice:" + x[:80] + run
                if key not in self.state["alerted"]:
                    self.state["alerted"][key] = time.time()
                    ja, en = worker_ja(x)
                    await self.emit(f"ℹ {ja}\n詳細（英語）: {en[:300]}",
                                    kind="gold_live" if "live terminal" in x else "alert")

    async def _worker_failures(self, ts: float, lines: list[str]) -> None:
        """Every failed step of the worker is told once, and again after REALERT_S while it lasts: one message with all
        that fail now, the new ones first. A step that worked again in two runs is over, so its next failure is told at
        once. Found 2026-12-24: it stayed told for 12 hours, and only the first failed step of a run was looked at."""
        def key(x: str) -> str:
            return "worker_failed:" + same_text_key(x)[:80]

        told, seen = self.state["alerted"], self.state.setdefault("worker_failed_at", {})     # key -> its last run
        now_failed = {key(x) for x in lines}
        seen.update(dict.fromkeys(now_failed, ts))
        for k in [k for k in told if k.startswith("worker_failed:") and k not in now_failed]:
            if ts - float(seen.get(k, 0)) > WORKER_OVER_S:
                told.pop(k)
                seen.pop(k, None)
        new = {k for k in now_failed if time.time() - float(told.get(k, 0)) > REALERT_S}
        if new:
            told.update(dict.fromkeys(now_failed, time.time()))
            said = listed([worker_ja(x) for x in sorted(lines, key=lambda x: key(x) not in new)])
            await self.emit("\n".join(["⚠ GOLD の自動処理（ワーカー）で、うまくいかなかったことがあります", *said]), kind="alert", once=True,
                            ref="page/live")

    def _tester_busy(self) -> bool:
        g = self._gold_settings()
        if g is None:
            return False
        from ..fx.gold.tester import tester_busy

        return tester_busy(g, self.root)

    async def check_forward_host(self) -> None:
        """The forward demo's host EA (2026-12-23): its status file (kind=forward) like the live one's: stale (the
        terminal is down or the EA left its chart), algo trading off, disconnected, no calendar. The forward days keep
        counting while it does not trade, so the human hears of it."""
        g = self._gold_settings()
        if g is None or not g.get("forward_bridge"):
            return
        if not (self.root / "state" / "fx" / "gold" / "host_fwd.json").exists():
            return                                  # no forward host yet
        from ..fx.gold import live as L

        s = next(iter(L.read_statuses(g, "forward")), None)
        stale_min = max(float(g["live"]["stale_min"]), 10.0)                # a new build: a restart
        await self._host_answers(g, "fwd", s, stale_min, "alert",
                                 lambda: why_down("fwd_stale", float((s or {}).get("ts_utc") or 0)))

    async def _host_answers(self, g: dict, host: str, s: dict | None, stale_min: float, kind: str,
                            why: Callable[[], str]) -> bool:
        """The faults that the status file of a host EA (live | fwd) shows. False: the EA is silent."""
        from ..fx.gold.control import in_hours, maintenance
        from ..fx.gold.live import status_age_min
        from .gold_panel import limits_now

        age = status_age_min(s)
        silent = s is None or age is None or age > stale_min
        await self._tell(f"{host}_stale", silent, kind, why=why() if silent else "",
                         what="状態ファイルがありません" if age is None else f"状態が {age:.0f} 分更新されていません")
        off = not silent and s.get("connected") != "1"
        if off and f"{host}_conn" not in self.state["alerted"] and maintenance(g, time.time()):
            off = False                             # counted from its end on; what was told before goes on
        lost = self._lasts(f"{host}_conn", off, CONN_LOST_S)
        if silent:
            return False
        lim = limits_now(self.root)
        shut = lim is not None and not in_hours(lim, time.time())
        for what, bad in (("algo", s.get("terminal_trade_allowed") != "1" or s.get("ea_trade_allowed") != "1"),
                          ("conn", lost), ("news", self._news_unread(f"{host}_news", s, shut)),
                          ("price", self._unpriced(f"{host}_price", s, shut))):
            await self._tell(f"{host}_{what}", bad, kind)
        return True

    def _trial_text(self) -> str:
        """The live trial in words (live_trial_* of config/fx_gold_risk_limits.yaml), for the promotion question."""
        try:
            from ..fx.gold.settings import load_gold_limits

            lim = load_gold_limits(root=self.root)
            return (f"最初の決済 {int(lim['live_trial_trades'])} 回は試用期間で、その損失が残高の "
                    f"{lim['live_trial_loss_pct']:g}% に達したら自動で外します")
        except Exception:                   # noqa: BLE001 - the question goes out without the numbers
            return "最初の決済の一定回数は試用期間で、損失の枠を超えたら自動で外します"

    def _live_fit_text(self, name: str, version: str) -> str:
        """What this candidate would risk on the live balance of now, and what one more live module means for the
        account's own halts (2026-12-24)."""
        g = self._gold_settings()
        if g is None:
            return ""
        try:
            from ..fx.gold import live as L
            from ..fx.gold.forward import host_trades
            from ..fx.gold.registry import GoldRegistry
            from ..fx.gold.settings import load_gold_limits

            lim = load_gold_limits(root=self.root)
            balance = float((L.live_status(g) or {}).get("balance") or 0) or float(g["tester"]["deposit"])
            with GoldRegistry(root=self.root) as reg:
                magic = {nv: m for m, nv in reg.slots().items()}.get((name, version))
                n = sum(reg.status(*nv) in L.LIVE_STATUSES for nv in reg.slots().values())
            t = host_trades(g)
            fit = L.live_fit(t[t["magic"] == magic] if len(t) else t, balance, lim)
        except Exception:                   # noqa: BLE001 - the question goes out without the numbers
            log.exception("gold live fit not measured")
            return ""
        out = ""
        if fit is not None:
            out += f"\n残高 {balance:,.0f} 円なら、1 回のリスクは残高の {fit['risk_pct']:.1f}% ほどです（中央値）。"
            if fit["above"] > 0:
                out += (f"デモの {fit['n']} 回の取引のうち {fit['above']:.0%} は、0.01 ロットでも残高の "
                        f"{lim['risk_per_trade_pct']:g}% を超えます。本番ではそれも 0.01 ロットで入ります（最大で残高の "
                        f"{fit['largest_pct']:.1f}%）。")
        cap = int(g["live"]["max_modules"])
        if n >= cap:
            return out + (f"\n⚠ 本番は今 {n} 本で、上限の {cap} 本に達しています。昇格するなら、先に 1 本を本番から"
                          "外してください。")
        return out + (f"\n本番は今 {n} 本です（上限 {cap} 本）。{n + 1} 本にすると、どれも想定どおりに稼いでいても、口座全体の"
                      f"自動停止が年に {L.halts_a_year(n + 1):.1f} 回ほど起きる試算です（残高 30 万円、2026 年 9 月までの "
                      "1 年の値動きで計算）。")

    def _by_side_text(self, name: str, version: str) -> str:
        """This candidate's buys and sells apart, in its gate run and on the forward demo (2026-12-25)."""
        g = self._gold_settings()
        if g is None:
            return ""
        try:
            from ..fx.gold.live import by_side
            from ..fx.gold.registry import GoldRegistry

            with GoldRegistry(root=self.root) as reg:
                parts = by_side(reg, g, name, version, self.root)
        except Exception:                   # noqa: BLE001 - the question goes out without the line
            log.exception("gold sides not measured")
            return ""

        def sides(by: dict) -> str:
            return "・".join(f"{ja} {by[k]['r']:+.1f}R（{by[k]['trades']} 回）" if k in by else f"{ja} 0 回"
                            for k, ja in SIDE_JA.items())
        said = [f"{where}が{sides(parts[k])}" for k, where in (("gate", "ゲートのテスト（最終確認期間の前）"),
                                                              ("forward", "フォワード")) if parts[k]]
        return f"\n買いと売りの内訳は、{'、'.join(said)}です。" if said else ""

    def _old_years_text(self, name: str, version: str) -> str:
        """How this candidate did in 2018-07 .. 2023, before the years it was chosen on (human decision 2026-12-24)."""
        try:
            from ..fx.gold import old_years
            from ..fx.gold.registry import GoldRegistry

            with GoldRegistry(root=self.root) as reg:
                return old_years.text_ja(old_years.of(reg, name, version))
        except Exception:                   # noqa: BLE001 - the question goes out without the line
            log.exception("gold old years not read")
            return ""

    def _same_trades_text(self, name: str, version: str) -> str:
        """The versions on their way to live, or there, that make the same trades as this candidate (2026-12-24)."""
        g = self._gold_settings()
        if g is None:
            return ""
        try:
            from ..fx.gold.forward import same_as
            from ..fx.gold.registry import GoldRegistry

            with GoldRegistry(root=self.root) as reg:
                same = same_as(reg, g, name, version, ("candidate", "approved", "live"))
        except Exception:                   # noqa: BLE001 - the question goes out; the button checks again
            log.exception("gold same trades not measured")
            return ""
        out = ""
        for s in same:
            who = f"`{s['name']}` v{s['version']}"
            out += (f"\n⚠ 本番候補の {who} と取引の {s['share']:.0%} が重なります。本番に上げられるのは、どちらか 1 本だけです"
                    if s["status"] == "candidate" else
                    f"\n⚠ 本番の {who} と取引の {s['share']:.0%} が重なります。本番では 1 本だけにするので、こちらに替えるなら"
                    "先に本番のほうを外してください")
        return out

    def _gold_settings(self) -> dict | None:
        """The GOLD settings; while their file cannot be read the last ones (2026-12-25: a typo switched off every check
        of the live account). None: there are none, as on a PC without FX."""
        from ..fx.gold.settings import load_gold_settings
        from .gold_panel import keep_settings, kept_settings

        try:
            g = load_gold_settings(root=self.root)
        except Exception:                   # noqa: BLE001 - check_settings tells it
            return kept_settings(self.root)
        keep_settings(g, self.root)
        return g

    async def check_settings(self) -> None:
        """A settings file that cannot be read, and its end. Seen in two checks: a merge writes the files anew."""
        was, self.broken = self.broken, broken_settings(self.root)
        if self.broken and not was:
            log.error("gold watch: config/%s cannot be read: %s", self.broken["file"], self.broken["detail"])
        await self._tell("settings", self._lasts("settings", self.broken is not None, CONN_LOST_S), **self.broken or {})

    async def check_live(self) -> None:
        """The live account (2026-12-22): halts, the live kill switch, the live host's status file."""
        g = self._gold_settings()
        if g is None or not (g.get("live") or {}).get("terminal"):
            return
        from ..fx.gold import control as C
        from ..fx.gold import live as L
        from .gold_panel import halt_ja, limits_now

        # a kill or a resume on Discord or in the app was answered there: not told again
        last = [o for o in C.read_ops(self.root, since_s=time.time() - 900) if o["op"] in (C.KILL, C.RESUME)][-1:]
        told = {o["op"] for o in last if str(o["who"]).startswith(("discord", "app"))}
        seen = self.state["halts_seen"]
        now_h = {h["login"]: h["reason"] for h in L.halts(g)}
        n = C.position_count(L.live_status(g))
        for login, reason in now_h.items():
            if (seen.get(login) or "").partition(" at ")[0] != reason.partition(" at ")[0]:      # its file has the time
                await self.emit(f"⛔ GOLD 本番が自動停止しました: {halt_ja(g, reason)}\n"
                                f"建玉をすべて閉じ{f'ています（残り {n} 件）。' if n else '、'}新規も止めています。「再開」を押すまで止まった"
                                "ままです（再開すると、損失の上限はその時点から数え直します）。", kind="gold_live", view="halt")
        if set(seen) - set(now_h) and C.RESUME not in told:
            await self.emit("▶ GOLD 本番の自動停止が解除されました", kind="gold_live")
        self.state["halts_seen"] = now_h
        kill = L.live_kill_path(g).exists()
        if self.state["live_kill"] is not None and kill != self.state["live_kill"] and \
                (C.KILL if kill else C.RESUME) not in told:
            await self.emit("🛑 GOLD 本番の全停止が入りました（建玉をすべて閉じ、新規も止めます）" if kill else
                            "▶ GOLD 本番の全停止が解除されました", kind="gold_live", view="halt" if kill else None)
        self.state["live_kill"] = kill
        term = L.live_terminal(g)
        try:
            bad = await asyncio.to_thread(L.nonportable_pids, term)
        except Exception:                           # noqa: BLE001 - the process query is a check, not a stop
            log.warning("gold watch: the /portable check failed", exc_info=True)
        else:
            await self._tell("live_portable", bool(bad), "gold_live", pids=", ".join(map(str, bad)),
                             exe=term / "terminal64.exe")
        if not L.live_state_path(self.root).exists():
            return                                  # the live host was never built: nothing to watch yet
        await self._removals(g)
        s = L.live_status(g)
        if not await self._host_answers(g, "live", s, float(g["live"]["stale_min"]), "gold_live",
                                        lambda: why_silent(s, time.time())):
            return
        lim = limits_now(self.root)
        load, detail = L.load_state(g, self.root)
        if load in ("ok", "failed"):
            await self._tell("live_load", load == "failed", "gold_live", detail=detail)
        await self._tell("live_demo", s.get("trade_mode") == "demo" and not self.state["rehearsal"], "gold_live",
                         login=s.get("login"))
        day = f"{s.get('login')}:{C.gold_day(g, lim, int(s.get('server_time') or 0))}"
        # the halt of the day (once in a day of the EA; it can come again after a restart). Not while the account is
        # stopped: that was told, and it does not end by itself
        if s.get("day_halted") == "1" and s.get("killed") != "1" and not s.get("halt") and \
                self.state.get("day_limit") != day:
            self.state["day_limit"] = day
            await self.emit(day_limit_ja(g, s, lim), kind="gold_live")
        await self._still_open(g, s, lim)
        await self._calendars(g, s)

    async def check_heartbeat(self) -> None:
        g = self._gold_settings()
        if not self.heartbeat_url or g is None:
            return
        from ..fx.gold import control as C
        from ..fx.gold import live as L

        s = L.live_status(g)
        age = L.status_age_min(s)
        if s is None or age is None or age > float(g["live"]["stale_min"]):
            return                                  # silence is the message
        if s.get("connected") != "1" and not C.maintenance(g, time.time()):
            return
        try:
            answer = await asyncio.to_thread(ping, self.heartbeat_url)
        except OSError as e:                        # no network: the other side notices by itself
            log.warning("gold watch: the heartbeat was not sent: %r", e)
            return
        await self._tell("heartbeat", "not found" in answer, "gold_live")

    async def _removals(self, g: dict) -> None:
        """The removal rule (human decision 2026-12-24, 標準), every 2 minutes: the worker, which records it and
        rebuilds the host, can be busy with a gate run for hours. Told also when the control file cannot be read or
        written (2026-12-25: that failure used up the one message)."""
        from ..fx.gold import control as C
        from ..fx.gold import live as L
        from .gold_panel import BENCHED, from_where, name_ja, tagged

        rows, failed = tagged(await asyncio.to_thread(L.judge_live, g, self.root)), None
        where, then = from_where(self.root)
        try:
            await asyncio.to_thread(L.stop_due, g, rows)         # it may wait for the control file's lock
        except (OSError, RuntimeError) as x:                     # tried again at the next check
            log.warning("gold watch: a stop was not written: %r", x)
            failed = x
        for r in rows:
            key = f"{r['name']}@{r['version']}"
            if not r["why"] or key in self.state["live_stopped"]:
                continue
            try:
                if failed:
                    raise failed
                cid = (await asyncio.to_thread(C.read_control, g))["id"]
                e = await asyncio.to_thread(C.wait_effect, g, C.STOP, cid, r["magic"])
            except (OSError, RuntimeError) as x:
                e = C.Effect(False, f"制御ファイルを読み書きできません（{type(x).__name__}）。2 分ごとにやり直します。{C.PHONE}")
            C.log_op(C.STOP, f"`{r['name']}` を外す（自動: {r['why']}）", "rule", self.root, e.ok)
            await self.emit(f"{'⏹' if r.get('bench') else '⛔'} GOLD {name_ja(r['name'], r['tag'])} を{where}から外"
                            f"{'して控えに回' if r.get('bench') else ''}します: {r['why']}\n"
                            f"通算 {r['r']:+.1f}R（{r['trades']} 回、{r['net']:+,.0f} 円）。建玉を閉じ、新規も止めます。"
                            f"{BENCHED if r.get('bench') else then}\n"
                            f"{'' if e.ok else '⚠ まだ効いていません: '}{e.text}", kind="gold_live")
            self.state["live_stopped"].append(key)
            self._save()

    async def _still_open(self, g: dict, s: dict, limits: dict | None) -> None:
        """A position the live host should have closed: for a release or a rest (human decision 2026-12-24), under
        全停止 or an automatic stop (2026-12-26). The EA closes it within seconds, which is not told; one still open
        OPEN_IN_WINDOW_S after that began, in an open market, is."""
        from ..fx.gold import control as C
        from ..fx.gold import live as L
        from ..fx.gold.registry import GoldRegistry
        from .gold_panel import position_line, stopped_at

        clock, n, now, begun = int(s.get("server_time") or 0), C.position_count(s), time.time(), []
        if s.get("killed") == "1":
            begun.append((C.server_now(g, stopped_at(g)), f"{'自動停止' if L.halts(g) else '全停止'}してから"))
        if s.get("news_window") == "1" and s.get("next_news_from"):
            begun.append((int(s["next_news_from"]), "経済指標の時間帯に入って"))
        if s.get("manual_window") == "1":
            ctl = C.read_control(g)
            told = C.server_now(g, ctl["id"])               # the file's id is the time it was written
            begun += [(max(int(w["from"]), told), f"休み（{w['name'] or '時刻指定'}）に入って") for w in C.running(ctl, clock)]
        if not n or not begun:
            await self._over("live_open", "✅ GOLD 本番: 残っていた建玉は閉じました" if not n else
                             f"ℹ GOLD 本番: 建玉 {n} 件を残したまま、休みや停止が終わりました。ここからは通常のルールで動きます",
                             kind="gold_live")
            return
        start, what = min(begun)
        since = max(start, C.server_now(g, C.opened(limits, now)))
        if clock - since <= OPEN_IN_WINDOW_S or C.closed(g, s, limits, now):      # a closed market: nothing can be done
            return
        with GoldRegistry(root=self.root) as reg:
            names = {m: nv[0] for m, nv in reg.slots().items()}
        lines = [f"🛑 GOLD 本番: {what} {(clock - start) // 60} 分たちましたが、建玉 {n} 件が残っています",
                 *(position_line(p, names) for p in C.open_positions(s)[:8]), C.why_open(g, s, limits)]
        await self._once("live_open", "\n".join(lines), kind="gold_live")

    async def _calendars(self, g: dict, s: dict) -> None:
        """The live host reads the calendar of its own terminal; the collecting terminals export theirs. Their next
        release windows must agree (2026-12-23: a terminal that did not know its server's offset yet gave every
        release 2 h early; the EA would hold positions through the release)."""
        from ..fx.gold import control as C
        from ..fx.gold import rehearse as RH
        from ..fx.gold import releases as R
        from ..fx.gold.settings import load_gold_limits
        from ..fx.settings import load_fx_settings

        now = time.time()
        if self.broken or C.quiet(g, s, now) or s.get("news_ok") != "1" \
                or s.get("limits") != RH.limits(self.root)[1]:
            return                                          # no ticks, told by live_news, or built with other limits
        cal, at = await asyncio.to_thread(R.load, load_fx_settings(self.root))
        if cal is None or now - at > CALENDAR_FRESH_S:
            return
        ours = next(iter(R.ahead(cal, load_gold_limits(self.root), now, hours=7 * 24)), None)
        shift = C.server_now(g, now) - int(now)             # MT5 gives every release at the server's offset of today
        ea = int(s["next_news_from"]) - shift if s.get("next_news_from") else float("inf")
        col = ours["from"] if ours else float("inf")
        bad = min(ea, col) - now < CALENDAR_AHEAD_S and not abs(ea - col) < CALENDAR_GAP_S
        if self._lasts("live_calendar", bad, CALENDAR_GAP_FOR_S):
            at_ = lambda t: "なし" if t == float("inf") else C.jst_text(g, C.server_now(g, t)) + " から"   # noqa: E731
            await self._once("live_calendar", "⚠ GOLD 本番の EA と収集側で、次の指標の時間帯が 30 分以上食い違っています\n"
                             f"本番の EA: {at_(ea)}\n収集側: {at_(col)}{'（' + ours['name'] + '）' if ours else ''}\n"
                             "EA が指標を見落とすと、建玉を持ったまま発表を迎えます。「イベントを登録」（アプリか操作パネル）で時間帯を足せます。",
                             kind="gold_live")
        elif not bad:
            await self._over("live_calendar", "✅ GOLD 本番の EA と収集側の指標カレンダーが一致しました", kind="gold_live")

    async def check_live_report(self) -> None:
        """The real account's results after a server day, a week and a month (ops/gold_live_report.py)."""
        g = self._gold_settings()
        if g is None or not (g.get("live") or {}).get("terminal") or self.broken:       # made when it can be read
            return
        from ..fx.settings import load_fx_settings
        from . import gold_live_report as LR

        posts, rows, prefix = await asyncio.to_thread(LR.make, load_fx_settings(self.root), g, self.root, self.state,
                                                      time.time())
        if rows:
            LR.write_days(rows, self.root)      # first: a chart that fails must not bring the report again
        for post in posts:
            made = {}
            if "period" in post:
                made = await asyncio.to_thread(LR.render_child, *post["period"], self.root, prefix)
            await self.emit(post["text"], file=made.get("md"), image=made.get("png"), kind="gold_result")

    async def tick(self) -> None:
        for fn in (self.check_settings, self.check_agent_runs, self.check_agent_skips, self.check_gate,
                   self.check_manual, self.check_returned, self.check_forward, self.check_taints, self.check_tests,
                   self.check_worker,
                   self.check_rehearsal, self.check_live, self.check_live_report, self.check_heartbeat,
                   self.check_forward_host):
            try:
                await fn()
                await self.failures.ok(fn.__name__)
            except Exception as e:
                await self.failures.fail(fn.__name__, f"GOLD の定期チェック `{fn.__name__}`", e,
                                         "このチェックが出すはずの通知が届きません")
        self._save()

    async def run(self) -> None:
        while True:
            await self.tick()
            await asyncio.sleep(120)
