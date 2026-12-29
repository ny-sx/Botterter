"""What the human does from the GOLD app (human decision 2026-12-25): the operations of the panel on Discord
(ops/gold_panel.py), the answers to open questions, and comments for the research.

The functions behind Discord's buttons do the work, in a thread; most of them wait up to a minute for the EA. A press
gets a receipt at once. The outcome goes to the page that asks for it, to Discord, the inbox and the devices.

- What stops the account needs one press. The stop file of 本番を全停止 is written before anything else can fail.
- What cannot be taken back is asked once more. The question is written here, and a press counts only when it brings
  back the question as it stands at that moment: nobody lifts a stop that was not on the screen.
- What lets the account trade again, and a merge, need the PIN too. After PIN_TRIES wrong ones in a row it is locked
  for PIN_LOCK_S, and Discord is told.

Who pressed is recorded as app:<device id> where Discord's buttons record discord:<user id>."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import secrets
import time
import unicodedata
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from math import ceil
from pathlib import Path

from ...agent import fixer
from ...fx.gold import comments
from ...fx.gold import control as C
from ...fx.gold import live as L
from ...fx.gold import rehearse as RH
from .. import autofix_watch as af
from .. import gold_panel as P
from .. import post_merge
from .notify import Notifier
from .text import in_app, REHEARSAL, words
from .views import Views

log = logging.getLogger(__name__)
PIN_TRIES = 5
PIN_LOCK_S = 900
SHOWN_S = 4                         # an outcome that a page fetched by then does not ring on that device
KEEP_JOBS = 50
WORKED = tuple("🛑▶⏸💤📅🗑⏹⏭✅🔄☑")   # the answers of gold_panel and autofix_watch begin so when it was done
MAX_COMMENT = 4000
MAX_IMAGES = 4
IMAGES = ((b"\x89PNG\r\n\x1a\n", ".png"), (b"\xff\xd8\xff", ".jpg"))


class Refused(Exception):
    """The answer to a request that is not granted: an HTTP status and a sentence for the human."""

    def __init__(self, status: int, text: str):
        super().__init__(text)
        self.status, self.text = status, text


@dataclass(frozen=True)
class Plan:
    """What a press would do."""
    work: Callable[[], str]
    question: str = ""              # "": done at once
    button: str = ""                # the one under the question
    pin: bool = False
    ends: bool = False              # it ends something: the button is red
    account: bool = True            # about the live account: told on every device
    ref: str | None = None          # the question of ops that it answers


def digits(x: object) -> str:
    """The digits of what was typed; Japanese keyboards also give １２３."""
    return re.sub(r"[^0-9]", "", unicodedata.normalize("NFKC", str(x or "")))


def checked_pin(x: object) -> str:
    pin = digits(x)
    if not 6 <= len(pin) <= 12:
        raise Refused(400, "暗証番号は 6〜12 桁の数字にしてください")
    if len({(int(b) - int(a)) % 10 for a, b in zip(pin, pin[1:])}) == 1:         # 111111, 123456, 987654
        raise Refused(400, "同じ数字や順番に並んだ数字は、すぐに当てられます。別の番号にしてください")
    return pin


def _scrypt(pin: str, salt: bytes) -> bytes:
    return hashlib.scrypt(pin.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)


def _event(d: dict) -> tuple[float, float, str]:
    """(start, end, name) of an event from the page: when = 2026-12-26T23:30 in Japan time, minutes before / after."""
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)T(\d\d:\d\d)", str(d.get("when") or ""))
    if not m:
        raise Refused(400, "日時を入れてください")
    name = " ".join(str(d.get("name") or "").split())[:40]
    if not name:
        raise Refused(400, "名前を入れてください")
    around = f"{digits(d.get('before'))}/{digits(d.get('after'))}"
    try:
        start, end = P.parse_event(f"{m[1]}/{m[2]}/{m[3]} {m[4]}", around)
    except ValueError as e:
        raise Refused(400, str(e)) from None
    return start, end, name


class Actions:
    def __init__(self, views: Views, notifier: Notifier, clock: Callable[[], float] = time.time,
                 to_stop: Callable[[], dict] = P.settings_to_stop):
        """clock and to_stop (the settings for 本番を全停止) are given by tests and the preview only."""
        self.views, self.notifier, self.clock, self.to_stop = views, notifier, clock, to_stop
        self.eq_busy: Callable[[float], bool] | None = None      # given by ops: a restart waits for the US stocks
        self.jobs: dict[str, dict] = {}
        self._pin_lock = asyncio.Lock()

    # ---- a press
    async def press(self, device: dict, d: dict) -> dict:
        """d: what the page sent, {op, key, ...}. A question first, for what needs one, then the receipt of the job."""
        op, who = str(d.get("op") or ""), f"app:{device['id']}"
        if op == "kill":
            asked, g = time.time(), self.to_stop()
            try:
                L.kill_live(g, True, who)                   # before anything else can fail
            except OSError:
                log.exception("gold app: the stop file was not written at once")
            return self._start(d, Plan(lambda: P.kill(g, who, asked, self.views.root)), device)
        plan = await asyncio.to_thread(self.plan, op, d, who)
        question = words(plan.question)
        if question and d.get("read") != question:
            return {"question": question, "button": plan.button, "pin": plan.pin, "ends": plan.ends,
                    "has_pin": self.has_pin()}
        if plan.pin:
            await self._check_pin(d.get("pin"), device)
        return self._start(d, plan, device)

    def plan(self, op: str, d: dict, who: str) -> Plan:
        g, root, key = self.views.settings()[1], self.views.root, str(d.get("key") or "")
        name, _, version = key.partition("@")
        match op:
            case "pause":
                return Plan(lambda: P.pause(g, True, who, root))
            case "rest" if key in P.REST:
                return Plan(lambda: P.rest(g, key, who, root))
            case "event":
                start, end, what = _event(d)
                return Plan(lambda: P.event(g, start, end, what, who, root))
            case "resume":
                question = P.resume_question(g, root)
                if question is None:
                    raise Refused(409, P.nothing_to_lift(g, root))
                return Plan(lambda: P.resume(g, who, root), question, "取引を再開する", pin=True)
            case "unpause":
                if not C.read_control(g)["pause"]:
                    raise Refused(409, "新規だけの停止は、入っていません。" + P.still_held(g, root))
                left = P.still_held(g, root, P.PAUSED)
                return Plan(lambda: P.pause(g, False, who, root),
                            f"新規の停止を解除します。{left}" if left else "新規エントリーを再開します。",
                            "新規の停止を解除する" if left else "新規を再開する", pin=True)
            case "cancel":
                w = next((w for w in C.read_control(g)["windows"] if f"{w['from']}-{w['to']}" == key), None)
                if w is None:
                    raise Refused(409, "その予定は、もうありません。")
                on, left = w["from"] <= C.server_now(g), P.still_held(g, root, P.RESTING + P.window_text(g, w))
                if left:
                    then = ("いまの休みが終わります。" if on else "この時間の休みがなくなります。") + left
                elif on:
                    begins = "市場が開くと" if P.market_closed(g, root) else "すぐに"
                    then = f"いまの休みが終わり、{begins}取引できるようになります。"
                else:
                    then = "この時間も、ふだんどおり取引します。"
                return Plan(lambda: P.cancel(g, key, who, root), f"{P.window_text(g, w)} を取り消します。{then}",
                            "休みを終える" if on else "予定を取り消す", pin=True)
            case "remove":
                return Plan(lambda: P.remove(g, key, who, root), P.remove_question(key, root),
                            f"{P.from_where(root)[0]}から外す", ends=True)
            case "restart":
                early = ("いまは 1 日の損失の上限で止まっています。起動し直すと、EA が今日の損失を数え直すので、今日のうちに取引を"
                         "再開することがあります。" if P.day_limit_until(g, root) else "")
                return Plan(lambda: P.restart(g, who, root), "本番の MT5 を閉じて、起動し直します。終わるまで 2〜4 分かかり、"
                            f"その間 EA は動きません。損切りと利確は XM のサーバーに残ります。{early}", "MT5 を再起動する")
            case "restart_ops":                             # after a merge, away from the PC (human request 2026-12-25)
                store = af.AutofixStore(self.views.autofix)
                return Plan(lambda: post_merge.ask_ops_restart(store, eq_busy=self.eq_busy),
                            "アプリの本体（PC の ops）を再起動して、新しい版に切り替えます。始まってから 1 分ほど、アプリと Discord の"
                            "操作が使えません。EA と建玉には影響しません。",
                            "アプリの本体を再起動する", account=False)
            case "promote" | "skip":
                self._still_open("candidate", key)
                on = op == "promote"
                back = P.returning(key, root)
                return Plan(lambda: P.decide(g, key, on, who, root), P.promote_question(key, root)
                            if on else f"{P.version_ja(name, version)}を見送ります。デモのフォワードからも外れ、この版はもう候補に"
                            "戻りません。迷うときは、答えずに閉じておけます。"
                            + ("リハーサル中でも、本物の記録に残ります。" if RH.running(root) else ""),
                            ("本番に戻す" if back else "本番に昇格") if on else "見送る", pin=on, ends=not on, ref=f"module/{key}")
            case "merge" | "discard":
                fix = self._still_open("fix", key)["title"].removesuffix("を取り込みますか？")
                store = af.AutofixStore(self.views.autofix)
                if op == "merge":
                    return Plan(lambda: af.merge(key, who, store), f"{fix}を取り込みます。PC で動くプログラムが変わります。",
                                "取り込む", pin=True, account=False, ref=f"fix/{key}")
                return Plan(lambda: af.discard(key, who, store), f"{fix}を取り込みません。同じ修正は、もう作られません。",
                            "取り込まない", ends=True, account=False, ref=f"fix/{key}")
            case "answer":
                return Plan(self._answer(key, d, who), account=False, ref=f"decision/{key}")
        raise Refused(400, "この操作はありません")

    def _still_open(self, kind: str, key: str) -> dict:
        found = next((t for t in self.views.todo() if (t["kind"], t["key"]) == (kind, key)), None)
        if found is None:
            raise Refused(409, "この質問には、もう答えが出ています。")
        return found

    def _answer(self, key: str, d: dict, who: str) -> Callable[[], str]:
        """判断待ちへの回答: one of the options, own words, or 不要. A later answer replaces an earlier one."""
        item = self.views.decisions()["items"].get(key)
        if item is None or af.APP_DOMAINS.isdisjoint(item.get("domains") or []):
            raise Refused(404, "この質問は見つかりません")
        option, text = d.get("option"), str(d.get("text") or "").strip()
        if type(option) is int and 0 <= option < len(fixer.decision_options(item)):
            return lambda: af.pick_decision(f"{key}:{option}", who)
        if text:
            return lambda: af.close_decision(key, "resolved", who, answer=text)
        if option in ("done", "drop"):
            return lambda: af.close_decision(key, "resolved" if option == "done" else "dismissed", who)
        raise Refused(400, "答えを選ぶか、書いてください")

    # ---- the job behind it
    def _start(self, d: dict, plan: Plan, device: dict) -> dict:
        """Begin, unless the very same is being done already (a second tap)."""
        same = json.dumps({k: v for k, v in d.items() if k not in ("read", "pin")}, sort_keys=True)
        job = next((j for j in self.jobs.values() if j["same"] == same and not j["done"]), None)
        if job is None:
            job = {"id": secrets.token_hex(8), "same": same, "done": False, "ok": None, "text": "",
                   "shown": asyncio.Event()}
            self.jobs = {**dict([*self.jobs.items()][1 - KEEP_JOBS:]), job["id"]: job}
            self.notifier.spawn(self._work(job, plan, device))
        return {"id": job["id"]}

    async def _work(self, job: dict, plan: Plan, device: dict) -> None:
        text = await asyncio.to_thread(P.attempt, plan.work, account=plan.account and not plan.ref)
        ok = text.startswith(WORKED)
        if plan.account and not plan.ref and RH.running(self.views.root):     # ref: 昇格 / 見送る, in the real books
            text = REHEARSAL + text
        job.update(done=True, ok=ok, text=in_app(text, ours=True))
        if plan.ref and job["ok"]:
            self.notifier.store.answered(plan.ref)
        with suppress(TimeoutError):
            await asyncio.wait_for(job["shown"].wait(), SHOWN_S)
        await self.notifier.done(text, device, plan.account, job["shown"].is_set(), ok, plan.ref)

    def outcome(self, job_id: str) -> dict:
        job = self.jobs.get(job_id)
        if job is None:                                     # ops was restarted meanwhile
            raise Refused(404, "結果は、お知らせか本番の画面で確かめてください")
        if job["done"]:
            job["shown"].set()
        return {"done": job["done"], "ok": job["ok"], "text": job["text"]}

    # ---- the PIN
    def has_pin(self) -> bool:
        return self.notifier.store.meta("pin") is not None

    def set_pin(self, pin: str) -> None:
        salt = secrets.token_bytes(16)
        self.notifier.store.set_meta("pin", f"{salt.hex()}:{_scrypt(pin, salt).hex()}")
        self.notifier.store.set_meta("pin_tries", "[0, 0]")

    async def _check_pin(self, typed: object, device: dict) -> None:
        store = self.notifier.store
        async with self._pin_lock:                          # one at a time: every try counts
            kept = store.meta("pin")
            if kept is None:
                raise Refused(403, "暗証番号がまだありません。設定の画面で決めてください。")
            tries, until = json.loads(store.meta("pin_tries") or "[0, 0]")
            if self.clock() < until:
                raise Refused(403, f"暗証番号が続けて違ったので、あと {ceil((until - self.clock()) / 60)} 分は使えません。"
                                   "急ぐときは、Discord の操作パネルを使ってください。")
            salt, want = (bytes.fromhex(x) for x in kept.split(":"))
            if secrets.compare_digest(await asyncio.to_thread(_scrypt, digits(typed), salt), want):
                store.set_meta("pin_tries", "[0, 0]")
                return
            tries += 1
            locked = tries >= PIN_TRIES
            store.set_meta("pin_tries", json.dumps([0, self.clock() + PIN_LOCK_S] if locked else [tries, 0]))
        if not locked:
            raise Refused(403, f"暗証番号が違います（あと {PIN_TRIES - tries} 回で、{PIN_LOCK_S // 60} 分間使えなくなります）")
        await self.notifier.tell(f"⚠ GOLD アプリの端末「{device['name']}」で、暗証番号が {PIN_TRIES} 回続けて違いました。"
                                 f"{PIN_LOCK_S // 60} 分間使えなくしています。自分でなければ、アプリの設定の「登録した端末」で解除するか、"
                                 "Discord で `/gold_app` を `remove_all: True` で実行してください（すべての端末を解除します）。")
        raise Refused(403, f"暗証番号が違います。{PIN_LOCK_S // 60} 分間使えなくしました。")

    # ---- comments
    def comment(self, device: dict, text: str, run_id: str, images: list[bytes]) -> None:
        """For the next research run, which must answer it; run_id: the 日報 it is about ("": none)."""
        text = text.replace("\r\n", "\n").strip()          # a form sends its line breaks so
        if not text and not images:
            raise Refused(400, "コメントを書いてください")
        if len(text) > MAX_COMMENT or len(images) > MAX_IMAGES:
            raise Refused(400, f"コメントは {MAX_COMMENT:,} 文字、画像は {MAX_IMAGES} 枚までです")
        about = self.views.report(run_id) if run_id else None
        if run_id and about is None:
            raise Refused(404, "この日報は見つかりません")
        if about and about["lane"]:                         # only GOLD's research reads and answers comments
            raise Refused(400, "コメントを読むのは、GOLD の研究だけです")
        kinds = [next((ext for magic, ext in IMAGES if b.startswith(magic)), None) for b in images]
        if None in kinds:
            raise Refused(400, "画像は PNG か JPEG だけ送れます")
        message, saved = f"app-{secrets.token_hex(12)}", []
        for i, (b, ext) in enumerate(zip(images, kinds)):
            p: Path = comments.attachment_path(message, i, f"image{ext}", self.views.root)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(b)
            saved.append(p.relative_to(self.views.base).as_posix())
        comments.ingest(message, "app", f"app:{device['id']}", f"{device['name']}（アプリ）", text, attachments=saved,
                        root=self.views.root, run_id=run_id or None)
