"""ops/post_merge.py: push and restarts after a Discord merge (2026-12-20)."""
from __future__ import annotations

import ast
import asyncio
import calendar
import inspect
import json
import re
import shutil
import subprocess
import sys
import textwrap
from importlib.util import resolve_name

from botterter import cli
from botterter.ops import app, discord_bot
from botterter.ops import autofix_watch as af
from botterter.ops import post_merge as pm
from botterter.ops.gold_app.fan import describe

ON = {"push": True, "restart": True}
RESTART = {"push": False, "restart": True}
PC = "PC での作業が要ります（スマホからはできません）"


def _t(minute: int) -> float:
    return float(calendar.timegm((2026, 12, 21, 3, minute, 0)))


class FakeRunner(pm.Runner):
    def __init__(self, service_ok=True, push_ok=True, under=True, stopped=(), error=None):
        """stopped: the services that the human set to manual start; error: why the code on the disk does not load."""
        self.calls = []
        self.service_ok, self.push_ok, self.under, self.stopped = service_ok, push_ok, under, stopped
        self.error = error

    def paused(self, name):
        return name in self.stopped

    def start_error(self):
        return self.error

    def restart_service(self, name):
        self.calls.append(("service", name))
        return self.service_ok, "Running" if self.service_ok else "Access denied"

    def restart_fx_tasks(self):
        self.calls.append(("fx",))
        return [("botterter-fx-collect", True, "ended 3 process(es), task Running")]

    def start_push_task(self):
        self.calls.append(("push",))
        return self.push_ok, "" if self.push_ok else "task not found"

    def under_service(self, service="botterter-ops"):
        return self.under


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


def _setup(tmp_path, hints, minute=40, runner=None, started=None, cfg=ON):
    store = af.AutofixStore(tmp_path / "pins")
    store.dir.mkdir(exist_ok=True)
    d = store.load()
    clock = Clock(_t(minute))
    runner = runner or FakeRunner()
    tail = pm.enqueue(d, "hl-1", "hl", hints, cfg, now=clock.t, runner=runner)
    store.save(d)
    msgs, restarted = [], []

    async def emit(domain, text):
        msgs.append((domain, text))

    post = pm.PostMerge(store, emit, runner=runner, on_ops_restart=lambda: restarted.append(1),
                        drained=lambda: True, clock=clock, push_result=tmp_path / "push.json",
                        started=clock.t - 3600 if started is None else started)
    return store, post, clock, msgs, restarted, tail


def _run(post, monkeypatch):
    async def nosleep(seconds):
        post.clock.t += seconds
    monkeypatch.setattr(pm.asyncio, "sleep", nosleep)
    asyncio.run(post.step())


def blocks(text: str) -> list[str]:
    """The blocks of a post as the app draws them (gold_app/web/md.js): what stands next to a fence is not shown."""
    assert all(line == "```" for line in text.split("\n") if "```" in line), text
    return re.findall(r"^```\n(.*?)\n```$", text, re.M | re.S)


def test_quiet_window():
    assert pm.quiet_reason(_t(11)) and pm.quiet_reason(_t(5)) and pm.quiet_reason(_t(24))
    assert pm.quiet_reason(_t(37)) and pm.quiet_reason(_t(52))           # event scan at minute 7 mod 15
    assert pm.quiet_reason(_t(30)) is None and pm.quiet_reason(_t(2)) is None
    assert pm.quiet_reason(_t(30), eq_busy=lambda now: True)


def test_enqueue_text_and_config(tmp_path):
    *_, tail = _setup(tmp_path, ["collector", "ops"])
    assert tail.startswith("GitHub への push と、「データ収集（collector）」「ops」の再起動は自動で行い")
    assert "静かな時間" in tail
    (tmp_path / "b").mkdir()
    (tmp_path / "c").mkdir()
    *_, tail = _setup(tmp_path / "b", ["signals"], cfg={"push": False, "restart": False})
    assert "自動再起動はオフ" in tail
    store, *_ = _setup(tmp_path / "c", [], cfg={"push": False, "restart": True})
    assert "restart" not in store.load()["post_merge"]
    (tmp_path / "d").mkdir()
    *_, tail = _setup(tmp_path / "d", ["ops"], cfg={"push": True, "restart": False})
    assert "push" in tail and "自動再起動はオフ" in tail                  # one of the two must not hide the other


def test_push_flow(tmp_path, monkeypatch):
    runner = FakeRunner()
    store, post, clock, msgs, _, _ = _setup(tmp_path, [], runner=runner)
    _run(post, monkeypatch)
    assert runner.calls == [("push",)] and store.load()["post_merge"]["push"]["triggered"] == clock.t
    _run(post, monkeypatch)                                              # no result yet: waits
    assert runner.calls == [("push",)] and not msgs
    (tmp_path / "push.json").write_text(json.dumps({"started": clock.t + 2, "done": True, "ok": True,
                                                    "head": "abc123"}))
    _run(post, monkeypatch)
    assert "push しました" in msgs[-1][1] and "abc123" in msgs[-1][1]
    assert "push" not in store.load()["post_merge"]


def test_push_old_result_ignored_then_timeout(tmp_path, monkeypatch):
    store, post, clock, msgs, _, _ = _setup(tmp_path, [])
    (tmp_path / "push.json").write_text(json.dumps({"started": clock.t - 900, "done": True, "ok": True}))
    _run(post, monkeypatch)
    _run(post, monkeypatch)
    assert not msgs                                                      # an earlier push is not this one
    clock.t += pm.PUSH_TIMEOUT_S + 1
    _run(post, monkeypatch)
    assert "届きません" in msgs[-1][1] and "急ぎません" in msgs[-1][1] and PC in msgs[-1][1]


def test_push_task_missing(tmp_path, monkeypatch):
    store, post, _, msgs, _, _ = _setup(tmp_path, [], runner=FakeRunner(push_ok=False))
    _run(post, monkeypatch)
    assert "install_autofix_push_task" in msgs[-1][1] and "push" not in store.load()["post_merge"]
    assert blocks(msgs[-1][1]) == ["task not found"] and "急ぎません" in msgs[-1][1] and PC in msgs[-1][1]


def test_a_refused_push_shows_what_git_said(tmp_path, monkeypatch):
    _, post, clock, msgs, _, _ = _setup(tmp_path, [])
    _run(post, monkeypatch)
    (tmp_path / "push.json").write_text(json.dumps({"started": clock.t, "done": True, "ok": False,
                                                    "out": "! [rejected] main\n```\nhint: fetch first"}))
    _run(post, monkeypatch)
    assert blocks(msgs[-1][1]) == ["! [rejected] main\n'''\nhint: fetch first"]      # a fence of its own ends no block
    assert "急ぎません" in msgs[-1][1] and PC in msgs[-1][1]
    assert pm.fenced(" \n") == ""                                         # nothing said: no empty box


def test_waits_for_running_push(tmp_path, monkeypatch):
    runner = FakeRunner()
    store, post, clock, msgs, _, _ = _setup(tmp_path, [], runner=runner)
    (tmp_path / "push.json").write_text(json.dumps({"started": clock.t - 10, "done": False}))
    _run(post, monkeypatch)
    assert runner.calls == []


def test_restarts_in_order_ops_last_and_quiet(tmp_path, monkeypatch):
    runner = FakeRunner()
    store, post, clock, msgs, restarted, _ = _setup(tmp_path, ["collector", "fx", "ops", "signals"], minute=11,
                                                    runner=runner)
    _run(post, monkeypatch)                      # HH:11: collector and fx now, signals and ops wait
    assert ("service", "botterter-collector") in runner.calls and ("fx",) in runner.calls
    assert ("service", "botterter-signals") not in runner.calls and not restarted
    assert set(store.load()["post_merge"]["restart"]) == {"signals", "ops"}
    clock.t = _t(30)
    (tmp_path / "push.json").write_text(json.dumps({"started": clock.t, "done": True, "ok": True}))
    _run(post, monkeypatch)
    assert ("service", "botterter-signals") in runner.calls and restarted == [1]
    st = store.load()["post_merge"]
    assert "restart" not in st and st["ops_restarting"]["fixes"] == ["hl-1"]
    assert "ops を再起動します" in msgs[-1][1]


def test_ops_back_after_restart(tmp_path, monkeypatch):
    store, post, clock, msgs, restarted, _ = _setup(tmp_path, ["ops"], minute=30, cfg={"push": False,
                                                                                      "restart": True})
    _run(post, monkeypatch)
    assert restarted == [1]
    post.started = clock.t + 20                  # the new process
    _run(post, monkeypatch)
    assert "再起動しました" in msgs[-1][1] and "ops_restarting" not in store.load()["post_merge"]


def test_ops_not_under_service_is_not_exited(tmp_path, monkeypatch):
    store, post, _, msgs, restarted, _ = _setup(tmp_path, ["ops"], minute=30, runner=FakeRunner(under=False),
                                                cfg={"push": False, "restart": True})
    _run(post, monkeypatch)
    assert not restarted and msgs[-1][1].startswith("⚠ ops を再起動しません（自動修正 hl-1）")
    assert "Windows のサービス" in msgs[-1][1] and "今までどおり使えます" in msgs[-1][1] and PC in msgs[-1][1]
    assert not store.load()["post_merge"]


def test_a_restart_of_ops_that_did_not_happen_is_told(tmp_path, monkeypatch):
    store, post, clock, msgs, _, _ = _setup(tmp_path, ["ops"], minute=30, cfg=RESTART)
    _run(post, monkeypatch)
    assert "1 分ほど、アプリと Discord の操作が使えません" in msgs[-1][1] and pm.HARMLESS in msgs[-1][1]
    clock.t += 601                                                        # still this process
    _run(post, monkeypatch)
    assert "⚠ ops の再起動が終わりませんでした（自動修正 hl-1）" in msgs[-1][1] and "「再起動」" in msgs[-1][1]
    assert f"{PC}: `nssm restart botterter-ops`" in msgs[-1][1] and not store.load()["post_merge"]


def test_service_failure_reported(tmp_path, monkeypatch):
    store, post, _, msgs, _, _ = _setup(tmp_path, ["collector"], runner=FakeRunner(service_ok=False),
                                        cfg={"push": False, "restart": True})
    _run(post, monkeypatch)
    assert "失敗" in msgs[-1][1] and "nssm restart botterter-collector" in msgs[-1][1]
    assert blocks(msgs[-1][1]) == ["Access denied"] and PC in msgs[-1][1]
    assert pm.HARMLESS in msgs[-1][1]


def test_a_failed_fx_task_is_not_called_restarted(tmp_path, monkeypatch):
    class Runner(FakeRunner):
        def restart_fx_tasks(self):
            return [("botterter-fx-collect", True, "ok"), ("botterter-fx-engine", False, "ERROR: no")]
    _, post, _, msgs, _, _ = _setup(tmp_path, ["fx"], runner=Runner(), cfg=RESTART)
    _run(post, monkeypatch)
    assert "再起動しました" not in msgs[-1][1] and PC in msgs[-1][1]
    assert "・botterter-fx-engine: 失敗 ERROR: no" in msgs[-1][1]


def test_what_is_said_about_the_fx_tasks(tmp_path, monkeypatch):
    """A merged GOLD fix restarts them (src/botterter/fx/), so this stands in the GOLD channel: no English, one that
    ended at once with the new code is not called restarted, and tasks that the human switched off are not "not
    registered"."""
    asked, tasks = [], "botterter-fx-collect|C:\\b\\botterterw.exe|fx collect\nbotterter-fx-daily|x|y"
    answers = [(True, tasks), (True, "2 Running"), (True, tasks), (True, "0 Ready"), (True, tasks),
               (False, "no\ndenied"), (True, "")]
    monkeypatch.setattr(pm, "_ps", lambda script, **kw: asked.append(script) or answers[len(asked) - 1])
    did = [pm.Runner().restart_fx_tasks() for _ in range(3)]
    assert did == [[("botterter-fx-collect", True, "動いていた 2 個を止めて、始め直しました")],
                   [("botterter-fx-collect", False, "始め直しましたが、動いていません")],
                   [("botterter-fx-collect", False, "denied")]]
    assert "$_.State -ne 'Disabled'" in asked[0] and "Start-ScheduledTask -TaskName 'botterter-fx-collect'" in asked[1]
    runner = FakeRunner()
    runner.restart_fx_tasks = pm.Runner().restart_fx_tasks
    _, post, _, msgs, _, _ = _setup(tmp_path, ["fx"], runner=runner, cfg=RESTART)
    _run(post, monkeypatch)
    assert msgs[-1][1] == "FX 常駐タスクは、登録がないか停止中のため再起動しません（自動修正 hl-1）。"


def test_what_failed_after_a_merge_is_a_fault_in_the_gold_app():
    """It was one of 研究の日報 there, between the reports."""
    async def go(domain, text):
        events: asyncio.Queue = asyncio.Queue()
        watch = af.AutofixWatch.__new__(af.AutofixWatch)
        watch.events = events
        await watch._emit_post(domain, text)
        return events.get_nowait()
    failed, done = asyncio.run(go("gold", "⚠ x")), asyncio.run(go("gold", "♻ x"))
    assert (failed["kind"], describe(failed)["category"], failed["once"]) == ("alert", "fault", True)
    assert (done["kind"], describe(done)["category"], done["quiet"]) == ("autofix", "fault", True)
    assert asyncio.run(go("majors", "⚠ x"))["kind"] == "alert" and asyncio.run(go("jp225", "♻ x"))["quiet"]
    assert asyncio.run(go("hl", "♻ x")) == {"kind": "autofix", "text": "♻ x"}
    assert asyncio.run(go("hl", "⚠ x"))["kind"] == "autofix"               # the channel the Merge click was in


def test_push_main_to_local_remote(tmp_path, monkeypatch):
    def g(cwd, *a):
        return subprocess.run(["git", *a], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

    remote = tmp_path / "remote.git"
    g(tmp_path, "init", "-q", "--bare", str(remote))
    repo = tmp_path / "repo"
    g(tmp_path, "init", "-q", "-b", "main", str(repo))
    g(repo, "config", "user.email", "t@t")
    g(repo, "config", "user.name", "t")
    (repo / "a.txt").write_text("1")
    g(repo, "add", ".")
    g(repo, "commit", "-q", "-m", "c")
    g(repo, "remote", "add", "origin", str(remote))
    monkeypatch.setattr(pm, "PROJECT_ROOT", repo)
    rec = pm.push_main(tmp_path / "push.json")
    assert rec["ok"] and rec["done"], rec
    assert g(remote, "rev-parse", "main") == g(repo, "rev-parse", "main")
    assert json.loads((tmp_path / "push.json").read_text())["ok"]


def test_second_merge_during_push_pushes_again(tmp_path, monkeypatch):
    runner = FakeRunner()
    store, post, clock, msgs, _, _ = _setup(tmp_path, [], runner=runner)
    _run(post, monkeypatch)                                              # push 1 triggered
    with store.transaction() as d:
        pm.enqueue(d, "eq-2", "hl", [], ON, now=clock.t + 1)            # a second merge before its result
    clock.t += 3
    (tmp_path / "push.json").write_text(json.dumps({"started": clock.t - 1, "done": True, "ok": True}))
    _run(post, monkeypatch)
    assert runner.calls == [("push",), ("push",)] and not msgs           # pushed again, for both fixes
    p = store.load()["post_merge"]["push"]
    assert p["fixes"] == ["eq-2", "hl-1"] and p["triggered"] == clock.t


def test_watch_check_runs_post_merge_into_merge_channel(tmp_path, monkeypatch):
    from botterter.agent import fixer
    from botterter.ops.discord_bot import route

    monkeypatch.setattr(fixer, "PROPOSALS", tmp_path / "proposals.jsonl")
    monkeypatch.setattr(fixer, "open_decisions", lambda: {})
    monkeypatch.setattr(pm, "PUSH_RESULT", tmp_path / "push.json")
    store = af.AutofixStore(tmp_path / "pins")
    store.dir.mkdir()
    events: asyncio.Queue = asyncio.Queue()
    runner = FakeRunner()
    w = af.AutofixWatch(None, events, store=store, runner=runner)
    with store.transaction() as d:
        pm.enqueue(d, "eq-1", "eq", ["collector"], ON, runner=runner)
    asyncio.run(w.check())
    assert ("push",) in runner.calls and ("service", "botterter-collector") in runner.calls
    ev = events.get_nowait()
    assert ev["kind"] == "autofix" and "strategy" not in ev and ev["domain"] == "moomoo"
    assert route(ev, {"equity": 1}) == "equity"
    assert route({"kind": "autofix", "text": ""}, {}) == "approvals"


# ------------------------------------------------------------ services that the human stopped (2026-12-25, review)
def test_a_merge_never_starts_a_service_that_the_human_stopped(tmp_path, monkeypatch):
    """Found 2026-12-25: `Restart-Service -Force` starts a stopped service. signals and collector are stopped since
    2026-12-23, and every merged fix of the GOLD lane would have started signals, on whose events the HL fast lane
    trades real money."""
    runner = FakeRunner(stopped=("botterter-collector", "botterter-signals"))
    store, post, _, msgs, restarted, tail = _setup(tmp_path, ["collector", "fx", "ops", "signals"], minute=30,
                                                   runner=runner, cfg={"push": False, "restart": True})
    assert set(store.load()["post_merge"]["restart"]) == {"fx", "ops"}
    will, wont = tail.split("\n")
    assert "ops" in will and "signals" not in will and "collector" not in will
    assert wont == ("データ収集（collector）とシグナル（signals）は停止中（手動起動の設定）のため再起動しません。")
    _run(post, monkeypatch)
    assert runner.calls == [("fx",)] and restarted == [1]


def test_nothing_but_stopped_services_to_restart(tmp_path):
    *_, tail = _setup(tmp_path, ["signals"], cfg={"push": False, "restart": True},
                      runner=FakeRunner(stopped=("botterter-signals",)))
    assert "再起動しません" in tail and "自動で行" not in tail and "必要です" not in tail


def test_a_service_stopped_after_the_merge_is_not_started_either(tmp_path, monkeypatch):
    runner = FakeRunner()
    store, post, _, msgs, restarted, _ = _setup(tmp_path, ["ops", "signals"], minute=30, runner=runner,
                                                cfg={"push": False, "restart": True})
    assert set(store.load()["post_merge"]["restart"]) == {"ops", "signals"}
    runner.stopped = ("botterter-signals",)
    _run(post, monkeypatch)
    assert runner.calls == [] and restarted == [1]                       # ops does not wait for it either
    assert "停止中（手動起動の設定）のため再起動しません" in msgs[0][1] and "hl-1" in msgs[0][1]


def test_what_counts_as_stopped_by_the_human(monkeypatch):
    asked = []
    monkeypatch.setattr(pm, "service_paused", lambda name: asked.append(name) or True)
    assert pm.Runner().paused("botterter-signals") and asked == ["botterter-signals"]
    assert not pm.Runner().paused("botterter-ops")                       # it runs: this is ops


# --------------------------------------------------------------- nobody at the PC to repair it (2026-12-25, review)
def test_merged_code_that_does_not_load_leaves_ops_running(tmp_path, monkeypatch):
    """Every test of the fix passed, but not on top of what main had become meanwhile: ops would not have come back,
    and with it neither the app nor Discord."""
    store, post, _, msgs, restarted, _ = _setup(tmp_path, ["ops"], minute=30, cfg={"push": False, "restart": True},
                                                runner=FakeRunner(error="ImportError: cannot import name 'x'"))
    _run(post, monkeypatch)
    _run(post, monkeypatch)                                               # told once, not tried every minute
    assert not restarted and len(msgs) == 1 and "post_merge" not in store.load()
    said = msgs[0][1]
    assert said.startswith("⚠ ops を再起動しません（自動修正 hl-1）") and "ImportError: cannot import name 'x'" in said
    assert "前のコードのまま動き続けます" in said and "今までどおり使えます" in said
    assert "PC での作業が要ります（スマホからはできません）" in said


def test_the_start_is_tried_with_the_gold_settings_as_well(tmp_path, monkeypatch):
    """Found 2026-12-25: with a broken file ops comes back, but can neither watch nor stop the GOLD account."""
    config = tmp_path / "config"
    config.mkdir()
    for name in ("settings.yaml", "fx.yaml", "fx_gold_risk_limits.yaml"):
        shutil.copy(pm.PROJECT_ROOT / "config" / name, config)
    monkeypatch.setattr(pm, "STARTS", "import pathlib, botterter.config as c\n"
                                      f"c.PROJECT_ROOT = pathlib.Path({str(tmp_path)!r})\n" + pm.STARTS)
    assert pm.start_error() is None
    for name, typo in (("fx.yaml", "gold:\n  no_such_key: 1\n"), ("fx_gold_risk_limits.yaml", "no_such_key: 1\n")):
        good = (config / name).read_text(encoding="utf-8")
        (config / name).write_text(f"{good}\n{typo}", encoding="utf-8")
        assert "no_such_key" in (pm.start_error() or ""), name
        (config / name).write_text(good, encoding="utf-8")
    (config / "fx.yaml").unlink()                                         # a PC without MT5
    assert pm.start_error() is None


# ------------------------------------------------------------- in the middle of an operation (2026-12-25, review)
def test_ops_waits_for_an_operation_on_the_gold_account(tmp_path, monkeypatch):
    """Cut off in the middle, 「MT5 を再起動」 leaves the terminal closed, and nobody hears how a stop ended."""
    store, post, clock, msgs, restarted, _ = _setup(tmp_path, ["ops"], minute=26, cfg=RESTART)
    at_work = [True]
    post.busy = lambda: at_work[0]
    for _ in range(4):                                                    # looked at again every minute
        _run(post, monkeypatch)
        clock.t += 60
    assert not restarted and not msgs and "ops" in store.load()["post_merge"]["restart"]
    at_work[0] = False
    _run(post, monkeypatch)
    assert restarted == [1]


def test_an_operation_that_hangs_does_not_hold_ops_for_ever(tmp_path, monkeypatch, caplog):
    _, post, clock, msgs, restarted, _ = _setup(tmp_path, ["ops"], minute=20, cfg=RESTART)
    post.busy = lambda: True
    for _ in range(5):                                                    # not a quiet minute yet, and it hangs already
        _run(post, monkeypatch)
        clock.t += 60
    _run(post, monkeypatch)
    assert not restarted and not msgs
    clock.t += 120
    before = clock.t
    _run(post, monkeypatch)
    assert restarted == [1] and clock.t - before < 60                     # not another seven minutes after the notice
    assert "still running" in caplog.text


def test_an_operation_begun_while_the_new_code_is_tried_comes_first(tmp_path, monkeypatch):
    """The check may take two minutes on a busy PC: no notice then, and the restart stays in the queue."""
    at_work = []

    class Runner(FakeRunner):
        def start_error(self):
            at_work.append(1)
    store, post, _, msgs, restarted, _ = _setup(tmp_path, ["ops"], minute=30, runner=Runner(), cfg=RESTART)
    post.busy = lambda: bool(at_work)
    _run(post, monkeypatch)
    assert at_work and not restarted and not msgs and "ops" in store.load()["post_merge"]["restart"]


def test_an_operation_begun_after_the_notice_is_waited_for_too(tmp_path, monkeypatch):
    _, post, clock, msgs, restarted, _ = _setup(tmp_path, ["ops"], minute=30, cfg=RESTART)
    until = clock.t + 260
    post.busy = lambda: bool(msgs) and clock.t < until
    done = []
    post.on_ops_restart = lambda: done.append(clock.t)
    _run(post, monkeypatch)
    assert len(msgs) == 1 and done and until + 5 <= done[0] < until + 30   # and its answer still goes out


# ------------------------------------------------------------------------ asked for in the GOLD app (2026-12-25)
def test_the_human_asks_for_the_restart_of_ops(tmp_path, monkeypatch):
    store, post, clock, msgs, restarted, _ = _setup(tmp_path, [], minute=11, cfg={"push": False, "restart": True})
    monkeypatch.setattr(pm, "start_error", lambda: None)
    assert "ほかの処理を避けて、12:26 ごろに始めます。" in pm.ask_ops_restart(store, clock.t)
    _run(post, monkeypatch)
    assert not restarted                                                  # the hourly run first
    clock.t = _t(30)
    said = pm.ask_ops_restart(store, clock.t)                             # asked twice: one restart
    assert "1〜2 分で始めます。ほかの操作の途中なら、その終わりを待ちます。" in said
    _run(post, monkeypatch)
    assert restarted == [1] and msgs[-1][0] == "gold" and "再起動します（アプリからの操作）" in msgs[-1][1]
    post.started = clock.t + 20
    _run(post, monkeypatch)
    _run(post, monkeypatch)
    assert restarted == [1] and len(msgs) == 2 and "✅ アプリの本体（ops）を再起動しました（アプリからの操作）" in msgs[-1][1]


def test_the_answer_says_when_the_restart_begins(tmp_path, monkeypatch):
    """Found 2026-12-26: 「1〜2 分で始めます」 at 22:00, and the order window of the US stocks held it until 23:01."""
    monkeypatch.setattr(pm, "start_error", lambda: None)
    store, t = af.AutofixStore(tmp_path), _t(30)
    asked = []

    def eq_busy(now):
        asked.append(now)
        return now < t + 3600 + 45 * 60
    assert "ほかの処理を避けて、14:26 ごろに始めます。" in pm.ask_ops_restart(store, t, eq_busy)  # 14:15, then the hourly run
    assert asked and "1〜2 分で始めます。" in pm.ask_ops_restart(store, t)
    assert "12:26 ごろに始めます。" in pm.ask_ops_restart(store, _t(4))                        # the hourly run is at hand
    said = pm.ask_ops_restart(store, t, lambda now: True)                                          # never free: no time
    assert "ほかの処理が終わってから始めます。" in said


def test_a_wish_and_a_merged_fix_are_one_restart(tmp_path, monkeypatch):
    store, post, clock, msgs, restarted, _ = _setup(tmp_path, ["ops"], minute=30, cfg={"push": False, "restart": True})
    monkeypatch.setattr(pm, "start_error", lambda: None)
    pm.ask_ops_restart(store, clock.t)
    _run(post, monkeypatch)
    assert restarted == [1] and "（自動修正 hl-1、アプリからの操作）" in msgs[-1][1]


def test_code_that_does_not_load_is_not_started(tmp_path, monkeypatch):
    assert pm.start_error() is None                                       # the real code, in a process of its own
    monkeypatch.setattr(pm, "STARTS", "import botterter.ops.no_such_module")
    store = af.AutofixStore(tmp_path)
    said = pm.ask_ops_restart(store)
    assert said.startswith("再起動しません") and "no_such_module" in said and "post_merge" not in store.load()
    assert "今までどおり使えます" in said and "PC での作業が要ります（スマホからはできません）" in said
    assert pm.Runner().start_error() == pm.start_error()                  # the same before a restart after a merge


def test_everything_that_ops_loads_at_its_start_is_tried():
    """Found 2026-12-25: ops/app.py, where the start itself is written, was not among it."""
    r = subprocess.run([sys.executable, "-c", f"{pm.STARTS}\nimport sys\nprint(*sys.modules)"], cwd=pm.PROJECT_ROOT,
                       capture_output=True, text=True, check=True)
    needed = set()
    for start in (cli.cmd_ops, app.run_ops, discord_bot.OpsBot.setup_hook):
        for node in ast.walk(ast.parse(textwrap.dedent(inspect.getsource(start)))):
            if isinstance(node, ast.ImportFrom):
                name = resolve_name("." * node.level + (node.module or ""), start.__module__.rpartition(".")[0])
                needed |= {name} if node.module else {f"{name}.{a.name}" for a in node.names}
    assert {"botterter.ops.app", "botterter.ops.gold_panel", "botterter.agent.fixer"} <= needed
    assert sorted(needed - set(r.stdout.split())) == []


def test_a_start_that_takes_too_long(monkeypatch):
    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, kw["timeout"])
    monkeypatch.setattr(pm.subprocess, "run", slow)
    assert pm.start_error() == "120 秒たっても読み込みが終わりませんでした"       # not the whole program that was tried
