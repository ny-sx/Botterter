"""What the human does from the GOLD app (ops/gold_app/actions.py, human decision 2026-12-25), on the made-up lane of
gold_app_sample.py with an acting EA: an operation reaches the files the live host reads and names the device, what
cannot be taken back is asked once more, what lets the account trade again needs the PIN, and the outcome is told."""
from __future__ import annotations

import asyncio
import json
import re
import sqlite3
import time
from types import SimpleNamespace

import aiohttp
import pytest
from aiohttp.test_utils import TestClient, TestServer
from gold_app_sample import ActingEa, build, isolated

from botterter.agent import fixer
from botterter.fsutil import write_json
from botterter.fx.gold import comments
from botterter.fx.gold import control as C
from botterter.fx.gold import live as L
from botterter.fx.gold import rehearse as RH
from botterter.fx.gold.registry import GoldRegistry
from botterter.ops import autofix_watch as af
from botterter.ops import gold_panel as P
from botterter.ops.gold_app import actions as A
from botterter.ops.gold_app import server as S
from botterter.ops.gold_app.server import CODE_S, GoldApp
from botterter.ops.gold_app.views import Views

WEB = "".join(p.read_text(encoding="utf-8") for p in S.WEB.glob("*.js"))
PIN = "482915"
PNG = b"\x89PNG\r\n\x1a\n" + bytes(200)
QUESTION = "gold-sample-question"
FIX = "gold-20261216-040012"


@pytest.fixture
async def site(tmp_path, monkeypatch):
    """The app with one iPhone, on a lane whose EA acts: s.act(op, ...) presses, s.end(answer) waits for the outcome."""
    monkeypatch.setattr(C, "POLL_S", 0.02)
    monkeypatch.setattr(C, "in_hours", lambda limits, now: True)        # also when the tests run at the weekend
    monkeypatch.setattr(A, "SHOWN_S", 0.3)
    w = build(tmp_path, time.time())
    isolated(w, monkeypatch.setattr)
    s = SimpleNamespace(w=w, root=w.root, g=w.g, late=0.0, say=asyncio.Queue())
    s.app = GoldApp(0, s.say, Views(**{**w.views, "clock": time.time}), tmp_path / "app.sqlite",
                    lambda: time.time() + s.late)
    s.app.actions.to_stop = lambda: w.g
    s.store = s.app.notifier.store
    s.token = s.store.add_device("iPhone", True)
    with ActingEa(w) as s.ea:
        async with TestClient(TestServer(s.app.web_app()), cookie_jar=aiohttp.DummyCookieJar()) as client:
            head = {"Origin": f"http://{client.host}:{client.port}", "Cookie": f"gold_app={s.token}"}

            async def call(method, path, **kw):
                async with client.request(method, path, headers=head, **kw) as r:
                    return SimpleNamespace(status=r.status, headers=r.headers, json=await r.json())

            async def act(op, **d):
                return await call("POST", "/api/act", json={"op": op, **d})

            async def end(pressed, look=True):
                assert pressed.status == 200 and "id" in pressed.json, pressed.json
                for _ in range(500):
                    r = (await call("GET", f"/api/act/{pressed.json['id']}")).json if look else s.app.actions.jobs[
                        pressed.json["id"]]
                    if r["done"]:
                        break
                    await asyncio.sleep(0.01)
                while s.app.notifier.sending:
                    await asyncio.sleep(0.01)
                return r
            s.call, s.act, s.end = call, act, end
            yield s


def _said(s) -> list[tuple[str, str]]:
    out = [s.say.get_nowait() for _ in range(s.say.qsize())]
    assert all(e["domain"] == "gold" for e in out)
    return [(e["kind"], e["text"]) for e in out]


async def _confirmed(s, op, pin=None, **d):
    """The question, then the press under it."""
    q = (await s.act(op, **d)).json
    return q, await s.act(op, read=q["question"], pin=pin, **d)


async def test_every_button_of_the_pages_has_its_operation(site):
    """The pages send names (act.js, live.js): one that the PC does not know would be a dead button."""
    sent = set(re.findall(r'\bop: "(\w+)"', WEB))
    assert {"kill", "resume", "pause", "unpause", "rest", "cancel", "event", "remove", "restart", "promote", "skip",
            "merge", "discard", "answer", "restart_ops"} == sent
    for op in sorted(sent - {"kill"}):
        try:
            site.app.actions.plan(op, {"key": "1h"}, "app:1")
        except A.Refused as e:
            assert "この操作はありません" not in e.text, op
    assert set(re.findall(r'\["(\w+)", "[^"]+", (?:now \+|d\.next_day)', WEB)) == set(P.REST)


# ---------------------------------------------------------------- stop and start again
async def test_stopping_needs_one_press_and_starting_again_the_question_and_the_pin(site):
    s = site
    r = await s.end(await s.act("kill"))
    assert r["ok"] and r["text"].startswith("GOLD 本番を全停止しました") and s.ea.positions == []        # and no emoji
    assert "app:1" in L.live_kill_path(s.g).read_text(encoding="utf-8")
    (kind, text), = _said(s)
    assert kind == "gold_live" and text.startswith("アプリ（iPhone）から: 🛑 GOLD 本番を全停止しました")
    q = await s.act("resume")
    assert "・全停止" in q.json["question"] and q.json["button"] == "取引を再開する"
    assert (q.json["pin"], q.json["has_pin"]) == (True, False) and L.live_kill_path(s.g).exists()
    r = await s.act("resume", read=q.json["question"], pin=PIN)
    assert r.status == 403 and "設定の画面で決めて" in r.json["error"]                                # there is none yet
    assert (await s.call("POST", "/api/pin", json={"pin": PIN})).status == 200                  # its code still counts
    assert (await s.act("resume", read=q.json["question"])).status == 403
    r = await s.end(await s.act("resume", read=q.json["question"], pin=PIN))
    assert r["ok"] and "再開しました" in r["text"] and not L.live_kill_path(s.g).exists() and P.held(s.g) == []
    assert [(o["op"], o["who"], o["ok"]) for o in C.read_ops(s.root)] == [("kill", "app:1", True),
                                                                          ("resume", "app:1", True)]
    r = await s.act("resume")
    assert r.status == 409 and "止まっていません" in r.json["error"]


async def test_a_resume_with_nothing_to_lift_says_what_holds_the_account(site, monkeypatch):
    real = L.live_status
    monkeypatch.setattr(L, "live_status", lambda g: {**real(g), "day_halted": "1"})
    r = await site.act("resume")
    assert r.status == 409 and "1 日の損失の上限" in r.json["error"] and "止まっていません" not in r.json["error"]


async def test_what_is_lifted_is_what_was_on_the_screen(site):
    """Between the question and the press the account was stopped for another reason: that one is asked too."""
    s = site
    s.app.actions.set_pin(PIN)
    await s.end(await s.act("pause"))
    q = (await s.act("resume")).json["question"]
    assert "・新規だけの停止" in q and "全停止" not in q
    L.kill_live(s.g, True, "discord:42")
    r = (await s.act("resume", read=q, pin=PIN)).json
    assert "id" not in r and "・全停止" in r["question"] and C.read_control(s.g)["pause"]
    assert L.live_kill_path(s.g).exists()


async def test_the_stop_works_while_the_settings_cannot_be_read(site, monkeypatch):
    def broken():
        raise ValueError("fx.yaml: line 3")
    s = site
    monkeypatch.setattr(s.app.views, "settings", broken)
    assert (await s.act("pause")).status == 500
    pressed = await s.act("kill")
    assert L.live_kill_path(s.g).exists()                                         # before the answer to the press
    assert (await s.end(pressed))["ok"]


async def test_the_stop_works_after_a_start_with_a_broken_settings_file(site, monkeypatch, tmp_path):
    """(2026-12-25) Nothing was read since ops started: 本番を全停止 works with the settings of an earlier start."""
    def broken():
        raise ValueError("fx.yaml: line 3")
    s = site
    for name, x in (("settings", broken), ("_READ", []), ("PROJECT_ROOT", tmp_path / "pc")):
        monkeypatch.setattr(P, name, x)
    monkeypatch.setattr(s.app.views, "settings", broken)
    s.app.actions.to_stop = P.settings_to_stop
    P.keep_settings(s.g)
    r = await s.end(await s.act("kill"))
    assert r["ok"] and s.ea.positions == [] and L.live_kill_path(s.g).exists()


async def test_an_operation_that_the_ea_does_not_take_up_is_told_as_such(site, monkeypatch):
    s = site
    monkeypatch.setattr(C, "WAIT_S", 0.05)
    monkeypatch.setattr(C.wait_effect, "__defaults__", (0, None, 0.05, None, time.time, time.sleep))
    s.ea.stop.set()
    s.ea.join()
    r = await s.end(await s.act("kill"))
    assert r["ok"] is False and "まだ効いていません" in r["text"] and "⚠" not in r["text"]
    assert L.live_kill_path(s.g).exists() and _said(s)[0][1].startswith("アプリ（iPhone）から: ⚠")


async def test_pause_rest_event_and_their_ends(site):
    s = site
    s.app.actions.set_pin(PIN)
    assert (await s.end(await s.act("pause")))["ok"] and C.read_control(s.g)["pause"] and len(s.ea.positions) == 1
    q, r = await _confirmed(s, "unpause", PIN)
    assert q["pin"] and (await s.end(r))["ok"] and not C.read_control(s.g)["pause"]
    assert (await s.act("unpause")).status == 409

    when = time.strftime("%Y-%m-%dT%H:%M", time.gmtime(time.time() + 9 * 3600 + 86400))
    event = {"when": when, "before": "30", "after": "６０", "name": " FRB \n議長 "}
    r = await s.end(await s.act("event", **event))
    mine = next(w for w in C.read_control(s.g)["windows"] if w["name"] == "FRB 議長")
    assert r["ok"] and mine["to"] - mine["from"] == 90 * 60 and len(s.ea.positions) == 1
    for bad in ({"when": "x"}, {"when": "2026-02-31T10:00"}, {"name": " "}, {"before": "", "after": ""},
                {"after": "9999"}):
        assert (await s.act("event", **{**event, **bad})).status == 400, bad

    r = await s.end(await s.act("rest", key="1h"))
    assert r["ok"] and s.ea.positions == [] and "休みます" in r["text"] and (await s.act("rest", key="9h")).status == 400
    live = (await s.call("GET", "/api/live")).json
    on = next(x for x in live["rests"] if x["on"])
    q, r = await _confirmed(s, "cancel", PIN, key=on["key"])
    assert "すぐに取引できる" in q["question"] and q["pin"] and (await s.end(r))["ok"]
    assert not C.running(C.read_control(s.g), C.server_now(s.g))
    q, r = await _confirmed(s, "cancel", PIN, key=f"{mine['from']}-{mine['to']}")
    assert "ふだんどおり取引します" in q["question"] and (await s.end(r))["ok"]
    assert (await s.act("cancel", key=on["key"])).status == 409


async def test_a_question_says_what_still_holds_the_account(site, monkeypatch):
    """(2026-12-25) Under 全停止 the question of 新規を再開 said 「新規エントリーを再開します」, that of a rest 「すぐに取引できる」."""
    s = site
    s.app.actions.set_pin(PIN)
    C.add_window(s.g, time.time() + 7200, time.time() + 9000, "FRB 議長")
    for op, d in (("pause", {}), ("rest", {"key": "1h"}), ("kill", {})):
        assert (await s.end(await s.act(op, **d)))["ok"]
    key = lambda name: next(f"{w['from']}-{w['to']}" for w in C.read_control(s.g)["windows"]       # noqa: E731
                            if w["name"] == name)
    q = (await s.act("unpause")).json
    assert q["question"].startswith("新規の停止を解除します。ただし、まだ取引しません。残っている停止: 全停止、休み: ")
    assert q["button"] == "新規の停止を解除する"
    q = (await s.act("cancel", key=key("決済して休む"))).json["question"]
    assert "いまの休みが終わります。ただし、まだ取引しません。残っている停止: 全停止、新規だけの停止。" in q
    q = (await s.act("cancel", key=key("FRB 議長"))).json["question"]
    assert "この時間の休みがなくなります。ただし、まだ取引しません。残っている停止: 全停止、新規だけの停止、休み: " in q
    P.resume(s.g, "discord:42", s.root)
    await s.end(await s.act("rest", key="1h"))
    monkeypatch.setattr(C, "in_hours", lambda limits, now: False)
    q = (await s.act("cancel", key=key("決済して休む"))).json["question"]
    assert "いまの休みが終わり、市場が開くと取引できるようになります。" in q
    L.kill_live(s.g, True)
    r = await s.act("unpause")
    assert r.status == 409 and r.json["error"].startswith("新規だけの停止は、入っていません。ただし、まだ取引しません。")


# ---------------------------------------------------------------- the modules
async def test_a_module_is_taken_out_after_one_question(site):
    s = site
    key = f"gold_sample_trend@{s.w.versions['gold_sample_trend']}"
    q, r = await _confirmed(s, "remove", key=key)
    assert f"（版 {key.split('@')[1][:4]}）を本番から外しますか？" in q["question"] and q["ends"] and not q["pin"]
    assert "ゲートからやり直し" in q["question"]
    r = await s.end(r)
    assert r["ok"] and s.ea.positions == []
    with GoldRegistry(root=s.root) as reg:
        assert reg.status(*key.split("@")) == "retired"
    assert (await s.end(await s.act("remove", key=key, read=q["question"])))["ok"] is False                # once


async def test_a_candidate_is_promoted_with_the_pin_and_skipped_without(site):
    s = site
    s.app.actions.set_pin(PIN)
    key = f"gold_sample_pool@{s.w.versions['gold_sample_pool']}"
    ref = f"module/{key}"
    s.store.add("todo", "昇格しますか？", ref)
    q = (await s.act("promote", key=key)).json
    assert "実際のお金で取引を始めます" in q["question"] and q["pin"] and "リハーサル" not in q["question"]
    assert f"`gold_sample_pool`（版 {key.split('@')[1][:4]}）を本番に昇格します" in q["question"]
    skip = (await s.act("skip", key=key)).json
    assert skip["pin"] is False and "もう候補に戻りません" in skip["question"] and "リハーサル" not in skip["question"]
    r = await s.end(await s.act("promote", key=key, read=q["question"], pin=PIN))
    assert r["ok"] and "本番に昇格しました" in r["text"] and "リハーサル" not in r["text"]
    with GoldRegistry(root=s.root) as reg:
        assert reg.status(*key.split("@")) == "approved" and str(reg.approval(*key.split("@"))["user_id"]) == "app:1"
    assert s.store.inbox(categories=["todo"])[0]["read"]                                # its post waits for nothing now
    for op in ("promote", "skip"):
        assert (await s.act(op, key=key)).status == 409
    assert (await s.act("promote", key="gold_sample_trend@x")).status == 409


async def test_a_refusal_of_the_lanes_own_rules_is_not_shown_as_done(site, monkeypatch):
    s = site
    s.app.actions.set_pin(PIN)
    monkeypatch.setitem(s.g["live"], "max_modules", 2)
    key = f"gold_sample_pool@{s.w.versions['gold_sample_pool']}"
    _, r = await _confirmed(s, "promote", PIN, key=key)
    r = await s.end(r)
    assert r["ok"] is False and "2 本までの決まり" in r["text"]
    assert any(t["kind"] == "candidate" for t in s.app.views.todo())                                   # still open


# ---------------------------------------------------------------- a rehearsal
@pytest.fixture
def rehearsal(site):
    """The live build rehearses: its books are a copy, on the second demo account."""
    write_json(RH.folder(site.root) / RH.MARK, RH._open_books(site.root))
    return site


async def test_passing_over_a_candidate_counts_also_from_within_a_rehearsal(rehearsal):
    s = rehearsal
    key = f"gold_sample_pool@{s.w.versions['gold_sample_pool']}"
    assert "リハーサル中でも、本物の記録に残ります" in (await s.act("skip", key=key)).json["question"]


async def test_an_answer_about_the_account_says_that_it_is_a_rehearsal(rehearsal):
    """(2026-12-25) 「GOLD 本番を全停止しました」 on the phone, while the demo account of the rehearsal was stopped."""
    s = rehearsal
    r = await s.end(await s.act("pause"))
    assert r["ok"] and r["text"].startswith("リハーサル: GOLD 本番の新規エントリーを止めました")
    (kind, text), = _said(s)
    assert kind == "gold_live" and text.startswith("アプリ（iPhone）から: 🧪 リハーサル: ⏸ GOLD 本番の新規")
    s.ea.stop.set()
    s.ea.join()
    with pytest.MonkeyPatch.context() as m:
        m.setattr(C.wait_effect, "__defaults__", (0, None, 0.05, None, time.time, time.sleep))
        r = await s.end(await s.act("kill"))
    assert r["ok"] is False and r["text"].startswith("リハーサル: 停止の指示は出しました")


async def test_a_version_leaves_the_rehearsal_and_not_the_real_account(rehearsal):
    s = rehearsal
    version = s.w.versions["gold_sample_trend"]
    key = f"gold_sample_trend@{version}"
    q, r = await _confirmed(s, "remove", key=key)
    assert f"gold_sample_trend`（版 {version[:4]}）をリハーサルから外しますか？" in q["question"]
    assert "本物の記録は変わりません" in q["question"] and "ゲートから" not in q["question"]
    r = await s.end(r)
    assert r["ok"] and "をリハーサルから外しました" in r["text"] and "本物の記録は変わりません" in r["text"]
    assert "ゲートから" not in r["text"] and s.ea.positions == []
    with GoldRegistry(root=s.root) as real, L.registry(s.root) as books:
        assert (real.status("gold_sample_trend", version), books.status("gold_sample_trend", version)) == ("live",
                                                                                                           "retired")
    r = await s.end(await s.act("remove", key=key, read=q["question"]))
    assert r["ok"] is False and "はリハーサルにありません" in r["text"]


async def test_a_promotion_during_a_rehearsal_is_one_for_later(rehearsal):
    """It is recorded in the real books: the EA that rehearses does not get it, and no real money trades yet."""
    s = rehearsal
    s.app.actions.set_pin(PIN)
    version = s.w.versions["gold_sample_pool"]
    key = f"gold_sample_pool@{version}"
    q, r = await _confirmed(s, "promote", PIN, key=key)
    for text in (q["question"], (await s.end(r))["text"]):
        assert f"（版 {version[:4]}）を本番に昇格" in text and "リハーサルには入りません" in text
        assert "リハーサルが終わると" in text and not text.startswith("リハーサル: ")
    with GoldRegistry(root=s.root) as real:
        assert real.status("gold_sample_pool", version) == "approved"


# ---------------------------------------------------------------- questions
async def test_a_decision_is_answered_and_can_be_changed(site):
    s = site
    ref = f"decision/{QUESTION}"
    item = s.store.add("todo", "何時まで許しますか？", ref)
    q = (await s.call("GET", f"/api/inbox/{item}")).json["question"]
    assert len(q["options"]) == 3 and "answer" not in q
    r = await s.end(await s.act("answer", key=QUESTION, option=1))
    assert r["ok"] and "20 時まで" in r["text"] and _said(s)[-1][0] == "autofix"           # not an alert of the account
    assert all(t["kind"] != "decision" for t in s.app.views.todo())
    kept = json.loads(fixer.DECISIONS.read_text(encoding="utf-8"))["items"][QUESTION]
    assert (kept["status"], kept["closed_by"], kept["answer"]) == ("resolved", "app:1", "(b) 20 時まで")
    q = (await s.call("GET", f"/api/inbox/{item}")).json["question"]
    assert q["answer"] == "(b) 20 時まで" and len(q["options"]) == 3                          # its post still offers them
    assert (await s.end(await s.act("answer", key=QUESTION, text=" 21 時まで ")))["ok"]
    assert (await s.end(await s.act("answer", key=QUESTION, option="drop")))["ok"]
    assert fixer.load_decisions()["items"][QUESTION]["status"] == "dismissed"
    assert "2 件" not in fixer.DECISIONS_MD.read_text(encoding="utf-8")
    for bad in ({"option": 3}, {"option": True}, {"option": "x"}, {}, {"text": "  "}):
        assert (await s.act("answer", key=QUESTION, **bad)).status == 400, bad
    assert (await s.act("answer", key="hl-other", option=0)).status == 404                  # another domain's question


async def test_a_question_answered_on_discord_does_not_wait_in_the_app(site, monkeypatch):
    """Its post stayed unread, and the number on the bell with it (until 2026-12-26)."""
    s = site
    refs = {t["kind"]: t["ref"] for t in s.app.views.todo()}
    for ref in (*refs.values(), "decision/unknown", "broken"):
        s.store.add("todo", "?", ref)
    first = (await s.call("GET", "/api/todo")).headers["X-Unread"]
    assert int(first) == len(refs) + 2                                                      # nothing without proof
    rows = {x["ref"]: x for x in (await s.call("GET", "/api/inbox?category=main")).json}
    assert {r for r, x in rows.items() if x["open"]} == set(refs.values())
    af.close_decision(QUESTION, "resolved", 42, answer="22 時まで")
    with monkeypatch.context() as m:
        m.setattr(fixer, "load_decisions", lambda *a: {"items": {}})                        # just being written
        assert (await s.call("GET", "/api/todo")).headers["X-Unread"] == first
    assert int((await s.call("GET", "/api/todo")).headers["X-Unread"]) == int(first) - 1


async def test_a_fix_is_merged_with_the_pin_and_discarded_after_a_question(site):
    s = site
    s.app.actions.set_pin(PIN)
    q = (await s.act("discard", key=FIX)).json
    assert q["ends"] and not q["pin"]
    q, r = await _confirmed(s, "merge", PIN, key=FIX)
    assert q["pin"] and "PC で動くプログラムが変わります" in q["question"]
    r = await s.end(r)
    pins = af.AutofixStore(s.app.views.autofix).load()["pins"]
    assert r["ok"] and (pins[FIX]["status"], pins[FIX]["by"]) == ("merged", "app:1")
    assert _said(s)[-1][0] == "autofix"
    for op, key in (("merge", FIX), ("discard", FIX), ("merge", "eq-1"), ("merge", "nothing")):
        assert (await s.act(op, key=key)).status == 409, (op, key)


async def test_what_the_app_does_not_know_does_nothing(site):
    s = site
    for op in ("", "close", "order", None):
        assert (await s.act(op)).status == 400
    assert C.read_ops(s.root) == [] and not _said(s)


async def test_a_restart_of_mt5_says_that_it_can_end_the_stop_of_the_day(site, monkeypatch):
    """(2026-12-26, Framework.mqh Init) The EA measures the day anew when it starts: after the day's loss limit it may
    trade again on the same day."""
    q, _ = await _confirmed(site, "restart")
    assert "起動し直します" in q["question"] and "損失の上限" not in q["question"]
    monkeypatch.setattr(P, "day_limit_until", lambda g, root: time.time() + 3600)
    q, r = await _confirmed(site, "restart")
    assert "いまは 1 日の損失の上限で止まっています" in q["question"] and "今日のうちに取引を再開することがあります" in q["question"]
    assert (await site.end(r))["ok"]


async def test_ops_is_restarted_after_one_question(site):
    s = site
    asked_at = []
    s.app.actions.eq_busy = lambda ts: bool(asked_at.append(ts))                 # US stocks: their hours count, too
    q, r = await _confirmed(s, "restart_ops")
    assert "EA と建玉には影響しません" in q["question"] and not q["pin"]
    r = await s.end(r)
    assert r["ok"] and "受け付けました" in r["text"] and asked_at
    asked = af.AutofixStore(s.app.views.autofix).load()["post_merge"]["restart"]["ops"]
    assert asked["asked"] and asked["domain"] == "gold"
    (kind, text), = _said(s)
    assert kind == "autofix" and "アプリ（iPhone）から: 🔄 アプリの本体（ops）の再起動" in text


# ---------------------------------------------------------------- the receipt and where the outcome is told
async def test_a_second_tap_is_the_same_operation(site):
    s = site
    s.ea.stop.set()                                                               # it takes a while
    s.ea.join()
    first, second = await s.act("pause"), await s.act("pause")
    assert first.json == second.json and (await s.act("rest", key="1h")).json != first.json
    s.app.actions.jobs[first.json["id"]]["done"] = True
    assert (await s.act("pause")).json != first.json
    assert not s.app.notifier.idle()                                              # ops does not restart in between
    with ActingEa(s.w):
        while s.app.notifier.sending:
            await asyncio.sleep(0.01)


async def test_an_outcome_rings_only_where_it_is_not_on_the_screen(site):
    s = site
    r = await s.act("pause")
    await s.end(r)                                                                # the page has asked for it
    out = s.app.notifier.outbox.get_nowait()
    top = s.store.inbox()[0]
    assert out["but"] == 1 and top["read"] and top["category"] == "live" and "止めました" in top["text"]
    s.app.actions.set_pin(PIN)
    _, r = await _confirmed(s, "unpause", PIN)
    await s.end(r, look=False)                                                    # the phone went to sleep
    out = s.app.notifier.outbox.get_nowait()
    assert out["but"] is None and not s.store.inbox()[0]["read"]
    r = await s.call("GET", "/api/act/0123456789abcdef")
    assert r.status == 404 and "お知らせ" in r.json["error"]


# ---------------------------------------------------------------- the PIN
async def test_the_pin_is_locked_after_five_wrong_ones_and_discord_is_told(site):
    s = site
    s.app.actions.set_pin(PIN)
    await s.end(await s.act("pause"))
    _said(s)
    q = (await s.act("unpause")).json["question"]
    for left in (4, 3, 2, 1):
        r = await s.act("unpause", read=q, pin="111112")
        assert r.status == 403 and f"あと {left} 回" in r.json["error"]
    assert not _said(s)
    r = await s.act("unpause", read=q, pin="111112")
    assert r.status == 403 and "15 分間使えなくしました" in r.json["error"]
    said = _said(s)
    assert len(said) == 1 and "5 回続けて違いました" in said[0][1] and PIN not in said[0][1]
    assert "設定の「登録した端末」で解除するか、Discord で `/gold_app` を `remove_all: True` で実行" in said[0][1]
    r = await s.act("unpause", read=q, pin=PIN)                                           # the right one, too soon
    assert r.status == 403 and "Discord" in r.json["error"] and C.read_control(s.g)["pause"]
    s.late = A.PIN_LOCK_S - 20
    assert "あと 1 分は使えません" in (await s.act("unpause", read=q, pin=PIN)).json["error"]             # and not 0
    s.late = A.PIN_LOCK_S + 1
    assert (await s.act("unpause", read=q, pin="1")).status == 403
    assert (await s.end(await s.act("unpause", read=q, pin=" ４８２９１５ ")))["ok"]                    # a Japanese keyboard
    assert json.loads(s.store.meta("pin_tries")) == [0, 0]


async def test_who_may_choose_the_pin(site):
    s = site

    async def choose(pin=PIN, **kw):
        return await s.call("POST", "/api/pin", json={"pin": pin, **kw})
    me = (await s.call("GET", "/api/me")).json
    assert (me["pin"], me["pin_needs_code"]) == (False, False)
    code = s.app.new_code()
    for bad in ("12345", "111111", "123456", "987654", "1234567890123", "", None):
        assert (await choose(bad, code=code)).status == 400, bad
    assert (await choose()).status == 200                                         # registered a moment ago
    kept = s.store.meta("pin")
    assert PIN not in kept and "暗証番号を、端末「iPhone」で決めました" in _said(s)[-1][1]
    me = (await s.call("GET", "/api/me")).json
    assert (me["pin"], me["pin_needs_code"]) == (True, True)
    assert (await choose("739164")).status == 403 and s.store.meta("pin") == kept           # now only with a new code
    assert (await choose("739164", code="00000000")).status == 403
    assert (await choose("739164", code=code)).status == 200 and s.store.meta("pin") != kept
    assert (await choose("739164", code=code)).status == 403                                       # once

    with sqlite3.connect(s.store.path) as db:
        db.execute("delete from meta where key = 'pin'")
    s.late = CODE_S + 1                                                           # a device of stage 1 has none yet
    assert (await s.call("GET", "/api/me")).json["pin_needs_code"] and (await choose()).status == 403
    assert (await choose(code=s.app.new_code())).status == 200


def test_the_same_pin_is_kept_differently_each_time(tmp_path):
    app = GoldApp(0, asyncio.Queue(), object.__new__(Views), tmp_path / "a.sqlite")
    kept = []
    for _ in range(2):
        app.actions.set_pin(PIN)
        kept.append(app.notifier.store.meta("pin"))
    assert kept[0] != kept[1] and all(re.fullmatch(r"[0-9a-f]{32}:[0-9a-f]{64}", k) for k in kept)


# ---------------------------------------------------------------- comments
def _form(text="", run="", images=()) -> aiohttp.FormData:
    form = aiohttp.FormData(default_to_multipart=True)
    form.add_field("text", text)
    form.add_field("run", run)
    for i, b in enumerate(images):
        form.add_field("image", b, filename=f"{i}.png", content_type="image/png")
    return form


async def test_a_comment_reaches_the_next_research_run(site):
    s = site
    run = s.w.runs[4]
    form = _form("この形は\nどうですか？", run, [PNG, b"\xff\xd8\xff" + bytes(300_000)])      # larger than any other request
    assert (await s.call("POST", "/api/comment", data=form)).status == 200
    c = comments.open_comments(s.root)[-1]
    assert (c["content"], c["run_id"], c["author"], c["author_id"]) == ("この形は\nどうですか？", run, "iPhone（アプリ）", "app:1")
    files = json.loads(c["attachments_json"])
    assert [f.rsplit(".", 1)[1] for f in files] == ["png", "jpg"]
    assert (s.root / files[0]).read_bytes() == PNG and files[0].startswith("reports/fx_gold/comments/att/app-")
    page = (s.root / "reports" / "fx_gold" / "comments.md").read_text(encoding="utf-8")
    assert "この形は" in page and files[1] in page and f"（研究 {run} への返信）" in page
    seen = (await s.call("GET", f"/api/report/{run}")).json["comments"]
    assert seen[0]["images"] == 2 and seen[0]["answers"] == []
    assert (await s.call("POST", "/api/comment", data=_form("日報ではないこと"))).status == 200
    assert comments.open_comments(s.root)[-1]["run_id"] is None


async def test_what_a_comment_may_not_be(site, monkeypatch):
    s = site
    n = len(comments.open_comments(s.root))
    for want, form in ((400, _form("  ")), (400, _form("x" * (A.MAX_COMMENT + 1))), (404, _form("x", "nothing")),
                       (400, _form("x", images=[b"<svg onload=alert(1)>"])), (400, _form("x", images=[b"GIF89a"])),
                       (413, _form("x", images=[PNG] * 5)), (413, _form("x" * 70_000)),
                       (413, _form("x", images=[PNG + bytes(8 * 1024 * 1024)]))):
        r = await s.call("POST", "/api/comment", data=form)
        assert r.status == want and r.json["error"], want
    monkeypatch.setattr(s.app.views, "report", lambda run_id: {"run_id": run_id, "lane": {"key": "majors"}})
    r = await s.call("POST", "/api/comment", data=_form("x", "majors-1"))      # GOLD's research would answer it
    assert r.status == 400 and "GOLD の研究だけ" in r.json["error"]
    assert (await s.call("POST", "/api/comment", json={"text": "x"})).status == 400
    att = s.root / "reports" / "fx_gold" / "comments" / "att"
    assert len(comments.open_comments(s.root)) == n and not list(att.glob("app-*"))
