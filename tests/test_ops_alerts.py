"""Notifications (ops/alerts.py, 2026-12-24): one message per fault and one per recovery, readable text, no alarms for
services paused on purpose, no lost posts."""
import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from botterter.config import load_settings
from botterter.ops import alerts as AL
from botterter.ops import app as A

HTML = ("<html>\r\n<head><title>502 Bad Gateway</title></head>\r\n<body>\r\n<center><h1>502 Bad Gateway</h1></center>"
        "\r\n<hr><center>nginx/1.30.6</center>\r\n</body>\r\n</html>\r\n")


def _bad_gateway():
    from hyperliquid.utils.error import ServerError

    return ServerError(502, HTML)


class Clock:
    t = 1_000_000.0

    def __call__(self):
        return self.t


def _incident(**kw):
    sent, clock = [], Clock()

    async def emit(text):
        sent.append(text)
    return AL.Incident(emit, "監視", "影響文", clock=clock, **kw), sent, clock


def test_errors_are_explained_without_html():
    import requests

    assert AL.explain(_bad_gateway()) == "接続先のサーバー障害（HTTP 502）" and AL.is_transient(_bad_gateway())
    assert "タイムアウト" in AL.explain(requests.exceptions.ReadTimeout("Read timed out"))
    assert "名前解決" in AL.explain(requests.exceptions.ConnectionError("Caused by NameResolutionError(x)"))
    assert AL.is_transient(requests.exceptions.ConnectionError("x")) and AL.is_transient(asyncio.TimeoutError())
    for e in (KeyError("x"), FileNotFoundError("x"), SimpleNamespace):
        assert not AL.is_transient(e if isinstance(e, Exception) else ValueError("x"))
    assert AL.explain(ValueError("boom")) == "ValueError: boom"
    t = AL.clean_text(f"(502, {HTML!r})")
    assert "502 Bad Gateway" in t and "<" not in t and "nginx" not in t and "\\r" not in t
    assert len(AL.clean_text("x" * 999)) == 300


def test_an_80_minute_outage_is_one_alert_and_one_recovery():
    inc, sent, clock = _incident()

    async def main():
        for _ in range(160):
            await inc.fail(_bad_gateway())
            clock.t += 30
        assert len(sent) == 1 and "HTTP 502" in sent[0] and "影響文" in sent[0] and "<" not in sent[0]
        await inc.ok()                              # 30 s after the last failure: may still flap
        assert len(sent) == 1
        clock.t += 300
        await inc.ok()
        await inc.ok()
    asyncio.run(main())
    assert len(sent) == 2 and "復旧" in sent[1] and "160 回" in sent[1]


def test_a_blip_is_silent_a_bug_is_told_at_once_and_a_long_fault_is_repeated():
    inc, sent, clock = _incident()

    async def main():
        await inc.fail(_bad_gateway())
        clock.t += 400
        await inc.ok()
        assert sent == []
        await inc.fail(KeyError("x"))
        assert len(sent) == 1
        await inc.fail(KeyError("x"))
        await inc.fail(ValueError("another bug"))   # a new kind of error during the incident
        assert len(sent) == 2 and "another bug" in sent[1]
        clock.t += 6 * 3600
        await inc.fail(KeyError("x"))
        assert len(sent) == 3
    asyncio.run(main())


def _live(tmp_path, exposed):
    from botterter.ops.live import LiveRuntime
    from botterter.ops.paper import PaperLedger
    from botterter.ops.protected import KillSwitch

    class Client:
        network = "testnet"

        def account(self):
            raise _bad_gateway()

    q = asyncio.Queue()
    rt = LiveRuntime(load_settings(), q, KillSwitch(tmp_path / "k.json"), Client(),
                     ledger=PaperLedger(tmp_path / "l.sqlite"), secrets={"LIVE_ENABLED": "1"})
    rt.exposed = lambda: exposed
    rt.guard_seconds = 0.001
    clock = Clock()
    rt.api.clock = clock
    return rt, q, clock


@pytest.mark.parametrize("exposed,first_s", [(False, 600), (True, 120)])
def test_the_live_guard_tells_an_outage_once_sooner_with_positions(tmp_path, exposed, first_s):
    rt, q, clock = _live(tmp_path, exposed)
    told = []

    async def main():
        for _ in range(100):
            await rt.api_failed(_bad_gateway())
            while not q.empty():
                told.append((clock.t - Clock.t, q.get_nowait()["text"]))
            clock.t += 30
        t = asyncio.create_task(rt.guard())         # the loop itself goes through the same incident
        await asyncio.sleep(0.2)
        t.cancel()
    asyncio.run(main())
    assert q.empty() and [s for s, _ in told] == [first_s]
    assert ("建玉がある状態" in told[0][1]) is exposed


def test_a_failed_flatten_is_told_after_a_minute(tmp_path):
    rt, q, clock = _live(tmp_path, False)
    rt.kill.engage("x", "test")

    async def main():
        for _ in range(4):
            await rt.api_failed(_bad_gateway())
            clock.t += 30
    asyncio.run(main())
    assert q.qsize() == 1 and "全決済を完了できていません" in q.get_nowait()["text"]


def test_the_kill_switch_during_a_told_outage_is_told_again(tmp_path):
    rt, q, clock = _live(tmp_path, True)

    async def main():
        for i in range(20):
            if i == 10:
                rt.kill.engage("x", "test")
            await rt.api_failed(_bad_gateway())
            clock.t += 30
    asyncio.run(main())
    out = _texts(q)
    assert len(out) == 2 and "建玉がある状態" in out[0] and "全決済を完了できていません" in out[1]


def test_throttle_drops_repeats_only():
    clock = Clock()
    th = AL.Throttle(clock=clock)
    ev = lambda t, **k: {"kind": "alert", "text": t, **k}   # noqa: E731
    assert th.text(ev("注文に失敗 BTC +1.5")) and th.text(ev("注文に失敗 BTC +2")) is None
    assert th.text(ev("注文に失敗 ETH +2")) and th.text(ev("注文に失敗 BTC +2", domain="gold"))
    assert th.text(ev("bot `p6_short_3d`")) and th.text(ev("bot `p7_short_3d`"))       # names keep their digits
    assert th.text(ev("bot `fade_15m`")) and th.text(ev("bot `fade_5m`"))
    for _ in range(3):
        assert th.text(ev("🛑 全決済 1 回目")) and th.text({"kind": "daily", "text": "同じ"})
        assert th.text(ev("候補", strategy="s"))
    clock.t += 3600
    assert "1 件省略" in th.text(ev("注文に失敗 BTC +3"))


def _posted(q, th):
    """What the Discord pump would post: the queued events through the throttle."""
    return [t for t in (th.text(q.get_nowait()) for _ in range(q.qsize())) if t]


def test_an_outage_that_comes_back_within_the_hour_is_told_again(tmp_path):
    """Found 2026-12-24: the throttle dropped the second alert, the sender counted it as told: 6 h of silence."""
    rt, q, clock = _live(tmp_path, True)
    th = AL.Throttle(clock=clock)

    async def main():
        for _ in range(2):
            for _ in range(20):
                await rt.api_failed(_bad_gateway())
                clock.t += 30
            clock.t += 300
            await rt.api.ok()
    asyncio.run(main())
    out = _posted(q, th)
    assert ["復旧しました" in t for t in out] == [False, True, False, True]


def test_a_check_and_a_service_that_fail_again_are_told_again(tmp_path, monkeypatch):
    from botterter.ops.gold_watch import GoldWatch

    th, q = AL.Throttle(), asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), q, root=tmp_path)
    for m in (10, 12):
        asyncio.run(w._once("fwd_stale", f"⚠ 状態が {m} 分更新されていません"))
        asyncio.run(w._once("fwd_stale", f"⚠ 状態が {m} 分更新されていません"))
        w.state["alerted"].pop("fwd_stale")                     # it recovered
    assert len(_posted(q, th)) == 2
    m, p = _monitor(tmp_path, monkeypatch, [False])
    for age in (900, 5, 900):
        p.write_text(json.dumps({"updated": time.time() - age, "stopped": False, "components": {}}))
        asyncio.run(m.check_collector())
    assert ["止まっています" in t for t in _posted(m.events, th)] == [True, False, True]


def test_every_incident_passes_the_throttle():
    """An Incident tells each fault once, so its alerts carry once=True (a new sender must do the same)."""
    ops = Path(A.__file__).parent
    lines = [(p.name, ln) for p in sorted(ops.glob("*.py")) for ln in p.read_text(encoding="utf-8").splitlines()
             if "lambda text: self." in ln and '"alert"' in ln]
    assert len(lines) >= 10 and [x for x in lines if "once=True" not in x[1]] == []


def _monitor(tmp_path, monkeypatch, paused):
    monkeypatch.setattr(A, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(A, "service_paused", lambda n: paused[0])
    (tmp_path / "state").mkdir(exist_ok=True)
    (tmp_path / "data").mkdir()
    m = A.Monitor(load_settings(), asyncio.Queue(), None)
    monkeypatch.setattr(type(m.s), "data_dir", property(lambda self: tmp_path / "data"), raising=False)
    return m, tmp_path / "data" / "_status.json"


def _texts(q):
    return [q.get_nowait()["text"] for _ in range(q.qsize())]


def test_a_paused_collector_is_told_once_and_a_broken_one_daily(tmp_path, monkeypatch):
    paused = [True]
    m, p = _monitor(tmp_path, monkeypatch, paused)

    def look(age, stopped=False):
        p.write_text(json.dumps({"updated": time.time() - age, "stopped": stopped, "components": {}}))
        asyncio.run(m.check_collector())
        return _texts(m.events)
    assert look(5) == []
    out = look(5, stopped=True)
    assert len(out) == 1 and "停止中" in out[0]
    m.state["services"]["collector"]["at"] -= 10 * 86400
    assert look(9000, stopped=True) == []                      # silent for as long as it is paused
    m._save()
    assert "collector" in A.Monitor(m.s, asyncio.Queue(), None).state["services"]      # an ops restart keeps it
    assert "動き始めました" in look(5)[0]
    paused[0] = False
    out = look(900)
    assert len(out) == 1 and "止まっています" in out[0] and "Restart-Service botterter-collector" in out[0]
    assert look(960) == []
    m.state["services"]["collector"]["at"] -= 86401
    assert len(look(1000)) == 1
    p.unlink()
    asyncio.run(m.check_collector())
    assert _texts(m.events) == []                              # still the same fault


def test_paper_without_signals_is_silent_while_the_worker_is_paused(tmp_path, monkeypatch):
    from botterter.ops import paper as P
    from botterter.ops import signals as S
    from botterter.ops.protected import KillSwitch

    async def none(*a, **k):
        raise S.SignalError("signal is for bar 1, need 2")
    monkeypatch.setattr(S, "wait_for_signal", none)
    q = asyncio.Queue()
    rt = P.PaperRuntime(load_settings(), q, P.PaperLedger(tmp_path / "p.sqlite"), KillSwitch(tmp_path / "k.json"))
    row = {"name": "s", "status": "paper", "params_json": "{}"}
    monkeypatch.setattr(P, "service_paused", lambda n: True)
    for h in (1, 2, 3):
        asyncio.run(rt._run_strategy(row, h * 3_600_000, {}, {}))
    assert q.empty()
    clock = Clock()
    monkeypatch.setattr(P, "service_paused", lambda n: False)
    asyncio.run(rt._run_strategy(row, 4 * 3_600_000, {}, {}))
    rt.incidents.by_key["signal:s"].clock = clock
    rt.incidents.by_key["signal:s"].start = clock.t
    for h in range(5, 15):
        clock.t += 3600
        asyncio.run(rt._run_strategy(row, h * 3_600_000, {}, {}))
    out = _texts(q)
    assert len(out) == 1 and "シグナルの取得" in out[0]


def _bot(closed=lambda: False):
    from botterter.ops.discord_bot import OpsBot

    bot = SimpleNamespace(events=asyncio.Queue(), ch_ids={"alerts": 1, "approvals": 2, "daily": 3},
                          throttle=AL.Throttle(), is_closed=closed, sent=[])

    async def ready():
        pass
    bot.wait_until_ready = ready
    bot._deliver = lambda ev, ch: OpsBot._deliver(bot, ev, ch)
    bot.pump = lambda: OpsBot._event_pump(bot)
    return bot


def test_a_post_that_failed_on_the_network_is_sent_again(monkeypatch):
    from botterter.ops import discord_bot as D

    monkeypatch.setattr(D, "POST_RETRY_S", (0,))
    bot, tries = _bot(), []

    async def post_event(ev, ch):
        tries.append(ev["text"])
        if ev["text"] == "bug":
            raise ValueError("bad embed")
        if len(tries) < 4:
            raise ConnectionResetError("x")
        bot.sent.append((ch, ev["text"]))
    bot._post_event = post_event

    async def main():
        for k, t in (("approval", "a"), ("daily", "bug"), ("alert", "b 1"), ("alert", "b 2"), ("alert", "c")):
            await bot.events.put({"kind": k, "text": t})
        t = asyncio.create_task(bot.pump())
        await asyncio.sleep(0.2)
        t.cancel()
    asyncio.run(main())
    assert bot.sent == [("approvals", "a"), ("alerts", "b 1"), ("alerts", "c")] and tries.count("bug") == 1


def test_a_closed_client_leaves_the_event_to_the_next_one():
    closed = [False]
    bot = _bot(lambda: closed[0])

    async def main():
        t = asyncio.create_task(bot.pump())
        await asyncio.sleep(0.01)
        closed[0] = True
        await bot.events.put({"kind": "approval", "text": "a"})
        await asyncio.wait_for(t, 2)
    asyncio.run(main())
    assert bot.events.qsize() == 1


def test_an_alert_waiting_for_its_retry_survives_a_new_client(monkeypatch):
    """Found 2026-12-24: put back into the queue, the next client's throttle took the alert for its own repeat."""
    from botterter.ops import discord_bot as D

    monkeypatch.setattr(D, "POST_RETRY_S", (0,))
    for error in (ConnectionResetError("x"), RuntimeError("Session is closed")):
        closed = [False]
        old, new = _bot(lambda: closed[0]), _bot()
        new.events, new.throttle = old.events, old.throttle         # one queue and one throttle per process

        async def refuse(ev, ch):
            closed[0] = True                                        # the client is replaced during this post
            raise error

        async def post(ev, ch):
            new.sent.append(ev["text"])
        old._post_event, new._post_event = refuse, post

        async def main():
            await old.events.put({"kind": "alert", "text": "⚠ a"})
            await asyncio.wait_for(old.pump(), 2)
            t = asyncio.create_task(new.pump())
            await asyncio.sleep(0.05)
            t.cancel()
        asyncio.run(main())
        assert new.sent == ["⚠ a"]


@pytest.mark.parametrize("refused,order", [(True, ["🛑 b", "✅ c", "⚠ a"]), (False, ["⚠ a", "🛑 b", "✅ c"])])
def test_one_post_discord_refuses_does_not_hold_up_the_others(monkeypatch, refused, order):
    """Discord answers one post with 5xx again and again: the others go first. No connection at all: the order stays."""
    import discord

    from botterter.ops import discord_bot as D

    monkeypatch.setattr(D, "POST_RETRY_S", (0, 0, 0))
    bot, tries = _bot(), []

    async def post_event(ev, ch):
        tries.append(ev["text"])
        if refused and ev["text"] == "⚠ a" and tries.count("⚠ a") < 6:
            raise discord.DiscordServerError(SimpleNamespace(status=503, reason="x"), "boom")
        if not refused and len(tries) < 9:
            raise ConnectionResetError("x")
        bot.sent.append(ev["text"])
    bot._post_event = post_event

    async def main():
        for t in ("⚠ a", "🛑 b", "✅ c"):
            await bot.events.put({"kind": "alert", "text": t})
        t = asyncio.create_task(bot.pump())
        await asyncio.sleep(0.2)
        t.cancel()
    asyncio.run(main())
    assert bot.sent == order


def test_a_check_that_keeps_failing_is_told(tmp_path):
    from botterter.ops.gold_watch import GoldWatch

    q = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), q, root=tmp_path)
    clock = Clock()
    w.failures.kw["clock"] = clock

    async def broken():
        raise KeyError("x")
    broken.__name__ = "check_live"
    w.check_live = broken
    for _ in range(10):
        asyncio.run(w.tick())
        clock.t += 120
    evs = [q.get_nowait() for _ in range(q.qsize())]
    assert len(evs) == 1 and evs[0]["domain"] == "gold" and "check_live" in evs[0]["text"]
