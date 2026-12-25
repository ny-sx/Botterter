"""What keeps the GOLD real account from trading, in words for the human (2026-12-24, its own module since 2026-12-25):
the states of the panel and of the GOLD app's live screen, what 再開 would lift, and what still holds the account after
another operation. Everything reads: the EA's status file, the files it obeys and the settings of a `snapshot`
(gold_panel.py)."""
from __future__ import annotations

import re
import time
from datetime import datetime

from ..fx.gold import control as C
from ..fx.gold import live as L
from ..fx.gold.settings import common_files

STOP_JA = {"peak_dd": "残高の最高値からの下落が上限を超えました", "week_loss": "今週の損失が上限を超えました",
           "month_loss": "今月の損失が上限を超えました", "account_stop": "残高が開始時からの下限を割りました"}
PAUSED, STOPPED_ALL, RESTING = "新規だけの停止", "PC 側の全体停止", "休み: "       # how `held` names them
UNREAD = ("ℹ", "指標カレンダーは、市場が開いたときに EA が読みます")                 # it holds nothing


def num(s: dict | None, key: str) -> float:
    try:
        return float((s or {}).get(key) or 0)
    except ValueError:
        return 0.0


def halt_ja(g: dict, reason: str) -> str:
    """The live host's halt reason (Framework.mqh Halt) in Japanese, with its figures and the time in JST."""
    m = re.match(r"(\w+): (.*?)(?: at (\d{4}\.\d\d\.\d\d \d\d:\d\d:\d\d))?$", reason)
    if not m or m[1] not in STOP_JA:
        return reason
    fig = re.search(r"(-?[\d.]+) this (?:week|month) \((-?[\d.]+)%", m[2])
    dd = re.search(r"is ([\d.]+)% below the balance peak ([\d.]+)", m[2])
    low = re.search(r"equity ([\d.]+) < ([\d.]+)% of the start balance ([\d.]+)", m[2])
    extra = (f"{float(fig[1]):+,.0f} 円、{float(fig[2]):+.1f}%" if fig else
             f"最高値 {float(dd[2]):,.0f} 円から -{float(dd[1]):.1f}%" if dd else
             f"{float(low[1]):,.0f} 円、開始時 {float(low[3]):,.0f} 円の {float(low[2]):.0f}% 未満" if low else m[2])
    when = ""
    if m[3]:
        srv = (datetime.strptime(m[3], "%Y.%m.%d %H:%M:%S") - datetime(1970, 1, 1)).total_seconds()
        when = f"、{C.jst_text(g, srv)}"
    return f"{STOP_JA[m[1]]}（{extra}{when}）"


def day_stop(g: dict, s: dict | None) -> float | None:
    """Until when (UTC s) the day's loss limit keeps the EA from trading: the server's next day, by the EA's own clock,
    which stands still in a closed market (Framework.mqh NewDay). None: it does not."""
    if s is None or s.get("day_halted") != "1":
        return None
    return C.next_day_utc_s(g, C.utc_of(g, num(s, "server_time")))


def unread_at_rest(snap: dict) -> bool:
    """The EA reads the calendar at a tick: one started in a closed market says news_ok=0 until the market opens, and
    that is no fault (2026-12-25, a new build at the weekend)."""
    s = snap["status"]
    return s.get("news_ok") == "0" and s.get("connected") == "1" and C.quiet(snap["g"], s, num(s, "ts_utc"))


def stopped(snap: dict) -> bool:
    """Until a human says 再開: every position is closed and nothing is bought."""
    return bool(snap["kill"] or snap["kill_all"] or snap["halts"])


def _positions_at_rest(snap: dict, end_utc_s: float) -> str:
    if not snap["fresh"]:
        return "EA が応答しないので、効いているかは分かりません"
    n = C.position_count(snap["status"])
    if not n:
        return "建玉なし・新規なし"
    if not C.able(snap["status"]):
        return f"建玉 {n} 件をまだ閉じられません・新規なし"
    if not snap["closed"]:
        return f"建玉 {n} 件を閉じています・新規なし"
    if snap["opens"] is not None and end_utc_s <= snap["opens"]:
        return f"市場が開く前に終わるので、建玉 {n} 件はそのまま残ります"
    return f"建玉 {n} 件は市場が開いたら閉じます・新規なし"


def states(snap: dict) -> list[tuple[str, str]]:
    """What holds trading now, the most serious first: (icon, text). Empty = it trades."""
    g, s, now, ctl, fresh = snap["g"], snap["status"], snap["now"], snap["control"], snap["fresh"]
    now_srv, age = C.server_now(g, now), snap["age_min"]
    out = []
    if snap["kill"]:
        out.append(("🛑", "**全停止中**（「再開」を押すまで取引しません）"))
    out += [("⛔", f"**自動停止中**: {halt_ja(g, h['reason'])}") for h in snap["halts"]]
    if snap["kill_all"]:
        out.append(("🛑", "**PC 側の全体停止が入っています**（フォワードのデモも停止。「再開」で解除できます）"))
    if s is None:
        out.append(("⚠", "**本番の EA が動いていません**（状態ファイルがありません）"))
    elif not fresh:
        out.append(("⚠", f"**本番の EA から {age:.0f} 分応答がありません**。下の数字はそのときのものです"))
    else:
        if s.get("connected") != "1":
            out.append(("⚠", "**MT5 が XM のサーバーにつながっていません**。つながるまで、EA は新規も決済もできません。建玉の"
                             "損切りと利確は XM のサーバーで効いています"))
        if s.get("terminal_trade_allowed") != "1" or s.get("ea_trade_allowed") != "1":
            out.append(("⚠", "**MT5 の自動売買がオフです**。EA は注文も決済も出せず、「全停止」でも建玉を閉じられません。閉じるときは"
                             "スマホの MT5 アプリを使ってください（損切りと利確は XM のサーバーで効いています）"))
        if snap["load"] == "failed":
            out.append(("⚠", "**新しいビルドをまだ読み込んでいません**。前のビルドのまま動いています（建玉も見ています）。"
                             "「MT5 を再起動」で読み込みます"))
        if int(s.get("control") or 0) < ctl["id"]:
            out.append(("⚠", "いちばん新しい操作が、まだ EA に届いていません"))
        if s.get("trade_mode") == "demo" and not snap["rehearsal"]:
            out.append(("ℹ", "デモ口座で動いています"))
        if s.get("build", "").startswith("rehearse-") and s.get("trade_mode") == "real":
            out.append(("⚠", "リハーサル用のビルドなので、本番口座では何もしません"))
        if s.get("news_ok") == "0":
            out.append(UNREAD if unread_at_rest(snap) else ("⚠", "指標カレンダーを読めないので、新規を止めています"))
        if s.get("price_ok") == "0":
            out.append(("⚠", "損失額を円に換算できない（ドル円のレートが無い）ので、新規を見送っています"))
        until, n = day_stop(g, s), C.position_count(s)
        if until is not None:
            out.append(("⏸", "**1 日の損失の上限に達しました**。EA が建玉をすべて閉じ、"
                             + (f"新規を {C.jst_day_text(until)} まで止めています" if until > now
                                else "新規を止めています。市場が開くと、新規も再開します")
                             + (f"（まだ閉じられていない建玉が {n} 件あります）" if n else "")))
    resting = C.running(ctl, now_srv)
    if resting:                             # rests that touch each other are one
        end, what = C.chain_end(ctl["windows"], now_srv), "、".join(w["name"] or "時刻指定" for w in resting)
        out.append(("💤", f"**{C.jst_text(g, end)} まで休み**（{what}。{_positions_at_rest(snap, C.utc_of(g, end))}）"))
    if ctl["pause"]:
        closing = stopped(snap) or resting or fresh and "1" in (s.get("day_halted"), s.get("news_window"))
        out.append(("⏸", "**新規だけ停止中**" + ("" if closing else "（いまの建玉は続けます）")))
    if fresh and s.get("news_window") == "1":                   # the EA names the next end, the windows may overlap
        end = max(C.utc_of(g, num(s, "next_news_to")), C.chain_end(snap["releases"], now) or 0)
        out.append(("⏳", f"指標の時間帯なので、{C.jst_text(g, C.server_now(g, end))} まで休みます"
                         f"（{_positions_at_rest(snap, end)}）"))
    if fresh and not int(num(s, "modules")):
        out.append(("ℹ", "本番で動く戦略は、まだありません"))
    elif fresh and num(s, "balance") <= 0:
        out.append(("ℹ", "入金を待っています"))
    return out


def window_text(g: dict, w: dict) -> str:
    a, b = C.jst_text(g, w["from"]), C.jst_text(g, w["to"])
    return f"{a}〜{b[-5:] if a.split()[0] == b.split()[0] else b}" + (f" {w['name']}" if w["name"] else "")


def held(g: dict, now_s: float | None = None) -> list[str]:
    """What 再開 would lift."""
    ctl, out = C.read_control(g), []
    if L.live_kill_path(g).exists():
        out.append("全停止")
    if (common_files(g) / C.KILL_ALL_FILE).exists():
        out.append(STOPPED_ALL)
    out += ["自動停止: " + halt_ja(g, h["reason"]) for h in L.halts(g)]
    if ctl["pause"]:
        out.append(PAUSED)
    return out + [RESTING + window_text(g, w) for w in C.running(ctl, C.server_now(g, now_s))]


def _by_itself(g: dict) -> list[str]:
    """What holds the account for a time and no button lifts: the day's loss limit, a release window."""
    s, now, out = L.live_status(g), time.time(), []
    until = day_stop(g, s)
    if until is not None and until > now:
        out.append(f"1 日の損失の上限（{C.jst_day_text(until)} まで）")
    if s is not None and s.get("news_window") == "1" and C.utc_of(g, num(s, "next_news_to")) > now:
        out.append("指標の時間帯の休み")
    return out


def remaining(g: dict, *lifted: str) -> list[str]:
    """What goes on holding the account when these of `held` are lifted."""
    return [x for x in held(g) if x not in lifted] + _by_itself(g)


def still_held(g: dict, *lifted: str) -> str:
    """The same as the end of a text; "" = it trades."""
    left = remaining(g, *lifted)
    return f"ただし、まだ取引しません。残っている停止: {'、'.join(left)}。" if left else ""


def nothing_to_lift(g: dict) -> str:
    """The answer to 再開 when it would lift nothing."""
    on = _by_itself(g)
    if not on:
        return "GOLD 本番は止まっていません。再開するものはありません。"
    return f"「再開」で解除するものはありません。いま取引を止めているのは {'、'.join(on)} です。終わると、自動で再開します。"


def resume_question(g: dict) -> str | None:
    """The text over the 再開する button, or None when nothing is stopped."""
    what = held(g)
    if not what:
        return None
    text = "次を解除して、取引を再開します。\n" + "\n".join(
        f"・{x}{'（フォワードのデモも動き出します）' if x == STOPPED_ALL else ''}" for x in what)
    if L.live_kill_path(g).exists() or L.halts(g):
        text += "\n損失の上限（週・月・最高値・開始時）は、再開した時点から数え直します。"
    left = still_held(g, *what)
    return f"{text}\n{left}" if left else text


def after_rest(g: dict) -> str:
    """What still holds the account when its rests are over."""
    left = [x for x in held(g) if not x.startswith(RESTING)]
    if left == [PAUSED]:
        return "休みのあとも、新規の停止は続きます。「新規を再開」（Discord では「新規の停止を解除」）で始まります。"
    return f"ただし、休みのあとも、まだ取引しません。残っている停止: {'、'.join(left)}。" if left else ""
