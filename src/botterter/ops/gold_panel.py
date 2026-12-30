"""The operations panel of the GOLD real account on Discord (human decision 2026-12-24): what a human sees and does
while the PC is out of reach. One pinned message in the operations channel (DISCORD_CHANNEL_GOLD_OPS), rewritten every
2 minutes.

- `snapshot` / `panel_text`: what holds trading now, the account, how much it may still lose, positions, modules, the
  next releases. Read from the live host's status file, botterter's own files and the collected calendar.
  What holds trading, in words, is in gold_holds.py; a silent EA and the restart of MT5 in gold_faults.py.
- "the operations": what a button asks for. Each one writes the file the EA reads, waits until the EA's status file
  shows the effect (fx/gold/control.py wait_effect, at most 60 s) and returns the answer; without an effect it says
  what is in the way and how to close by phone. They block: `handle` runs them in a thread. No order is ever sent from
  here. `decide` (本番に昇格 / 見送り under a candidate's question) only checks and records.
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
from collections import Counter
from collections.abc import Iterable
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
from ..fx.gold.renewal import ON_BENCH, open_look
from ..fx.gold.settings import common_files, load_gold_settings
from .alerts import is_transient
from .gold_faults import details_ja, restart, why
from .gold_holds import (  # noqa: F401 - what holds the account; others take them from here
    PAUSED, RESTING, STOPPED_ALL, UNREAD, after_rest, day_end, day_limit_until, day_stop, halt_ja, held,
    limits_now, nothing_to_lift, num, remaining, resume_question, states, still_held, stopped, stopped_at,
    unread_at_rest, window_text)

log = logging.getLogger(__name__)
EVERY_S = 120                    # how often the panel is looked at
REFRESH_S = 600                  # an unchanged panel gets a new time this often
MAX_TEXT = 1900
REST = {"1h": ("1 時間", 3600), "4h": ("4 時間", 4 * 3600), "day": ("翌営業日まで", None)}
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


def market_closed(g: dict, root: Path | None = None) -> bool:
    s = L.live_status(g)
    return s is not None and C.closed(g, s, limits_now(root), time.time())


# ------------------------------------------------------------------ what the panel shows
def version_ja(name: str, version: str) -> str:
    return f"`{name}`（版 {version[:4]}）"


def tags(versions: Iterable[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """(name, version) -> the first four characters of the version where its name is there twice, else ""."""
    versions = set(versions)
    times = Counter(n for n, _ in versions)
    return {(n, v): v[:4] if times[n] > 1 else "" for n, v in versions}


def tagged(rows: list[dict], others: Iterable[tuple[str, str]] = ()) -> list[dict]:
    """The rows of judge_live with the `tag` of their version among them and these others."""
    tag = tags([*((r["name"], r["version"]) for r in rows), *others])
    return [{**r, "tag": tag[r["name"], r["version"]]} for r in rows]


def name_ja(name: str, tag: str | None) -> str:
    return f"`{name}`" + (f"（版 {tag}）" if tag else "")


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
    if s is not None and (not C.in_hours(lim, now) or now >= day_end(g, s, lim)):
        s = {**s, "day_start_equity": s.get("equity")}      # gold's next tick begins a day, whose limit counts anew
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

    rows = L.judge_live(g, root, now, trades, status=s)
    here = [*waiting, *(slots[p["magic"]] for p in C.open_positions(s) if p["magic"] in slots)]
    return {"now": now, "g": g, "rehearsal": RH.running(root), "status": s, "age_min": age, "fresh": fresh,
            "closed": closed, "opens": C.opens(lim, now) if closed else None, "load": load, "limits": lim,
            "trades": trades,
            "nets": {"今日": net(today), "今週": net(today - timedelta(days=today.weekday())),
                     "今月": net(today.replace(day=1))},
            "kill": L.live_kill_path(g).exists(), "kill_all": (common_files(g) / C.KILL_ALL_FILE).exists(),
            "halts": L.halts(g), "control": C.read_control(g), "rows": tagged(rows, here), "slots": slots,
            "tags": tags([*((r["name"], r["version"]) for r in rows), *here]), "waiting": waiting,
            "calendar_at": cal_at, "releases": R.ahead(cal, lim, now, ahead_h)}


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


def position_line(p: dict, names: dict) -> str:
    return (f"・`{names.get(p['magic'], p['magic'])}` {'買い' if p['side'] == 'buy' else '売り'} {p['lots']:.2f} ロット "
            f"@{p['price']:,.2f} → 含み {p['profit']:+,.0f} 円（損切り {p['sl']:,.2f}、利確 {p['tp']:,.2f}）"
            ).replace(" 0.00", "なし")


def _position_lines(snap: dict) -> list[str]:
    s = snap["status"]
    pos, n = C.open_positions(s), C.position_count(s)
    out = [f"**建玉 {n} 件**" + (f"（ほかに EA が触らない建玉 {int(num(s, 'other_positions'))} 件）"
                              if num(s, "other_positions") else "")]
    names = {m: f"{n}（版 {snap['tags'][n, v]}）" if snap["tags"].get((n, v)) else n
             for m, (n, v) in snap["slots"].items()}
    return out + [position_line(p, names) for p in pos[:8]]


def trial_ja(r: dict, trial_n: int) -> str:
    """A version in its trial: what it may still lose, which ends it before the fall in R does ("": not in one)."""
    trial = r.get("trial") or {}
    if trial.get("state") != "trial":
        return ""
    if r["trial_left"] is None:                 # the EA does not know the balance yet
        return f"試用 {trial['closes']}/{trial_n} 回"
    return f"試用の損失の枠まで あと {max(r['trial_left'], 0):,.0f} 円（{trial['closes']}/{trial_n} 回）"


def module_line(r: dict, trial_n: int, where: str = "本番") -> str:
    text = f"・{name_ja(r['name'], r.get('tag'))} 通算 {r['r']:+.1f}R（{r['trades']} 回、{r['net']:+,.0f} 円）"
    if r["why"]:
        return text + f" → **{where}から外します**: {r['why']}"
    return "、".join(filter(None, [text, trial_ja(r, trial_n), f"外す基準まで {r['limit_r'] + r['dd_now']:.1f}R"]))


def live_rows(snap: dict) -> list[dict]:
    """The live versions; one that was told to stop has its reason, whoever gave it."""
    stops = {int(x["magic"]): x for x in snap["control"]["stops"]}
    return [{**r, "why": r["why"] or stops[r["magic"]]["why"] or "停止を指示済み"} if r["magic"] in stops else r
            for r in snap["rows"]]


def _module_lines(snap: dict) -> list[str]:
    trial_n, where = int(snap["limits"]["live_trial_trades"]), "リハーサル" if snap["rehearsal"] else "本番"
    out = [module_line(r, trial_n, where) for r in live_rows(snap)]
    out += [f"・{name_ja(nv[0], snap['tags'][nv])} 昇格済み、組み込み待ち" for nv in snap["waiting"]]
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


def health(snap: dict) -> dict[str, str]:
    """What the live EA says of MT5, in words: OK, NG or 開場待ち; 不明 while it says nothing."""
    s = snap["status"]
    ok = {"接続": s.get("connected") == "1", "自動売買": s.get("terminal_trade_allowed") == "1"
          and s.get("ea_trade_allowed") == "1", "カレンダー": s.get("news_ok") == "1", "円換算": s.get("price_ok") != "0"}
    words = {k: "不明" if not snap["fresh"] else "OK" if v else "NG" for k, v in ok.items()}
    if snap["fresh"] and unread_at_rest(snap):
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
    if st in ([], [UNREAD]):
        head.append(_calm(snap))
    head += [f"{i} {t}" for i, t in st]
    silent = why(snap)
    if silent:
        head.append(silent)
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
    tail.append("-# 「本番を全停止」は確認なしで、すぐ EA に指示を出します。損切りと利確は XM のサーバーにあり、PC が落ちても残ります")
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
    gone = {int(x["magic"]) for x in snap["control"]["stops"]}
    out = [(f"{r['name']}@{r['version']}", r["name"],
            f"版 {r['version'][:4]}、通算 {r['r']:+.1f}R（{r['trades']} 回）")
           for r in snap["rows"] if r["status"] == "live" and r["magic"] not in gone]
    return (out + [(f"{n}@{v}", n, f"版 {v[:4]}、昇格済み、組み込み待ち") for n, v in snap["waiting"]])[:25]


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
    e = C.wait_effect(g, C.KILL, asked=asked, limits=limits_now(root))
    C.log_op(C.KILL, "本番を全停止", who, root, e.ok)
    return _answer("🛑 GOLD 本番を全停止しました。新規も止まっています。戻すときは「再開」を押してください。",
                   "停止の指示は出しましたが、まだ効いていません。", e)


def resume(g: dict, who: str, root: Path | None = None) -> str:
    asked, what = time.time(), held(g)
    if not what:
        return nothing_to_lift(g, root)
    day = day_limit_until(g, root) or 0.0       # asked before: with the stop files goes the day it was stopped on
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
    return _answer("▶ GOLD 本番を再開しました。" + still_held(g, root, day=day), "解除しましたが、本番の EA がまだ再開していません。", e)


def pause(g: dict, on: bool, who: str, root: Path | None = None) -> str:
    asked, op = time.time(), C.PAUSE if on else C.UNPAUSE
    e = C.wait_effect(g, op, C.set_pause(g, on)["id"], asked=asked)
    C.log_op(op, "新規だけ停止" if on else "新規の停止を解除", who, root, e.ok)
    if on:
        beside = remaining(g, root, PAUSED)
        return _answer("⏸ GOLD 本番の新規エントリーを止めました。" + (
            f"ほかの停止も続いています: {'、'.join(beside)}。" if beside else
            "いまの建玉は、損切り・利確・EA の判断で決済されます。"), "新規停止の指示は出しましたが、まだ効いていません。", e)
    left = still_held(g, root)
    return _answer(f"▶ GOLD 本番の新規の停止を解除しました。{left}" if left else "▶ GOLD 本番の新規エントリーを再開しました。",
                   "解除しましたが、まだ効いていません。", e)


def _rest_effect(g: dict, st: dict, asked: float, root: Path | None) -> tuple[C.Effect, float]:
    """(did the EA take the rest that has just begun, when (UTC s) it is over with all that touch it)"""
    end = C.utc_of(g, C.chain_end(st["windows"], C.server_now(g, asked)))
    return C.wait_effect(g, C.REST, st["id"], asked=asked, limits=limits_now(root), until=end), end


def rest(g: dict, value: str, who: str, root: Path | None = None) -> str:
    label, seconds = REST[value]
    asked = time.time()
    end = C.next_day_utc_s(g) if seconds is None else asked + seconds
    e, over = _rest_effect(g, C.rest(g, end), asked, root)
    until = C.jst_day_text(over)
    C.log_op(C.REST, f"決済して {C.jst_text(g, C.server_now(g, end))} まで休み（{label}）", who, root, e.ok)
    done = "💤 GOLD 本番の休みを受け付けました。" if e.waits else f"💤 GOLD 本番の建玉を閉じ、{until} まで休みます。"
    after = after_rest(g, over, root) or ("" if e.waits else
                                          "時刻になると自動で再開します（早めるときは「休みを終える」。Discord では「再開」）。")
    return _answer(done + after, f"{until} まで休む指示は出しましたが、まだ終わっていません。", e)


def event(g: dict, start_utc_s: float, end_utc_s: float, name: str, who: str, root: Path | None = None) -> str:
    asked = time.time()
    st = C.add_window(g, start_utc_s, end_utc_s, name)
    a, b = C.server_now(g, start_utc_s), C.server_now(g, end_utc_s)
    begun = a <= C.server_now(g, asked)
    e = _rest_effect(g, st, asked, root)[0] if begun else C.wait_effect(g, C.EVENT, st["id"], asked=asked)
    text = window_text(g, {"from": a, "to": b, "name": name})
    C.log_op(C.EVENT, f"イベントを登録: {text}", who, root, e.ok)
    then = ("" if e.waits else "この間は市場が閉まっているので、建玉はそのまま残ります。"
            if C.shut(limits_now(root), start_utc_s, end_utc_s) else "この間は建玉を閉じ、新規も出しません。")
    return _answer(f"📅 GOLD 本番に登録しました: {text}。{then}",
                   f"登録しましたが（{text}）、本番の EA にはまだ届いていません。", e)


def cancel(g: dict, value: str, who: str, root: Path | None = None) -> str:
    a, b = (int(x) for x in value.split("-"))
    known = [w for w in C.read_control(g)["windows"] if (w["from"], w["to"]) == (a, b)]
    text = window_text(g, known[0] if known else {"from": a, "to": b, "name": ""})
    asked = time.time()
    e = C.wait_effect(g, C.CANCEL, C.cancel_window(g, a, b)["id"], asked=asked)
    C.log_op(C.CANCEL, f"予定を取り消し: {text}", who, root, e.ok)
    return _answer(f"🗑 取り消しました: {text}。{still_held(g, root)}",
                   f"取り消しましたが（{text}）、本番の EA にはまだ届いていません。", e)


def from_where(root: Path | None) -> tuple[str, str]:
    """(what a version is taken out of, what that means for it later): a rehearsal has its own books."""
    return ("リハーサル", "外れるのはリハーサルの中だけで、本物の記録は変わりません。") if RH.running(root) else \
        ("本番", "戻すにはゲートからやり直しです。")


BENCHED = "デモは続けます。次からの定期点検で、デモの直近の成績がプラスに戻ったら、本番に戻すかどうかをお聞きします。"


def remove_question(key: str, root: Path | None = None) -> str:
    (name, _, version), (where, then) = key.partition("@"), from_where(root)
    return (f"{version_ja(name, version)}を{where}から外しますか？ すぐに新規を止め、建玉を閉じます（市場が閉まっていれば、開いたときに"
            f"閉じます）。{then}")


def remove(g: dict, key: str, who: str, root: Path | None = None) -> str:
    """このモジュールを外す: stopped on the live host first, then the journaled record; the next worker cycle rebuilds."""
    name, _, version = key.partition("@")
    (place, person), asked = _person(who), time.time()
    why = f"人間が {place} で外しました"
    with L.registry(root) as reg:
        st = reg.status(name, version)
        magic = {nv: m for m, nv in reg.slots().items()}.get((name, version))
    which, (where, then) = version_ja(name, version), from_where(root)
    if st not in L.LIVE_STATUSES or magic is None:
        return f"{which}は{where}にありません（いまの状態: {L.STATUS_JA.get(st, st)}）。"
    control_id, fault = 0, None
    try:
        control_id = C.stop_module(g, magic, name, version, why)["id"]
    except (C.ControlBusy, OSError) as x:           # the record below still takes it out at the next build
        log.exception("gold panel: %s was not stopped at once", name)
        fault = x
    L.retire_by_human(name, version, person, why, root)
    if fault is not None:
        C.log_op(C.STOP, f"`{name}` を外す", who, root, False)
        return (f"⚠ {which}を外す記録はしましたが、すぐには止められませんでした。次の GOLD ワーカー（15 分ごと、ゲート中は"
                f"その後）で外れます。急ぐときは「全停止」（Discord では「本番を全停止」）を押してください。{details_ja(str(fault))}")
    e = C.wait_effect(g, C.STOP, control_id, magic, asked=asked, limits=limits_now(root))
    C.log_op(C.STOP, f"`{name}` を外す", who, root, e.ok)
    return _answer(f"⏹ GOLD {which}を{where}から外しました。建玉は閉じ、新規も出しません。{then}",
                   f"{which}を外す指示は出しましたが、まだ効いていません。", e)


def returning(key: str, root: Path | None = None) -> bool:
    """The version was on the real account and waits on the bench to go back (fx/gold/renewal.py)."""
    name, _, version = key.partition("@")
    with GoldRegistry(root=root) as reg:
        return reg.status(name, version) in ON_BENCH


def promote_question(key: str, root: Path | None = None) -> str:
    name, _, version = key.partition("@")
    return f"{version_ja(name, version)}を{'控えから本番に戻します' if returning(key, root) else '本番に昇格します'}。" + (
        "いまはリハーサル中なので、本物の記録に残すだけで、リハーサルには入りません。リハーサルが終わると、GOLD ワーカーが本番の EA に"
        "組み込み、実際のお金で取引を始めます。" if RH.running(root) else
        "15 分ごとの GOLD ワーカーが本番の EA に組み込み、実際のお金で取引を始めます。")


def decide(g: dict, key: str, promote: bool, who: str, root: Path | None = None) -> str:
    """本番に昇格 / 見送り under a candidate's question: the journaled record; the next worker cycle builds it in. Always in
    the real books, also while the live build rehearses. Real money: what cannot be checked is not promoted."""
    name, _, version = key.partition("@")
    try:
        with _DECIDING, GoldRegistry(root=root) as reg:
            st = reg.status(name, version)
            back = st == "bench ready"
            if back and not promote:
                raise GoldRefused(f"`{name}` v{version} は、答えなければ控えのまま続きます。見送る操作は要りません")
            if back and any((s["name"], s["version"]) == (name, version) for s in C.read_control(g)["stops"]):
                # still in the build that stopped it: put back now, it would stay stopped there
                raise GoldRefused(f"`{name}` v{version} は、本番の EA からまだ外し終わっていません。GOLD ワーカー（15 分ごと）の"
                                  "あとで、もう一度押してください")
            if back and (day := open_look(reg.forward_events(name, version), server_date(time.time(), g["server_time"]), g)):
                raise GoldRefused(f"`{name}` v{version} は、{day:%m/%d} の定期点検がまだ終わっていません。GOLD ワーカー（15 分ごと）の"
                                  "点検のあとで、まだこの質問が残っていれば、もう一度押してください")
            if st != "candidate" and not back:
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
    which, done = version_ja(name, version), "控えから本番に戻しました" if back else "本番に昇格しました"
    if not promote:
        return f"⏭ GOLD {which}を見送りました（次の再生成でフォワードから外れます）。"
    if RH.running(root):
        return (f"✅ GOLD {which}を{done}。いまはリハーサル中なので、本物の記録に残しただけで、リハーサルには入りません。"
                "リハーサルが終わると、GOLD ワーカー（15 分ごと）が本番の EA に組み込みます。デモでのフォワードも続けます。")
    return (f"✅ GOLD {which}を{done}。GOLD ワーカー（15 分ごと）が本番ホスト EA（GoldHostLive）に"
            "組み込みます。本番ホストがポジションを持っている間は、決済されるまで待ちます。デモでのフォワードも続けます。")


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


def attempt(fn: Callable[..., str], *args, account: bool = True) -> str:
    """An operation's answer; what went wrong becomes one too (also in the GOLD app, gold_app/actions.py). account: it
    is about the live account, whose positions can be closed by phone as well."""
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
        help_ = C.PHONE if account else "もう一度押してください。"
        return f"⚠ 失敗しました。{help_}{details_ja(f'{type(e).__name__}: {e}')}"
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
            return await interaction.response.send_message(nothing_to_lift(g), ephemeral=True)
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
