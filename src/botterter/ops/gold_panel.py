"""The operations panel of the GOLD real account on Discord (human decision 2026-12-24): what a human sees and does
while the PC is out of reach. One pinned message in the operations channel (DISCORD_CHANNEL_GOLD_OPS), rewritten every
2 minutes.

- `snapshot` / `panel_text`: what holds trading now, the account, how much it may still lose, positions, modules, the
  next releases. Read from the live host's status file, botterter's own files and the collected calendar.
- "the operations": what a button asks for. Each one writes the file the EA reads, waits until the EA's status file
  shows the effect (fx/gold/control.py wait_effect, at most 60 s) and returns the answer; without an effect it says
  what is in the way and how to close by phone. They block: `handle` runs them in a thread. No order is ever sent from
  here. `decide` (本番に昇格 / 見送り under a candidate's question) only checks and records.
- MT5 を再起動: the terminal lives in the user's session, the ops service does not. It starts the on-demand task
  botterter-gold-live-restart (scripts/install_gold_restart_task.ps1, `botterter fx gold restart-live`).
- `PanelPost`: keeps the message. An edit that changes nothing is left out (Discord limits edits of old messages), and
  a message that cannot be edited any more is replaced.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

import discord

from ..config import PROJECT_ROOT
from ..fsutil import replace_atomic
from ..fx.gold import control as C
from ..fx.gold import live as L
from ..fx.gold import rehearse as RH
from ..fx.gold import releases as R
from ..fx.gold.forward import host_trades, same_as, server_date
from ..fx.gold.gate import GoldRefused
from ..fx.gold.mql import load_pinned
from ..fx.gold.registry import GoldRegistry
from ..fx.gold.settings import common_files, load_gold_settings
from . import gold_faults
from .alerts import is_transient

log = logging.getLogger(__name__)
EVERY_S = 120                    # how often the panel is looked at
REFRESH_S = 600                  # an unchanged panel gets a new time this often
MAX_TEXT = 1900
RESTART_TASK = "botterter-gold-live-restart"
RESTART_WAIT_S = 240             # closing the terminal may take 90 s, three starts 100 s
LOADED_WAIT_S = 90
REST = {"1h": ("1 時間", 3600), "4h": ("4 時間", 4 * 3600), "day": ("翌営業日まで", None)}
STOP_JA = {"peak_dd": "残高の最高値からの下落が上限を超えました", "week_loss": "今週の損失が上限を超えました",
           "month_loss": "今月の損失が上限を超えました", "account_stop": "残高が開始時からの下限を割りました"}
PAUSED, STOPPED_ALL, RESTING = "新規だけの停止", "PC 側の全体停止", "休み: "       # how `held` names them
_DECIDING = threading.Lock()       # one decision at a time: two presses must not both pass the same check
_READ: list[dict] = []             # the last GOLD settings that could be read
KEPT_FILE = "gold_settings.json"   # the same, kept in secrets/runtime by ops
_COUNTING = threading.Lock()
_AT_WORK = [0]                     # operations that are being done now


def settings() -> tuple[dict, dict]:
    from ..fx.settings import load_fx_settings

    cfg = load_fx_settings()
    _READ[:] = [load_gold_settings(cfg)]
    return cfg, _READ[0]


def _kept(root: Path | None) -> Path:
    return (root or PROJECT_ROOT) / "secrets" / "runtime" / KEPT_FILE


def keep_settings(g: dict, root: Path | None = None) -> None:
    """Kept by ops for the day it starts with a broken settings file: without them the account could not be stopped
    from the phone and its watch would be silent (2026-12-25). Only for stopping and watching, never for a decision."""
    p, text = _kept(root), json.dumps(g, ensure_ascii=False, sort_keys=True, default=str)
    try:
        if p.exists() and p.read_text(encoding="utf-8") == text:
            return
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        replace_atomic(tmp, p)
    except OSError:                         # the settings themselves are fine: tried again at the next check
        log.warning("gold panel: the settings were not kept", exc_info=True)


def kept_settings(root: Path | None = None) -> dict | None:
    """The last GOLD settings that ops could read, also those of an earlier start; None: there are none."""
    try:
        g = json.loads(_kept(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return g if isinstance(g, dict) else None


def settings_to_stop() -> dict:
    """The GOLD settings for 本番を全停止, which must work while a settings file is broken (a typo): then the last ones
    that could be read."""
    try:
        return settings()[1]
    except Exception:                       # noqa: BLE001
        last = _READ[0] if _READ else kept_settings()
        if last is None:
            raise
        log.exception("gold panel: the settings cannot be read, the account is stopped with the last ones")
        return last


def _person(who: str) -> tuple[str, str]:
    """(where, the id in the journal of approvals) of discord:<user id> or app:<device id>."""
    return ("アプリ", who) if who.startswith("app:") else ("Discord", who.removeprefix("discord:"))


def _limits(root: Path | None) -> dict | None:
    """For what a rest in a closed market says: a limits file that cannot be read must not hold up the rest itself."""
    try:
        return RH.limits(root)[0]
    except Exception:                       # noqa: BLE001
        log.warning("gold panel: the limits were not read", exc_info=True)
        return None


def market_closed(g: dict, root: Path | None = None) -> bool:
    s = L.live_status(g)
    return s is not None and C.closed(g, s, _limits(root), time.time())


def num(s: dict | None, key: str) -> float:
    try:
        return float((s or {}).get(key) or 0)
    except ValueError:
        return 0.0


# ------------------------------------------------------------------ what the panel shows
def snapshot(cfg: dict, g: dict, root: Path | None = None, now_s: float | None = None, ahead_h: float = 72.0) -> dict:
    now = time.time() if now_s is None else now_s
    s = L.live_status(g)
    trades = host_trades(g, RH.prefix(root))
    with L.registry(root) as reg:
        slots = reg.slots()
        waiting = [nv for nv in slots.values() if reg.status(*nv) == "approved"]
    try:
        cal, cal_at = R.load(cfg)
    except Exception:                       # noqa: BLE001 - the panel works without the names of the releases
        log.warning("gold panel: the calendar was not read", exc_info=True)
        cal, cal_at = None, None
    lim = RH.limits(root)[0]
    today = server_date(now, g["server_time"])
    age = L.status_age_min(s, now)
    fresh = age is not None and age <= float(g["live"]["stale_min"])
    closed = fresh and s.get("connected") == "1" and C.closed(g, s, lim, now)
    try:
        load = L.load_state(g, root, now)[0]
    except (OSError, ValueError):           # the worker is writing the build's record just now
        load = "none"

    def net(first: date) -> float:
        if not len(trades):
            return 0.0
        t = trades["close_time"]
        return float(trades.loc[(t >= str(first)) & (t < str(today + timedelta(days=1))), "net"].sum())

    return {"now": now, "g": g, "rehearsal": RH.running(root), "status": s, "age_min": age, "fresh": fresh,
            "closed": closed, "opens": C.opens(lim, now) if closed else None, "load": load, "limits": lim,
            "trades": trades,
            "nets": {"今日": net(today), "今週": net(today - timedelta(days=today.weekday())),
                     "今月": net(today.replace(day=1))},
            "kill": L.live_kill_path(g).exists(), "kill_all": (common_files(g) / C.KILL_ALL_FILE).exists(),
            "halts": L.halts(g), "control": C.read_control(g), "rows": L.judge_live(g, root, now, trades, status=s),
            "names": {m: nv[0] for m, nv in slots.items()}, "waiting": waiting, "calendar_at": cal_at,
            "releases": R.ahead(cal, lim, now, ahead_h)}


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


def room(s: dict, lim: dict) -> dict[str, float]:
    """How much the account may still lose, open positions included, before each of the EA's limits (Framework.mqh Tick
    and LiveGuard). Today's limit ends at the next server day, the others need a human."""
    bal, eq = num(s, "balance"), num(s, "equity")
    floating, out = eq - bal, {}
    if num(s, "day_start_equity") > 0:
        out["今日"] = eq - num(s, "day_start_equity") * (1 - lim["account_daily_loss_pct"] / 100)
    for name, key, pct in (("今週", "week_net", "live_week_loss_pct"), ("今月", "month_net", "live_month_loss_pct")):
        net = num(s, key)
        out[name] = (bal - net) * lim[pct] / 100 + net + floating
    if num(s, "peak") > 0:
        out["最高値から"] = eq - num(s, "peak") * (1 - lim["live_peak_dd_pct"] / 100)
    if num(s, "start_balance") > 0:
        out["開始時から"] = eq - num(s, "start_balance") * lim["live_account_stop_pct"] / 100
    return out


def allowance(s: dict, lim: dict) -> dict[str, float]:
    """The whole of each limit of `room`: what is left of it when nothing is lost."""
    out = {}
    if num(s, "day_start_equity") > 0:
        out["今日"] = num(s, "day_start_equity") * lim["account_daily_loss_pct"] / 100
    for name, key, pct in (("今週", "week_net", "live_week_loss_pct"), ("今月", "month_net", "live_month_loss_pct")):
        out[name] = (num(s, "balance") - num(s, key)) * lim[pct] / 100
    if num(s, "peak") > 0:
        out["最高値から"] = num(s, "peak") * lim["live_peak_dd_pct"] / 100
    if num(s, "start_balance") > 0:
        out["開始時から"] = num(s, "start_balance") * (1 - lim["live_account_stop_pct"] / 100)
    return out


def counted_from(g: dict, s: dict, now_s: float) -> str:
    """The rest of the month after a 再開: the EA counts its limits from then on (only the day's goes on), while the
    results shown beside them are those of the whole week and month."""
    t = L.resumed_at(g, s.get("login"))
    if not 0 < t < float("inf"):
        return ""
    day = datetime.fromtimestamp(t, timezone.utc).date()
    return f"{C.jst_text(g, t)} の再開から数えています" if day >= server_date(now_s, g["server_time"]).replace(day=1) else ""


def day_stop(g: dict, s: dict | None) -> float | None:
    """Until when (UTC s) the day's loss limit keeps the EA from trading: the server's next day, by the EA's own clock,
    which stands still in a closed market (Framework.mqh NewDay). None: it does not."""
    if s is None or s.get("day_halted") != "1":
        return None
    return C.next_day_utc_s(g, C.utc_of(g, num(s, "server_time")))


def _unread_at_rest(snap: dict) -> bool:
    """The EA reads the calendar at a tick: one started in a closed market says news_ok=0 until the market opens, and
    that is no fault (2026-12-25, a new build at the weekend)."""
    s = snap["status"]
    return s.get("news_ok") == "0" and s.get("connected") == "1" and C.quiet(snap["g"], s, num(s, "ts_utc"))


def stopped(snap: dict) -> bool:
    """Until a human says 再開: every position is closed and nothing is bought."""
    return bool(snap["kill"] or snap["kill_all"] or snap["halts"])


def _positions_at_rest(snap: dict, end_utc_s: float) -> str:
    n = C.position_count(snap["status"]) if snap["fresh"] else 0
    if not n:
        return "建玉なし・新規なし"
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
            out.append(("💤", "市場が閉まっています。指標カレンダーは、開いたときに EA が読みます") if _unread_at_rest(snap)
                       else ("⚠", "指標カレンダーを読めないので、新規を止めています"))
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


def position_line(p: dict, names: dict) -> str:
    return (f"・`{names.get(p['magic'], p['magic'])}` {'買い' if p['side'] == 'buy' else '売り'} {p['lots']:.2f} ロット "
            f"@{p['price']:,.2f} → 含み {p['profit']:+,.0f} 円（損切り {p['sl']:,.2f}、利確 {p['tp']:,.2f}）"
            ).replace(" 0.00", "なし")


def _position_lines(snap: dict) -> list[str]:
    s = snap["status"]
    pos, n = C.open_positions(s), C.position_count(s)
    out = [f"**建玉 {n} 件**" + (f"（ほかに EA が触らない建玉 {int(num(s, 'other_positions'))} 件）"
                              if num(s, "other_positions") else "")]
    return out + [position_line(p, snap["names"]) for p in pos[:8]]


def module_line(r: dict, trial_n: int) -> str:
    trial = r.get("trial")
    text = f"・`{r['name']}` 通算 {r['r']:+.1f}R（{r['trades']} 回、{r['net']:+,.0f} 円）"
    if r["why"]:
        return text + f" → **本番から外します**: {r['why']}"
    text += f"、外す基準まで {r['limit_r'] + r['dd_r']:.1f}R"
    if trial and trial["state"] == "trial":
        text += f"、試用 {trial['closes']}/{trial_n} 回"
    return text


def live_rows(snap: dict) -> list[dict]:
    """The live versions; one that was told to stop has its reason, whoever gave it."""
    stops = {int(x["magic"]): x for x in snap["control"]["stops"]}
    return [{**r, "why": r["why"] or stops[r["magic"]]["why"] or "停止を指示済み"} if r["magic"] in stops else r
            for r in snap["rows"]]


def _module_lines(snap: dict) -> list[str]:
    out = [module_line(r, int(snap["limits"]["live_trial_trades"])) for r in live_rows(snap)]
    out += [f"・`{name}` 昇格済み、組み込み待ち" for name, _ in snap["waiting"]]
    return out


def _agenda_lines(snap: dict) -> list[str]:
    g, now_srv = snap["g"], C.server_now(snap["g"], snap["now"])
    out = []
    def hm(utc_s: float) -> str:
        return C.jst_text(g, C.server_now(g, utc_s))
    if snap["releases"]:
        w = snap["releases"][0]
        out.append(f"次の指標: {hm(w['ts'])} {w['name']}（{hm(w['from'])[-5:]}〜{hm(w['to'])[-5:]} は建玉なし）")
    elif num(snap["status"], "next_news_from"):
        s = snap["status"]
        out.append(f"次の指標の時間帯: {C.jst_text(g, num(s, 'next_news_from'))}〜"
                   f"{C.jst_text(g, num(s, 'next_news_to'))[-5:]}")
    for w in [w for w in snap["control"]["windows"] if w["from"] > now_srv][:5]:
        out.append(f"登録した休み: {window_text(g, w)}")
    return out


def window_text(g: dict, w: dict) -> str:
    a, b = C.jst_text(g, w["from"]), C.jst_text(g, w["to"])
    return f"{a}〜{b[-5:] if a.split()[0] == b.split()[0] else b}" + (f" {w['name']}" if w["name"] else "")


def health(snap: dict) -> dict[str, str]:
    """What the live EA says of MT5, in words: OK, NG or 開場待ち; 不明 while it says nothing."""
    s = snap["status"]
    ok = {"接続": s.get("connected") == "1", "自動売買": s.get("terminal_trade_allowed") == "1"
          and s.get("ea_trade_allowed") == "1", "カレンダー": s.get("news_ok") == "1", "円換算": s.get("price_ok") != "0"}
    words = {k: "不明" if not snap["fresh"] else "OK" if v else "NG" for k, v in ok.items()}
    if snap["fresh"] and _unread_at_rest(snap):
        words["カレンダー"] = "開場待ち"
    return words


def _calm(snap: dict) -> str:
    if not snap["closed"]:
        return "**稼働中**（新規エントリーあり）"
    when = "" if snap["opens"] is None else f"{C.jst_day_text(snap['opens'])} に"
    return f"**稼働中**（いま市場は閉まっています。{when}開くと、自動で取引を続けます）"


def panel_text(snap: dict) -> str:
    s, st = snap["status"], states(snap)
    head = [f"{st[0][0] if st else '🟢'} **GOLD 本番の操作パネル**（更新 <t:{int(snap['now'])}:R>）"]
    if snap["rehearsal"]:
        head.append("🧪 **リハーサル中**（デモ口座。本番と同じコードで動き、本物の記録には残りません）")
    head += [f"{i} {t}" for i, t in st] or [_calm(snap)]
    why = gold_faults.why(snap)
    if why:
        head.append(why)
    if s is not None and num(s, "balance") > 0:
        floating = num(s, "equity") - num(s, "balance")
        head += ["", f"残高 **{num(s, 'balance'):,.0f} 円**（含み損益 {floating:+,.0f} 円）",
                 "・".join(f"{k} {v:+,.0f} 円" for k, v in snap["nets"].items()),
                 "損失の上限まで: " + "・".join(f"{k} {max(v, 0):,.0f} 円" for k, v in room(s, snap["limits"]).items())]
        counted = counted_from(snap["g"], s, snap["now"])
        if counted:
            head.append(f"-# 「今日」のほかの上限は、{counted}")
    mods = _module_lines(snap)
    tail = [""] + _agenda_lines(snap)
    if s is not None:
        tail.append("MT5: " + "・".join(f"{k} {'**NG**' if v == 'NG' else v}" for k, v in health(snap).items()))
    tail.append("-# 「本番を全停止」は確認なしですぐ効きます。損切りと利確は XM のサーバーにあり、PC が落ちても残ります")
    body = head + ([""] + _position_lines(snap) if s is not None else [])
    for keep in range(len(mods), -1, -1):
        part = ([f"**モジュール {len(mods)} 本**"] + mods[:keep] + ([f"・ほか {len(mods) - keep} 本"] if keep < len(mods)
                                                               else [])) if mods else []
        text = "\n".join(body + part + tail)
        if len(text) <= MAX_TEXT:
            break
    return text[:MAX_TEXT + 90]


def module_options(snap: dict) -> list[tuple[str, str, str]]:
    """(value name@version, name, description) of the modules a human can take out."""
    stopped = {int(x["magic"]) for x in snap["control"]["stops"]}
    out = [(f"{r['name']}@{r['version']}", r["name"], f"通算 {r['r']:+.1f}R（{r['trades']} 回）")
           for r in snap["rows"] if r["status"] == "live" and r["magic"] not in stopped]
    return (out + [(f"{n}@{v}", n, "昇格済み、組み込み待ち") for n, v in snap["waiting"]])[:25]


def window_options(snap: dict) -> list[tuple[str, str, str]]:
    g, now_srv = snap["g"], C.server_now(snap["g"], snap["now"])
    return [(f"{w['from']}-{w['to']}", window_text(g, w)[:100], "いま実行中" if w["from"] <= now_srv else "予定")
            for w in snap["control"]["windows"] if w["to"] > now_srv][:25]


# ------------------------------------------------------------------ the operations
def _answer(done: str, not_yet: str, e: C.Effect) -> str:
    return f"{done}\n{e.text}" if e.ok else f"⚠ {not_yet}\n{e.text}"


def kill(g: dict, who: str, asked: float | None = None, root: Path | None = None) -> str:
    """The stop file is written first (also by `handle`, before anything else can fail)."""
    asked = time.time() if asked is None else asked
    if not L.live_kill_path(g).exists():
        L.kill_live(g, True, who)
    e = C.wait_effect(g, C.KILL, asked=asked)
    C.log_op(C.KILL, "本番を全停止", who, root, e.ok)
    return _answer("🛑 GOLD 本番を全停止しました。新規も止まっています。戻すときは「再開」を押してください。",
                   "停止の指示は出しましたが、まだ効いていません。", e)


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


def still_held(g: dict, *lifted: str) -> str:
    """What goes on holding the account when these of `held` are lifted, as the end of a text; "" = it trades."""
    left, until = [x for x in held(g) if x not in lifted], day_stop(g, L.live_status(g))
    if until is not None and until > time.time():
        left.append(f"1 日の損失の上限（{C.jst_day_text(until)} まで）")
    return f"ただし、まだ取引しません。残っている停止: {'、'.join(left)}。" if left else ""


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


def resume(g: dict, who: str, root: Path | None = None) -> str:
    asked, what = time.time(), held(g)
    if not what:
        return "GOLD 本番は止まっていません。"
    now, ctl = C.server_now(g), C.read_control(g)
    if ctl["pause"]:
        ctl = C.set_pause(g, False)
    for w in C.running(ctl, now):
        ctl = C.cancel_window(g, w["from"], w["to"])
    if L.live_kill_path(g).exists() or L.halts(g):
        L.resume_live(g, who)
    (common_files(g) / C.KILL_ALL_FILE).unlink(missing_ok=True)
    e = C.wait_effect(g, C.RESUME, asked=asked)
    if e.ok and ctl["id"] > int(num(e.status, "control")):
        e = C.wait_effect(g, C.CANCEL, ctl["id"], asked=asked)
    C.log_op(C.RESUME, "再開（解除: " + "、".join(re.split("[:（]", x)[0] for x in what) + "）", who, root, e.ok)
    return _answer("▶ GOLD 本番を再開しました。" + still_held(g), "解除しましたが、本番の EA がまだ再開していません。", e)


def pause(g: dict, on: bool, who: str, root: Path | None = None) -> str:
    asked, op = time.time(), C.PAUSE if on else C.UNPAUSE
    e = C.wait_effect(g, op, C.set_pause(g, on)["id"], asked=asked)
    C.log_op(op, "新規だけ停止" if on else "新規の停止を解除", who, root, e.ok)
    if on:
        return _answer("⏸ GOLD 本番の新規エントリーを止めました。いまの建玉は、損切り・利確・EA の判断で決済されます。",
                       "新規停止の指示は出しましたが、まだ効いていません。", e)
    left = still_held(g)
    return _answer(f"▶ GOLD 本番の新規の停止を解除しました。{left}" if left else "▶ GOLD 本番の新規エントリーを再開しました。",
                   "解除しましたが、まだ効いていません。", e)


def _rest_effect(g: dict, st: dict, asked: float, root: Path | None) -> tuple[C.Effect, str]:
    """(did the EA take the rest that has just begun, when it is over with all that touch it)"""
    end = C.utc_of(g, C.chain_end(st["windows"], C.server_now(g, asked)))
    return C.wait_effect(g, C.REST, st["id"], asked=asked, limits=_limits(root), until=end), C.jst_day_text(end)


def _after_rest(g: dict) -> str:
    """What still holds the account when its rests are over."""
    left = [x for x in held(g) if not x.startswith(RESTING)]
    if left == [PAUSED]:
        return "休みのあとも、新規の停止は続きます。「新規を再開」（Discord では「新規の停止を解除」）で始まります。"
    return f"ただし、休みのあとも、まだ取引しません。残っている停止: {'、'.join(left)}。" if left else ""


def rest(g: dict, value: str, who: str, root: Path | None = None) -> str:
    label, seconds = REST[value]
    asked = time.time()
    end = C.next_day_utc_s(g) if seconds is None else asked + seconds
    e, until = _rest_effect(g, C.rest(g, end), asked, root)
    C.log_op(C.REST, f"決済して {C.jst_text(g, C.server_now(g, end))} まで休み（{label}）", who, root, e.ok)
    done = "💤 GOLD 本番の休みを受け付けました。" if e.waits else f"💤 GOLD 本番の建玉を閉じ、{until} まで休みます。"
    after = _after_rest(g) or ("" if e.waits else "時刻になると自動で再開します（早めるときは「再開」）。")
    return _answer(done + after, f"{until} まで休む指示は出しましたが、まだ終わっていません。", e)


def event(g: dict, start_utc_s: float, end_utc_s: float, name: str, who: str, root: Path | None = None) -> str:
    asked = time.time()
    st = C.add_window(g, start_utc_s, end_utc_s, name)
    a, b = C.server_now(g, start_utc_s), C.server_now(g, end_utc_s)
    begun = a <= C.server_now(g, asked)
    e = _rest_effect(g, st, asked, root)[0] if begun else C.wait_effect(g, C.EVENT, st["id"], asked=asked)
    text = window_text(g, {"from": a, "to": b, "name": name})
    C.log_op(C.EVENT, f"イベントを登録: {text}", who, root, e.ok)
    return _answer(f"📅 GOLD 本番に登録しました: {text}。" + ("" if e.waits else "この間は建玉を閉じ、新規も出しません。"),
                   f"登録しましたが（{text}）、本番の EA にはまだ届いていません。", e)


def cancel(g: dict, value: str, who: str, root: Path | None = None) -> str:
    a, b = (int(x) for x in value.split("-"))
    known = [w for w in C.read_control(g)["windows"] if (w["from"], w["to"]) == (a, b)]
    text = window_text(g, known[0] if known else {"from": a, "to": b, "name": ""})
    asked = time.time()
    e = C.wait_effect(g, C.CANCEL, C.cancel_window(g, a, b)["id"], asked=asked)
    C.log_op(C.CANCEL, f"予定を取り消し: {text}", who, root, e.ok)
    return _answer(f"🗑 取り消しました: {text}。{still_held(g)}",
                   f"取り消しましたが（{text}）、本番の EA にはまだ届いていません。", e)


def remove_question(key: str) -> str:
    return f"`{key.partition('@')[0]}` を本番から外しますか？ すぐに建玉を閉じて止めます。戻すにはゲートからやり直しです。"


def remove(g: dict, key: str, who: str, root: Path | None = None) -> str:
    """このモジュールを外す: stopped on the live host first, then the journaled record; the next worker cycle rebuilds."""
    name, _, version = key.partition("@")
    (place, person), asked = _person(who), time.time()
    why = f"人間が {place} で外しました"
    with L.registry(root) as reg:
        st = reg.status(name, version)
        magic = {nv: m for m, nv in reg.slots().items()}.get((name, version))
    if st not in L.LIVE_STATUSES or magic is None:
        return f"`{name}` は本番にありません（いまの状態: {L.STATUS_JA.get(st, st)}）。"
    control_id, fault = 0, None
    try:
        control_id = C.stop_module(g, magic, name, version, why)["id"]
    except (C.ControlBusy, OSError) as x:           # the record below still takes it out at the next build
        log.exception("gold panel: %s was not stopped at once", name)
        fault = x
    L.retire_by_human(name, version, person, why, root)
    if fault is not None:
        C.log_op(C.STOP, f"`{name}` を外す", who, root, False)
        return (f"⚠ `{name}` を外す記録はしましたが、すぐには止められませんでした（{fault}）。次の GOLD ワーカー（15 分ごと、"
                f"ゲート中はその後）で外れます。急ぐときは「本番を全停止」を押してください。")
    e = C.wait_effect(g, C.STOP, control_id, magic, asked=asked)
    C.log_op(C.STOP, f"`{name}` を外す", who, root, e.ok)
    return _answer(f"⏹ GOLD `{name}` を本番から外しました。建玉は閉じ、新規も出しません。戻すにはゲートからやり直しです。",
                   f"`{name}` を外す指示は出しましたが、まだ効いていません。", e)


def decide(g: dict, key: str, promote: bool, who: str, root: Path | None = None) -> str:
    """本番に昇格 / 見送り under a candidate's question: the journaled record; the next worker cycle builds it in. Always in
    the real books, also while the live build rehearses. Real money: what cannot be checked is not promoted."""
    name, _, version = key.partition("@")
    try:
        with _DECIDING, GoldRegistry(root=root) as reg:
            st = reg.status(name, version)
            if st != "candidate":
                raise GoldRefused(f"`{name}` v{version} は本番候補ではありません（いまの状態: {L.STATUS_JA.get(st, st)}）")
            if promote:
                # (human decision 2026-12-24) versions that make the same trades run side by side on the demo, but only
                # one of them is live: two would risk twice on every signal
                same = same_as(reg, g, name, version)
                if same:
                    others = "、".join(f"`{s['name']}` v{s['version']}（{s['share']:.0%}）" for s in same)
                    raise GoldRefused(f"昇格していません。本番の {others} と取引が重なっていて、本番では 1 本だけにする決まりです。"
                                      f"`{name}` に替えるなら、先に本番のほうを外してから、もう一度押してください")
                # (human decision 2026-12-25) 0.01 lot goes in above 1 % too, so the cap on the open risk does not hold
                # it: 10 % of the balance with 3 modules in the worst hour of a year, 21 % with 11
                on = [f"`{n}` v{v}" for n, v in reg.slots().values() if reg.status(n, v) in L.LIVE_STATUSES]
                if len(on) >= int(g["live"]["max_modules"]):
                    raise GoldRefused(f"昇格していません。本番で同時に動かすのは {g['live']['max_modules']} 本までの決まりです"
                                      f"（いま {'、'.join(on)}）。`{name}` に替えるなら、先に 1 本を本番から外してから、もう一度"
                                      "押してください")
            reg.approve(name, version, "approve" if promote else "decline", _person(who)[1],
                        load_pinned(name, version, root).sha256)
    except GoldRefused:
        raise
    except Exception as e:      # noqa: BLE001
        log.exception("gold decision on %s not recorded", key)
        raise GoldRefused(f"確認か記録に失敗したので、昇格も見送りもしていません（{type(e).__name__}: {e}）") from e
    if not promote:
        return f"⏭ GOLD `{name}` v{version} を見送りました（次の再生成でフォワードから外れます）。"
    return (f"✅ GOLD `{name}` v{version} を本番に昇格しました。GOLD ワーカー（15 分ごと）が本番ホスト EA（GoldHostLive）に"
            "組み込みます。本番ホストがポジションを持っている間は、決済されるまで待ちます。デモでのフォワードも続けます。")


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


def parse_event(when: str, minutes: str, now_s: float | None = None) -> tuple[float, float]:
    """(start, end) in UTC s of a registered event: "12/26 23:30" (JST; also with a year, or only the time) and the
    minutes before / after ("30/60", or one number for both). ValueError says in Japanese what is wrong."""
    now = datetime.fromtimestamp(time.time() if now_s is None else now_s, tz=C.JST)
    m = re.fullmatch(r"(?:(?:(\d{4})[/-])?(\d{1,2})[/-](\d{1,2})\s+)?(\d{1,2}):(\d{2})",
                     re.sub(r"\s+", " ", unicodedata.normalize("NFKC", when)).strip())
    if not m:
        raise ValueError(f"日時「{when}」を読めません。「12/26 23:30」のように日本時間で書いてください")
    try:
        if int(m[4]) > 29:                                      # 25:30 = 01:30 of the next day
            raise ValueError
        t = datetime(int(m[1] or now.year), int(m[2] or now.month), int(m[3] or now.day), int(m[4]) % 24, int(m[5]),
                     tzinfo=C.JST) + timedelta(days=int(m[4]) // 24)
        if m[2] and not m[1] and t < now - timedelta(days=180):      # written in December for January
            t = t.replace(year=t.year + 1)
    except ValueError:
        raise ValueError(f"日時「{when}」はありません") from None
    n = [int(x) for x in re.findall(r"\d+", unicodedata.normalize("NFKC", minutes))]
    if not 1 <= len(n) <= 2 or max(n) > 1440 or max(n) == 0:
        raise ValueError(f"前後の分「{minutes}」を読めません。「30/60」（30 分前から 60 分後まで）のように書いてください")
    if not m[2] and t + timedelta(minutes=n[-1]) <= now:         # only a time, and it is over today
        t += timedelta(days=1)
    return t.timestamp() - 60 * n[0], t.timestamp() + 60 * n[-1]


def busy() -> bool:
    """An operation is being done now: ops is not restarted in the middle of one (post_merge.py)."""
    return _AT_WORK[0] > 0


def attempt(fn: Callable[..., str], *args) -> str:
    """An operation's answer; what went wrong becomes one too (also in the GOLD app, gold_app/actions.py)."""
    with _COUNTING:
        _AT_WORK[0] += 1
    try:
        return fn(*args)
    except C.ControlBusy:
        return "⚠ 別の操作と重なりました。効いていないので、もう一度押してください。"
    except GoldRefused as e:
        return f"できませんでした: {e}"
    except Exception as e:  # noqa: BLE001 - the human must hear that it did not work
        log.exception("gold operation %s failed", getattr(fn, "__name__", fn))
        return f"⚠ 失敗しました（{type(e).__name__}: {e}）。{C.PHONE}"
    finally:
        with _COUNTING:
            _AT_WORK[0] -= 1


# ------------------------------------------------------------------ Discord: the buttons
class _View(discord.ui.View):
    def __init__(self, bot: Any, timeout: float | None = None):
        super().__init__(timeout=timeout)
        self.bot = bot

    def button(self, label: str, custom_id: str, style: str) -> None:
        b = discord.ui.Button(label=label[:80], style=getattr(discord.ButtonStyle, style), custom_id=custom_id[:100])
        b.callback = self._cb
        self.add_item(b)

    def select(self, placeholder: str, custom_id: str, options: list[tuple[str, str, str]]) -> None:
        s = discord.ui.Select(placeholder=placeholder, custom_id=custom_id, options=[
            discord.SelectOption(value=v, label=label[:100], description=d[:100] or None) for v, label, d in options])
        s.callback = self._cb
        self.add_item(s)

    async def _cb(self, interaction: discord.Interaction) -> None:
        await self.bot.handle_button(interaction)


class GoldPanelView(_View):
    """Fixed custom ids. Without a snapshot it holds every button: attached at the start, it answers for a panel that
    was posted before a restart."""

    def __init__(self, bot: Any, snap: dict | None = None):
        super().__init__(bot)
        paused = None if snap is None else snap["control"]["pause"]
        self.button("本番を全停止", "goldkill:live", "danger")
        self.button("再開", "goldresume:live", "success")
        if paused is not True:
            self.button("新規だけ止める", "goldpause:live", "secondary")
        if paused is not False:
            self.button("新規の停止を解除", "goldunpause:live", "primary")
        self.button("イベントを登録", "goldevent:live", "secondary")
        self.button("MT5 を再起動", "goldrestart:live", "secondary")
        any_ = [("-", "-", "")]
        day = ""
        if snap is not None:
            day = C.jst_text(snap["g"], C.server_now(snap["g"], C.next_day_utc_s(snap["g"], snap["now"])))
        self.select("今すぐ決済して休む", "goldrest:live", [
            (k, label, f"{day} に再開" if sec is None and day else "そのあと自動で再開") for k, (label, sec) in REST.items()])
        for placeholder, cid, options in (
                ("モジュールを外す", "goldpick:live", any_ if snap is None else module_options(snap)),
                ("予定・休みを取り消す", "goldcancel:live", any_ if snap is None else window_options(snap))):
            if options:
                self.select(placeholder, cid, options)


class ConfirmView(_View):
    """One button under a question only the asker sees. Its custom id is of this question alone (`asked`: the
    interaction's id): discord.py forgets the id when the view ends, for every other message that has the same one
    too."""

    def __init__(self, bot: Any, label: str, action: str, asked: int, key: str = "", style: str = "danger"):
        super().__init__(bot, timeout=300)
        self.button(label, f"{action}:{asked}:{key}", style)


class GoldEventModal(discord.ui.Modal):
    def __init__(self, bot: Any):
        super().__init__(title="GOLD 本番: イベントを登録", timeout=900)
        self.bot = bot
        self.when = discord.ui.TextInput(label="日時（日本時間）", placeholder="12/26 23:30", max_length=20)
        self.minutes = discord.ui.TextInput(label="何分前から / 何分後まで", default="30/60", max_length=12)
        self.what = discord.ui.TextInput(label="名前", placeholder="FRB 議長の講演", max_length=40)
        for item in (self.when, self.minutes, self.what):
            self.add_item(item)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not self.bot.is_admin(interaction):
            return await interaction.response.send_message("権限がありません", ephemeral=True)
        try:
            start, end = parse_event(str(self.when.value), str(self.minutes.value))
        except ValueError as e:
            return await interaction.response.send_message(f"登録していません: {e}", ephemeral=True)
        await run(self.bot, interaction, event, settings()[1], start, end, str(self.what.value).strip(),
                  f"discord:{interaction.user.id}")


async def run(bot: Any, interaction: discord.Interaction, fn: Callable[..., str], *args) -> None:
    """Do it in a thread (it waits for the EA), answer in the channel, and bring the panel up to date."""
    if not interaction.response.is_done():
        await interaction.response.defer(thinking=True)
    text = await asyncio.to_thread(attempt, fn, *args)
    await interaction.followup.send(f"<@{interaction.user.id}> {text}"[:MAX_TEXT])
    if bot.gold_panel is not None:
        bot.gold_panel.wake.set()


async def handle(bot: Any, interaction: discord.Interaction, action: str, key: str) -> None:
    """A press on the panel, on an alert's buttons, on a candidate's question or on an older post (the caller checked
    that it is an admin)."""
    who = f"discord:{interaction.user.id}"
    if action == "goldevent":                       # a modal must be the first answer
        return await interaction.response.send_modal(GoldEventModal(bot))
    g = settings_to_stop() if action == "goldkill" else settings()[1]
    if action in ("goldcand", "goldskip"):
        return await run(bot, interaction, decide, g, key, action == "goldcand", who)
    value = ((interaction.data or {}).get("values") or [""])[0]
    if action == "goldkill":
        asked = time.time()
        L.kill_live(g, True, who)                   # before anything else can fail
        return await run(bot, interaction, kill, g, who, asked)
    if action == "goldresume":
        q = resume_question(g)
        if q is None:
            return await interaction.response.send_message("GOLD 本番は止まっていません。再開するものはありません。", ephemeral=True)
        view = ConfirmView(bot, "再開する", "goldresumeyes", interaction.id, style="success")
        return await interaction.response.send_message(q, view=view, ephemeral=True)
    if action == "goldpick":
        name = value.partition("@")[0]
        return await interaction.response.send_message(
            remove_question(value),
            view=ConfirmView(bot, f"{name} を外す", "goldretireyes", interaction.id, value), ephemeral=True)
    if action in ("goldresumeyes", "goldretireyes"):
        await interaction.response.edit_message(content="実行しています…（結果はこのチャンネルに出ます）", view=None)
        if action == "goldresumeyes":
            return await run(bot, interaction, resume, g, who)
        return await run(bot, interaction, remove, g, key.partition(":")[2], who)
    if action in ("goldpause", "goldunpause"):
        return await run(bot, interaction, pause, g, action == "goldpause", who)
    if action == "goldrest" and value in REST:
        return await run(bot, interaction, rest, g, value, who)
    if action == "goldcancel" and re.fullmatch(r"\d+-\d+", value):
        return await run(bot, interaction, cancel, g, value, who)
    if action == "goldretire":
        return await run(bot, interaction, remove, g, key, who)
    if action == "goldrestart":
        return await run(bot, interaction, restart, g, who)
    await interaction.response.send_message("パネルが古いようです。`/gold` で出し直してください。", ephemeral=True)


# ------------------------------------------------------------------ Discord: the message
class PanelPost:
    """The panel's message: made once, then edited; its ids are kept in state/discord_state.json."""

    def __init__(self, bot: Any):
        self.bot = bot
        self.wake = asyncio.Event()
        self.fails = 0

    def _load(self) -> dict:
        try:
            return json.loads(self.bot.state_file.read_text(encoding="utf-8")).get("gold_panel") or {}
        except (OSError, ValueError):
            return {}

    def _save(self, rec: dict) -> None:
        try:
            st = json.loads(self.bot.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            st = {}
        self.bot.state_file.write_text(json.dumps({**st, "gold_panel": rec}, indent=1), encoding="utf-8")

    async def show(self, new: bool = False) -> int | None:
        """Bring the message up to date (new: post it again at the bottom). Its channel id, or None: there is no live
        account or no channel."""
        name = next((k for k in ("gold_ops", "gold") if k in self.bot.ch_ids), None)
        rec = self._load()
        if name is None or (name != "gold_ops" and not new and not rec):      # by itself only in its own channel
            return None
        cfg, g = settings()
        if L.live_terminal(g) is None:
            return None
        snap = await asyncio.to_thread(snapshot, cfg, g)
        text, now = panel_text(snap), time.time()
        view = GoldPanelView(self.bot, snap)
        same = re.sub(r"<t:\d+:R>", "", text) + str(module_options(snap)) + str(window_options(snap))
        ch = self.bot.get_channel(self.bot.ch_ids[name]) or await self.bot.fetch_channel(self.bot.ch_ids[name])
        old = ch.get_partial_message(rec["message"]) if rec.get("channel") == ch.id else None
        if old is not None and not new:
            if rec.get("same") == same and now - rec.get("at", 0) < REFRESH_S:
                return ch.id
            try:
                await asyncio.wait_for(old.edit(content=text, view=view), 60)
                self._save({**rec, "same": same, "at": now})
                return ch.id
            except (discord.HTTPException, asyncio.TimeoutError) as e:
                if isinstance(e, discord.HTTPException) and is_transient(e) and e.code != 30046:
                    raise                           # Discord is down: the message is still there
                log.warning("gold panel: the message cannot be edited (%r), a new one is posted", e)
        sent = await ch.send(text, view=view, silent=True)
        self._save({"channel": ch.id, "message": sent.id, "same": same, "at": now})
        if old is not None:
            try:
                await old.delete()
            except discord.HTTPException:
                pass
        try:
            await sent.pin()
        except discord.HTTPException as e:
            log.warning("gold panel: not pinned (the bot needs the permission メッセージのピン留め): %s", e)
        return ch.id

    async def loop(self) -> None:
        await self.bot.wait_until_ready()
        while not self.bot.is_closed():
            self.wake.clear()
            try:
                await self.show()
                self.fails = 0
            except Exception:  # noqa: BLE001 - tried again; the panel shows its own age
                self.fails += 1
                log.exception("gold panel not updated (%d in a row)", self.fails)
                if self.fails == 5:                 # ~10 min: once per fault
                    await self.bot.events.put({
                        "kind": "gold_live", "domain": "gold", "once": True,
                        "text": "⚠ GOLD 本番の操作パネルを更新できていません。パネルの数字は古いままですが、ボタンと `/gold_stop` は使えます。"})
            try:
                await asyncio.wait_for(self.wake.wait(), EVERY_S)
            except asyncio.TimeoutError:
                pass
