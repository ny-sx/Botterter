"""What keeps the GOLD real account from trading, in words for the human (2026-12-24, its own module since 2026-12-25):
the states of the panel and of the GOLD app's live screen, what 再開 would lift, and what still holds the account after
another operation. Everything reads: the EA's status file, the files it obeys and the settings of a `snapshot`
(gold_panel.py)."""
from __future__ import annotations

import logging
import re
import time
from contextlib import suppress
from datetime import datetime
from pathlib import Path

from ..fx.gold import control as C
from ..fx.gold import live as L
from ..fx.gold import rehearse as RH
from ..fx.gold.settings import common_files

log = logging.getLogger(__name__)
STOP_JA = {"peak_dd": "残高の最高値からの下落が上限を超えました", "week_loss": "今週の損失が上限を超えました",
           "month_loss": "今月の損失が上限を超えました", "account_stop": "残高が開始時からの下限を割りました"}
PAUSED, STOPPED_ALL, RESTING = "新規だけの停止", "PC 側の全体停止", "休み: "       # how `held` names them
UNREAD = ("ℹ", "指標カレンダーは、市場が開いたときに EA が読みます")                 # it holds nothing


def num(s: dict | None, key: str) -> float:
    try:
        return float((s or {}).get(key) or 0)
    except ValueError:
        return 0.0


def limits_now(root: Path | None = None) -> dict | None:
    """The limits for the words about the market's hours: a file that cannot be read must hold up no operation."""
    try:
        return RH.limits(root)[0]
    except Exception:                       # noqa: BLE001
        log.warning("gold: the limits were not read", exc_info=True)
        return None


def halt_ja(g: dict, reason: str) -> str:
    """The live host's halt reason (Framework.mqh Halt) in Japanese, with its figures and the time in JST."""
    if reason.startswith("halted before this start"):       # all that the EA knows after a restart, without its file
        return "MT5 を起動し直す前からの停止です"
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


def stopped_at(g: dict) -> float | None:
    """Since when (UTC s) a stop file has held the live EA; None: there is none."""
    times, files = [], [L.live_kill_path(g), common_files(g) / C.KILL_ALL_FILE]
    for p in files + [Path(h["file"]) for h in L.halts(g) if h["file"]]:
        with suppress(OSError):
            times.append(p.stat().st_mtime)
    return min(times, default=None)


def day_end(g: dict, s: dict, limits: dict | None) -> float:
    """When the day of the EA is over (UTC s). While it is stopped it begins no new one (Framework.mqh Tick): it is in
    the day on which it was stopped, whatever its clock says (2026-12-26)."""
    at = stopped_at(g) if s.get("killed") == "1" else None
    return C.day_end_utc_s(g, limits, num(s, "server_time") if at is None else C.server_now(g, at))


def day_stop(g: dict, s: dict | None, limits: dict | None, now: float) -> float | None:
    """Until when (UTC s) the day's loss limit keeps the EA from trading; None: it does not. One whose day is over goes
    with the first tick of gold: it still holds a closed market, but nothing beyond another stop."""
    if s is None or s.get("day_halted") != "1":
        return None
    end = day_end(g, s, limits)
    return None if s.get("killed") == "1" and end <= now else end


def unread_at_rest(snap: dict) -> bool:
    """The EA reads the calendar at a tick of gold. Until the market opens one that was just started has read none, and
    after a weekend what it read is too old: news_ok=0 is no fault then (2026-12-25; 2026-12-26: nor in the hour before
    the opening, when its clock already runs; 2026-12-26: nor at the weekend while XM is not connected, when only the
    trading hours tell that the market is closed)."""
    shut = snap["limits"] is not None and not C.in_hours(snap["limits"], snap["now"])
    return (snap["closed"] or shut) and snap["status"].get("news_ok") == "0"


def stopped(snap: dict) -> bool:
    """Until a human says 再開: every position is closed and nothing is bought."""
    return bool(snap["kill"] or snap["kill_all"] or snap["halts"])


def _closing(snap: dict) -> str:
    """What becomes of the positions that a stop or a rest closes ("": there are none, or the EA says nothing)."""
    n = C.position_count(snap["status"]) if snap["fresh"] else 0
    if not n:
        return ""
    if not C.able(snap["status"]):
        return f"建玉 {n} 件をまだ閉じられません"
    return f"建玉 {n} 件は市場が開いたら閉じます" if snap["closed"] else f"建玉 {n} 件を閉じています"


def _positions_at_rest(snap: dict, end_utc_s: float) -> str:
    if not snap["fresh"]:
        return "EA が応答しないので、効いているかは分かりません"
    n = C.position_count(snap["status"])
    if n and snap["closed"] and snap["opens"] is not None and end_utc_s <= snap["opens"]:
        return f"市場が開く前に終わるので、建玉 {n} 件はそのまま残ります"
    return f"{_closing(snap) or '建玉なし'}・新規なし"


def states(snap: dict) -> list[tuple[str, str]]:
    """What holds trading now, the most serious first: (icon, text). Empty = it trades."""
    g, s, now, ctl, fresh = snap["g"], snap["status"], snap["now"], snap["control"], snap["fresh"]
    now_srv, age = C.server_now(g, now), snap["age_min"]
    out, left = [], _closing(snap)          # (2026-12-26) a position that stays open under a stop is told with it
    if snap["kill"]:
        out.append(("🛑", f"**全停止中**（「再開」を押すまで取引しません{f'。{left}' if left else ''}）"))
    out += [("⛔", f"**自動停止中**: {halt_ja(g, h['reason'])}{f'。{left}' if left else ''}") for h in snap["halts"]]
    if snap["kill_all"]:
        out.append(("🛑", "**PC 側の全体停止が入っています**（フォワードのデモも停止。「再開」で解除できます"
                         f"{f'。{left}' if left else ''}）"))
    if s is None:
        out.append(("⚠", "**本番の EA が動いていません**（状態ファイルがありません）"))
    elif not fresh:
        out.append(("⚠", f"**本番の EA から {age:.0f} 分応答がありません**。下の数字はそのときのものです"))
    else:
        if s.get("connected") != "1":
            out.append(("⚠", "**MT5 が XM のサーバーにつながっていません**。つながるまで、EA は新規も決済もできません。建玉の"
                             "損切りと利確は XM のサーバーで効いています"))
        if s.get("terminal_trade_allowed") != "1" or s.get("ea_trade_allowed") != "1":
            account = "EA が取引している口座（2 つ目のデモ口座）" if snap["rehearsal"] else "本番の口座"
            out.append(("⚠", "**MT5 の自動売買がオフです**。EA は注文も決済も出せず、「全停止」でも建玉を閉じられません。閉じるときは"
                             f"スマホの MT5 アプリで{account}を開きます（損切りと利確は XM のサーバーで効いています）"))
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
        until, n = day_stop(g, s, snap["limits"], now), C.position_count(s)
        if until is not None:
            out.append(("⚠", "**1 日の損失の上限に達しました**。EA が建玉をすべて閉じ、"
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


def day_limit_until(g: dict, root: Path | None = None) -> float | None:
    """Until when (UTC s) the day's loss limit goes on holding the account; None: it does not."""
    now = time.time()
    until = day_stop(g, L.live_status(g), limits_now(root), now)
    return until if until is not None and until > now else None


def _by_itself(g: dict, root: Path | None, day: float | None = None) -> list[str]:
    """What holds the account for a time and no button lifts: the day's loss limit, a release window."""
    s, now, out = L.live_status(g), time.time(), []
    until = day_limit_until(g, root) if day is None else day
    if until:
        out.append(f"1 日の損失の上限（{C.jst_day_text(until)} まで）")
    if s is not None and s.get("news_window") == "1" and C.utc_of(g, num(s, "next_news_to")) > now:
        out.append("指標の時間帯の休み")
    return out


def remaining(g: dict, root: Path | None, *lifted: str, day: float | None = None) -> list[str]:
    """What goes on holding the account when these of `held` are lifted. day: until when the day's loss limit does (UTC
    s, 0 = it does not); None: looked up."""
    return [x for x in held(g) if x not in lifted] + _by_itself(g, root, day)


def still_held(g: dict, root: Path | None, *lifted: str, day: float | None = None) -> str:
    """The same as the end of a text; "" = it trades."""
    left = remaining(g, root, *lifted, day=day)
    return f"ただし、まだ取引しません。残っている停止: {'、'.join(left)}。" if left else ""


def nothing_to_lift(g: dict, root: Path | None = None) -> str:
    """The answer to 再開 when it would lift nothing."""
    on = _by_itself(g, root)
    if not on:
        return "GOLD 本番は止まっていません。再開するものはありません。"
    return f"「再開」で解除するものはありません。いま取引を止めているのは {'、'.join(on)} です。終わると、自動で再開します。"


def resume_question(g: dict, root: Path | None = None) -> str | None:
    """The text over the 再開する button, or None when nothing is stopped."""
    what = held(g)
    if not what:
        return None
    text = "次を解除して、取引を再開します。\n" + "\n".join(
        f"・{x}{'（フォワードのデモも動き出します）' if x == STOPPED_ALL else ''}" for x in what)
    if L.live_kill_path(g).exists() or L.halts(g):
        text += "\n損失の上限（週・月・最高値・開始時）は、再開した時点から数え直します。"
    left = still_held(g, root, *what)
    return f"{text}\n{left}" if left else text


def after_rest(g: dict, end: float, root: Path | None = None) -> str:
    """What still holds the account when its rests are over (end, UTC s)."""
    left, day = [x for x in held(g) if not x.startswith(RESTING)], day_limit_until(g, root)
    if day is not None and day > end:
        left.append(f"1 日の損失の上限（{C.jst_day_text(day)} まで）")
    if left == [PAUSED]:
        return "休みのあとも、新規の停止は続きます。「新規を再開」（Discord では「新規の停止を解除」）で始まります。"
    return f"ただし、休みのあとも、まだ取引しません。残っている停止: {'、'.join(left)}。" if left else ""
