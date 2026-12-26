"""GOLD EA lane, operating the live account from outside the terminal (human decision 2026-12-24): the control file
the live host reads, what an operation answers, the rule that takes a module out of live, and the parts of the EA
behind it."""
from __future__ import annotations

import asyncio
import inspect
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
import yaml

from gold_helpers import ROOT, FakeLauncher, gold_cfg
from test_fx_gold_live import _approved, _live_cfg, _live_trades, _status, portable_terminal, root  # noqa: F401

from botterter.fx.gold import control as C
from botterter.fx.gold import live as L
from botterter.fx.gold.forward import server_date
from botterter.fx.gold.gate import GoldRefused
from botterter.fx.gold.mql import FRAMEWORK_FILES
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import load_gold_limits, paths, render_limits_mqh

GOLD_INC = ROOT / "mql5" / "Include" / "Botterter" / "Gold"


def _lines(g) -> list[str]:
    raw = C.control_path(g).read_bytes()
    assert b"\n" not in raw.replace(b"\r\n", b"")                     # the EA reads CRLF lines
    return raw.decode("ascii").splitlines()                           # ASCII: names are escaped in meta=


# ---------------------------------------------------------------- the control file
def test_the_control_file_holds_every_order_until_it_is_taken_back(tmp_path, root):
    _, g = _live_cfg(tmp_path, root)
    now = time.time()
    a = C.set_pause(g, True)
    b = C.stop_module(g, 78003, "gold_x", "abc", "手動")
    c = C.add_window(g, now + 3600, now + 7200, "FRB 議長の講演")
    assert a["id"] < b["id"] < c["id"]
    lines = _lines(g)
    w = c["windows"][0]
    assert lines[0] == f"id={c['id']}" and lines[-1] == "end=1"
    assert "pause=1" in lines and "stop=78003" in lines and f"window={w['from']}-{w['to']}" in lines
    assert w["to"] - w["from"] == 3600 and w["from"] == C.server_now(g, now + 3600)      # the server's clock
    assert C.read_control(g) == c and c["windows"][0]["name"] == "FRB 議長の講演"
    assert C.stop_module(g, 78003, "gold_x", "abc", "again")["id"] == c["id"]            # already stopped: no new file
    d = C.set_pause(g, False)
    assert "pause=1" not in _lines(g) and "stop=78003" in _lines(g) and len(d["windows"]) == 1
    C.cancel_window(g, w["from"], w["to"])
    with pytest.raises(GoldRefused):
        C.cancel_window(g, w["from"], w["to"])
    assert C.forget_stops(g, {78003})["stops"] and not C.forget_stops(g, {78004})["stops"]
    assert [x for x in _lines(g) if not x.startswith("meta=")] == [f"id={C.read_control(g)['id']}", "end=1"]


def test_a_new_id_after_the_file_was_lost_and_ended_windows_go(tmp_path, root):
    _, g = _live_cfg(tmp_path, root)
    first = C.set_pause(g, True)["id"]
    second = C.set_pause(g, True)["id"]
    C.control_path(g).unlink()
    assert C.read_control(g)["id"] == 0
    assert first < second and C.set_pause(g, True)["id"] >= first        # never one of a lost file from before
    st = C.rest(g, time.time() + 1.5)
    assert st["windows"][0]["from"] <= C.server_now(g) - C.START_MARGIN_S + 1
    time.sleep(2.0)
    assert C.set_pause(g, False)["windows"] == []


def test_windows_that_make_no_sense_are_refused(tmp_path, root):
    _, g = _live_cfg(tmp_path, root)
    now = time.time()
    far = now + 61 * 86400
    for a, b in ((now - 7200, now - 3600), (now + 100, now + 50), (now, now + 8 * 86400), (far, far + 60)):
        with pytest.raises(GoldRefused):
            C.add_window(g, a, b, "x")
    assert not C.control_path(g).exists()
    for i in range(C.MAX_WINDOWS):
        C.add_window(g, now + 100 + i, now + 200 + i, "x")
    with pytest.raises(GoldRefused, match="件まで"):
        C.add_window(g, now + 5000, now + 6000, "x")


def test_two_processes_do_not_overwrite_each_other(tmp_path, root, monkeypatch):
    _, g = _live_cfg(tmp_path, root)
    lock = C.control_path(g).with_suffix(".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("{}", encoding="utf-8")
    real = C.TesterLock.acquire
    monkeypatch.setattr(C.TesterLock, "acquire", lambda self, wait_s, poll_s: real(self, 0.2, 0.05))
    with pytest.raises(C.ControlBusy):
        C.set_pause(g, True)
    assert not C.control_path(g).exists()
    old = time.time() - 60
    os.utime(lock, (old, old))                                          # left by a process that died
    assert C.set_pause(g, True)["pause"] and not lock.exists()


def test_a_file_written_by_hand_is_read_like_the_ea_reads_it(tmp_path, root):
    _, g = _live_cfg(tmp_path, root)
    p = C.control_path(g)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("id=7\npause=1\nwindow=100-200\nstop=78005\nend=1\n", encoding="utf-8")
    st = C.read_control(g)
    assert (st["id"], st["pause"]) == (7, True)
    assert st["windows"] == [{"from": 100, "to": 200, "name": ""}] and st["stops"][0]["magic"] == 78005


def test_research_sessions_operate_nothing(tmp_path, root, monkeypatch):
    _, g = _live_cfg(tmp_path, root)
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", "1")
    for fn in (lambda: C.set_pause(g, True), lambda: C.rest(g, time.time() + 60),
               lambda: C.stop_module(g, 78001, "x", "v", "")):
        with pytest.raises(GoldRefused):
            fn()
    assert not C.control_path(g).exists()


def test_the_next_trading_day_skips_the_weekend(tmp_path, root):
    _, g = _live_cfg(tmp_path, root)
    g["server_time"] = "eet"
    utc = lambda *a: datetime(*a, tzinfo=timezone.utc).timestamp()      # noqa: E731
    assert C.next_day_utc_s(g, utc(2026, 12, 23, 10)) == utc(2026, 12, 23, 22)     # Wed -> Thu 00:00 server = 07:00 JST
    assert C.next_day_utc_s(g, utc(2026, 12, 25, 10)) == utc(2026, 12, 27, 22)      # Fri -> Mon 00:00 server
    assert C.next_day_utc_s(g, utc(2027, 7, 1, 10)) == utc(2027, 7, 1, 21)          # summer: 06:00 JST
    assert C.jst_text(g, C.server_now(g, utc(2026, 12, 23, 22))) == "12/24 07:00"


# ---------------------------------------------------------------- the market's hours
def _utc(*a):
    return datetime(*a, tzinfo=timezone.utc).timestamp()


@pytest.mark.parametrize("now, closed, opens", [
    (_utc(2026, 12, 16, 13, 50), False, None),
    (_utc(2026, 12, 16, 21, 54), False, None),
    (_utc(2026, 12, 16, 21, 56), True, _utc(2026, 12, 16, 23, 5)),         # the daily break, 23:55 to 01:05 there
    (_utc(2026, 12, 16, 23, 4), True, _utc(2026, 12, 16, 23, 5)),
    (_utc(2026, 12, 16, 23, 6), False, None),
    (_utc(2026, 12, 18, 22, 0), True, _utc(2026, 12, 20, 23, 5)),           # the weekend: Monday 08:05 in Japan
    (_utc(2026, 12, 19, 12, 0), True, _utc(2026, 12, 20, 23, 5)),
    (_utc(2026, 7, 2, 21, 30), True, _utc(2026, 7, 2, 22, 5)),              # summer time: an hour earlier in UTC
    (_utc(2027, 3, 16, 20, 50), False, None),                                 # the US has summer time, the EU not yet:
    (_utc(2027, 3, 16, 20, 56), True, _utc(2027, 3, 16, 22, 5)),            # 22:55 to 00:05 on the server (Risk.mqh)
    (_utc(2027, 3, 16, 22, 6), False, None),
    (_utc(2026, 12, 24, 17, 59), False, None),
    (_utc(2026, 12, 24, 18, 1), True, None),                                  # an early close: the next day may be off
    (_utc(2026, 12, 25, 22, 30), True, _utc(2026, 12, 27, 23, 5)),
])
def test_the_market_is_closed_outside_the_hours_of_the_limits(tmp_path, root, now, closed, opens):
    _, g = _live_cfg(tmp_path, root)
    g["server_time"] = "eet"
    lim = load_gold_limits(ROOT)
    s = {"ts_utc": str(int(now)), "server_time": str(C.server_now(g, now))}         # a tick a moment ago
    assert C.closed(g, s, lim, now) == closed and C.opens(lim, now) == opens
    assert not C.closed(g, s, None, now)                                       # limits that cannot be read: the ticks


def test_a_whole_window_can_lie_in_a_closed_market():
    lim, at = load_gold_limits(ROOT), lambda *a: datetime(*a, tzinfo=C.JST).timestamp()
    assert C.shut(lim, at(2027, 1, 9, 12), at(2027, 1, 11, 8)) and not C.shut(None, 0, 1)
    assert not C.shut(lim, at(2027, 1, 9, 12), at(2027, 1, 11, 9))                          # Monday opens at 08:05
    assert not C.shut(lim, at(2027, 1, 8, 12), at(2027, 1, 9, 12))                          # Friday is open
    assert not C.shut(lim, at(2026, 12, 25, 6), at(2026, 12, 25, 7))                        # when it opens is not known


@pytest.mark.parametrize("now, day, end", [
    (_utc(2026, 12, 29, 13, 0), "2026-12-29", _utc(2026, 12, 29, 22)),           # Tuesday 22:00 in Japan
    (_utc(2026, 12, 29, 21, 59), "2026-12-29", _utc(2026, 12, 29, 22)),
    (_utc(2026, 12, 29, 22, 20), "2026-12-29", _utc(2026, 12, 29, 22)),          # Wednesday 07:20: no gold yet
    (_utc(2026, 12, 29, 23, 5), "2026-12-30", _utc(2026, 12, 30, 22)),           # gold's first tick
    (_utc(2026, 12, 18, 21, 54), "2026-12-18", _utc(2026, 12, 20, 22)),          # Friday: until Monday 07:00
    (_utc(2026, 12, 20, 22, 30), "2026-12-18", _utc(2026, 12, 20, 22)),          # and still that Friday on Monday 07:30
    (_utc(2026, 7, 2, 21, 30), "2026-07-02", _utc(2026, 7, 2, 21)),              # summer time: 06:00 in Japan
    (_utc(2027, 3, 16, 21, 30), "2027-03-16", _utc(2027, 3, 16, 22)),            # summer time in the US, not in the EU
    (_utc(2027, 3, 16, 22, 3), "2027-03-16", _utc(2027, 3, 16, 22)),
    (_utc(2027, 3, 16, 22, 5), "2027-03-17", _utc(2027, 3, 17, 22)),
])
def test_the_ea_begins_its_day_with_golds_first_tick(tmp_path, root, now, day, end):
    """(2026-12-26, Framework.mqh NewDay) The currencies quote an hour before gold and move the server's clock past
    midnight: a second alert of the day's loss limit, with an end that was a day too late."""
    _, g = _live_cfg(tmp_path, root)
    g["server_time"] = "eet"
    lim, clock = load_gold_limits(ROOT), C.server_now(g, now)
    assert str(pd.Timestamp(C.gold_day(g, lim, clock) * 86400, unit="s").date()) == day
    assert C.day_end_utc_s(g, lim, clock) == end
    assert C.gold_day(g, None, clock) == clock // 86400                          # limits that cannot be read: midnight
    assert C.day_end_utc_s(g, lim, 0) < now                                      # an EA before its first quote


def test_since_when_the_market_is_open():
    lim, first = load_gold_limits(ROOT), _utc(2026, 12, 29, 23, 5)
    assert C.opened(lim, first) == C.opened(lim, _utc(2026, 12, 30, 21, 50)) == first
    assert C.opened(lim, first - 1) == C.opened(None, first) == 0.0


def test_a_long_silence_is_told_in_minutes(tmp_path):
    g = {"server_time": "ny_close"}
    s = {"ts_utc": "1000", "positions": "0"}
    assert "90 秒間応答がありません" in C._why_not(g, s, C.PAUSE, 2000, 1090)
    assert "200 分間応答がありません" in C._why_not(g, s, C.PAUSE, 2000, 13000)


def test_a_market_without_ticks_is_closed_on_a_weekday_too(tmp_path, root):
    """A holiday: the limits do not name it, so nobody knows when it opens. An old status file says nothing."""
    _, g = _live_cfg(tmp_path, root)
    g["server_time"] = "eet"
    now, lim = _utc(2026, 12, 25, 12), load_gold_limits(ROOT)
    s = {"ts_utc": str(int(now)), "server_time": str(C.server_now(g, now) - 3600)}
    assert C.closed(g, s, lim, now) and C.closed(g, s, None, now) and C.opens(lim, now) is None
    s = {"ts_utc": str(int(now) - 240), "server_time": str(C.server_now(g, now) - 240)}
    assert not C.closed(g, s, lim, now)                                        # MT5 has been silent for four minutes


def test_rests_that_touch_each_other_are_one():
    w = [{"from": 50, "to": 60}, {"from": 0, "to": 10}, {"from": 5, "to": 8}, {"from": 10, "to": 20},
         {"from": 21, "to": 30}]
    assert C.chain_end(w, 1) == C.chain_end(w, 15) == 20 and C.chain_end(w, 55) == 60
    assert C.chain_end(w, 20) is None and C.chain_end([], 1) is None


# ---------------------------------------------------------------- did it work?
class Ea:
    """A live host that acts `after` seconds later: the fake clock's sleep writes its status file. Until then the one
    from 20 s before the request is there."""

    def __init__(self, g, after=4, **status):
        self.g, self.t0, self.t, self.after, self.status = g, time.time(), time.time(), after, status
        _status(g, ts_utc=str(int(self.t0) - 20))

    def clock(self):
        return self.t

    def sleep(self, s):
        self.t += s
        if self.after is not None and self.t - self.t0 >= self.after:
            _status(self.g, ts_utc=str(int(self.t)), server_time=str(C.server_now(self.g, self.t)), **self.status)

    def wait(self, op, **kw):
        return C.wait_effect(self.g, op, clock=self.clock, sleep=self.sleep, **kw)


def test_an_operation_is_confirmed_by_the_ea(tmp_path, root):
    _, g = _live_cfg(tmp_path, root)
    pos = "78003:buy:0.01:2650.10:2640.00:2670.00:-120.50:1798000000"
    ok = Ea(g, killed="1", positions="0", other_positions="2").wait(C.KILL)
    assert ok.ok and "4 秒" in ok.text and "手動などの建玉が 2 件" in ok.text
    assert not Ea(g, killed="1", positions="1", pos=pos).wait(C.KILL).ok
    assert Ea(g, control="10", paused="1").wait(C.PAUSE, control_id=10).ok
    assert Ea(g, control="11", paused="1").wait(C.PAUSE, control_id=10).ok               # a later change holds it too
    assert not Ea(g, control="9", paused="1").wait(C.PAUSE, control_id=10).ok
    assert Ea(g, control="10", paused="0").wait(C.UNPAUSE, control_id=10).ok
    assert Ea(g, control="10", manual_window="1", positions="0").wait(C.REST, control_id=10).ok
    assert not Ea(g, control="10", manual_window="1", positions="1", pos=pos).wait(C.REST, control_id=10).ok
    assert not Ea(g, control="10", positions="1", pos=pos).wait(C.STOP, control_id=10, magic=78003).ok
    assert Ea(g, control="10", positions="1", pos=pos).wait(C.STOP, control_id=10, magic=78004).ok
    assert Ea(g, control="10").wait(C.EVENT, control_id=10).ok


def test_a_status_from_before_the_request_is_no_answer(tmp_path, root):
    _, g = _live_cfg(tmp_path, root)
    r = Ea(g, after=None).wait(C.RESUME)                                  # that one says killed=0
    assert not r.ok and "応答がありません" in r.text and "スマホの MT5" in r.text


@pytest.mark.parametrize("op, status, why", [
    (C.PAUSE, {}, "古いビルド"),
    (C.KILL, {"killed": "1", "positions": "1", "connected": "0"}, "サーバーにつながっていません"),
    (C.KILL, {"killed": "1", "positions": "2", "terminal_trade_allowed": "0"}, "自動売買がオフ"),
    (C.KILL, {"killed": "1", "positions": "1"}, "出し直しています"),
    (C.PAUSE, {"control": "3"}, "まだ反映していません"),
])
def test_what_is_in_the_way_is_said(tmp_path, root, op, status, why):
    _, g = _live_cfg(tmp_path, root)
    r = Ea(g, **status).wait(op, control_id=10)
    assert not r.ok and why in r.text, r.text


def test_a_closed_market_and_the_switch_for_every_ea_are_named(tmp_path, root):
    _, g = _live_cfg(tmp_path, root)
    ea = Ea(g, killed="1", positions="1")
    ea.sleep = lambda s: (setattr(ea, "t", ea.t + s),
                          _status(g, ts_utc=str(int(ea.t)), killed="1", positions="1",
                                  server_time=str(C.server_now(g, ea.t0) - 3600)))[0]
    assert "市場が閉まっている" in ea.wait(C.KILL).text
    (tmp_path / "common" / "botterter_gold_kill").write_text("x", encoding="utf-8")
    assert "fx gold kill --off" in Ea(g, killed="1").wait(C.RESUME).text
    assert "状態ファイルがありません" in C._why_not(g, None, C.KILL, 0.0, 1.0)


CLOSED = datetime(2026, 12, 19, 3, tzinfo=timezone.utc).timestamp()         # a Saturday, 12:00 in Japan


def _asleep(g, **status):
    """Seconds after a press at the weekend: the EA answers, its server's clock stands at Friday's last tick."""
    g["server_time"] = "eet"
    last = C.server_now(g, datetime(2026, 12, 18, 21, 54, 59, tzinfo=timezone.utc).timestamp())
    _status(g, ts_utc=str(int(CLOSED) + 3), server_time=str(last), **{"control": "10", "manual_window": "0", **status})
    return lambda until=None, **kw: C.wait_effect(g, C.REST, 10, asked=CLOSED, clock=lambda: CLOSED + 4, sleep=None,
                                                  wait_s=0, limits=load_gold_limits(ROOT), until=until, **kw)


def test_a_rest_in_a_closed_market_is_done_when_the_ea_has_it(tmp_path, root):
    """(2026-12-25) It said 「まだ終わっていません」: the EA's clock stands still, so its window has not begun there."""
    _, g = _live_cfg(tmp_path, root)
    tuesday, two = CLOSED + 3 * 86400, "78003:buy:0.01:1:1:1:1:1;78004:sell:0.01:1:1:1:1:1"
    e = _asleep(g)(tuesday)
    assert e.ok and e.waits and "市場は閉まっています" in e.text and "建玉" not in e.text
    assert "12/21（月）08:05 に開いたあとも、12/22（火）12:00 までは取引しません" in e.text
    e = _asleep(g, positions="2", pos=two)(tuesday)
    assert e.ok and "建玉 2 件は、12/21（月）08:05 に市場が開いたら、EA が閉じます" in e.text and "12/22（火）12:00 まで" in e.text
    e = _asleep(g, positions="2", pos=two)(CLOSED + 3600)
    assert e.ok and e.waits and "開く前に終わる" in e.text and "建玉 2 件はそのまま残ります" in e.text
    assert "12/19（土）13:00" in e.text and "12/21（月）08:05" in e.text and "全停止" in e.text and "閉じます" not in e.text
    assert "そのまま残ります" not in _asleep(g)(CLOSED + 3600).text


def test_a_rest_on_a_holiday_does_not_say_when_the_market_opens(tmp_path, root):
    _, g = _live_cfg(tmp_path, root)
    g["server_time"] = "eet"
    now = datetime(2026, 12, 25, 12, tzinfo=timezone.utc).timestamp()
    one = {"positions": "1", "pos": "78003:buy:0.01:1:1:1:1:1"}
    for limits, pos in ((load_gold_limits(ROOT), one), (None, one), (None, {})):
        _status(g, ts_utc=str(int(now)), server_time=str(C.server_now(g, now) - 50000), control="10", **pos)
        e = C.wait_effect(g, C.REST, 10, asked=now, wait_s=0, clock=lambda: now, limits=limits, until=now + 4 * 3600)
        assert e.ok and "市場は閉まっています" in e.text and "12/26（土）01:00 まで" in e.text and "取引しません" in e.text
        assert ("12/26（土）01:00 までに開いたら、EA が建玉 1 件を閉じ" in e.text and "そのまま残ります" in e.text) == bool(pos)


@pytest.mark.parametrize("status, why", [({"control": "9"}, "まだ反映していません"), ({"connected": "0"}, "つながっていません"),
                                         ({"ea_trade_allowed": "0"}, "自動売買がオフ")])
def test_a_rest_the_ea_cannot_carry_out_is_not_done_in_a_closed_market_either(tmp_path, root, status, why):
    _, g = _live_cfg(tmp_path, root)
    e = _asleep(g, **status)(CLOSED + 86400)
    assert not e.ok and not e.waits and why in e.text


def test_in_the_hour_before_the_opening_nothing_can_be_closed_either(tmp_path, root, monkeypatch):
    """(2026-12-26) 07:30 in Japan: the server's clock runs, gold does not trade. 全停止 and 外す said that the close does
    not go through, and to close by phone, which cannot work either."""
    _, g = _live_cfg(tmp_path, root)
    g["server_time"] = "eet"
    now, lim = _utc(2026, 12, 29, 22, 30), load_gold_limits(ROOT)
    _status(g, ts_utc=str(int(now)), server_time=str(C.server_now(g, now)), killed="1", control="10", positions="1",
            pos="78003:buy:0.01:1:1:1:1:1")
    ask = lambda op, **kw: C.wait_effect(g, op, 10, asked=now, wait_s=0, clock=lambda: now, **kw)      # noqa: E731
    for op, kw in ((C.KILL, {}), (C.STOP, {"magic": 78003})):
        e = ask(op, limits=lim, **kw)
        assert not e.ok and e.text == "市場が閉まっているので、建玉 1 件をまだ決済できません。開いたら EA が決済します。"
    assert "出し直しています" in ask(C.KILL).text                                  # the hours are not known
    monkeypatch.setattr(time, "time", lambda: now)
    assert "市場が閉まっている" in C.why_open(g, L.live_status(g), lim)


def test_a_halt_whose_file_is_missing_is_still_one(tmp_path, root):
    """(2026-12-26, Framework.mqh Halt) The EA stands still although it could not write that file; 稼働中 stood there,
    and 再開 had nothing to resume."""
    _, g = _live_cfg(tmp_path, root)
    now, week = int(time.time()), "week_loss: -8100 this week (-8.1% of 100000)"
    _status(g, killed="1", halt=week)
    assert L.halts(g) == [{"login": "123", "reason": week, "file": None}] and week in L.status_text(g, root)
    L.resume_live(g)
    assert L.halts(g) == []                                             # asked for: the EA takes it up within seconds
    (L.host_dir(g) / "resume_123.txt").write_text(f"{now - 60}\n", encoding="utf-8")       # that was an earlier 再開
    assert len(L.halts(g)) == 1
    (L.host_dir(g) / "halt_123.txt").write_text(f"{week}\t2026.12.24 13:31:00\n", encoding="utf-8")
    assert [Path(h["file"]).name for h in L.halts(g)] == ["halt_123.txt"]                   # once
    (L.host_dir(g) / "halt_123.txt").unlink()
    _status(g, killed="1")                                                                  # 全停止
    assert L.halts(g) == []


def test_a_second_全停止_keeps_the_time_of_the_first(tmp_path, root):
    """Since when the EA stands still tells which day it is in (ops/gold_holds.py)."""
    _, g = _live_cfg(tmp_path, root)
    p, old = L.kill_live(g, True, "app:1"), time.time() - 3600
    os.utime(p, (old, old))
    L.kill_live(g, True, "cli")
    assert p.stat().st_mtime == pytest.approx(old, abs=2) and "app:1" in p.read_text(encoding="utf-8")
    L.kill_live(g, False)
    assert not p.exists()


def test_the_way_to_close_by_phone_names_the_account(tmp_path, root):
    """(2026-12-25) In a rehearsal the EA trades on another account than 本番: who opened that one saw no position."""
    assert "スマホの MT5 アプリ" in C.PHONE and "本番の口座（リハーサル中は 2 つ目のデモ口座）" in C.PHONE
    _, g = _live_cfg(tmp_path, root)
    for kw in ({"connected": "0"}, {"terminal_trade_allowed": "0"}):
        text = Ea(g, killed="1", positions="1", **kw).wait(C.KILL).text
        assert C.PHONE in text and "損切りと利確は XM のサーバーで効いています" in text


def test_the_operations_of_a_day_are_kept(tmp_path, root):
    t0 = time.time()
    C.log_op("kill", "本番を全停止", "42", root, True)
    C.log_op("event", "イベントを登録", "42", root)
    with open(C.ops_log_path(root), "a", encoding="utf-8") as f:
        f.write("half a line\n")
    assert [r["op"] for r in C.read_ops(root, t0 - 1)] == ["kill", "event"]
    assert C.read_ops(root, t0 - 10, t0 - 5) == [] and C.read_ops(root / "none") == []
    assert json.loads(C.ops_log_path(root).read_text(encoding="utf-8").splitlines()[0])["text"] == "本番を全停止"


# ---------------------------------------------------------------- when a module leaves the live account (標準)
def _row(rs, gate_dd=-8.0, **kw):
    c, best, dd = 0.0, 0.0, 0.0
    for r in rs:
        c += r
        best = max(best, c)
        dd = min(dd, c - best)
    return {"status": "live", "rs": rs, "dd_r": dd, "limit_r": kw.pop("limit", 12.0), "e_short": 1.0, **kw}


def test_the_fall_from_the_best_has_a_limit_from_the_gate(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    assert L.removal_limit(-8.0, 1.0, g) == 12.0                          # 1.5 x the gate's largest drawdown
    assert L.removal_limit(-10.0, 1.0, g) == L.removal_limit(-40.0, 1.0, g) == 15.0       # at most 15 R
    assert L.removal_limit(None, 1.0, g) == L.removal_limit(0.0, 1.0, g) == 15.0
    assert L.decide_live(_row([5.0] + [-1.0] * 11), g) is None            # 11 R below the best
    why = L.decide_live(_row([5.0] + [-1.0] * 12), g)
    assert "12.0R 下がり" in why and "外す基準の 12.0R" in why
    assert L.decide_live(_row([-1.0] * 12), g)                            # from the first trade: below the start too
    assert L.decide_live(_row([5.0] + [-1.0] * 12 + [30.0]), g) == why    # asked later: the same answer


def test_a_version_whose_trades_vary_much_may_fall_by_25_r(tmp_path, root):  # noqa: F811
    """(human decision 2026-12-25) gold_slow_pool: 2.1 R a trade, 19.5 R down in its own gate test."""
    _, g, _m, magic, start, _ = _live_version(tmp_path, root, oos_max_dd_r=-19.5, sd_r_per_trade=2.1)
    assert L.removal_limit(-19.5, 2.1, g) == L.removal_limit(-19.5, 1.5, g) == 25.0
    assert [L.removal_limit(-19.5, sd, g) for sd in (1.49, None, float("nan"))] == [15.0] * 3
    assert L.removal_limit(-9.0, 2.1, g) == 13.5                          # 1.5 x the gate's drawdown is still a limit
    assert L.removal_limit(None, 2.1, g) == L.removal_limit(0.0, 2.1, g) == 15.0          # its drawdown is unknown
    lost = _live_trades(magic, start, 9, 0.0).assign(r=-1.0)              # three trades a day, each a full loss
    row, = L.judge_live(g, root, trades=lost.head(24), demo=pd.DataFrame())
    assert (row["dd_r"], row["limit_r"], row["why"]) == (-24.0, 25.0, None)
    row, = L.judge_live(g, root, trades=lost.head(25), demo=pd.DataFrame())
    assert "25.0R 下がり、外す基準の 25.0R" in row["why"]


def test_the_wider_limit_is_never_below_the_strict_one(tmp_path, root):  # noqa: F811
    for bad in ({"remove_wide_max_r": 14.0}, {"remove_wide_max_r": 101}, {"remove_wide_sd_r": 0}):
        with pytest.raises(ValueError, match="remove_wide"):
            gold_cfg(tmp_path, root, gold={"live": bad})


def test_a_loss_after_60_closes_takes_a_module_out(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    down, up = [1.0, -1.02] * 30, [1.0, -0.98] * 30
    assert L.decide_live(_row(down[:59]), g) is None and L.decide_live(_row(up), g) is None
    assert "60 回決済した時点の通算が -0.6R" in L.decide_live(_row(down), g)
    assert L.decide_live(_row(down + [5.0]), g)                           # asked later: the same answer
    late = up + [-1.0] + [0.0] * 18                                       # 79 closes, negative since the 61st
    assert L.decide_live(_row(late), g) is None and sum(late) < 0
    assert "80 回決済した時点" in L.decide_live(_row(late + [0.0]), g)


def test_the_older_reasons_still_count(tmp_path, root):  # noqa: F811
    _, g = _live_cfg(tmp_path, root)
    assert "大きく下回って" in L.decide_live(_row([0.1], e_short=20.0), g)
    assert "フォワードデモから外れました（終了）" == L.decide_live(_row([0.1], status="removed"), g)
    assert L.decide_live(_row([]), g) is None


def _live_version(tmp_path, root, days_ago=30, **summary):  # noqa: F811
    cfg, g = _live_cfg(tmp_path, root)
    m = _approved(root, summary={"oos_max_dd_r": -6.0, **summary})
    fake = FakeLauncher(root, tmp_path / "common")
    L.update_live_host(g, root, launcher=fake)
    with GoldRegistry(root=root) as reg:
        entered = time.time() - days_ago * 86400
        reg.db.execute("update forward_events set ts = ? where event = 'live_entered'", (entered,))
        reg.db.commit()
        magic = reg.slot(m.name, m.version)
    start = server_date(time.time() - (days_ago - 1) * 86400, "ny_close")
    return cfg, g, m, magic, start, fake


def test_a_live_row_compares_with_the_gate_and_the_demo(tmp_path, root):  # noqa: F811
    _, g, _m, magic, start, _ = _live_version(tmp_path, root)
    live = _live_trades(magic, start, 12, 0.2)
    demo = live.assign(run_id="fwd-x", r=live["r"] + 0.1, signal_time=live["signal_time"] + pd.Timedelta(seconds=40))
    demo.loc[demo.index[0], "signal_time"] += pd.Timedelta(minutes=30)       # that signal the demo took later
    row = L.judge_live(g, root, trades=live, demo=demo)[0]
    assert row["limit_r"] == 9.0 and row["trades"] == 36 and row["net"] == pytest.approx(live["net"].sum())
    assert row["expected_r"] == pytest.approx(0.3 * 36) and row["band_r"] == pytest.approx(1.2816 * 6.0)
    assert row["cost_ratio"] == pytest.approx(0.15 / 0.15)                 # filled 0.15 above the mid, as in the tester
    assert (row["demo_pairs"], row["demo_gap_r"]) == (35, pytest.approx(-0.1))
    assert L.demo_gap(live, pd.DataFrame()) == (0, None)
    # a human closed one of the live trades and another one of the demo's: these two pairs say nothing about fills
    live.loc[live.index[5], ["close_reason", "r"]] = ["manual_window", -0.9]
    demo.loc[demo.index[7], ["close_reason", "r"]] = ["kill", 2.0]
    assert L.demo_gap(live, demo) == (33, pytest.approx(-0.1))


def test_the_way_left_to_the_removal_counts_from_where_the_version_is_now(tmp_path, root):  # noqa: F811
    """(2026-12-25) The screens counted from the deepest fall so far: a version at its best stood 3 R from the end."""
    _, g, _m, magic, start, _ = _live_version(tmp_path, root)
    t = _live_trades(magic, start, 3, 0.0).head(8)

    def row(rs):
        return L.judge_live(g, root, trades=t.head(len(rs)).assign(r=rs), demo=pd.DataFrame(), status={})[0]
    assert (row([2.0, -6.0, 1.0])["dd_r"], row([2.0, -6.0, 1.0])["dd_now"]) == (-6.0, -5.0)
    assert (row([2.0, -6.0, 9.0])["dd_r"], row([2.0, -6.0, 9.0])["dd_now"]) == (-6.0, 0.0)              # a new best
    assert row([-1.0, -1.0])["dd_now"] == -2.0 and row([])["dd_now"] == 0.0                         # the start counts
    assert row([1.0])["trial_left"] is None


def test_the_budget_left_in_the_trial_counts_the_open_trade(tmp_path, root):  # noqa: F811
    """Framework.mqh JudgeTrial: the trial's closed trades plus the profit of its open one, against the budget."""
    _, g, _m, magic, _start, _ = _live_version(tmp_path, root)

    def row(trial, pos=""):
        return L.judge_live(g, root, trades=pd.DataFrame(), demo=pd.DataFrame(), status={"trial": trial, "pos": pos})[0]
    pos = f"{magic}:buy:0.01:1:1:1:-1500.50:1;99999:buy:0.01:1:1:1:-9000:1"
    assert row(f"{magic}:4:-2000.00:30000.00:trial", pos)["trial_left"] == 26499.5
    assert row(f"{magic}:4:-2000.00:30000.00:trial")["trial_left"] == 28000
    assert row(f"{magic}:0:0.00:0.00:trial")["trial_left"] is None     # the EA does not know the balance yet
    for state in ("passed", "failed"):
        assert row(f"{magic}:30:-2000.00:30000.00:{state}")["trial_left"] is None


def test_a_module_that_must_go_is_stopped_at_once_and_recorded_after_a_research_run(tmp_path, root):  # noqa: F811
    cfg, g, m, magic, start, fake = _live_version(tmp_path, root)
    bad = _live_trades(magic, start, 12, -1.0)
    rows = L.judge_live(g, root, trades=bad)
    assert [r["name"] for r in L.stop_due(g, rows)] == [m.name] and L.stop_due(g, rows) == []      # the ops service
    stop = C.read_control(g)["stops"][0]
    assert stop["magic"] == magic and "外す基準の 9.0R" in stop["why"]
    lock = paths(root).research_lock
    lock.write_text("", encoding="utf-8")
    out = L.evaluate_live(g, root, trades=bad)
    assert any("its record waits" in x for x in out)
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "live"
    lock.unlink()
    assert "live_retired" in L.evaluate_live(g, root, trades=bad)[0]
    assert "0 modules" in L.update_live_host(g, root, launcher=fake)
    assert C.read_control(g)["stops"]                                        # until the EA runs the build without it
    _status(g, build=json.loads(L.live_state_path(root).read_text(encoding="utf-8"))["build_id"])
    L.update_live_host(g, root, launcher=fake)
    assert C.read_control(g)["stops"] == []


def test_a_stop_that_cannot_be_written_is_reported_and_the_module_leaves(tmp_path, root, monkeypatch):  # noqa: F811
    _, g, m, magic, start, _ = _live_version(tmp_path, root)

    def busy(*a, **k):
        raise C.ControlBusy("held")
    monkeypatch.setattr(C, "stop_module", busy)
    out = L.evaluate_live(g, root, trades=_live_trades(magic, start, 12, -1.0))
    assert out[0].startswith("FAILED") and m.name in out[0] and "live_retired" in out[1]


def test_the_worker_looks_after_the_real_account_before_the_gate():
    from botterter.fx.gold import cli

    src = inspect.getsource(cli.worker)
    at = [src.index(f'("{k}"') for k in ("live terminal", "live eval", "live host", "terminals", "gate", "forward")]
    assert at == sorted(at)


def test_the_promotion_numbers_use_the_lots_of_the_ea():
    lim = load_gold_limits(ROOT)
    t = pd.DataFrame({"risk_money": [700.0, 2000.0, 4000.0, 9000.0], "lots": [0.01, 0.01, 0.01, 0.01],
                      "conviction": [1.0, 1.0, 1.0, 1.0]})
    # 300,000 JPY risks 3,000: 0.04 lots of the first, one minimum lot of the others, two of them above 1 %
    f = L.live_fit(t, 300000, lim)
    assert f == {"n": 4, "risk_pct": pytest.approx((2800 + 4000) / 2 / 3000), "largest_pct": pytest.approx(3.0),
                 "above": 0.5}
    assert L.live_fit(t.assign(conviction=0.3).tail(1), 300000, lim) is None              # the gate does not trade it
    assert L.live_fit(t, 0, lim) is None and L.live_fit(t.iloc[:0], 300000, lim) is None
    assert L.halts_a_year(1) == 0.3 and 5.3 < L.halts_a_year(7) < 9.0


def test_the_promotion_question_names_the_risk_and_the_halts(tmp_path, root, monkeypatch):  # noqa: F811
    from botterter.fx.gold import forward as F
    from botterter.ops.gold_watch import GoldWatch

    _, g, m, magic, start, _ = _live_version(tmp_path, root)                  # one version is live already
    w = GoldWatch(SimpleNamespace(), asyncio.Queue(), root=root)
    monkeypatch.setattr(w, "_gold_settings", lambda: g)
    t = _live_trades(magic, start, 5, 0.2).assign(run_id="fwd-x")
    monkeypatch.setattr(F, "host_trades", lambda g, prefix="fwd-": t)
    text = w._live_fit_text(m.name, m.version)
    assert "残高 100,000 円なら" in text and "残高の 1.0% ほど" in text                 # not funded: the planned deposit
    assert "超えます" not in text and "本番は今 1 本です（上限 3 本）。2 本にすると" in text and "1.0 回ほど" in text
    _status(g, balance="60000")                                                 # a minimum lot risks 1.7 %
    text = w._live_fit_text(m.name, m.version)
    assert "残高 60,000 円なら" in text and "うち 100% は、0.01 ロットでも残高の 1% を超えます" in text
    assert "0.01 ロットで入ります（最大で残高の 1.7%）" in text


# ---------------------------------------------------------------- the EA
def test_only_live_builds_read_the_control_file():
    fw = (GOLD_INC / "Framework.mqh").read_text(encoding="utf-8")
    ctl = (GOLD_INC / "Control.mqh").read_text(encoding="utf-8")
    assert "Control.mqh" in FRAMEWORK_FILES           # copied to every terminal, part of the build hash
    assert 'BG_CONTROL_FILE "botterter_gold\\\\' + C.CONTROL_FILE + '"' in ctl
    depth, live = 0, []                                # every use sits in an #ifdef BOTTERTER_GOLD_LIVE
    for line in fw.splitlines():
        s = line.strip()
        if s.startswith("#if"):
            depth += 1
            live.append(s == "#ifdef BOTTERTER_GOLD_LIVE")
        elif s.startswith("#else"):
            live[-1] = False
        elif s.startswith("#endif"):
            depth -= 1
            live.pop()
        elif not s.startswith("//") and ("m_control" in s or "ReadControl(" in s or "ControlGuard(" in s):
            assert any(live), line
    assert depth == 0
    guard = fw.split("void              ControlGuard(datetime now)")[1].split("string            PositionsText")[0]
    assert 'CloseAll("manual_window")' in guard and 'Close(m_slots[k], "removed")' in guard
    assert "TrialGuard(now);\n      ControlGuard(now);" in fw            # every tick, after the account's own halts
    entry = fw.split("bool              EntryAllowed(CGoldSlot *s")[1].split("void              Act(")[0]
    assert "m_control.Holds(s.magic, now)" in entry and "SkipLog(s, held, now);" in entry
    for reason in ("removed", "manual_window", "paused"):
        assert f'"{reason}"' in ctl.split("string            Holds(")[1].split("string            Text(")[0]
    status = fw.split("void              WriteStatus(bool force)")[1].split("double            CapRisk(")[0]
    assert "m_control.Text(now)" in status and '"pos=" + open_positions' in status and "StatusKey(now)" in status


def test_a_withdrawal_while_stopped_is_no_loss_of_the_day():
    """The day's start is measured again after a resume, before the daily limit is checked."""
    fw = (ROOT / "mql5" / "Include" / "Botterter" / "Gold" / "Framework.mqh").read_text(encoding="utf-8")
    kill = fw[fw.index("bool              CheckKill(void)"):fw.index("// OnTimer of the host")]
    released = kill[kill.index("kill switch released"):kill.index("m_killed = k;")]
    assert "m_day_reloads = MathMax(m_day_reloads, 1);\n         m_day_reload_at = 0;" in released
    tick = fw[fw.index("void              Tick(void)"):]
    assert tick.index("if(m_day_reloads > 0 && now >= m_day_reload_at)") < tick.index("m_day_equity * (1.0 -")
    load = fw[fw.index("bool              LoadDay(datetime now)"):fw.index("// the time of the last resume")]
    assert "m_day_balance = AccountInfoDouble(ACCOUNT_BALANCE) - net;\n      m_day_equity = m_day_balance;" in load


def test_the_status_file_is_right_while_the_host_is_stopped_and_before_the_first_tick():
    """(2026-12-25, seen in the rehearsal) After a start in a closed market the week's and the month's result stood at
    0 until the opening, and a stopped host never counted the trades the stop itself had closed: the panel's room to
    the limits was wrong, and the daily report told of a gap that was none. After six hours of a stop the calendar
    passed for unreadable too. Checked in the strategy tester by hand (stops, starts, a resume); here only the text."""
    fw = (GOLD_INC / "Framework.mqh").read_text(encoding="utf-8")
    status = fw.split("void              WriteStatus(bool force)")[1].split("double            CapRisk(")[0]
    look = "if(now > 0 && (m_killed || m_guard_checked == 0))\n         ReadNets(now, false);"
    assert status.index(look) < status.index('"week_net="')
    guard = fw.split("void              LiveGuard(datetime now, double equity)")[1].split("TrialLoad(")[0]
    assert guard.index("if(!ReadNets(now, true))") < guard.index("Halt(")      # the limits: the same figures as before
    # the status file only looks at a resume that was asked for: stamped there, CheckKill would not carry it out
    resumed = fw.split("datetime          Resumed(bool stamp)")[1].split("bool              ResumeRequested(void)")[0]
    assert resumed.index("if(!stamp)\n            return m_resumed;") < resumed.index("WriteText(f, ")
    assert "Resumed(true);" in fw.split("kill switch released")[1].split("m_killed = k;")[0]
    stopped = fw.split("void              Tick(void)")[1].split("if(m_killed)\n        {")[1].split("}")[0]
    assert stopped.index('CloseAll("kill");') < stopped.index("m_news.Refresh(now);") < stopped.index("return;")


def test_the_status_lines_the_ea_writes_are_the_ones_python_reads():
    ctl = (GOLD_INC / "Control.mqh").read_text(encoding="utf-8")
    text = ctl.split("string            Text(datetime now)")[1]
    for key in ("control=", "paused=", "manual_window="):
        assert f'"{key}"' in text
    s = L.parse_status("control=5\npaused=0\nmanual_window=1\npos=78003:buy:0.02:2650.1:2640:2670:-12.5:1798000000;"
                       "78004:sell:0.01:2650.1:2660:2630:3:1798000100\npositions=1\nend=1\n")
    p = C.open_positions(s)
    assert [x["magic"] for x in p] == [78003, 78004] and p[0]["profit"] == -12.5 and p[1]["side"] == "sell"
    assert C.position_count(s) == 2                                      # also one no module of the build owns
    assert C.open_positions({}) == [] and C.position_count(None) == 0


# ---------------------------------------------------------------- the releases that count at any importance
def test_extra_release_codes_are_optional_and_reach_the_ea(root):  # noqa: F811
    p = root / "config" / "fx_gold_risk_limits.yaml"
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    raw.pop("news_extra_codes", None)
    p.write_text(yaml.safe_dump(raw), encoding="utf-8")
    lim = load_gold_limits(root)
    assert lim["news_extra_codes"] == [] and '#define BG_NEWS_EXTRA_CODES ""' in render_limits_mqh(lim, "h")
    raw["news_extra_codes"] = ["fomc-minutes", "fed-chair"]
    p.write_text(yaml.safe_dump(raw), encoding="utf-8")
    assert '#define BG_NEWS_EXTRA_CODES "fomc-minutes,fed-chair"' in render_limits_mqh(load_gold_limits(root), "h")
    raw["news_extra_codes"] = ["FOMC, minutes"]
    p.write_text(yaml.safe_dump(raw), encoding="utf-8")
    with pytest.raises(ValueError, match="news_extra_codes"):
        load_gold_limits(root)


def test_the_release_rule_reads_them_in_the_tester_and_on_a_chart():
    news = (GOLD_INC / "News.mqh").read_text(encoding="utf-8")
    assert "return importance >= BG_NEWS_MIN_IMPORTANCE || Starts(code, m_extra);" in news
    assert "if(!Relevant((int)StringToInteger(parts[2]), code))" in news          # the tester's file
    assert "if(!Relevant((int)ev.importance, ev.event_code) || (int)ev.time_mode != 0)" in news
    assert "StringSplit(BG_NEWS_EXTRA_CODES, ',', m_extra);" in news


def test_an_overnight_module_is_closed_for_a_release_near_the_daily_break_too():
    fw = (GOLD_INC / "Framework.mqh").read_text(encoding="utf-8")
    flat = fw.split("if(m_risk.MustFlat(now))")[1].split("for(int round = 0")[0]
    assert "\n      if(m_news.InWindow(now) && AnyPosition())" in flat and "else" not in flat
