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
DEMO, WORKER = "デモの EA", "自動処理"
NEEDS_PC = "PC での作業が要ります（スマホからはできません）。"
# the watch's key of a fault that lasts (gold_watch.json "alerted") -> what it means; the first one counts
DEMO_JA = {"fwd_stale": "応答がありません。デモでの取引が止まっています（本番とは別の MT5 です）。",
           "fwd_conn": "MT5 が XM のサーバーにつながっていません。デモでの取引が止まっています。",
           "fwd_algo": "MT5 の自動売買がオフです。デモで注文を出せません。",
           "fwd_news": "指標カレンダーを読めないので、デモの新規を止めています。",
           "fwd_price": "損失額を円に換算できないので、デモの新規を見送っています。"}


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


def restart(g: dict, who: str, root: Path | None = None, starter: Callable[[], tuple[bool, str]] = start_restart_task,
            clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep) -> str:
    """Close and start the live MT5 in the user's session, then wait until the EA writes its status again."""
    asked = clock()

    def end(ok: bool, text: str) -> str:
        C.log_op("restart", "MT5 を再起動", who, root, ok)
        return text
    ok, out = starter()
    if not ok:
        return end(False, f"⚠ MT5 を再起動できませんでした。タスク `{RESTART_TASK}` を起動できません（PC で "
                          f"`scripts\\install_gold_restart_task.ps1` を実行すると登録されます）。\n{out[-300:]}")
    while True:
        res = L.read_restart(root)
        if res and res.get("done") and float(res.get("started") or 0) >= asked - 5:
            break
        if clock() - asked > RESTART_WAIT_S:
            return end(False, "⚠ MT5 の再起動が終わりません。PC にログオンしていないと動きません（再起動のあとはログオンが必要です）。"
                              + C.PHONE)
        sleep(2.0)
    if not res.get("ok"):
        return end(False, f"⚠ MT5 を再起動できませんでした: {res.get('text', '')[:300]}\n{C.PHONE}")
    t0 = clock()
    while clock() - t0 <= LOADED_WAIT_S:
        s = L.live_status(g)
        if s is not None and num(s, "ts_utc") >= float(res["finished"]) - 5 and s.get("connected") == "1":
            return end(True, f"🔄 本番の MT5 を再起動しました。EA は動いています（建玉 {C.position_count(s)} 件）。")
        sleep(2.0)
    return end(False, "⚠ MT5 は起動しましたが、本番の EA からまだ応答がありません。数分待っても戻らなければ、ログインと "
                      f"GoldHostLive のチャートを確認してください。{C.PHONE}")
