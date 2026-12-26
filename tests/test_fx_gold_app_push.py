"""The GOLD app's notifications (ops/gold_app/ fan.py, notify.py, push.py, 2026-12-25): Discord gets every event
whatever happens in the app, the encryption is that of RFC 8291, and a notification that does not get through is told
once."""
from __future__ import annotations

import asyncio
import json
import re
import ssl
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature

from botterter.ops.gold_app import fan as FAN
from botterter.ops.gold_app import notify as N
from botterter.ops.gold_app import push as PU
from botterter.ops.gold_app.store import CATEGORIES, Store
from botterter.ops.gold_app.text import IN_APP, in_app, plain, words

NOW = 1_800_000_000.0
KEYS = {"p256dh": "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6SRpkNtoIAiw4",
        "auth": "BTBZMqHH6r4Tts7J_aSIgg"}
APPLE = {"endpoint": "https://web.push.apple.com/QGuQ-made-up", "keys": KEYS}


# ---------------------------------------------------------------- the protocol
def test_the_encryption_gives_the_example_of_rfc_8291():
    """Section 5 and appendix A: the keys, the salt and the body of the example."""
    private = int.from_bytes(PU.unb64u("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw"), "big")
    body = PU.encrypt(b"When I grow up, I want to be a watermelon", **KEYS, salt=PU.unb64u("DGv6ra1nlYgDCS1FRnbzlw"),
                      key=ec.derive_private_key(private, ec.SECP256R1()))
    assert PU.b64u(body) == ("DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6e3vCYLocInmY"
                             "WAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexS"
                             "gSxsj_Qulcy4a-fN")
    again = [PU.encrypt(b"x", **KEYS) for _ in range(2)]
    assert again[0][:16] != again[1][:16] and again[0][21:86] != again[1][21:86]          # a salt and a key per message


def test_the_senders_token_is_signed_names_nobody_and_is_reused():
    v = PU.Vapid()
    m = re.fullmatch(r"vapid t=([\w-]+)\.([\w-]+)\.([\w-]+), k=([\w-]+)", v.authorization(APPLE["endpoint"], NOW))
    head, claims = (json.loads(PU.unb64u(m[i])) for i in (1, 2))
    assert head == {"typ": "JWT", "alg": "ES256"} and claims["aud"] == "https://web.push.apple.com"
    assert claims["sub"] == "mailto:webpush@example.com" and 0 < claims["exp"] - NOW <= 86400
    sig = PU.unb64u(m[3])
    v.key.public_key().verify(encode_dss_signature(*(int.from_bytes(x, "big") for x in (sig[:32], sig[32:]))),
                              f"{m[1]}.{m[2]}".encode(), ec.ECDSA(hashes.SHA256()))
    assert m[4] == v.public == PU.Vapid(v.pem()).public                  # the kept key is the same one after a restart
    assert v.authorization(APPLE["endpoint"], NOW + 3600) == m[0]        # Apple: not a new token for each message
    assert v.authorization(APPLE["endpoint"], NOW + 8 * 3600) != m[0]
    assert v.authorization("https://fcm.googleapis.com/fcm/send/x", NOW) != m[0]


@pytest.mark.parametrize("sub", [
    None, "x", {}, {"endpoint": APPLE["endpoint"]}, {**APPLE, "keys": {"p256dh": "AAAA", "auth": KEYS["auth"]}},
    {**APPLE, "keys": {**KEYS, "auth": "AAAA"}}, {**APPLE, "keys": {**KEYS, "p256dh": PU.b64u(b"\x04" + bytes(64))}},
    {**APPLE, "endpoint": "http://web.push.apple.com/x"}, {**APPLE, "endpoint": "https://web.push.apple.com:8443/x"},
    {**APPLE, "endpoint": "https://example.com/web.push.apple.com"},
    {**APPLE, "endpoint": "https://web.push.apple.com.example.com/x"}, {**APPLE, "endpoint": "https://127.0.0.1/x"}])
def test_only_the_browsers_push_services_are_ever_called(sub):
    assert PU.valid_subscription(sub) is None


def test_a_subscription_of_each_browser_is_taken():
    for host in ("web.push.apple.com", "fcm.googleapis.com", "wns2-ln2p.notify.windows.com",
                 "updates.push.services.mozilla.com"):
        sub = {"endpoint": f"https://{host}/abc", "keys": KEYS, "expirationTime": None}
        assert PU.valid_subscription(sub) == {"endpoint": f"https://{host}/abc", "keys": KEYS}


def test_the_message_is_declarative_plain_and_small_enough():
    text = "🚦 **GOLD ゲート** `gold_x`\n-# 小さい字\n\n\n> 引用\n" + "あ" * 3000
    raw = PU.payload("ゲートの結果", text, "https://pc.example.ts.net/#/inbox/7", 3)
    d = json.loads(raw)
    assert d["web_push"] == 8030 and set(d) == {"web_push", "notification", "app_badge"}
    n = d["notification"]
    assert (n["title"], n["navigate"]) == ("ゲートの結果", "https://pc.example.ts.net/#/inbox/7")
    assert d["app_badge"] == n["app_badge"] == "3"                       # iOS 26 reads the outer one, iOS 18 the other
    assert n["body"].startswith("GOLD ゲート gold_x\n小さい字\n引用\nあ") and n["body"].endswith("…")
    assert len(PU.encrypt(raw, **KEYS)) <= 4096                          # Apple takes 4 KB


def test_only_the_first_sign_goes_and_a_list_still_says_what_failed():
    """A gate's conditions (gold_report.gate_text): the app strips pictures, and the sign alone says what failed."""
    post = ("❌ **GOLD ゲート** 不合格\n✅ 取引の回数\n❌ 最終確認期間\n- ✖️ 直近の窓\n☑️ 記録\n⭕ ログ\n> ✔ 引用\n⚠ 参考: 値動き\n"
            "表 | ✅ | ❌")
    assert words(post) == ("**GOLD ゲート** 不合格\n✓ 取引の回数\n✗ 最終確認期間\n- ✗ 直近の窓\n✓ 記録\n○ ログ\n> ✓ 引用\n参考: 値動き\n"
                           "表 | ✓ | ✗")
    assert plain(post).splitlines()[:3] == ["GOLD ゲート 不合格", "✓ 取引の回数", "✗ 最終確認期間"]
    assert words("- ✅ 1 行だけ") == "- 1 行だけ" and words("🧪 リハーサル: ⚠ 本番の EA") == "リハーサル: 本番の EA"


@pytest.mark.parametrize("post,shown", [
    ("push に失敗しました。\n```error\nfatal: no route```", "push に失敗しました。\nerror\nfatal: no route"),
    ("変更: ```失敗したテスト\n1 failed```\n`gold_x` を **確認**", "変更: 失敗したテスト\n1 failed\ngold_x を 確認"),
    ("理由:\n```\nHTTP 500\n```\nもう一度押してください", "理由:\nHTTP 500\nもう一度押してください")])
def test_a_fence_takes_no_line_of_the_text_with_it(post, shown):
    assert plain(post) == shown


def test_the_push_services_certificates_are_checked_and_known():
    """Apple's push server hangs on a root that Windows does not bring along: 2026-12-25, the first try on a phone."""
    ctx = PU.trusted()
    assert ctx.verify_mode is ssl.CERT_REQUIRED and ctx.check_hostname
    roots = {v for c in ctx.get_ca_certs() for part in c["subject"] for k, v in part if k == "commonName"}
    assert "COMODO ECC Certification Authority" in roots


async def test_what_is_sent_to_the_push_service():
    calls = []

    class Http:
        def post(self, url, **kw):
            calls.append((url, kw))
            return Answer(201)
    assert await PU.send(Http(), APPLE, b"{}", PU.Vapid(), True) == (201, "")
    url, kw = calls[0]
    assert url == APPLE["endpoint"] and kw["allow_redirects"] is False and kw["ssl"] is PU.trusted()
    h = kw["headers"]
    assert (h["Content-Encoding"], h["Urgency"], h["TTL"]) == ("aes128gcm", "high", "86400")
    assert h["Authorization"].startswith("vapid t=")
    assert b"{}" not in kw["data"] and len(kw["data"]) == 86 + 2 + 1 + 16


class Answer:
    def __init__(self, status: int, text: str = ""):
        self.status, self._text = status, text

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def text(self):
        return self._text


# ---------------------------------------------------------------- the two readers of ops' events
async def _fan(events: list[dict], take) -> list[dict]:
    q, bot = asyncio.Queue(), asyncio.Queue()
    for e in events:
        q.put_nowait(e)
    task = asyncio.create_task(FAN.fan(q, bot, take))
    out = [await asyncio.wait_for(bot.get(), 2) for _ in events]
    await asyncio.sleep(0)
    task.cancel()
    return out


async def test_discord_gets_every_event_first_and_unchanged_whatever_the_app_does():
    events = [{"kind": "gold_live", "domain": "gold", "text": "1"}, {"kind": "alert", "text": "HL"},
              {"kind": "alert", "domain": "equity", "text": "eq"}, {"kind": "gate", "domain": "gold", "text": "2"}]
    seen = []

    async def broken(ev):
        seen.append(ev["text"])
        raise RuntimeError("the app is broken")
    assert await _fan(events, broken) == events
    assert seen == ["1", "2"]                                            # and the other domains never reach the app


def test_every_kind_of_gold_event_has_its_place():
    src = Path(FAN.__file__).parents[1]
    kinds = set()
    for f in ("gold_watch.py", "autofix_watch.py", "gold_panel.py", "app.py"):
        kinds |= set(re.findall(r'kind(?:"\s*:|=)\s*"(\w+)"', (src / f).read_text(encoding="utf-8")))
    kinds |= {"daily"}                                                   # the default of GoldWatch.emit
    assert {"gold_live", "gold_candidate", "gold_result", "gate", "backtest", "strategy", "forward", "alert"} <= kinds
    assert kinds - set(FAN.CATEGORY) <= {"gold"}, "an event of a new kind would be filed as アプリ・故障"
    assert set(FAN.CATEGORY.values()) == {k for k, _, _ in CATEGORIES}


@pytest.mark.parametrize("ev,category,ref", [
    ({"kind": "gold_candidate", "strategy": "gold_a@v1"}, "todo", "module/gold_a@v1"),
    ({"kind": "gold_live", "strategy": "gold_a@v1", "view": "trial"}, "live", "module/gold_a@v1"),
    ({"kind": "gold_live", "strategy": "live", "view": "halt"}, "live", None),
    ({"kind": "gold_live"}, "live", None),
    ({"kind": "daily", "run_id": "20261225-040000"}, "research", "report/20261225-040000"),
    ({"kind": "daily", "ref": "module/gold_a@v1"}, "research", "module/gold_a@v1"),
    ({"kind": "backtest", "ref": "test/9"}, "test", "test/9"),
    ({"kind": "decision", "strategy": "gold-q"}, "todo", "decision/gold-q"),
    ({"kind": "autofix", "strategy": "gold-1"}, "todo", "fix/gold-1"),
    ({"kind": "autofix"}, "research", None),                             # "pushed": nothing to answer
    ({"kind": "autofix", "category": "fault", "quiet": True}, "fault", None),
    ({"kind": "alert", "ref": "page/forward"}, "fault", "page/forward"),
    ({"kind": "something new"}, "fault", None)])
def test_what_an_event_is_about(ev, category, ref):
    d = FAN.describe({**ev, "domain": "gold", "text": " x \n"})
    assert (d["category"], d["ref"], d["text"]) == (category, ref, "x")


def test_a_post_names_what_is_there_in_the_app():
    """The buttons and the reply that a text names are those of Discord. The phrases are taken from the sources: when
    one is worded anew there, this says so."""
    ops = Path(FAN.__file__).parents[1]
    src = "".join((ops / f).read_text(encoding="utf-8") for f in ("autofix_watch.py", "gold_watch.py", "gold_panel.py"))
    for there, here in IN_APP:
        assert there in src, there
        text = FAN.describe({"kind": "daily", "domain": "gold", "text": f"⚠ x\n{there}。"})["text"]
        assert text == f"⚠ x\n{here}。"


# ---------------------------------------------------------------- notifications
@pytest.fixture
def world(tmp_path, monkeypatch):
    """A notifier with one phone (notified) and one PC (registered, notifications off), and a push service that gives
    the answers in w.answers, then 201."""
    w = SimpleNamespace(now=NOW, sent=[], answers=[], waits=[], say=asyncio.Queue())
    w.n = N.Notifier(w.say, tmp_path / "app.sqlite", lambda: w.now)

    async def send(http, sub, message, vapid, urgent):
        w.sent.append((sub["endpoint"], json.loads(message)["notification"], urgent))
        a = w.answers.pop(0) if w.answers else (201, "")
        if isinstance(a, Exception):
            raise a
        return a

    async def sleep(s):
        w.waits.append(s)
    monkeypatch.setattr(N, "send", send)
    monkeypatch.setattr(N, "asyncio", SimpleNamespace(sleep=sleep, Queue=asyncio.Queue,
                                                      create_task=asyncio.create_task))
    for name, phone in (("iPhone", True), ("PC", False)):
        w.n.store.add_device(name, phone, NOW)
    w.phone = w.n.store.devices()[0]["id"]
    w.n.store.set_push(w.phone, APPLE, "https://pc.example.ts.net")
    return w


def _said(w) -> list[str]:
    out = []
    while not w.say.empty():
        ev = w.say.get_nowait()
        assert (ev["kind"], ev["domain"]) == ("gold_live", "gold")      # the live alerts' channel: it stays on Discord
        out.append(ev["text"])
    return out


async def _deliver(w, text="🛑 止まりました", category="live"):
    item = w.n.store.add(category, text, now_s=w.now)
    return await w.n.deliver(None, w.n.store.devices()[0], {"id": item, "category": category, "text": text})


async def test_an_event_goes_to_the_inbox_and_to_the_devices_that_want_it(world):
    w = world
    run = asyncio.create_task(w.n.run())
    await w.n.take({"kind": "gold_live", "domain": "gold", "text": "⛔ **止まりました**", "strategy": "live", "view": "halt"})
    await w.n.take({"kind": "backtest", "domain": "gold", "text": "🧪 テスト", "ref": "test/3"})      # off at first
    for _ in range(200):
        await asyncio.sleep(0.005)
        if w.sent and w.n.idle():
            break
    run.cancel()
    (to, note, urgent), = w.sent
    assert to == APPLE["endpoint"] and urgent and note["title"] == "本番の警報" and note["body"] == "止まりました"
    assert note["navigate"] == "https://pc.example.ts.net/#/inbox/1" and note["app_badge"] == "1"
    assert [(x["category"], x["ref"]) for x in w.n.store.inbox()] == [("test", "test/3"), ("live", None)]
    assert not _said(w)


@pytest.mark.parametrize("text,title", [
    ("⛔ GOLD 本番が自動停止しました", "本番の警報"), ("🛑 GOLD 本番を全停止しました", "本番の警報"),
    ("⚠ GOLD 本番の EA の応答がありません", "本番の警報"), ("🧪 リハーサル: ⚠ GOLD 本番の MT5 がサーバーに接続していません", "本番の警報"),
    ("✅ GOLD 本番の EA が戻りました", "本番のお知らせ"), ("🧪 リハーサル: ✅ GOLD 本番の EA が戻りました", "本番のお知らせ"),
    ("▶ GOLD 本番を再開しました", "本番のお知らせ"), ("💤 GOLD 本番の建玉を閉じ、休みます", "本番のお知らせ"),
    ("GOLD 本番は止まっていません", "本番のお知らせ")])
async def test_good_news_does_not_ring_as_an_alarm(world, text, title):
    """Until 2026-12-25 the end of a fault was titled 本番の警報 like its beginning."""
    await _deliver(world, text)
    assert world.sent[0][1]["title"] == title and world.sent[0][2]                    # and it still arrives at once


@pytest.mark.parametrize("text, category, title", [
    ("⚠ GOLD の自動処理（ワーカー）が 75 分動いていません", "fault", "アプリ・故障"),
    ("🚫 GOLD `gold_a` は無効になりました", "fault", "アプリ・故障"),
    ("✅ GOLD の自動処理（ワーカー）が、また動いています", "fault", "お知らせ"),
    ("ℹ GOLD のデモ用の MT5 が動いていなかったので、ワーカーが起動しました", "fault", "お知らせ"),
    ("🔄 ops の再起動を受け付けました", "fault", "お知らせ"),
    ("✅ 合格", "gate", "ゲートの結果")])
async def test_the_end_of_a_fault_is_not_titled_as_one(world, text, category, title):
    await _deliver(world, text, category)
    assert world.sent[0][1]["title"] == title


def test_the_live_account_has_one_switch_for_both_titles():
    assert next(n for k, n, _ in CATEGORIES if k == "live") == "本番の警報・動き"       # one switch in the settings for both


async def test_what_worked_after_a_merge_is_kept_but_does_not_ring(world):
    w = world
    await w.n.take({"kind": "autofix", "domain": "gold", "text": "⬆ push しました", "category": "fault", "quiet": True})
    assert w.n.store.inbox()[0]["category"] == "fault" and w.n.outbox.empty()


@pytest.mark.parametrize("account,ok,ref,category,rings", [
    (True, True, None, "live", True), (True, False, None, "live", True),
    (False, True, "decision/gold-q", "research", False), (False, False, "decision/gold-q", "fault", True),
    (False, True, "fix/gold-1", "fault", False), (False, False, "fix/gold-1", "fault", True),
    (False, True, None, "fault", False)])
async def test_a_press_that_did_not_work_rings_elsewhere(world, account, ok, ref, category, rings):
    """A merge that failed was silent when the page was closed by then (until 2026-12-26)."""
    w = world
    await w.n.done("x", w.n.store.devices()[0], account, True, ok, ref)
    assert w.n.store.inbox()[0]["category"] == category
    assert (None if w.n.outbox.empty() else w.n.outbox.get_nowait()["but"]) == (w.phone if rings else None)


async def test_a_post_about_the_app_leads_to_its_settings(world):
    await world.n.tell("📱 登録しました")
    assert world.n.store.inbox()[0]["ref"] == "page/settings"


async def test_the_same_alert_again_and_again_is_one_entry(world):
    """The app thins repeats like Discord does (alerts.Throttle)."""
    w = world
    for _ in range(5):
        await w.n.take({"kind": "alert", "domain": "gold", "text": "⚠ 同じ警告です"})
    assert len(w.n.store.inbox()) == 1


async def test_a_push_service_that_is_down_is_tried_again_and_told_once(world):
    w = world
    w.answers += [(503, "busy"), OSError("no route"), (201, "")]
    assert await _deliver(w) is None and w.waits == [5, 30] and not _said(w)
    for _ in range(3):
        w.answers += [(500, "down")] * 4
        assert "HTTP 500" in await _deliver(w)
    said = _said(w)
    assert len(said) == 1 and "「iPhone」に通知を送れません" in said[0] and "Discord にも届いています" in said[0]
    assert w.n.store.devices()[0]["push_error"].startswith("HTTP 500")
    assert await _deliver(w) is None and await _deliver(w) is None
    said = _said(w)
    assert len(said) == 1 and "また通知を送れるようになりました" in said[0]
    assert w.n.store.devices()[0]["push_error"] is None and w.n.store.devices()[0]["push_ok"] == NOW


async def test_a_deleted_app_is_forgotten_and_told_once(world):
    w = world
    w.answers += [(410, "Unregistered")]
    assert "HTTP 410" in await _deliver(w)
    assert w.waits == [] and w.n.store.devices()[0]["push"] is None        # no second try, and no third message there
    said = _said(w)
    assert len(said) == 1 and "通知が届かなくなりました" in said[0]
    assert [x["category"] for x in w.n.store.inbox()][0] == "fault"


async def test_a_refused_message_is_not_repeated(world):
    w = world
    w.answers += [(403, '{"reason":"BadJwtToken"}')]
    assert "BadJwtToken" in await _deliver(w) and w.waits == []
    assert w.n.store.devices()[0]["push"] == APPLE                       # the address stays: not the device's fault


async def test_a_test_notification_leaves_time_to_lock_the_phone(world):
    w = world
    w.answers += [(503, "busy")]
    w.n.send_test(w.n.store.devices()[0])
    assert not w.n.idle()
    for _ in range(200):
        await asyncio.sleep(0.005)
        if w.n.idle():
            break
    (to, note, urgent), = w.sent
    assert w.waits == [N.TEST_S] and urgent                                                # sent once, 10 s later
    assert "テスト通知" in note["body"] and note["navigate"].endswith("/#/settings")
    assert w.n.store.devices()[0]["push_error"].startswith("HTTP 503") and not w.n.store.inbox(categories=["live"])


async def test_the_outcome_of_an_address_given_up_meanwhile_says_nothing(world):
    w = world
    device = w.n.store.devices()[0]
    w.n.store.set_push(w.phone, None)
    w.answers += [(410, "")]
    assert await w.n.deliver(None, device, {"id": 1, "category": "live", "text": "x"})
    assert not _said(w)


# ---------------------------------------------------------------- the store
def test_what_is_kept_of_a_device_and_how_long_the_inbox_lives(tmp_path):
    s = Store(tmp_path / "app.sqlite")
    token = s.add_device("iPhone", True, NOW)
    assert token.encode() not in (tmp_path / "app.sqlite").read_bytes()
    d = s.device(token)
    assert d["name"] == "iPhone" and "token_hash" not in d and s.device(token + "x") is None
    assert [k for k, on in d["prefs"].items() if on] == ["live", "todo", "result", "research", "gate", "fault"]
    s.add_device("PC", False, NOW)
    assert not any(s.devices()[1]["prefs"].values())
    s.add("live", "old", now_s=NOW - 400 * 86400)
    a, b, c = (s.add(k, k, now_s=NOW) for k in ("gate", "test", "live"))
    assert [x["text"] for x in s.inbox()] == ["live", "test", "gate"]      # a year
    assert [x["id"] for x in s.inbox(before=c)] == [b, a] and [x["id"] for x in s.inbox(categories=["gate"])] == [a]
    assert [x["id"] for x in s.inbox(categories=["gate", "live"])] == [c, a]
    pc = s.devices()[1]
    assert s.unread(d) == 2 == s.unread(pc)                              # a test counts only where it is notified of
    s.set_prefs(d["id"], dict.fromkeys(d["prefs"], False))
    s.set_prefs(pc["id"], {**pc["prefs"], "test": True})
    assert [s.unread(x) for x in s.devices()] == [0, 1]
    s.mark_read(b, all_before=True)
    assert s.unread(d) == 1 and s.remove_all() == 2 and s.device(token) is None


def test_a_figure_stands_apart_from_its_unit():
    """The posts and the records write 「+0.4R」 and 「46.0分」."""
    assert words("+0.4R、46.0分、R10、3RD") == "+0.4 R、46 分、R10、3RD"


def test_the_app_has_its_own_words_where_discord_names_its_buttons():
    assert in_app("✅ 自動修正 `gold-1` を main にマージしました（`abc`）。") == "✅ 自動修正 `gold-1` を取り込みました（`abc`）。"
    assert in_app("❓ 人間の判断待ち `gold-q` [GOLD]\n何時まで許しますか？") == "❓ 何時まで許しますか？"
    assert in_app("モジュールの一覧", ours=True) == "戦略の一覧" and in_app("モジュールの一覧") == "モジュールの一覧"


async def test_an_answer_keeps_discords_words_on_discord(world):
    w = world
    await w.n.done("✅ モジュールを外しました", w.n.store.devices()[0], True, True)
    assert "モジュール" in _said(w)[-1] and w.n.store.inbox()[0]["text"] == "✅ 戦略を外しました"
