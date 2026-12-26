"""What a human operates on the live GOLD host besides the kill switch (human decision 2026-12-24): no new trades, a
time without positions (a rest from now on, or around an event the calendar does not know), a module taken out at
once.

The live host reads Common\\Files\\botterter_gold\\control_live.txt every 5 s (the format:
mql5/Include/Botterter/Gold/Control.mqh) and answers in its status file with control=<id>. Python only writes that
file; every order is the EA's. The ops service (Discord, the removal rule) and the worker both write it, each change
under a lock file next to it. The kill switch and the host's own halts are other files (fx/gold/live.py): a kill never
waits here.

`wait_effect` watches the status file until the EA did what was asked, for at most WAIT_S, and otherwise says what is
in the way. Operations and their results are lines in state/fx/gold/live_ops.jsonl (the daily report lists them;
research sessions cannot read it).
"""
from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from ...fsutil import replace_atomic
from ..servertime import server_to_utc_ms, utc_to_server_s
from .gate import GoldRefused, research_session
from .live import host_dir, live_status, status_age_min
from .settings import common_files, paths
from .tester import TesterLock

log = logging.getLogger(__name__)
CONTROL_FILE = "control_live.txt"
KILL_ALL_FILE = "botterter_gold_kill"      # every GOLD EA on this PC (`fx gold kill`), not only the live one
WAIT_S = 60.0
POLL_S = 1.0
START_MARGIN_S = 300            # a rest from now on starts this long ago: the PC's clock may run ahead of the server's
MAX_AHEAD_DAYS = 60
MAX_WINDOW_H = 7 * 24
MAX_WINDOWS = 24
QUIET_S = 120                   # the server's clock stands still for this long: no ticks, the market is closed
# New York + 7 h: the exchange's hours stand still on this clock all year. The server's shows them an hour earlier in
# the weeks when US and EU summer time differ (Risk.mqh Clock)
MARKET_CLOCK = "ny_close"
# (2026-12-26, human decision) XM takes its MT5 servers down every Saturday: the terminals here lost them at 17:20 JST
# on 12-19 and 12-26 and were back by 17:35. Its hours, 10:05-10:35 on the server's clock (17:05 JST in winter, 16:05
# in summer), and 5 minutes to connect again
MAINTENANCE_S = (10 * 3600 + 5 * 60, 10 * 3600 + 40 * 60)
JST = timezone(timedelta(hours=9))
WEEKDAY_JA = "月火水木金土日"
# operations: what the status file must show (_done)
KILL, RESUME, PAUSE, UNPAUSE, REST, EVENT, CANCEL, STOP = (
    "kill", "resume", "pause", "unpause", "rest", "event", "cancel", "stop")


class ControlBusy(RuntimeError):
    """Another process has held the control file's lock for too long: the operation was not done."""


# ------------------------------------------------------------------ the file
def control_path(g: dict) -> Path:
    return host_dir(g) / CONTROL_FILE


def server_now(g: dict, now_s: float | None = None) -> int:
    """The server clock (s) at the UTC instant now_s."""
    return utc_to_server_s(int((time.time() if now_s is None else now_s) * 1000), g["server_time"])


def quiet(g: dict, s: dict, now_s: float | None = None) -> bool:
    """The server's clock in a status file stands still: no ticks, the market is closed."""
    return server_now(g, now_s) - int(s.get("server_time") or 0) > QUIET_S


def _weekend(day: int) -> bool:
    return (day + 3) % 7 >= 5                  # days since 1970-01-01, a Thursday


def _hours(limits: dict, day: int) -> tuple[int, int] | None:
    """When the market opens and closes on a day (since 1970), in seconds of MARKET_CLOCK; None at the weekend."""
    if _weekend(day):
        return None
    early = limits["early_closes"].get(str(date(1970, 1, 1) + timedelta(days=day)), "24:00")
    begin = limits["daily_open_hour"] * 60 + limits["daily_open_minute"]
    end = min(limits["daily_close_hour"] * 60 + limits["daily_close_minute"], int(early[:2]) * 60 + int(early[3:]))
    return day * 86400 + begin * 60, day * 86400 + end * 60


def in_hours(limits: dict, now_s: float) -> bool:
    """Inside the trading hours of the limits: a weekday, between the daily open and the close of that day?"""
    t = utc_to_server_s(int(now_s * 1000), MARKET_CLOCK)
    h = _hours(limits, t // 86400)
    return h is not None and h[0] <= t < h[1]


def maintenance(g: dict, now_s: float) -> bool:
    """XM's weekly maintenance: a terminal that is not connected is no fault then."""
    day, second = divmod(server_now(g, now_s), 86400)
    return (day + 3) % 7 == 5 and MAINTENANCE_S[0] <= second < MAINTENANCE_S[1]


def closed(g: dict, s: dict, limits: dict | None, now_s: float) -> bool:
    """The market is closed: outside the trading hours, or without ticks when the status file was written (a holiday,
    which the limits do not name). limits None: they cannot be read, only the ticks count."""
    return quiet(g, s, float(s.get("ts_utc") or 0)) or (limits is not None and not in_hours(limits, now_s))


def opens(limits: dict | None, now_s: float) -> float | None:
    """When the closed market opens again (UTC s). None = not known: it is a holiday, or the day before was an early
    close, which a holiday can follow."""
    if limits is None or in_hours(limits, now_s):
        return None
    t = utc_to_server_s(int(now_s * 1000), MARKET_CLOCK)
    day = t // 86400
    while (h := _hours(limits, day)) is None or h[0] <= t:
        day += 1
    if str(date(1970, 1, 1) + timedelta(days=day - 1)) in limits["early_closes"]:
        return None
    return server_to_utc_ms(h[0] * 1000, MARKET_CLOCK) / 1000


def _session(limits: dict, now_s: float) -> tuple[float, float]:
    """The opening and the close (UTC s) of the last trading day that had begun by now."""
    t = utc_to_server_s(int(now_s * 1000), MARKET_CLOCK)
    day = t // 86400
    while (h := _hours(limits, day)) is None or h[0] > t:
        day -= 1
    return server_to_utc_ms(h[0] * 1000, MARKET_CLOCK) / 1000, server_to_utc_ms(h[1] * 1000, MARKET_CLOCK) / 1000


def opened(limits: dict | None, now_s: float) -> float:
    """Since when (UTC s) the market has been open; 0 = not known."""
    return 0.0 if limits is None or not in_hours(limits, now_s) else _session(limits, now_s)[0]


def shut(limits: dict | None, a: float, b: float) -> bool:
    """The market is closed from a to b (UTC s), as far as that is known."""
    return limits is not None and not in_hours(limits, a) and b <= (opens(limits, a) or 0)


def utc_of(g: dict, server_s: float) -> float:
    return server_to_utc_ms(int(server_s) * 1000, g["server_time"]) / 1000


def jst_text(g: dict, server_s: float) -> str:
    d = datetime.fromtimestamp(utc_of(g, server_s), tz=JST)
    return f"{d.month}/{d.day} {d:%H:%M}"


def jst_day_text(utc_s: float) -> str:
    """12/28（月）08:05"""
    d = datetime.fromtimestamp(utc_s, tz=JST)
    return f"{d.month}/{d.day}（{WEEKDAY_JA[d.weekday()]}）{d:%H:%M}"


def read_control(g: dict) -> dict:
    """{id, pause, windows: [{from, to, name}], stops: [{magic, name, version, why}]} (server seconds)."""
    out: dict = {"id": 0, "pause": False, "windows": [], "stops": []}
    p = control_path(g)
    for i in range(40):
        try:
            text = p.read_text(encoding="utf-8")
            break
        except FileNotFoundError:
            return out
        except PermissionError:                # the EA reads it, or it is being replaced
            if i == 39:
                raise
            time.sleep(0.05)
    lines = [ln.partition("=") for ln in text.splitlines()]
    for k, _, v in lines:
        if k == "meta":
            try:
                return {**out, **json.loads(v)}
            except ValueError:
                break
    # written by hand or damaged: what the EA would read from it
    for k, _, v in lines:
        if k == "id" and v.isdigit():
            out["id"] = int(v)
        elif k == "pause":
            out["pause"] = v == "1"
        elif k == "stop" and v.isdigit():
            out["stops"].append({"magic": int(v), "name": "", "version": "", "why": ""})
        elif k == "window" and v.count("-") == 1 and v.replace("-", "").isdigit():
            a, b = v.split("-")
            out["windows"].append({"from": int(a), "to": int(b), "name": ""})
    return out


def render(st: dict) -> str:
    lines = [f"id={int(st['id'])}"] + (["pause=1"] if st["pause"] else [])
    lines += [f"window={int(w['from'])}-{int(w['to'])}" for w in st["windows"]]
    lines += [f"stop={int(s['magic'])}" for s in st["stops"]]
    return "\r\n".join(lines + ["meta=" + json.dumps(st), "end=1"]) + "\r\n"


def _change(g: dict, change: Callable[[dict], object]) -> dict:
    """Read, change and replace the file under its lock. `change` edits the state; False = nothing to write."""
    if research_session():
        raise GoldRefused("the live host is never operated from research sessions")
    p = control_path(g)
    lock = TesterLock(p.with_suffix(".lock"), stale_s=30.0)
    if not lock.acquire(wait_s=10.0, poll_s=0.1):
        raise ControlBusy(f"{lock.p} is held by another process")
    try:
        st = read_control(g)
        if change(st) is False:
            return st
        now = server_now(g)
        st["windows"] = sorted((w for w in st["windows"] if w["to"] > now), key=lambda w: (w["from"], w["to"]))
        st["id"] = max(int(st["id"]) + 1, int(time.time()))      # never one the EA has seen, also after a lost file
        tmp = p.with_suffix(".tmp")
        tmp.write_bytes(render(st).encode("utf-8"))
        replace_atomic(tmp, p)
        return st
    finally:
        lock.release()


# ------------------------------------------------------------------ the operations
def set_pause(g: dict, on: bool) -> dict:
    def change(st):
        st["pause"] = bool(on)
    return _change(g, change)


def add_window(g: dict, start_utc_s: float, end_utc_s: float, name: str) -> dict:
    """No position and no new trade from start to end (UTC s). GoldRefused when the times make no sense."""
    a, b, now = server_now(g, start_utc_s), server_now(g, end_utc_s), server_now(g)
    if b <= now:
        raise GoldRefused("終わりの時刻がもう過ぎています")
    if b <= a or b - a > MAX_WINDOW_H * 3600:
        raise GoldRefused(f"時間帯は 1 分以上、{MAX_WINDOW_H // 24} 日以内にしてください")
    if a > now + MAX_AHEAD_DAYS * 86400:
        raise GoldRefused(f"登録できるのは {MAX_AHEAD_DAYS} 日先までです")

    def change(st):
        if sum(w["to"] > now for w in st["windows"]) >= MAX_WINDOWS:
            raise GoldRefused(f"登録は {MAX_WINDOWS} 件までです。要らないものを取り消してください")
        st["windows"] = [w for w in st["windows"] if (w["from"], w["to"]) != (a, b)]
        st["windows"].append({"from": a, "to": b, "name": name[:60]})
    return _change(g, change)


def rest(g: dict, end_utc_s: float, name: str = "決済して休む") -> dict:
    """Close everything now and trade nothing until then."""
    return add_window(g, time.time() - START_MARGIN_S, end_utc_s, name)


def _next_weekday(g: dict, day: int) -> float:
    """The start (UTC s) of the first weekday after a server day (06:00 or 07:00 JST)."""
    day += 1
    while _weekend(day):
        day += 1
    return utc_of(g, day * 86400)


def next_day_utc_s(g: dict, now_s: float | None = None) -> float:
    """The start of the next weekday on the server clock."""
    return _next_weekday(g, server_now(g, now_s) // 86400)


def gold_day(g: dict, limits: dict | None, server_s: float) -> int:
    """The server day (since 1970) that the EA is in at this time of the server's clock. It begins one with the first
    tick of gold (Framework.mqh NewDay). The currencies quote an hour before that and move the clock past midnight, so
    in a closed market it is still in the day of the last ticks (2026-12-26)."""
    now = utc_of(g, server_s)
    if limits is not None and not in_hours(limits, now):
        server_s = server_now(g, _session(limits, now)[1] - 1)
    return int(server_s) // 86400


def day_end_utc_s(g: dict, limits: dict | None, server_s: float) -> float:
    """When the day that the EA is in at this time of the server's clock is over (UTC s)."""
    return _next_weekday(g, gold_day(g, limits, server_s))


def cancel_window(g: dict, start: int, end: int) -> dict:
    """Drop one window (its server seconds, as in read_control)."""
    def change(st):
        kept = [w for w in st["windows"] if (int(w["from"]), int(w["to"])) != (int(start), int(end))]
        if len(kept) == len(st["windows"]):
            raise GoldRefused("その予定はもうありません")
        st["windows"] = kept
    return _change(g, change)


def stop_module(g: dict, magic: int, name: str, version: str, why: str) -> dict:
    """The live host closes this module's position and takes no new trade for it, until the module leaves the build."""
    def change(st):
        if any(int(s["magic"]) == int(magic) for s in st["stops"]):
            return False
        st["stops"].append({"magic": int(magic), "name": name, "version": version, "why": why})
    return _change(g, change)


def forget_stops(g: dict, magics: set[int]) -> dict:
    """Drop the stops of modules the running build (its magics) no longer has."""
    def change(st):
        kept = [s for s in st["stops"] if int(s["magic"]) in magics]
        if len(kept) == len(st["stops"]):
            return False
        st["stops"] = kept
    if not read_control(g)["stops"]:
        return {}
    return _change(g, change)


def clear(g: dict) -> dict:
    """Take back everything asked of the live host (the end of a rehearsal). The kill switch is another file."""
    def change(st):
        if not (st["pause"] or st["windows"] or st["stops"]):
            return False
        st.update(pause=False, windows=[], stops=[])
    return _change(g, change)


# ------------------------------------------------------------------ did it work?
def open_positions(s: dict | None) -> list[dict]:
    """The live host's open positions from its status file (pos=)."""
    out = []
    for part in ((s or {}).get("pos") or "").split(";"):
        f = part.split(":")
        if len(f) != 8 or not f[0].isdigit():
            continue
        out.append({"magic": int(f[0]), "side": f[1], "lots": float(f[2]), "price": float(f[3]), "sl": float(f[4]),
                    "tp": float(f[5]), "profit": float(f[6]), "time": int(f[7])})
    return out


def position_count(s: dict | None) -> int:
    return max(int((s or {}).get("positions") or 0), len(open_positions(s)))


@dataclass(frozen=True)
class Effect:
    ok: bool
    text: str
    status: dict | None = None
    waits: bool = False             # a rest that the EA has, in a closed market: `text` says what it will do


def _done(s: dict, op: str, control_id: int, magic: int | None) -> bool:
    if op == KILL:
        return s.get("killed") == "1" and position_count(s) == 0
    if op == RESUME:
        return s.get("killed") == "0"
    if int(s.get("control") or 0) < control_id:          # a later id holds this change too
        return False
    if op == PAUSE:
        return s.get("paused") == "1"
    if op == UNPAUSE:
        return s.get("paused") == "0"
    if op == REST:
        return s.get("manual_window") == "1" and position_count(s) == 0
    if op == STOP:
        return all(p["magic"] != magic for p in open_positions(s))
    return True


def running(control: dict, server_s: float) -> list[dict]:
    """The windows of read_control that are on at this server time."""
    return [w for w in control["windows"] if w["from"] <= server_s < w["to"]]


def chain_end(windows: list[dict], t: float) -> float | None:
    """When the window that is on at t is over, with all that touch it ({from, to} on the clock of t); None: none is."""
    end = None
    for w in sorted(windows, key=lambda w: w["from"]):
        if w["to"] > t and w["from"] <= (t if end is None else end):
            end = max(w["to"], end or 0)
    return end


# what helps now, for a human with a phone. In a rehearsal the EA trades on another account than 本番 (2026-12-25)
PHONE = ("急ぐときは、スマホの MT5 アプリで本番の口座（リハーサル中は 2 つ目のデモ口座）を開き、「トレード」で建玉を左にスワイプすると"
         "決済できます。")
AT_XM = "建玉の損切りと利確は XM のサーバーで効いています。"


def _others(s: dict) -> str:
    n = int(s.get("other_positions") or 0)
    return f"ほかに、EA が触らない手動などの建玉が {n} 件あります。" if n else ""


def able(s: dict) -> bool:
    """The EA can send orders: MT5 is connected and algo trading is on."""
    return s.get("connected") == s.get("terminal_trade_allowed") == s.get("ea_trade_allowed") == "1"


def _in_closed_market(s: dict, limits: dict | None, until: float | None, now: float) -> str:
    """What a rest that the EA has will do: nothing can be closed or bought before the market opens."""
    n, at = position_count(s), opens(limits, now)
    end = "休みの終わり" if until is None else jst_day_text(until) + " "
    text = "いま市場は閉まっています。"
    if at is None:                             # a holiday: it may open after the rest is over
        return text + (f"市場が {end}までに開いたら、EA が建玉 {n} 件を閉じ、{end}まで取引しません。開くのがそれよりあとなら、建玉はそのまま残ります。"
                       if n else f"市場が開いても、{end}までは取引しません。")
    if until is not None and until <= at:
        return (f"{text}この休みは、市場が開く前に終わるので（休みは {end}まで、市場が開くのは {jst_day_text(at)}）、何も決済せず、"
                f"取引も止めません。{f'建玉 {n} 件はそのまま残ります。' if n else ''}"
                "市場が開いたあとも止めておくなら、新規の停止か全停止を使ってください。")
    if n:
        text += f"建玉 {n} 件は、{jst_day_text(at)} に市場が開いたら、EA が閉じます。そのあとも、"
    else:
        text += f"{jst_day_text(at)} に開いたあとも、"
    return f"{text}{end}までは取引しません。"


def _why_not(g: dict, s: dict | None, op: str, asked: float, now: float, magic: int | None = None,
             limits: dict | None = None) -> str:
    """magic: the module that is stopped; the others' positions stay."""
    age = status_age_min(s, now)
    if s is None or age is None:
        return f"本番の EA が動いていません（状態ファイルがありません）。{AT_XM}{PHONE}"
    if int(float(s["ts_utc"])) < int(asked):
        ago = f"{age * 60:.0f} 秒" if age < 3 else f"{age:.0f} 分"
        return (f"本番の EA から {ago}間応答がありません。MT5 が落ちているか、EA がチャートから外れています。"
                f"起動すれば、そのときに効きます。{AT_XM}{PHONE}")
    if op not in (KILL, RESUME) and "control" not in s:
        return "動いている本番 EA が古いビルドなので、この操作を受け取れません。「全停止」は使えます。"
    n = position_count(s) if magic is None else sum(p["magic"] == magic for p in open_positions(s))
    if s.get("connected") != "1":
        return f"本番の MT5 が XM のサーバーにつながっていません（建玉 {n} 件）。つながれば効きます。{AT_XM}{PHONE}"
    if not able(s):
        return f"本番の MT5 で自動売買がオフなので、EA は注文も決済も出せません（建玉 {n} 件）。{AT_XM}{PHONE}"
    if op == RESUME and (common_files(g) / KILL_ALL_FILE).exists():
        return "PC 側の全体停止（`botterter fx gold kill`）が入ったままです。PC で `botterter fx gold kill --off` が要ります。"
    if n and op in (KILL, REST, STOP):
        if closed(g, s, limits, now):
            return f"市場が閉まっているので、建玉 {n} 件をまだ決済できません。開いたら EA が決済します。"
        return f"建玉 {n} 件の決済がまだ通っていません。EA は 5 秒おきに出し直しています。{PHONE}"
    return f"本番の EA がまだ反映していません（建玉 {n} 件）。{PHONE if n else ''}"


def why_open(g: dict, s: dict, limits: dict | None = None) -> str:
    """What keeps the live host from closing the positions it should close (its status file is fresh)."""
    return _why_not(g, s, KILL, 0.0, time.time(), limits=limits)


def wait_effect(g: dict, op: str, control_id: int = 0, magic: int | None = None, wait_s: float = WAIT_S,
                asked: float | None = None, clock: Callable[[], float] = time.time,
                sleep: Callable[[float], None] = time.sleep, *, limits: dict | None = None,
                until: float | None = None) -> Effect:
    """Wait until a status file written after the request (`asked`) shows its effect; else why it does not. limits: the
    market's hours (None: they cannot be read). until: the end (UTC s) of a rest, which in a closed market is done when
    the EA has it."""
    t0 = clock()
    asked = t0 if asked is None else asked
    while True:
        s = live_status(g)
        now = clock()
        if s is not None and int(float(s.get("ts_utc") or 0)) >= int(asked):
            if op == REST and int(s.get("control") or 0) >= control_id and able(s) and closed(g, s, limits, now):
                text = "本番の EA に届きました。" + _in_closed_market(s, limits, until, now) + _others(s)
                return Effect(True, text, s, waits=True)
            if _done(s, op, control_id, magic):
                return Effect(True, f"本番の EA が {max(now - asked, 0):.0f} 秒で反映しました（建玉 {position_count(s)} 件）。"
                                    + _others(s), s)
        if now - t0 >= wait_s:
            return Effect(False, _why_not(g, s, op, asked, now, magic, limits), s)
        sleep(POLL_S)


# ------------------------------------------------------------------ the record
def ops_log_path(root: Path | None = None) -> Path:
    return paths(root).state / "live_ops.jsonl"


def log_op(op: str, text: str, who: str, root: Path | None = None, ok: bool | None = None) -> None:
    """One line per operation (ok None: no answer of the EA is expected)."""
    p = ops_log_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8", newline="\n") as f:
        r = {"ts": time.time(), "op": op, "text": text, "who": who, "ok": ok}
        f.write(json.dumps(r, ensure_ascii=False) + "\n")


def read_ops(root: Path | None = None, since_s: float = 0.0, until_s: float = float("inf")) -> list[dict]:
    out = []
    try:
        lines = ops_log_path(root).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return out
    for line in lines:
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if since_s <= float(r.get("ts") or 0) < until_s:
            out.append(r)
    return out
