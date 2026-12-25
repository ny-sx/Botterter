"""What is wrong with the machines of the GOLD lane and what helps, for a human who has only the phone (human decision
2026-12-25): why the live EA does not answer and what that means for the positions, how the demo's EA and the worker are
doing, which no screen shows by itself, and MT5 を再起動.

What holds trading is gold_holds.states; the alerts are those of gold_watch.py. The terminal lives in the user's
session, the ops service does not: a restart starts the on-demand task botterter-gold-live-restart
(scripts/install_gold_restart_task.ps1, `botterter fx gold restart-live`)."""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from pathlib import Path

from ..fx.gold import control as C
from ..fx.gold import live as L
from ..fx.gold.settings import paths
from .gold_holds import num
from .gold_watch import silence

RESTART_TASK = "botterter-gold-live-restart"
RESTART_WAIT_S = 240             # closing the terminal may take 90 s, three starts 100 s
LOADED_WAIT_S = 90
DEMO, WORKER = "フォワードの EA", "自動処理"      # not デモの EA: in a rehearsal the live one trades on a demo account, too
NEEDS_PC = "PC での作業が要ります（スマホからはできません）。"
AGAIN = "もう一度「MT5 を再起動」を押してください。"
# the watch's key of a fault that lasts (gold_watch.json "alerted") -> what it means; the first one counts
DEMO_JA = {"fwd_stale": "応答がありません。フォワードの取引が止まっています（本番とは別の MT5 です）。",
           "fwd_conn": "MT5 が XM のサーバーにつながっていません。フォワードの取引が止まっています。",
           "fwd_algo": "MT5 の自動売買がオフです。フォワードの注文を出せません。",
           "fwd_news": "指標カレンダーを読めないので、フォワードの新規を止めています。",
           "fwd_price": "損失額を円に換算できないので、フォワードの新規を見送っています。"}


def _silent(snap: dict) -> bool:
    """The live EA was set up and says nothing."""
    return not snap["fresh"] and L.live_terminal(snap["g"]) is not None


def why(snap: dict) -> str | None:
    """Why the live EA does not answer and what that means for the positions; None: it does, or there is none yet."""
    if not _silent(snap):
        return None
    text, logged_on = silence(snap["status"], snap["now"])
    if logged_on is False:                  # it speaks of the positions itself
        return text + NEEDS_PC
    return f"{text}{C.AT_XM}EA の判断での決済（指標前など）は動きません。「MT5 を再起動」で戻せます。"


def restart_helps(snap: dict) -> bool:
    """「MT5 を再起動」 can mend it: the EA is silent and somebody is, or may be, logged on; or it runs an old build."""
    if snap["fresh"]:
        return snap["load"] == "failed"
    return _silent(snap) and silence(snap["status"], snap["now"])[1] is not False


def lanes(root: Path | None = None) -> list[dict]:
    """The demo's EA (once there is one) and the worker, as the watch found them at its last look (every 2 minutes):
    {name, word: OK / NG / 不明, text: what is wrong}."""
    p = paths(root)
    try:
        told = set(json.loads((p.root / "state" / "gold_watch.json").read_text(encoding="utf-8"))["alerted"])
    except (OSError, ValueError, KeyError, TypeError):
        told = None

    def lane(name: str, runs: bool, fault: str | None) -> dict:
        if told is None or not runs:
            return {"name": name, "word": "不明", "text": "見張りの記録を読めません。" if runs else "まだ一度も動いていません。"}
        return {"name": name, "word": "NG" if fault else "OK", "text": fault or ""}

    failed = sum(k.startswith("worker_failed:") for k in told or ())
    worker = ("15 分ごとの処理が動いていません。昇格や除外の組み込み、ゲート、フォワードの評価が進みません（本番の EA は動き続けます）。"
              if "worker" in (told or ()) else f"15 分ごとの処理の一部が失敗しています（{failed} 件）。" if failed else None)
    out = [lane(WORKER, (p.state / "worker_status.json").exists(), worker)]
    if (p.state / "host_fwd.json").exists():
        out.insert(0, lane(DEMO, True, next((text for k, text in DEMO_JA.items() if k in (told or ())), None)))
    return out


def start_restart_task() -> tuple[bool, str]:
    from .post_merge import _ps

    return _ps(f"$ErrorActionPreference='Stop'; Start-ScheduledTask -TaskName '{RESTART_TASK}'", timeout=60)


def details_ja(raw: str) -> str:
    """What a program said, as the last line of an answer: the human reads what helps first (2026-12-25)."""
    raw = raw.strip()[-300:]
    return f"\n詳細{'（英語）' if raw.isascii() else ''}: {raw}" if raw else ""


def restart(g: dict, who: str, root: Path | None = None, starter: Callable[[], tuple[bool, str]] = start_restart_task,
            clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep) -> str:
    """Close and start the live MT5 in the user's session, then wait until the EA writes its status again."""
    asked = clock()

    def end(ok: bool, text: str) -> str:
        C.log_op("restart", "MT5 を再起動", who, root, ok)
        return text
    nobody, logged_on = silence(L.live_status(g), asked)
    if logged_on is False:                  # the task runs in the user's session only
        return end(False, f"⚠ MT5 を再起動できません。{nobody}{NEEDS_PC}{C.PHONE}")
    ok, out = starter()
    if not ok:
        return end(False, f"⚠ MT5 を再起動できませんでした。再起動のタスクを起動できません。{AGAIN}それでもだめなら、{NEEDS_PC}"
                          f"`scripts\\install_gold_restart_task.ps1` を実行すると、タスク `{RESTART_TASK}` を登録し直せます。"
                          f"{C.AT_XM}{C.PHONE}{details_ja(out)}")
    while True:
        res = L.read_restart(root)
        if res and res.get("done") and float(res.get("started") or 0) >= asked - 5:
            break
        if clock() - asked > RESTART_WAIT_S:
            return end(False, f"⚠ MT5 の再起動が、{RESTART_WAIT_S // 60} 分待っても終わりません。{AGAIN}PC に誰もログオンしていないと、"
                              f"何度押しても動きません。{C.AT_XM}{C.PHONE}")
        sleep(2.0)
    if not res.get("ok"):
        raw = str(res.get("text", ""))
        what = ("MT5 を閉じられなかったので、再起動していません。" if "did not close" in raw else
                "MT5 が立ち上がりませんでした。" if "does not run" in raw else "MT5 を再起動できませんでした。")
        return end(False, f"⚠ {what}{AGAIN}{C.AT_XM}{C.PHONE}{details_ja(raw)}")
    t0, s = clock(), None
    while clock() - t0 <= LOADED_WAIT_S:
        s = L.live_status(g)
        if s is not None and num(s, "ts_utc") < float(res["finished"]) - 5:
            s = None                        # from before the restart
        if s is not None and C.able(s):
            return end(True, f"🔄 本番の MT5 を再起動しました。EA は動いています（建玉 {C.position_count(s)} 件）。")
        sleep(2.0)
    if s is not None and s.get("connected") == "1":
        return end(False, f"⚠ MT5 と EA は起動しましたが、自動売買がオフです。EA は注文も決済も出せません（建玉 {C.position_count(s)} 件）。"
                          f"オンに戻すには、{NEEDS_PC}{C.AT_XM}{C.PHONE}")
    if s is not None:
        return end(False, "⚠ MT5 と EA は起動しましたが、XM のサーバーにまだつながっていません。つながるまで、EA は新規も決済も"
                          f"できません。{C.AT_XM}{C.PHONE}")
    return end(False, "⚠ MT5 は起動しましたが、本番の EA からまだ応答がありません。2〜3 分待っても戻らなければ、"
                      f"{AGAIN}それでもだめなら、{NEEDS_PC}ログインと、GoldHostLive がチャートにあるかを確認してください。"
                      f"{C.AT_XM}{C.PHONE}")
