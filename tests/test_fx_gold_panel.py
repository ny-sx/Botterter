"""The GOLD operations panel on Discord (2026-12-24, ops/gold_panel.py): what it shows, what its buttons do to the
files the live host reads, and what the human is told. A thread plays the live host."""
from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from datetime import datetime, timezone
from types import SimpleNamespace

import discord
import pandas as pd
import pytest

from gold_helpers import ROOT, FakeLauncher
from test_fx_gold_live import (_approved, _drain, _live_cfg, _live_trades, _status,  # noqa: F401 - fixtures
                               portable_terminal, root)
from test_fx_gold_live_control import _live_version

from botterter.fx.gold import control as C
from botterter.fx.gold import live as L
from botterter.fx.gold import releases as R
from botterter.fx.gold.gate import GoldRefused
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import load_gold_limits
from botterter.ops import gold_faults as GF
from botterter.ops import gold_panel as P

LIM = load_gold_limits(ROOT)
IN_HOURS = C.in_hours


class LiveEa(threading.Thread):
    """What Framework.mqh does with the files, every 10 ms: kill / halt / control -> positions -> status file."""

    def __init__(self, g, positions=(), clock=None, **status):
        """clock: the server's stands still there (a closed market)."""
        super().__init__(daemon=True)
        self.g, self.positions, self.status, self.on, self.clock = g, list(positions), status, True, clock
        self.id, self.pause, self.windows, self.stops = 0, False, [], []

    def control(self):
        p = C.control_path(self.g)
        try:
            lines = [ln.partition("=")[::2] for ln in p.read_text(encoding="utf-8").splitlines()]
        except OSError:
            return
        d = dict(lines)
        if d.get("end") == "1" and int(d["id"]) != self.id:
            self.id, self.pause = int(d["id"]), d.get("pause") == "1"
            self.windows = [tuple(map(int, v.split("-"))) for k, v in lines if k == "window"]
            self.stops = [int(v) for k, v in lines if k == "stop"]

    def run(self):
        while self.on:
            self.control()
            now = self.clock or C.server_now(self.g)
            killed = (L.live_kill_path(self.g).exists() or (L.common_files(self.g) / C.KILL_ALL_FILE).exists()
                      or bool(L.halts(self.g)))
            window = any(a <= now < b for a, b in self.windows)
            if self.status.get("terminal_trade_allowed", "1") == "1":
                self.positions = [p for p in self.positions if not (killed or window or p[0] in self.stops)]
            pos = ";".join(f"{m}:{side}:0.01:2650.10:2643.00:2664.00:120.00:1798117000" for m, side in self.positions)
            try:
                _status(self.g, whole=True, **{
                    "server_time": str(now), "killed": str(int(killed)), "control": str(self.id),
                    "paused": str(int(self.pause)), "manual_window": str(int(window)), "pos": pos,
                    "positions": str(len(self.positions)), "day_start_equity": "100000", **self.status})
            except PermissionError:                     # a reader has it open just now
                pass
            time.sleep(0.01)

    def __enter__(self):
        self.start()
        time.sleep(0.05)
        return self

    def __exit__(self, *a):
        self.on = False
        self.join()


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(C, "POLL_S", 0.02)
    monkeypatch.setattr(C, "in_hours", lambda limits, now: True)        # also when the tests run at the weekend
    monkeypatch.setattr(C, "maintenance", lambda g, now: False)
    monkeypatch.setattr("botterter.ops.pc_state.user_logged_on", lambda: True)
    monkeypatch.setattr("botterter.ops.pc_state.boot_time", lambda now_s=None: None)
    monkeypatch.setattr(P, "settings", lambda: (_ for _ in ()).throw(AssertionError("the test must give the settings")))


@pytest.fixture
def at(monkeypatch):
    """at(2026, 12, 29, 7): it is that time (UTC) on this PC, in the real hours of the market. The EA does at once what
    it is asked for."""
    def stand(*utc) -> float:
        t = datetime(*utc, tzinfo=timezone.utc).timestamp()
        monkeypatch.setattr(time, "time", lambda: t)
        return t
    monkeypatch.setattr(C, "in_hours", IN_HOURS)
    monkeypatch.setattr(C, "wait_effect", lambda *a, **k: C.Effect(True, "本番の EA が 1 秒で反映しました（建玉 0 件）。"))
    return stand


def _ea(g, t, **kw):
    """The EA's status file of that time; the server's clock runs."""
    g["server_time"] = "eet"
    _status(g, **{"ts_utc": str(int(t)), "server_time": str(C.server_now(g, t)), **kw})


def _snap(cfg, g, root, now=None):  # noqa: F811
    return P.snapshot(cfg, g, root, now)


# ---------------------------------------------------------------- the operations
@pytest.fixture
def broken_settings(tmp_path, monkeypatch):
    """ops has just started, and a settings file has a typo."""
    def broken():
        raise ValueError("fx.yaml: line 3")
    monkeypatch.setattr(P, "settings", broken)
    monkeypatch.setattr(P, "_READ", [])
    monkeypatch.setattr(P, "PROJECT_ROOT", tmp_path / "pc")                     # never the kept file of this checkout


def test_the_account_can_be_stopped_while_a_settings_file_is_broken(broken_settings):
    with pytest.raises(ValueError):
        P.settings_to_stop()
    P._READ[:] = [{"last": "good"}]
    assert P.settings_to_stop() == {"last": "good"}


def test_also_after_a_start_with_the_broken_file(tmp_path, root, broken_settings):  # noqa: F811
    """(2026-12-25) Nothing was read since the start then: the settings that ops kept in an earlier one are used."""
    _, g = _live_cfg(tmp_path, root)
    P.keep_settings(g)
    kept = P.settings_to_stop()
    assert kept == json.loads(json.dumps(g, default=str)) and P.kept_settings() == kept
    with LiveEa(g, [(78001, "buy")]) as ea:
        assert P.kill(kept, "app:1", root=root).startswith("🛑") and ea.positions == []
    for bad in ("", "{", "[1]", "null"):                                        # half written, or something else
        (tmp_path / "pc" / "secrets" / "runtime" / P.KEPT_FILE).write_text(bad, encoding="utf-8")
        assert P.kept_settings() is None
        with pytest.raises(ValueError, match="line 3"):
            P.settings_to_stop()


def test_ops_is_busy_while_an_operation_is_being_done():
    """A restart of ops waits for it (post_merge.py)."""
    def broken():
        raise ValueError("x")
    seen = []
    outer = lambda: P.attempt(broken) and P.attempt(lambda: "in") and seen.append(P.busy()) or "out"      # noqa: E731
    assert not P.busy() and P.attempt(outer) == "out" and seen == [True] and not P.busy()


def test_kill_closes_everything_and_resume_asks_what_it_lifts(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    with LiveEa(g, [(78001, "buy")]) as ea:
        text = P.kill(g, "discord:42", root=root)
        assert text.startswith("🛑") and "建玉 0 件" in text and ea.positions == []
        assert "discord:42" in L.live_kill_path(g).read_text(encoding="utf-8")
        C.set_pause(g, True)
        P.rest(g, "1h", "discord:42", root)
        q = P.resume_question(g)
        assert "・全停止" in q and "・新規だけの停止" in q and "・休み: " in q and "数え直します" in q
        assert P.resume(g, "discord:42", root).startswith("▶")
        assert P.held(g) == [] and P.resume_question(g) is None and ea.pause is False and ea.windows == []
        assert "止まっていません" in P.resume(g, "discord:42", root)
    ops = C.read_ops(root)
    assert [(o["op"], o["ok"]) for o in ops] == [("kill", True), ("rest", True), ("resume", True)]
    assert ops[-1]["text"] == "再開（解除: 全停止、新規だけの停止、休み）" and ops[-1]["who"] == "discord:42"


def test_resuming_a_pause_does_not_restart_the_loss_limits(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    with LiveEa(g):
        peak = L.host_dir(g) / "peak_123.txt"
        peak.write_text("120000", encoding="utf-8")
        P.pause(g, True, "discord:42", root)
        assert "数え直します" not in P.resume_question(g)
        P.resume(g, "discord:42", root)
        assert peak.exists()                                 # only a stop's resume measures from now on
        halt = "week_loss: -8100 this week (-8.1% of 100000)\t2026.12.24 13:31:00\n"
        (L.host_dir(g) / "halt_123.txt").write_text(halt, encoding="utf-8")
        assert "今週の損失が上限を超えました（-8,100 円、-8.1%、12/24 20:31）" in P.resume_question(g) or \
            g["server_time"] != "eet"
        (L.common_files(g) / C.KILL_ALL_FILE).write_text("x", encoding="utf-8")
        assert "PC 側の全体停止" in P.resume_question(g)
        assert P.resume(g, "discord:42", root).startswith("▶")
        assert not peak.exists() and L.halts(g) == [] and not (L.common_files(g) / C.KILL_ALL_FILE).exists()


def test_pause_keeps_the_position_and_rest_closes_it(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    with LiveEa(g, [(78001, "buy")]) as ea:
        assert "建玉 1 件" in P.pause(g, True, "discord:42", root) and len(ea.positions) == 1
        assert P.pause(g, False, "discord:42", root).startswith("▶") and ea.pause is False
        text = P.rest(g, "4h", "discord:42", root)
        end = C.jst_text(g, C.server_now(g, time.time() + 4 * 3600))
        assert text.startswith("💤") and end[-5:-1] in text and ea.positions == []


def test_an_operation_says_what_still_holds_the_account(tmp_path, root):  # noqa: F811
    """(2026-12-25) After 全停止, 新規の停止を解除 said 「再開しました」, and a rest that it goes on by itself."""
    _, g = _live_cfg(tmp_path, root)
    with LiveEa(g):
        P.pause(g, True, "discord:42", root)
        text = P.rest(g, "1h", "discord:42", root)
        assert "休みのあとも、新規の停止は続きます。「新規を再開」" in text and "自動で再開します" not in text
        w, = C.read_control(g)["windows"]
        text = P.cancel(g, f"{w['from']}-{w['to']}", "discord:42", root)
        assert text.startswith("🗑") and "ただし、まだ取引しません。残っている停止: 新規だけの停止" in text
        P.kill(g, "discord:42", root=root)
        text = P.rest(g, "1h", "discord:42", root)
        assert "休みのあとも、まだ取引しません。残っている停止: 全停止、新規だけの停止" in text and "休み: " not in text
        text = P.pause(g, False, "discord:42", root)
        assert text.startswith("▶") and "再開しました" not in text
        assert "ただし、まだ取引しません。残っている停止: 全停止、休み: " in text
        (L.common_files(g) / C.KILL_ALL_FILE).write_text("x", encoding="utf-8")
        assert "PC 側の全体停止" in P.still_held(g, root) and "フォワードのデモも動き出します" not in P.still_held(g, root)
        assert "フォワードのデモも動き出します" in P.resume_question(g)
        P.resume(g, "discord:42", root)
        assert P.still_held(g, root) == "" and "ただし" not in P.pause(g, False, "discord:42", root)
        text = P.rest(g, "1h", "discord:42", root)
        assert "時刻になると自動で再開します" in text and "残っている" not in text


def test_a_rest_ends_with_the_last_of_those_that_touch_it(tmp_path, root):  # noqa: F811
    cfg, g = _live_cfg(tmp_path, root)
    now = time.time()
    with LiveEa(g):
        C.add_window(g, now + 1800, now + 5 * 3600, "FRB 議長の講演")
        text = P.rest(g, "1h", "discord:42", root)
        assert f"{C.jst_day_text(now + 5 * 3600)} まで休みます" in text
        snap = _snap(cfg, g, root)
        (icon, line), = [x for x in P.states(snap) if "まで休み" in x[1]]
        assert icon == "💤" and f"**{C.jst_text(g, C.server_now(g, now + 5 * 3600))} まで休み**（決済して休む。" in line
    assert "（1 時間）" in C.read_ops(root)[-1]["text"]


def test_a_rest_in_a_closed_market_is_told_as_taken(tmp_path, root, monkeypatch):  # noqa: F811
    cfg, g = _live_cfg(tmp_path, root)
    monkeypatch.setattr(C, "in_hours", lambda limits, now: False)
    monkeypatch.setattr(C, "opens", lambda limits, now: time.time() + 1800)
    with LiveEa(g, [(78001, "buy")], clock=C.server_now(g) - 40000) as ea:
        text = P.rest(g, "4h", "discord:42", root)
        assert text.startswith("💤") and "建玉を閉じ、" not in text and "建玉 1 件は、" in text and len(ea.positions) == 1
        assert "市場は閉まっています" in text and "まだ終わっていません" not in text and C.read_ops(root)[-1]["ok"] is True
        line = next(t for _, t in P.states(_snap(cfg, g, root)) if "まで休み" in t)
        assert "建玉 1 件は市場が開いたら閉じます・新規なし" in line
        C.clear(g)
        monkeypatch.setattr(C, "opens", lambda limits, now: time.time() + 86400)
        text = P.rest(g, "1h", "discord:42", root)
        assert text.startswith("💤") and "開く前に終わる" in text and "自動で再開" not in text
        line = next(t for _, t in P.states(_snap(cfg, g, root)) if "まで休み" in t)
        assert "建玉 1 件はそのまま残ります" in line and "新規なし" not in line
        text = P.event(g, time.time() - 60, time.time() + 600, "今", "discord:42", root)
        assert text.startswith("📅") and "この間は建玉を閉じ" not in text and "市場は閉まっています" in text


def test_a_rest_says_nothing_of_positions_that_nobody_closes(tmp_path, root):  # noqa: F811
    """(2026-12-25) 「建玉なし・新規なし」 also stood there while the EA was silent, or could not close."""
    cfg, g = _live_cfg(tmp_path, root)
    C.rest(g, time.time() + 3600)
    line = lambda: _state(_snap(cfg, g, root), "まで休み")                                         # noqa: E731
    _status(g, ts_utc=str(int(time.time()) - 1200), positions="2")
    assert "効いているかは分かりません" in line() and "建玉" not in line()
    for off in ({"connected": "0"}, {"terminal_trade_allowed": "0"}):
        _status(g, positions="2", server_time=str(C.server_now(g)), **off)
        assert "建玉 2 件をまだ閉じられません・新規なし" in line()
    _status(g, server_time=str(C.server_now(g)))
    assert "建玉なし・新規なし" in line()


def test_a_broken_limits_file_holds_up_no_rest(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    (root / "config" / "fx_gold_risk_limits.yaml").write_text("news_before_min: [", encoding="utf-8")
    with LiveEa(g, [(78001, "buy")]) as ea:
        assert P.rest(g, "1h", "discord:42", root).startswith("💤") and ea.positions == []


def test_a_pause_beside_a_stop_does_not_say_that_positions_go_on(tmp_path, root):  # noqa: F811
    """(2026-12-25) 「全停止中」 stood beside 「新規だけ停止中（いまの建玉は続けます）」."""
    cfg, g = _live_cfg(tmp_path, root)
    _status(g)
    line = lambda: next(t for _, t in P.states(_snap(cfg, g, root)) if "新規だけ停止中" in t)      # noqa: E731
    C.set_pause(g, True)
    assert "いまの建玉は続けます" in line()
    for hold, lift in ((lambda: L.kill_live(g, True), lambda: L.kill_live(g, False)),
                       (lambda: C.rest(g, time.time() + 600), lambda: C.cancel_window(g, *w[0].values())),
                       (lambda: (L.common_files(g) / C.KILL_ALL_FILE).write_text("x", encoding="utf-8"),
                        lambda: (L.common_files(g) / C.KILL_ALL_FILE).unlink()),
                       (lambda: (L.host_dir(g) / "halt_123.txt").write_text("week_loss: x\t1\n", encoding="utf-8"),
                        lambda: (L.host_dir(g) / "halt_123.txt").unlink())):
        hold()
        w = [{k: x[k] for k in ("from", "to")} for x in C.read_control(g)["windows"]]
        assert "続けます" not in line() and line().startswith("**新規だけ停止中**")
        lift()
        assert "いまの建玉は続けます" in line()


def test_an_event_ahead_is_taken_and_can_be_cancelled(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    now = time.time()
    with LiveEa(g, [(78001, "buy")]) as ea:
        text = P.event(g, now + 3600, now + 7200, "FRB 議長の講演", "discord:42", root)
        assert text.startswith("📅") and "FRB 議長の講演" in text and len(ea.positions) == 1
        w = C.read_control(g)["windows"][0]
        assert ea.windows == [(w["from"], w["to"])]
        assert P.cancel(g, f"{w['from']}-{w['to']}", "discord:42", root).startswith("🗑") and ea.windows == []
        with pytest.raises(GoldRefused, match="もうありません"):
            P.cancel(g, f"{w['from']}-{w['to']}", "discord:42", root)
        assert "建玉 0 件" in P.event(g, now - 60, now + 60, "今", "discord:42", root)        # it has begun: closed now


def test_a_module_is_stopped_first_and_recorded(tmp_path, root):  # noqa: F811
    _, g, m, magic, _, _ = _live_version(tmp_path, root)
    with LiveEa(g, [(magic, "buy"), (78077, "sell")]) as ea:
        text = P.remove(g, f"{m.name}@{m.version}", "discord:42", root)
        assert text.startswith("⏹") and ea.positions == [(78077, "sell")]              # only that module
        with GoldRegistry(root=root) as reg:
            assert reg.status(m.name, m.version) == "retired"
        assert "本番にありません" in P.remove(g, f"{m.name}@{m.version}", "discord:42", root)


def test_a_module_taken_out_in_a_closed_market_is_closed_at_the_open(tmp_path, root, monkeypatch):  # noqa: F811
    """(2026-12-25) The question said 「すぐに建玉を閉じて」, and the answer counted the other modules' positions too."""
    _, g, m, magic, _, _ = _live_version(tmp_path, root)
    monkeypatch.setattr(C.wait_effect, "__defaults__", (0, None, 0.1, None, time.time, time.sleep))
    pos = ";".join(f"{x}:buy:0.01:2650:2643:2664:120:1" for x in (magic, 78077, 78078))
    _status(g, ts_utc=str(int(time.time()) + 60), server_time=str(C.server_now(g) - 40000), control=str(10 ** 15),
            positions="3", pos=pos)
    assert "市場が閉まっていれば、開いたときに閉じます" in P.remove_question(f"{m.name}@{m.version}", root)
    text = P.remove(g, f"{m.name}@{m.version}", "discord:42", root)
    assert text.startswith("⚠") and "建玉 1 件をまだ決済できません。開いたら EA が決済します" in text


def test_a_module_that_cannot_be_stopped_at_once_is_still_recorded(tmp_path, root, monkeypatch):  # noqa: F811
    _, g, m, _, _, _ = _live_version(tmp_path, root)

    def busy(*a, **k):
        raise C.ControlBusy("held")
    monkeypatch.setattr(C, "stop_module", busy)
    text = P.remove(g, f"{m.name}@{m.version}", "discord:42", root)
    assert text.startswith("⚠") and "本番を全停止" in text and text.endswith("\n詳細（英語）: held")
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "retired"


def test_an_operation_without_effect_says_why_and_how_to_close_by_phone(tmp_path, root, monkeypatch):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    monkeypatch.setattr(C.wait_effect, "__defaults__", (0, None, 0.3, None, time.time, time.sleep))
    with LiveEa(g, [(78001, "buy")], terminal_trade_allowed="0"):
        text = P.kill(g, "discord:42", root=root)
    assert text.startswith("⚠") and "自動売買がオフ" in text and "スマホの MT5 アプリ" in text
    assert C.read_ops(root)[-1]["ok"] is False


# ---------------------------------------------------------------- restarting MT5
def test_the_restart_runs_in_the_users_task_and_waits_for_the_ea(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    assert "restarted" in L.restart_by_request(g, root, restarter=lambda term: "live terminal restarted")
    assert L.read_restart(root)["ok"] and L.read_restart(root)["done"]

    def start():
        L.restart_by_request(g, root, restarter=lambda term: "live terminal restarted")
        return True, ""
    with LiveEa(g, [(78001, "buy")]):
        assert P.restart(g, "discord:42", root, start).startswith("🔄")
    t = [time.time()]
    quick_ = {"clock": lambda: t[0], "sleep": lambda s: t.__setitem__(0, t[0] + 30)}

    def ended(text):
        def start():
            L.restart_by_request(g, root, restarter=lambda term: text)
            return True, ""
        t[0] = time.time()
        return P.restart(g, "x", root, start, **quick_)
    again = "もう一度「MT5 を再起動」を押してください"
    for raw, said in (("FAILED the live terminal did not close within 90 s (pid 4): not restarted", "閉じられなかった"),
                      ("FAILED the live terminal was started 3 times and does not run (x)", "立ち上がりませんでした"),
                      ("FAILED OSError(5)", "再起動できませんでした")):
        text = ended(raw)                                       # Japanese first, what helps, the raw text last
        assert text.index(said) < text.index(again) < text.index(f"\n詳細（英語）: {raw}"), text
        assert text.startswith("⚠") and "スマホの MT5 アプリ" in text and C.read_ops(root)[-1]["ok"] is False
    assert "XM のサーバー" in ended("FAILED the live terminal was started 3 times and does not run (x)")
    _status(g, ts_utc=str(int(time.time()) - 900))                          # started, and the EA says nothing
    text = ended("live terminal restarted")
    assert "応答がありません" in text and again in text and "PC での作業" in text and "詳細" not in text
    _status(g, ts_utc=str(int(time.time()) + 60), connected="0")
    text = ended("live terminal restarted")
    assert "つながっていません" in text and "応答がありません" not in text
    for off in ("terminal_trade_allowed", "ea_trade_allowed"):                 # (2026-12-26) 「EA は動いています」
        _status(g, ts_utc=str(int(time.time()) + 60), positions="1", **{off: "0"})
        text = ended("live terminal restarted")
        assert text.startswith("⚠") and "自動売買がオフです" in text and "EA は動いています" not in text
        assert "PC での作業" in text and "スマホの MT5 アプリ" in text and C.read_ops(root)[-1]["ok"] is False
    t[0] = time.time() + 3600
    text = P.restart(g, "x", root, lambda: (True, ""), **quick_)                                        # no answer
    assert "終わりません" in text and again in text and "ログオン" in text
    text = P.restart(g, "x", root, lambda: (False, "no such task"), **quick_)
    assert "何もしていません" not in text                      # a call that did not come back may have started it
    assert "install_gold_restart_task.ps1" in text and again in text and text.endswith("\n詳細（英語）: no such task")
    text = P.restart(g, "x", root, lambda: (False, "タスクがありません"), **quick_)
    assert text.endswith("\n詳細: タスクがありません")
    script = (ROOT / "scripts" / "install_gold_restart_task.ps1").read_text(encoding="utf-8")
    assert GF.RESTART_TASK in script and "restart-live" in script


def test_nothing_is_started_while_nobody_is_logged_on(tmp_path, root, monkeypatch):  # noqa: F811
    """(2026-12-25) It waited four minutes and then said that somebody has to be logged on."""
    _, g = _live_cfg(tmp_path, root)
    _status(g, ts_utc=str(int(time.time()) - 900), positions="1")
    monkeypatch.setattr("botterter.ops.pc_state.user_logged_on", lambda: False)
    text = P.restart(g, "app:1", root, lambda: pytest.fail("the task was started"))
    assert text.startswith("⚠") and "誰もログオンしていません" in text and "スマホからはできません" in text
    assert "損切りと利確は XM のサーバーで効いています" in text and "もう一度" not in text and C.PHONE in text
    assert C.read_ops(root)[-1]["ok"] is False


def test_what_went_wrong_is_told_in_japanese_first():
    def broken():
        raise ValueError("line 3")
    text = P.attempt(broken)
    assert text.startswith("⚠ 失敗しました。") and text.endswith("\n詳細（英語）: ValueError: line 3")
    assert text.index("スマホの MT5 アプリ") < text.index("詳細")
    text = P.attempt(broken, account=False)                                     # an answer, a merge: no position in it
    assert "スマホの MT5 アプリ" not in text and "もう一度押してください。" in text


# ---------------------------------------------------------------- what a human types
def test_an_event_is_typed_in_japan_time():
    now = datetime(2026, 12, 24, 11, 40, tzinfo=timezone.utc).timestamp()            # 20:40 JST
    jst = lambda *a: datetime(*a, tzinfo=C.JST).timestamp()                           # noqa: E731
    at = lambda s, m="30/60": P.parse_event(s, m, now)                                # noqa: E731
    assert at("12/26 23:30") == (jst(2026, 12, 26, 23, 0), jst(2026, 12, 27, 0, 30))
    assert at("１２／２６　２３：３０", "１５") == (jst(2026, 12, 26, 23, 15), jst(2026, 12, 26, 23, 45))
    assert at("2027-01-05 09:00", "0/30") == (jst(2027, 1, 5, 9), jst(2027, 1, 5, 9, 30))
    assert at("1/5 9:00")[0] == jst(2027, 1, 5, 8, 30)                                # January, written in December
    assert at("22:00")[0] == jst(2026, 12, 24, 21, 30) and at("08:00")[0] == jst(2026, 12, 25, 7, 30)
    assert at("12/26 25:30")[0] == jst(2026, 12, 27, 1, 0)
    assert at("20:30") == (jst(2026, 12, 24, 20, 0), jst(2026, 12, 24, 21, 30))       # it is going on now
    for bad in ("あした", "13/40 10:00", "12/26 31:00", ""):
        with pytest.raises(ValueError, match="日時"):
            at(bad)
    for bad in ("", "0", "30/60/90", "2000"):
        with pytest.raises(ValueError, match="前後の分"):
            at("12/26 23:30", bad)


# ---------------------------------------------------------------- the text
def test_the_room_left_is_what_the_ea_measures():
    s = {"balance": "98000", "equity": "97000", "day_start_equity": "100000", "week_net": "-2000", "month_net": "3000",
         "peak": "101000", "start_balance": "95000"}
    r = P.room(s, LIM)
    assert r["今日"] == 97000 - 95000                                  # halts below 5 % under the day's first equity
    assert r["今週"] == pytest.approx(100000 * 0.08 - 2000 - 1000)     # open positions count
    assert r["今月"] == pytest.approx(95000 * 0.15 + 3000 - 1000)
    assert r["最高値から"] == pytest.approx(97000 - 80800) and r["開始時から"] == pytest.approx(97000 - 76000)


def test_the_halt_reasons_are_told_in_japanese(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    g["server_time"] = "eet"
    assert P.halt_ja(g, "peak_dd: equity 79000 is 21.0% below the balance peak 100000 at 2026.12.24 13:31:00") == \
        "残高の最高値からの下落が上限を超えました（最高値 100,000 円から -21.0%、12/24 20:31）"
    assert "今月の損失が上限を超えました（-15,100 円、-15.1%）" == P.halt_ja(g, "month_loss: -15100 this month (-15.1% of 100000)")
    assert "開始時 100,000 円の 80% 未満" in P.halt_ja(g, "account_stop: equity 79999 < 80% of the start balance 100000")
    assert P.halt_ja(g, "something else") == "something else"
    assert P.halt_ja(g, "halted before this start (halt file)") == "MT5 を起動し直す前からの停止です"


def test_the_panel_shows_what_holds_trading(tmp_path, root):  # noqa: F811
    cfg, g, m, magic, start, _ = _live_version(tmp_path, root)
    text = P.panel_text(_snap(cfg, g, root))
    assert text.startswith("⚠") and "状態ファイルがありません" in text
    ea = LiveEa(g, [(magic, "buy")], balance="300000", equity="300120", trial=f"{magic}:12:900.00:5000.00:trial")
    with ea:
        text = P.panel_text(_snap(cfg, g, root))
        assert text.startswith("🟢") and "**稼働中**" in text and "残高 **300,000 円**（含み損益 +120 円）" in text
        assert "**建玉 1 件**" in text and f"`{m.name}` 買い 0.01 ロット @2,650.10 → 含み +120 円" in text
        assert "**モジュール 1 本**" in text
        assert "試用の損失の枠まで あと 6,020 円（12/30 回）、外す基準まで 9.0R" in text   # 5,000 + 900 + 120
        assert "\n今日 +0 円・今週 " in text and "損失の上限まで: 今日 " in text and "MT5: 接続 OK・自動売買 OK" in text
        P.pause(g, True, "discord:42", root)
        assert P.panel_text(_snap(cfg, g, root)).startswith("⏸")
        P.rest(g, "1h", "discord:42", root)
        text = P.panel_text(_snap(cfg, g, root))
        assert text.startswith("💤") and "まで休み" in text and "新規だけ停止中" in text and "**建玉 0 件**" in text
        P.kill(g, "discord:42", root=root)
        assert P.panel_text(_snap(cfg, g, root)).startswith("🛑 **GOLD 本番の操作パネル**")
    late = P.panel_text(_snap(cfg, g, root, time.time() + 1200))
    assert "20 分応答がありません" in late
    _status(g, balance="0", equity="0", modules="1")
    L.kill_live(g, False)
    C.set_pause(g, False)
    assert "入金を待っています" in P.panel_text(_snap(cfg, g, root))


def test_two_versions_of_a_name_are_told_apart(tmp_path, root):  # noqa: F811
    """(2026-12-25) gold_slow_pool with be 0 and be 75: the panel and the choice of 外す showed the same name twice."""
    cfg, g = _live_cfg(tmp_path, root)
    one, two = (_approved(root, "gold_slow", slow_grid=(50, n)) for n in (100, 110))
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    other = _approved(root, "gold_other")                                               # waits for the next build
    with GoldRegistry(root=root) as reg:
        magic = {nv: m for m, nv in reg.slots().items()}
    _status(g, positions="1", pos=f"{magic[two.name, two.version]}:buy:0.01:2650:2643:2664:120:1", modules="2")
    snap = _snap(cfg, g, root)
    assert {(r["name"], r["version"]): r["tag"] for r in snap["rows"]} == {
        (m.name, m.version): m.version[:4] for m in (one, two)}
    text = P.panel_text(snap)
    for m in (one, two):
        assert f"・`gold_slow`（版 {m.version[:4]}） 通算" in text
    assert f"・`gold_slow（版 {two.version[:4]}）` 買い" in text and "・`gold_other` 昇格済み、組み込み待ち" in text
    opts = {k: d for k, _, d in P.module_options(snap)}
    assert opts[f"gold_slow@{one.version}"] == f"版 {one.version[:4]}、通算 +0.0R（0 回）"
    assert opts[f"gold_other@{other.version}"] == f"版 {other.version[:4]}、昇格済み、組み込み待ち"
    assert P.tags([("a", "1111x"), ("a", "1111x"), ("b", "2222x")]) == {("a", "1111x"): "", ("b", "2222x"): ""}


def test_the_panel_promises_no_effect_that_the_ea_cannot_give(tmp_path, root):  # noqa: F811
    """Under 「自動売買がオフ … 「全停止」でも建玉を閉じられません」 its last line said 「すぐ効きます」."""
    cfg, g = _live_cfg(tmp_path, root)
    _status(g, terminal_trade_allowed="0")
    text = P.panel_text(_snap(cfg, g, root))
    assert "「全停止」でも建玉を閉じられません" in text and "すぐ効きます" not in text and "確認なし" in text


def test_the_trial_is_named_only_while_it_goes_on():
    t = {"closes": 4, "net": -2000.0, "limit": 30000.0, "state": "trial"}
    assert P.trial_ja({"trial": t, "trial_left": 28000.4}, 30) == "試用の損失の枠まで あと 28,000 円（4/30 回）"
    assert P.trial_ja({"trial": t, "trial_left": -100.0}, 30) == "試用の損失の枠まで あと 0 円（4/30 回）"
    assert P.trial_ja({"trial": {**t, "limit": 0.0}, "trial_left": None}, 30) == "試用 4/30 回"      # not known yet
    for x in (None, {**t, "state": "passed"}, {**t, "state": "failed"}):
        assert P.trial_ja({"trial": x, "trial_left": None}, 30) == ""


def test_a_long_panel_stays_within_discords_limit(tmp_path, root):  # noqa: F811
    cfg, g, _, magic, _, _ = _live_version(tmp_path, root)
    _status(g, pos=";".join(f"{magic}:buy:0.01:2650.1:2643:2664:120:1" for _ in range(20)), positions="20")
    s = _snap(cfg, g, root)
    s["rows"] = [{**s["rows"][0], "name": f"gold_a_long_module_name_{i:02d}", "why": "通算の R が最高点から下がりました" * 2}
                 for i in range(30)]
    text = P.panel_text(s)
    assert len(text) <= 1990 and "**モジュール 30 本**" in text and "・ほか " in text and "MT5: " in text


# ---------------------------------------------------------------- the releases ahead
def _cal(rows):
    return pd.DataFrame([{"ts": int(pd.Timestamp(t, tz="UTC").timestamp() * 1000), "currency": cur, "time_mode": mode,
                          "importance": imp, "event_code": code, "name": name}
                         for t, cur, mode, imp, code, name in rows])


def test_the_releases_ahead_have_the_eas_windows():
    cal = _cal([("2026-12-24 13:30", "USD", 0, 3, "initial-jobless-claims", "新規失業保険申請件数"),
                ("2026-12-24 13:30", "USD", 0, 3, "philadelphia-fed", "フィリー指数（Philly Fed Index）"),
                ("2026-12-24 14:00", "EUR", 0, 3, "ecb", "ECB"), ("2026-12-24 15:00", "USD", 1, 3, "holiday", "休場"),
                ("2026-12-24 16:00", "USD", 0, 2, "minor", "小さな指標"),
                ("2026-12-25 13:30", "USD", 0, 3, "consumer-price-index-yy", "CPI前年比"),
                ("2026-12-25 13:30", "USD", 0, 3, "consumer-price-index", "CPI"),
                ("2026-12-25 13:30", "USD", 0, 3, "retail", "小売"),
                ("2026-12-26 19:00", "USD", 0, 2, "fomc-minutes", "FOMC議事録")])
    at = lambda t: pd.Timestamp(t, tz="UTC").timestamp()                              # noqa: E731
    out = R.ahead(cal, {**LIM, "news_extra_codes": []}, at("2026-12-24 12:00"))
    assert [(w["name"], w["major"]) for w in out] == [("フィリー指数 ほか 1 件", False), ("CPI ほか 2 件", True)]
    assert (out[0]["from"], out[0]["to"]) == (at("2026-12-24 13:15"), at("2026-12-24 13:45"))
    assert (out[1]["from"], out[1]["to"]) == (at("2026-12-25 13:00"), at("2026-12-25 14:30"))
    extra = R.ahead(cal, {**LIM, "news_extra_codes": ["fomc-minutes"]}, at("2026-12-24 13:46"))
    assert [w["name"] for w in extra] == ["CPI ほか 2 件", "FOMC議事録"]                   # the first window is over
    assert R.ahead(None, LIM, 0) == [] and len(R.ahead(cal, LIM, at("2026-12-24 12:00"), hours=5)) == 1


# ---------------------------------------------------------------- Discord
class Reply:
    def __init__(self, log):
        self.log, self.done = log, False

    def is_done(self):
        return self.done

    async def defer(self, **kw):
        self.done = True
        self.log.append(("defer", L.live_kill_path(self.g).exists() if hasattr(self, "g") else None))

    async def send_message(self, text, view=None, ephemeral=False):
        self.done = True
        self.log.append(("ask" if ephemeral else "say", text, view))

    async def edit_message(self, content=None, view=None):
        self.done = True
        self.log.append(("edit", content, view))

    async def send_modal(self, modal):
        self.done = True
        self.log.append(("modal", modal, None))


def _press(g, action, key="live", values=None, bot=None):
    log = []
    r = Reply(log)
    r.g = g

    async def send(text, **kw):
        log.append(("answer", text, None))
    i = SimpleNamespace(id=99, user=SimpleNamespace(id=42), response=r, followup=SimpleNamespace(send=send),
                        data={"values": values} if values else {})
    bot = bot or SimpleNamespace(gold_panel=SimpleNamespace(wake=asyncio.Event()), is_admin=lambda i: True)
    asyncio.run(P.handle(bot, i, action, key))
    return log


def test_the_buttons(tmp_path, root, monkeypatch):  # noqa: F811
    _, g, m, magic, _, _ = _live_version(tmp_path, root)
    monkeypatch.setattr(P, "settings", lambda: ({}, g))
    key = f"{m.name}@{m.version}"
    with LiveEa(g, [(magic, "buy")]) as ea:
        log = _press(g, "goldresume")
        assert log[0][0] == "ask" and "止まっていません" in log[0][1]
        log = _press(g, "goldkill")
        assert log[0] == ("defer", True)                       # the stop file is there before anything is sent
        assert log[1][0] == "answer" and log[1][1].startswith("<@42> 🛑") and ea.positions == []
        kind, q, view = _press(g, "goldresume")[0]
        assert kind == "ask" and "・全停止" in q and view.children[0].custom_id == "goldresumeyes:99:"
        log = _press(g, "goldresumeyes", "99:")
        assert log[0][0] == "edit" and log[0][2] is None and "▶" in log[1][1] and not L.live_kill_path(g).exists()
        kind, q, view = _press(g, "goldpick", values=[key])[0]
        assert kind == "ask" and "外しますか" in q and view.children[0].custom_id == f"goldretireyes:99:{key}"
        with GoldRegistry(root=root) as reg:
            assert reg.status(m.name, m.version) == "live"                                  # only asked
        assert "⏹" in _press(g, "goldretireyes", f"99:{key}")[1][1]
        with GoldRegistry(root=root) as reg:
            assert reg.status(m.name, m.version) == "retired"
        assert "⏸" in _press(g, "goldpause")[1][1] and "▶" in _press(g, "goldunpause")[1][1]
        assert "💤" in _press(g, "goldrest", values=["1h"])[1][1]
        w = C.read_control(g)["windows"][0]
        assert "🗑" in _press(g, "goldcancel", values=[f"{w['from']}-{w['to']}"])[1][1]
        assert "できませんでした" in _press(g, "goldcancel", values=[f"{w['from']}-{w['to']}"])[1][1]
        assert "/gold" in _press(g, "goldrest", values=["-"])[0][1]                       # an old panel's empty choice
        assert _press(g, "goldevent")[0][0] == "modal"


def _state(snap, *words):
    """The one state that has all these words."""
    text, = [t for _, t in P.states(snap) if all(w in t for w in words)]
    return text


def test_what_the_ea_cannot_do_is_told_with_what_it_means(tmp_path, root):  # noqa: F811
    """(2026-12-25) Not connected and 自動売買 off were named, not that a stop closes nothing then."""
    cfg, g = _live_cfg(tmp_path, root)
    _status(g, connected="0", positions="1")
    text = _state(_snap(cfg, g, root), "つながっていません")
    assert "つながるまで" in text and "新規も決済もできません" in text and "損切りと利確は XM のサーバーで効いています" in text
    for off in ("terminal_trade_allowed", "ea_trade_allowed"):
        _status(g, **{off: "0"})
        text = _state(_snap(cfg, g, root), "自動売買がオフ")
        assert "「全停止」でも建玉を閉じられません" in text and "スマホの MT5 アプリ" in text and "XM のサーバー" in text


def test_a_silent_ea_is_explained_and_its_old_words_are_not_shown(tmp_path, root, monkeypatch):  # noqa: F811
    cfg, g = _live_cfg(tmp_path, root)
    now = time.time()
    _status(g, ts_utc=str(int(now) - 1200), news_ok="0")
    snap = _snap(cfg, g, root)
    assert set(P.health(snap).values()) == {"不明"} and "**NG**" not in P.panel_text(snap)
    why = GF.why(snap)
    assert "MT5 が落ちているか" in why and "損切りと利確は XM のサーバーで効いています" in why and "「MT5 を再起動」" in why
    assert GF.restart_helps(snap) and why in P.panel_text(snap)
    monkeypatch.setattr("botterter.ops.pc_state.user_logged_on", lambda: None)              # Windows does not say
    assert GF.restart_helps(snap)
    monkeypatch.setattr("botterter.ops.pc_state.user_logged_on", lambda: False)
    monkeypatch.setattr("botterter.ops.pc_state.boot_time", lambda now_s=None: now - 600)
    why = GF.why(snap)
    assert "誰もログオンしていません" in why and "再起動しました" in why and "スマホからはできません" in why
    assert "「MT5 を再起動」" not in why and why.count("XM のサーバー") == 1 and not GF.restart_helps(snap)
    _status(g)
    snap = _snap(cfg, g, root)
    assert GF.why(snap) is None and not GF.restart_helps(snap) and set(P.health(snap).values()) == {"OK"}


def test_without_a_status_file_the_phone_can_start_mt5_once_it_is_set_up(tmp_path, root):  # noqa: F811
    cfg, g = _live_cfg(tmp_path, root)
    snap = _snap(cfg, g, root)
    assert snap["status"] is None and GF.restart_helps(snap) and "XM のサーバー" in GF.why(snap)
    g["live"]["terminal"] = None                                       # nothing there yet
    snap = _snap(cfg, g, root)
    assert not GF.restart_helps(snap) and GF.why(snap) is None and "動いていません" in P.states(snap)[0][1]


def test_a_build_that_was_not_loaded_is_a_fault_that_a_restart_mends(tmp_path, root, monkeypatch):  # noqa: F811
    cfg, g, *_ = _live_version(tmp_path, root)
    want, late = L.live_state(root)["build_id"], time.time() + 3 * 3600
    _status(g, ts_utc=str(int(late)), build=want)
    assert not any("ビルド" in t for _, t in P.states(_snap(cfg, g, root, late)))
    _status(g, ts_utc=str(int(late)), build="live-old")
    snap = _snap(cfg, g, root, late)
    assert "「MT5 を再起動」" in _state(snap, "新しいビルドをまだ読み込んでいません") and GF.restart_helps(snap)
    assert dict((t, i) for i, t in P.states(snap))[_state(snap, "新しいビルド")] == "⚠"
    _status(g, ts_utc=str(int(late) - 1200), build="live-old")                     # silent: that is said instead
    assert not any("ビルド" in t for _, t in P.states(_snap(cfg, g, root, late)))
    _status(g, ts_utc=str(int(late)), build="live-old")
    L.live_state_path(root).write_text('{"build_id": "li', encoding="utf-8")       # being written just now
    assert not any("ビルド" in t for _, t in P.states(_snap(cfg, g, root, late)))


def test_the_days_loss_limit_says_what_happened_and_until_when(tmp_path, root):  # noqa: F811
    """Framework.mqh: at -5 % on the day it closes everything; the first tick of the server's next day lifts it."""
    cfg, g = _live_cfg(tmp_path, root)
    g["server_time"] = "eet"
    at = datetime(2026, 12, 18, 19, tzinfo=timezone.utc).timestamp()                      # a Friday, 21:00 there
    kw = {"ts_utc": str(int(at)), "server_time": str(C.server_now(g, at)), "day_halted": "1"}
    _status(g, **kw)
    text = _state(_snap(cfg, g, root, at), "1 日の損失")
    assert "建玉をすべて閉じ" in text and "12/21（月）07:00 まで" in text and "まだ閉じられていない" not in text
    _status(g, positions="1", **kw)
    assert "まだ閉じられていない建玉が 1 件あります" in _state(_snap(cfg, g, root, at), "1 日の損失")
    sunday = at + 2 * 86400 + 4 * 3600                                                     # Monday 08:00 in Japan
    _status(g, **{**kw, "ts_utc": str(int(sunday))})                                    # its clock stands still
    text = _state(_snap(cfg, g, root, sunday), "1 日の損失")
    assert "市場が開くと、新規も再開します" in text and "まで" not in text


def test_a_stop_ends_the_day_of_the_loss_limit(tmp_path, root, at):  # noqa: F811
    """(2026-12-26) The EA begins no new day while it is stopped, so day_halted=1 stays: two days later 再開 said that the
    day's loss limit still holds, and the EA traded at the next tick."""
    cfg, g = _live_cfg(tmp_path, root)
    for press, holds in (((2026, 12, 29, 7), True), ((2026, 12, 29, 22, 20), False), ((2026, 12, 31, 3), False)):
        stopped = at(2026, 12, 29, 6)                                           # Tuesday 15:00 in Japan
        os.utime(L.kill_live(g, True), (stopped, stopped))
        now = at(*press)
        _ea(g, now, day_halted="1", killed="1")
        assert any("1 日の損失" in t for _, t in P.states(_snap(cfg, g, root))) == holds, press
        said = P.resume_question(g, root), P.resume(g, "app:1", root)
        limit = "残っている停止: 1 日の損失の上限（12/30（水）07:00 まで）。"
        assert all((limit in x) == ("まだ取引しません" in x) == holds for x in said), said


def test_the_room_of_a_day_that_is_over_is_whole_again(tmp_path, root, at):  # noqa: F811
    """(2026-12-26) 「損失の上限が近づいています（今日 …）」 stood there the whole weekend, and for days of a 全停止."""
    cfg, g = _live_cfg(tmp_path, root)
    money = {"balance": "97500", "equity": "97500", "day_start_equity": "102000"}
    left = lambda: P.room(_snap(cfg, g, root)["status"], LIM)["今日"]                                # noqa: E731
    _ea(g, at(2026, 12, 18, 7), **money)                                        # Friday 16:00 in Japan
    assert left() == pytest.approx(600)
    friday = str(C.server_now(g, at(2026, 12, 18, 21, 54)))
    _ea(g, at(2026, 12, 19, 3), **money, server_time=friday)
    assert left() == pytest.approx(4875)                                        # Saturday
    _ea(g, at(2026, 12, 20, 22, 20), **money)
    assert left() == pytest.approx(4875)                                        # Monday 07:20: only currencies quote
    stopped = at(2026, 12, 29, 6)
    os.utime(L.kill_live(g, True), (stopped, stopped))
    for utc, room in (((2026, 12, 29, 7), 600), ((2026, 12, 31, 3), 4875)):
        _ea(g, at(*utc), **money, killed="1")
        assert left() == pytest.approx(room), utc


def test_a_rest_shorter_than_the_days_loss_limit_promises_no_start(tmp_path, root, at):  # noqa: F811
    """(2026-12-26) 「時刻になると自動で再開します」, while the limit held the account until the next day."""
    _, g = _live_cfg(tmp_path, root)
    _ea(g, at(2026, 12, 29, 7), day_halted="1")
    text = P.rest(g, "1h", "app:1", root)
    assert "ただし、休みのあとも、まだ取引しません。残っている停止: 1 日の損失の上限（12/30（水）07:00 まで）。" in text
    assert "自動で再開" not in text
    text = P.rest(g, "day", "app:1", root)                                      # it ends with the limit
    assert "残っている" not in text and "時刻になると自動で再開します（早めるときは「休みを終える」。Discord では「再開」）" in text


def test_a_position_left_open_under_a_stop_is_told_with_it(tmp_path, root):  # noqa: F811
    """(2026-12-26) XM refused a close: 「全停止中」 stood there as if everything were closed."""
    cfg, g = _live_cfg(tmp_path, root)
    one = {"killed": "1", "positions": "1", "pos": "78001:buy:0.01:2650:2643:2664:120:1"}
    L.kill_live(g, True)
    (L.common_files(g) / C.KILL_ALL_FILE).write_text("x", encoding="utf-8")
    (L.host_dir(g) / "halt_123.txt").parent.mkdir(parents=True, exist_ok=True)
    (L.host_dir(g) / "halt_123.txt").write_text("week_loss: x\t2026.12.24 13:31:00\n", encoding="utf-8")
    now = C.server_now(g)
    for closed, kw, words in ((False, {}, "建玉 1 件を閉じています"), (True, {}, "建玉 1 件は市場が開いたら閉じます"),
                              (False, {"ea_trade_allowed": "0"}, "建玉 1 件をまだ閉じられません"),
                              (False, {"positions": "0", "pos": ""}, None)):
        _status(g, server_time=str(now), **{**one, **kw})
        snap = {**_snap(cfg, g, root), "closed": closed}
        for stop in ("**全停止中**", "**自動停止中**", "PC 側の全体停止"):
            text = _state(snap, stop)
            assert words in text if words else "建玉" not in text, (stop, text)
    _status(g, server_time=str(now), ts_utc=str(int(time.time()) - 1200), **one)
    assert "建玉" not in _state(_snap(cfg, g, root), "**全停止中**")                # what a silent EA last said is old


def test_an_automatic_stop_without_its_file_can_be_resumed(tmp_path, root, at):  # noqa: F811
    """(2026-12-26) 稼働中 stood there, and 「再開するものはありません」."""
    cfg, g = _live_cfg(tmp_path, root)
    _ea(g, at(2026, 12, 29, 7), killed="1", halt="week_loss: -8100 this week (-8.1% of 100000)")
    snap = _snap(cfg, g, root)
    assert P.stopped(snap) and "今週の損失が上限を超えました（-8,100 円、-8.1%）" in _state(snap, "自動停止中")
    assert "・自動停止: 今週の損失" in P.resume_question(g, root) and "数え直します" in P.resume_question(g, root)
    assert P.resume(g, "app:1", root).startswith("▶ GOLD 本番を再開しました")
    assert (L.host_dir(g) / "resume_123.txt").read_text(encoding="utf-8") == "0\n" and P.held(g) == []


def test_the_days_loss_limit_is_named_after_an_operation_too(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    with LiveEa(g, day_halted="1"):
        P.pause(g, True, "discord:42", root)
        until = C.jst_day_text(C.next_day_utc_s(g))
        for text in (P.pause(g, False, "discord:42", root), P.cancel(g, _added(g), "discord:42", root)):
            assert f"ただし、まだ取引しません。残っている停止: 1 日の損失の上限（{until} まで）。" in text
        L.kill_live(g, True)
        assert f"1 日の損失の上限（{until} まで）" in P.resume_question(g)
        assert "残っている停止: 1 日の損失の上限" in P.resume(g, "discord:42", root)


def test_a_resume_that_lifts_nothing_says_what_ends_by_itself(tmp_path, root):  # noqa: F811
    """(2026-12-25) 「GOLD 本番は止まっていません」 was the answer while the day's loss limit held it."""
    _, g = _live_cfg(tmp_path, root)
    assert "再開するものはありません" in P.nothing_to_lift(g)
    now = C.server_now(g)
    _status(g, server_time=str(now), day_halted="1")
    until = C.jst_day_text(C.next_day_utc_s(g))
    for text in (P.nothing_to_lift(g), P.resume(g, "discord:42", root)):
        assert "止まっていません" not in text and f"1 日の損失の上限（{until} まで）" in text and "自動で" in text
    _status(g, server_time=str(now), news_window="1", next_news_to=str(now + 600))
    assert "指標の時間帯の休み" in P.nothing_to_lift(g)
    _status(g, server_time=str(now - 7200), news_window="1", next_news_to=str(now - 600))      # an old status file
    assert "止まっていません" in P.nothing_to_lift(g)


def test_a_release_window_holds_the_account_too(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    with LiveEa(g, news_window="1", next_news_to=str(C.server_now(g) + 600)):
        P.pause(g, True, "discord:42", root)
        text = P.pause(g, False, "discord:42", root)
    assert text.startswith("▶") and "ただし、まだ取引しません。残っている停止: 指標の時間帯の休み。" in text


def test_a_pause_beside_a_stop_does_not_speak_of_open_positions(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    with LiveEa(g):
        assert "いまの建玉は、損切り・利確・EA の判断で決済されます" in P.pause(g, True, "discord:42", root)
        P.kill(g, "discord:42", root=root)
        text = P.pause(g, True, "discord:42", root)
    assert text.startswith("⏸") and "ほかの停止も続いています: 全停止。" in text and "いまの建玉は" not in text


def test_an_event_in_a_closed_market_closes_nothing(tmp_path, root, monkeypatch):  # noqa: F811
    """A Saturday's event: the positions of Friday stay."""
    _, g = _live_cfg(tmp_path, root)
    monkeypatch.setattr(C, "in_hours", IN_HOURS)
    today, said = int(time.time() // 86400), {}
    sat = next(d for d in range(today + 7, today + 14) if (d + 3) % 7 == 5) * 86400 + 12 * 3600      # noon in UTC
    with LiveEa(g, [(78001, "buy")]):
        for name, a, b in (("G7", sat, sat + 3600), ("月曜まで", sat, sat + 2 * 86400), ("金曜から", sat - 86400, sat)):
            said[name] = P.event(g, a, b, name, "discord:42", root)
    assert "この間は市場が閉まっているので、建玉はそのまま残ります" in said["G7"] and "建玉を閉じ" not in said["G7"]
    assert all("この間は建玉を閉じ、新規も出しません" in said[x] for x in ("月曜まで", "金曜から"))


def _added(g):
    w, = C.add_window(g, time.time() + 3600, time.time() + 7200, "x")["windows"]
    return f"{w['from']}-{w['to']}"


def test_a_release_window_says_that_positions_are_closed(tmp_path, root):  # noqa: F811
    cfg, g = _live_cfg(tmp_path, root)
    now = C.server_now(g)
    snap = lambda: {**_snap(cfg, g, root), "releases": []}                                       # noqa: E731
    kw = {"server_time": str(now), "news_window": "1", "next_news_to": str(now + 1800)}
    _status(g, **kw)
    assert f"{C.jst_text(g, now + 1800)} まで休みます（建玉なし・新規なし）" in _state(snap(), "指標の時間帯")
    _status(g, positions="2", **kw)
    assert "建玉 2 件を閉じています・新規なし" in _state(snap(), "指標の時間帯")
    t = time.time()                                                         # two releases whose windows overlap
    ahead = [{"from": t - 60, "to": t + 1800}, {"from": t + 600, "to": t + 5400}]
    assert f"{C.jst_text(g, C.server_now(g, t + 5400))} まで休みます" in _state(
        {**snap(), "releases": ahead}, "指標の時間帯")


def test_the_lanes_that_nobody_looks_at_are_told_as_the_watch_sees_them(tmp_path, root):  # noqa: F811
    st = root / "state"
    demo, worker = "フォワードの EA", "自動処理"
    word = lambda: {x["name"]: x["word"] for x in GF.lanes(root)}                                 # noqa: E731
    text = lambda: {x["name"]: x["text"] for x in GF.lanes(root)}                                 # noqa: E731
    assert word() == {worker: "不明"} and text()[worker]                                       # nothing there yet
    (st / "fx" / "gold").mkdir(parents=True, exist_ok=True)
    (st / "fx" / "gold" / "host_fwd.json").write_text("{}", encoding="utf-8")
    (st / "fx" / "gold" / "worker_status.json").write_text("{}", encoding="utf-8")
    for broken in (None, "{", "[]", '{"alerted": 3}'):
        if broken is not None:
            (st / "gold_watch.json").write_text(broken, encoding="utf-8")
        assert word() == {demo: "不明", worker: "不明"} and all(text().values()), broken

    def alerted(*keys):
        (st / "gold_watch.json").write_text(json.dumps({"alerted": {k: 1.0 for k in keys}}), encoding="utf-8")
    alerted("live_conn", "worker_notice:x")                                                # neither is their fault
    assert word() == {demo: "OK", worker: "OK"} and set(text().values()) == {""}
    for key, words in (("fwd_stale", "応答がありません"), ("fwd_algo", "自動売買がオフ"), ("fwd_conn", "つながっていません"),
                       ("fwd_news", "カレンダー"), ("fwd_price", "円に換算できない")):
        alerted(key)
        assert word() == {demo: "NG", worker: "OK"} and words in text()[demo], key
    alerted("fwd_news", "fwd_stale")                                   # what a silent EA said before is not known now
    assert "カレンダー" not in text()[demo] and "応答がありません" in text()[demo]
    alerted("worker_failed:gate", "worker_failed:report")
    assert word() == {demo: "OK", worker: "NG"} and "一部が失敗しています（2 件）" in text()[worker]
    alerted("worker", "worker_failed:gate")
    assert "動いていません" in text()[worker] and "本番の EA は動き続けます" in text()[worker]


def test_the_panel_says_that_no_stop_can_be_priced(tmp_path, root):  # noqa: F811
    """2026-12-25: without USDJPY the EA skips every signal; an EA from before that day has no such line."""
    cfg, g = _live_cfg(tmp_path, root)
    for ok, bad in (("0", True), ("1", False), (None, False)):
        _status(g, **({"price_ok": ok} if ok else {}))
        snap = _snap(cfg, g, root)
        assert any("円に換算できない" in t for _, t in P.states(snap)) == bad
        assert ("円換算 **NG**" in P.panel_text(snap)) == bad
        assert ("NOT KNOWN (no entries)" in L.status_text(g, root)) == bad


def test_a_calendar_not_read_yet_in_a_closed_market_is_no_fault(tmp_path, root):  # noqa: F811
    """2026-12-25: a new build at the weekend; the EA reads the calendar at the first tick after the opening."""
    cfg, g = _live_cfg(tmp_path, root)
    now = C.server_now(g)
    for clock, kw, fault in ((now - 1000, {}, False), (now, {}, True), (now - 1000, {"connected": "0"}, True)):
        _status(g, news_ok="0", server_time=str(clock), **kw)
        text = P.panel_text(_snap(cfg, g, root))
        assert ("指標カレンダーを読めない" in text and "カレンダー **NG**" in text) == fault
        assert all(x in text for x in ("**稼働中**（いま市場は閉まっています", "市場が開いたときに EA が読みます",
                                       "カレンダー 開場待ち")) != fault
    _status(g, server_time=str(now - 1000))
    assert "カレンダー OK" in P.panel_text(_snap(cfg, g, root))


def test_a_calendar_from_before_the_weekend_is_no_fault_until_gold_trades(tmp_path, root, at):  # noqa: F811
    """(2026-12-26) On a Monday the server's clock runs again with the currencies, an hour before gold; the EA reads the
    calendar at gold's first tick, and what it read on Friday is too old by then. Nor is it a fault while XM is not
    connected on a Saturday (its weekly maintenance)."""
    cfg, g = _live_cfg(tmp_path, root)
    for utc, on, fault in (((2026, 12, 26, 8, 27), "0", False), ((2026, 12, 27, 22, 6), "1", False),
                           ((2026, 12, 27, 23, 4), "1", False), ((2026, 12, 27, 23, 6), "1", True),
                           ((2026, 12, 27, 23, 6), "0", True)):
        _ea(g, at(*utc), news_ok="0", connected=on)
        text = P.panel_text(_snap(cfg, g, root))
        assert ("カレンダー **NG**" in text) == fault == ("カレンダー 開場待ち" not in text), (utc, on)
        assert ("つながっていません" in text) == (on == "0")


def test_what_leaves_a_rehearsal_does_not_leave_the_real_account(tmp_path, root):  # noqa: F811
    cfg, g, m, magic, _, _ = _live_version(tmp_path, root)
    C.stop_module(g, magic, m.name, m.version, "人間が アプリ で外しました")
    _status(g)
    snap = _snap(cfg, g, root)
    assert "**本番から外します**" in P.panel_text(snap)
    assert "**リハーサルから外します**" in P.panel_text({**snap, "rehearsal": {"modules": 1}})


def test_every_gold_button_reaches_its_operation(tmp_path, root, monkeypatch):  # noqa: F811
    """The buttons of the panel, of the alerts and of a candidate's question, as the bot gets them."""
    from botterter.ops.discord_bot import GoldLiveView, GoldView, OpsBot

    _, g = _live_cfg(tmp_path, root)
    monkeypatch.setattr(P, "settings", lambda: ({}, g))
    monkeypatch.setattr(P, "resume_question", lambda g: "?")
    asked = []

    async def run(bot, interaction, fn, *args):
        asked.append(fn.__name__)

    async def views():
        return [P.GoldPanelView(None), GoldView(None, "gold_x@1"), GoldLiveView(None, "halt"),
                GoldLiveView(None, "module", "gold_x@1"), P.ConfirmView(None, "x", "goldresumeyes", 1),
                P.ConfirmView(None, "x", "goldretireyes", 1, "gold_x@1")]
    monkeypatch.setattr(P, "run", run)
    values = {"goldrest": ["1h"], "goldcancel": ["1-2"], "goldpick": ["gold_x@1"]}
    bot = SimpleNamespace(is_admin=lambda i: True, gold_panel=None)
    for cid in {c.custom_id for v in asyncio.run(views()) for c in v.children}:
        log = []
        i = SimpleNamespace(id=99, user=SimpleNamespace(id=42), response=Reply(log),
                            data={"custom_id": cid, "values": values.get(cid.split(":")[0], [])})
        asyncio.run(OpsBot.handle_button(bot, i))
        assert not any(kind in ("ask", "say") and "/gold" in text for kind, text, _ in log), cid
    assert set(asked) == {"kill", "pause", "rest", "cancel", "remove", "restart", "resume", "decide"}


def test_the_panel_fits_and_shows_what_can_be_done(tmp_path, root):  # noqa: F811
    cfg, g, m, magic, _, _ = _live_version(tmp_path, root)
    C.add_window(g, time.time() + 3600, time.time() + 7200, "講演")
    _status(g)

    async def views():
        return P.GoldPanelView(None), P.GoldPanelView(None, P.snapshot(cfg, g, root))
    empty, full = asyncio.run(views())
    ids = lambda v: [c.custom_id for c in v.children]                                  # noqa: E731
    assert set(ids(full)) < set(ids(empty)) and "goldunpause:live" not in ids(full)
    assert len(full.to_components()) == 4 and len(empty.to_components()) == 5            # Discord takes 5 rows
    pick = next(c for c in full.children if c.custom_id == "goldpick:live")
    assert [o.value for o in pick.options] == [f"{m.name}@{m.version}"]
    C.set_pause(g, True)
    P.C.stop_module(g, magic, m.name, m.version, "x")
    full = asyncio.run(views())[1]
    assert "goldunpause:live" in ids(full) and "goldpause:live" not in ids(full) and "goldpick:live" not in ids(full)


class Message:
    def __init__(self, ch, id_):
        self.ch, self.id = ch, id_

    async def edit(self, content=None, view=None):
        if self.ch.refuse is not None:
            raise self.ch.refuse
        self.ch.log.append(("edit", self.id))

    async def delete(self):
        self.ch.log.append(("delete", self.id))

    async def pin(self):
        self.ch.log.append(("pin", self.id))


class Channel:
    id = 7

    def __init__(self):
        self.log, self.n, self.refuse = [], 100, None

    def get_partial_message(self, i):
        return Message(self, i)

    async def send(self, text, view=None, silent=False):
        assert silent                                          # a panel never rings
        self.n += 1
        self.log.append(("send", self.n))
        return Message(self, self.n)


def test_one_panel_message_is_kept_up_to_date(tmp_path, root, monkeypatch):  # noqa: F811
    cfg, g, _, _, _, _ = _live_version(tmp_path, root)
    monkeypatch.setattr(P, "settings", lambda: (cfg, g))
    ch = Channel()
    bot = SimpleNamespace(ch_ids={"gold_ops": 7, "gold": 1}, state_file=tmp_path / "discord_state.json",
                          get_channel=lambda i: ch if i == 7 else None)

    async def show(new=False):
        return await P.PanelPost(bot).show(new)
    with LiveEa(g):
        assert asyncio.run(show()) == 7 and ch.log == [("send", 101), ("pin", 101)]
        ch.log.clear()
        asyncio.run(show())
        assert ch.log == []                                                       # nothing new: no edit
        C.set_pause(g, True)
        time.sleep(0.05)
        asyncio.run(show())
        assert ch.log == [("edit", 101)]
        ch.log.clear()
        C.set_pause(g, False)
        time.sleep(0.05)
        resp = SimpleNamespace(status=503, reason="x")
        ch.refuse = discord.HTTPException(resp, {"code": 0, "message": "down"})
        with pytest.raises(discord.HTTPException):                               # Discord is down: the message stays
            asyncio.run(show())
        ch.refuse = discord.HTTPException(SimpleNamespace(status=429, reason="x"), {"code": 30046, "message": "old"})
        asyncio.run(show())
        assert ch.log == [("send", 102), ("delete", 101), ("pin", 102)]
        ch.log.clear()
        asyncio.run(show(new=True))                                              # /gold
        assert ch.log == [("send", 103), ("delete", 102), ("pin", 103)]
    bot.ch_ids = {"gold": 7}
    (tmp_path / "discord_state.json").unlink()
    assert asyncio.run(show()) is None                                           # by itself only in its own channel


def test_the_live_account_has_its_own_channels():
    from botterter.ops.discord_bot import route

    full = {"gold": 4, "gold_approvals": 7, "gold_ops": 8, "gold_results": 9}
    assert route({"kind": "gold_live", "domain": "gold"}, full) == "gold_ops"
    assert route({"kind": "gold_result", "domain": "gold"}, full) == "gold_results"
    assert route({"kind": "gold_candidate", "domain": "gold"}, full) == "gold_approvals"
    for kind in ("gold_live", "gold_result"):
        assert route({"kind": kind, "domain": "gold"}, {"gold": 4, "gold_approvals": 7}) == "gold"
        assert route({"kind": kind, "domain": "gold"}, {"gold": 4}) == "gold"
        assert route({"kind": kind, "domain": "gold"}, {"approvals": 2}) is None
    src = (ROOT / "src" / "botterter" / "ops" / "discord_bot.py").read_text(encoding="utf-8")
    assert 'name="gold_stop"' in src and 'name="gold"' in src and src.count("Hyperliquid のみ: ") == 2
    secrets = (ROOT / "scripts" / "setup_secrets.ps1").read_text(encoding="utf-8")
    for k in ("DISCORD_CHANNEL_GOLD_OPS", "DISCORD_CHANNEL_GOLD_RESULTS", "HEALTHCHECK_URL_GOLD"):
        assert f"{k}=" in secrets


# ---------------------------------------------------------------- the watch
def test_the_rule_stops_a_module_within_one_check_and_tells_it_once(tmp_path, root, monkeypatch):  # noqa: F811
    from botterter.ops.gold_watch import GoldWatch

    _, g, m, magic, start, _ = _live_version(tmp_path, root)
    trades = {"t": _live_trades(magic, start, 3, 0.5)}
    monkeypatch.setattr(L, "host_trades", lambda g, prefix="fwd-": trades["t"] if prefix == "live-" else pd.DataFrame())
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w._gold_settings = lambda: g
    with LiveEa(g, [(magic, "buy")]) as ea:
        asyncio.run(w.tick())
        _drain(events)
        assert C.read_control(g)["stops"] == []
        trades["t"] = _live_trades(magic, start, 8, -1.0)
        asyncio.run(w.tick())
        told = [e for e in _drain(events) if "本番から外します" in e["text"]]
        assert len(told) == 1 and "外す基準の 9.0R" in told[0]["text"] and "建玉 0 件" in told[0]["text"]
        assert ea.positions == [] and C.read_ops(root)[-1]["who"] == "rule"
        asyncio.run(w.tick())
        assert "live_retired" in L.evaluate_live(g, root, trades=trades["t"])[0]            # the worker's record
        asyncio.run(w.tick())
        assert not [e for e in _drain(events) if "本番から外します" in e["text"]]


@pytest.mark.parametrize("who, where", [("discord:42", "Discord"), ("app:3", "アプリ")])
def test_what_was_done_on_discord_or_in_the_app_is_not_told_again(tmp_path, root, who, where):  # noqa: F811
    from botterter.ops.gold_watch import GoldWatch

    _, g, m, magic, _, _ = _live_version(tmp_path, root)
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w._gold_settings = lambda: g
    with LiveEa(g, [(magic, "buy")]):
        asyncio.run(w.tick())
        _drain(events)
        P.kill(g, who, root=root)
        asyncio.run(w.tick())
        assert not [e for e in _drain(events) if "全停止" in e["text"]]
        P.resume(g, who, root)
        P.remove(g, f"{m.name}@{m.version}", who, root)
        assert C.read_control(g)["stops"][0]["why"] == f"人間が {where} で外しました"
        asyncio.run(w.tick())
        assert not [e for e in _drain(events) if e["kind"] == "gold_live"]
        L.kill_live(g, True)                                                     # from the PC: told, with 再開
        C.log_op(C.KILL, "x", "cli", root)
        asyncio.run(w.tick())
        assert [e["view"] for e in _drain(events) if "全停止が入りました" in e["text"]] == ["halt"]


def test_the_bot_knows_the_commands_and_only_admins_press(tmp_path, root, monkeypatch):  # noqa: F811
    from botterter.ops.discord_bot import OpsBot

    _, g = _live_cfg(tmp_path, root)
    monkeypatch.setattr(P, "settings", lambda: ({}, g))
    secrets = {"DISCORD_GUILD_ID": "1", "DISCORD_CHANNEL_ALERTS": "2", "DISCORD_CHANNEL_APPROVALS": "3",
               "DISCORD_CHANNEL_DAILY": "4", "DISCORD_ADMIN_USER_IDS": "42", "DISCORD_CHANNEL_GOLD": "5",
               "DISCORD_CHANNEL_GOLD_OPS": "8", "DISCORD_CHANNEL_GOLD_RESULTS": "9"}

    async def go():
        bot = OpsBot(secrets, asyncio.Queue())
        try:
            assert {"gold", "gold_stop", "kill", "resume"} <= {c.name for c in bot.tree.get_commands(guild=bot.guild)}
            assert (bot.ch_ids["gold_ops"], bot.ch_ids["gold_results"]) == (8, 9)
            log = []
            for uid in (7, 42):
                i = SimpleNamespace(id=1, user=SimpleNamespace(id=uid), response=Reply(log),
                                    data={"custom_id": "goldresume:live"})
                await bot.handle_button(i)
            return log
        finally:
            await bot.close()
    log = asyncio.run(go())
    assert "権限がありません" in log[0][1] and "止まっていません" in log[1][1]


# ---------------------------------------------------------------- releases and rests: what the watch tells
def _watch(g, root):  # noqa: F811
    from botterter.ops.gold_watch import GoldWatch

    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w._gold_settings = lambda: g
    return w, events


def _told(w, events, part):
    asyncio.run(w.tick())
    return [e["text"] for e in _drain(events) if part in e["text"]]


def test_a_position_left_open_in_a_window_is_told_and_a_normal_close_is_not(tmp_path, root,  # noqa: F811
                                                                            monkeypatch):
    monkeypatch.setattr(C, "opened", lambda limits, now: 0.0)           # long ago, also when the tests run at 08:06
    _, g, m, magic, _, _ = _live_version(tmp_path, root)
    w, events = _watch(g, root)
    now = C.server_now(g)
    one = {"positions": "1", "pos": f"{magic}:buy:0.01:2650.10:2643.00:2664.00:120.00:1", "server_time": str(now)}
    news = {"news_window": "1", "next_news_to": str(now + 900)}
    _status(g, **one, **news, next_news_from=str(now - 60))                       # it is being closed
    assert not _told(w, events, "残っています")
    _status(g, **news, next_news_from=str(now - 200), server_time=str(now))       # closed
    assert not _told(w, events, "残っています")
    _status(g, **one, **news, next_news_from=str(now - 200))
    text = _told(w, events, "残っています")
    assert len(text) == 1 and text[0].startswith("🛑") and "経済指標の時間帯に入って 3 分" in text[0]
    assert f"`{m.name}` 買い 0.01 ロット" in text[0] and "スマホの MT5 アプリ" in text[0]
    assert not _told(w, events, "残っています")                                    # told once
    _status(g, server_time=str(now))
    assert _told(w, events, "残っていた建玉は閉じました")
    # a rest asked for just now began START_MARGIN_S ago on purpose: that is not a delay
    C.rest(g, time.time() + 3600)
    rest = {"manual_window": "1", "control": str(C.read_control(g)["id"])}
    _status(g, **one, **rest)
    assert not _told(w, events, "残っています")
    st = C.read_control(g)
    st["id"] -= 600                                                              # written 10 minutes ago
    C.control_path(g).write_text(C.render(st), encoding="utf-8")
    _status(g, **one, **rest)
    assert "決済して休む" in _told(w, events, "残っています")[0]
    w.state["alerted"].clear()
    _status(g, **{**one, "server_time": str(now - 600)}, **news, next_news_from=str(now - 1200))
    assert not _told(w, events, "残っています")                                    # a closed market: nothing can be closed


def test_two_calendars_that_differ_are_told_after_half_an_hour(tmp_path, root, monkeypatch):  # noqa: F811
    from botterter.fx.gold.settings import limits_hash

    _, g, _, _, _, _ = _live_version(tmp_path, root)
    w, events = _watch(g, root)
    shift = C.server_now(g) - int(time.time())
    release = int(time.time()) + 30 * 3600
    cal = pd.DataFrame([{"ts": release * 1000, "currency": "USD", "time_mode": 0, "importance": 3,
                         "event_code": "consumer-price-index", "name": "CPI"}])
    monkeypatch.setattr(R, "load", lambda cfg: (cal, time.time()))
    monkeypatch.setattr("botterter.fx.settings.load_fx_settings", lambda root=None: {})

    def status(ea_from, **kw):
        _status(g, **{"server_time": str(C.server_now(g)), "limits": limits_hash(root),
                      "next_news_from": "" if ea_from is None else str(ea_from + shift), **kw})
    begin = release - 60 * LIM["news_major_before_min"]
    status(begin)
    assert not _told(w, events, "食い違って") and "live_calendar" not in w.state["since"]
    status(begin - 2 * 3600)
    assert not _told(w, events, "食い違って")                                       # not yet for half an hour
    w.state["since"]["live_calendar"] -= 1801
    text = _told(w, events, "食い違って")
    assert len(text) == 1 and "CPI" in text[0] and "イベントを登録" in text[0]
    status(begin)
    assert _told(w, events, "一致しました")
    for kw in ({"limits": "other"}, {"server_time": str(C.server_now(g) - 600)}, {"news_ok": "0"}):
        w.state["since"]["live_calendar"] = 0
        status(None, **kw)
        assert not _told(w, events, "食い違って")                                   # nothing to compare just now
    status(None)
    assert "本番の EA: なし" in _told(w, events, "食い違って")[0]                    # the EA knows no release at all
    monkeypatch.setattr(R, "load", lambda cfg: (cal.assign(ts=cal["ts"] + 6 * 86400 * 1000), time.time()))
    assert _told(w, events, "一致しました")                                          # both see nothing for five days


def test_a_short_loss_of_the_connection_is_not_told(tmp_path, root):  # noqa: F811
    _, g, _, _, _, _ = _live_version(tmp_path, root)
    w, events = _watch(g, root)
    _status(g, connected="0")
    assert not _told(w, events, "接続していません")
    w.state["since"]["live_conn"] -= 120
    _status(g, connected="0")
    assert _told(w, events, "接続していません") and not _told(w, events, "接続していません")
    _status(g)
    assert _told(w, events, "つながりました") and not _told(w, events, "つながりました")


# ---------------------------------------------------------------- the PC or MT5 is down
def test_the_heartbeat_is_sent_only_while_the_live_ea_answers(tmp_path, root, monkeypatch):  # noqa: F811
    from botterter.ops import gold_watch as GW

    _, g, _, _, _, _ = _live_version(tmp_path, root)
    w, events = _watch(g, root)
    calls, answer = [], ["OK"]

    def ping(url):
        calls.append(url)
        if isinstance(answer[0], Exception):
            raise answer[0]
        return answer[0]
    monkeypatch.setattr(GW, "ping", ping)
    _status(g)
    asyncio.run(w.check_heartbeat())
    assert calls == []                                                       # no address, no call
    w.heartbeat_url = "https://example.invalid/x"
    asyncio.run(w.check_heartbeat())
    assert calls == [w.heartbeat_url]
    for kw in ({"ts_utc": str(int(time.time()) - 1200)}, {"connected": "0"}):
        _status(g, **kw)
        asyncio.run(w.check_heartbeat())
    assert len(calls) == 1                                                   # silence is the message
    monkeypatch.setattr(C, "maintenance", lambda g, now: True)               # XM's weekly one: the PC and MT5 run
    asyncio.run(w.check_heartbeat())
    _status(g, ts_utc=str(int(time.time()) - 1200), connected="0")
    asyncio.run(w.check_heartbeat())
    assert len(calls) == 2
    monkeypatch.setattr(C, "maintenance", lambda g, now: False)
    _status(g)
    answer[0] = OSError("no network")
    asyncio.run(w.check_heartbeat())
    assert events.empty()
    answer[0] = "OK (not found)"
    asyncio.run(w.check_heartbeat())
    asyncio.run(w.check_heartbeat())
    answer[0] = "OK"
    asyncio.run(w.check_heartbeat())
    asyncio.run(w.check_heartbeat())
    assert [e["text"][:1] for e in _drain(events)] == ["⚠", "✅"]
    src = (ROOT / "src" / "botterter" / "ops" / "app.py").read_text(encoding="utf-8")
    assert 'gold_watch.heartbeat_url = secrets.get("HEALTHCHECK_URL_GOLD") or None' in src


def test_a_wrong_heartbeat_address_is_an_answer_not_an_error(monkeypatch):
    import io
    import urllib.error

    from botterter.ops import gold_watch as GW

    def refuse(url, timeout):
        raise urllib.error.HTTPError(url, 404, "x", {}, io.BytesIO())
    monkeypatch.setattr("urllib.request.urlopen", refuse)
    assert "not found" in GW.ping("https://example.invalid/x")
    monkeypatch.setattr("urllib.request.urlopen", lambda url, timeout: io.BytesIO(b"OK (not found)"))
    assert GW.ping("https://example.invalid/x") == "OK (not found)"


def test_a_silent_ea_after_a_reboot_says_that_somebody_must_log_on(tmp_path, root, monkeypatch):  # noqa: F811
    from botterter.ops import pc_state

    _, g, _, _, _, _ = _live_version(tmp_path, root)
    w, events = _watch(g, root)
    monkeypatch.setattr(pc_state, "user_logged_on", lambda: False)
    monkeypatch.setattr(pc_state, "boot_time", lambda now=None: time.time() - 600)
    _status(g, ts_utc=str(int(time.time()) - 1200))
    text = _told(w, events, "更新されていません")
    assert len(text) == 1 and "に再起動しましたが、PC に誰もログオンしていません" in text[0] and "XM のサーバー" in text[0]
    _status(g)
    assert _told(w, events, "本番の EA が戻りました")
    monkeypatch.setattr(pc_state, "user_logged_on", lambda: True)
    _status(g, ts_utc=str(int(time.time()) - 1200))
    assert "MT5 を再起動" in _told(w, events, "更新されていません")[0]
