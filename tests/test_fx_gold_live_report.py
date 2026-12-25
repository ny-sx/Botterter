"""The daily, weekly and monthly results of the GOLD real account (2026-12-24, ops/gold_live_report.py): when they
come, what counts as profit, and what is shown apart from it. The dates are fixed: Monday 2026-12-28 and the days
after it."""
from __future__ import annotations

import asyncio
import json
import time
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pandas as pd
import pytest

from gold_helpers import ROOT
from test_fx_gold_live import _drain, _status, portable_terminal, root  # noqa: F401 - fixtures
from test_fx_gold_live_control import _live_version

from botterter.fsutil import write_json
from botterter.fx.gold import control as C
from botterter.fx.gold import live as L
from botterter.fx.gold import rehearse as RH
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import load_gold_limits
from botterter.fx.gold.tester import TRADE_COLS
from botterter.ops import gold_live_report as LR
from botterter.ops import gold_panel as P

MON, TUE, WED, THU = (date(2026, 12, 28 + i) for i in range(4))         # the week and the month end on Thursday (1 Jan)


@pytest.fixture
def live(tmp_path, root):  # noqa: F811
    cfg, g, m, magic, _, _ = _live_version(tmp_path, root)
    cfg["server_time"] = g["server_time"] = "eet"
    with GoldRegistry(root=root) as reg:
        entered = datetime(2026, 12, 25, tzinfo=timezone.utc).timestamp()
        reg.db.execute("update forward_events set ts = ? where event = 'live_entered'", (entered,))
        reg.db.commit()
    x = SimpleNamespace(cfg=cfg, g=g, m=m, magic=magic, root=root, rows=[], state={})
    assert _run(x, MON, 9, **_money(300000)) == []                  # the first money seen: the books open, no post
    return x


def _trade(live, d, hm, net, reason="tp", risk=1000.0, build="live-1", magic=None, module=None):
    t = pd.Timestamp(f"{d} {hm}")
    live.rows.append({
        "run_id": build, "module": module or live.m.name, "version": live.m.version, "magic": magic or live.magic,
        "position_id": len(live.rows) + 1, "side": "buy", "lots": 0.01, "conviction": 1.0, "signal_time": t,
        "signal_bid": 2650.0, "signal_ask": 2650.3, "open_time": t, "open_price": 2650.3, "sl": 2643.0, "tp": 2664.0,
        "sl_dist": 7.0, "risk_money": risk, "spread_cost": 40.0, "close_time": t + pd.Timedelta(minutes=30),
        "close_price": 2660.0, "close_reason": reason, "profit": net, "commission": 0.0, "swap": 0.0, "net": net,
        "r": net / risk if risk else 0.0, "hold_min": 30.0})
    f = pd.DataFrame(live.rows, columns=TRADE_COLS)
    for c in ("signal_time", "open_time", "close_time"):
        f[c] = f[c].dt.strftime("%Y.%m.%d %H:%M:%S")
    p = L.host_dir(live.g) / "host_123.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    f.to_csv(p, index=False)


def _clock(live, d, h=0, m=0, s=0):
    """UTC seconds of a server time."""
    return C.utc_of(live.g, LR._server_s(d) + h * 3600 + m * 60 + s)


def _run(live, d, h=0, m=1, status_ago=20, tick=None, **status):
    """One check at this server time, with a status file written status_ago seconds before; the records are kept."""
    now = _clock(live, d, h, m)
    clock = LR._server_s(d) + h * 3600 + m * 60 - status_ago if tick is None else tick
    build = (L.live_state(live.root) or {"build_id": "rehearse-1"})["build_id"]            # the newest one is loaded
    _status(live.g, ts_utc=str(int(now - status_ago)), server_time=str(clock), **{"build": build, **status})
    posts, rows, _ = LR.make(live.cfg, live.g, live.root, live.state, now)
    LR.write_days(rows, live.root)
    return posts


def _money(balance, **kw):
    return {"balance": str(balance), "equity": str(balance), "peak": "300000", "start_balance": "300000", **kw}


# ---------------------------------------------------------------- the words
def test_the_removal_rule_is_told_with_the_numbers_of_the_settings(live):
    g, lim = live.g, load_gold_limits(ROOT)
    text = "\n".join(LR.removal_ja(g, lim))
    for words in ("30 回", "残高の 10%", "1.5 倍", "15R", "25R", "60 回目", "20 回ごと", "20 回に 1 回", "デモから外れ", "ゲート"):
        assert words in text, words
    g["live"]["remove_dd_max_r"], lim = 11.0, {**lim, "live_trial_loss_pct": 7.5}
    text = "\n".join(LR.removal_ja(g, lim))
    assert "11R" in text and "7.5%" in text and "15R" not in text and "ゲートからやり直し" in text
    text = "\n".join(LR.removal_ja(g, lim, rehearsal=True))                            # its books are a copy (12-26)
    assert "リハーサルの中だけ" in text and "ゲートからやり直し" not in text and "デモから外れ" not in text


# ---------------------------------------------------------------- the day
def test_a_day_is_told_with_its_trades_and_the_modules_state(live):
    _trade(live, MON, "15:31", 1200.0)
    _trade(live, MON, "19:00", -500.0, "sl")
    _trade(live, MON, "16:00", 300.0, "news")
    skips = pd.DataFrame([{"run_id": "live-1", "module": live.m.name, "version": "x", "magic": live.magic,
                           "time": f"2026.12.28 {h}:00:00", "reason": why}
                          for h, why in ((10, "spread"), (11, "spread"), (12, "trial_risk"))])
    skips.to_csv(L.host_dir(live.g) / "skips_123.csv", index=False)
    p = C.ops_log_path(live.root)
    p.write_text(json.dumps({"ts": _clock(live, MON, 20), "op": "pause", "text": "新規だけ停止", "who": "discord:42",
                             "ok": True}, ensure_ascii=False) + "\n", encoding="utf-8")
    posts = _run(live, TUE, **_money(301000, week_net="1000", month_net="1000",
                                     trial=f"{live.magic}:3:1000.00:15000.00:trial"))
    assert len(posts) == 1
    text = posts[0]["text"]
    assert "GOLD 本番の日報　12/28（月）" in text and "日本時間 12/28 07:00〜12/29 07:00" in text
    assert "🟢 **+1,000 円**（+1.0 R、+0.33%）　取引 3 回（2 勝 1 敗）" in text
    assert "残高 **301,000 円**｜今週 +1,000 円｜今月 +1,000 円｜通算 +1,000 円" in text
    assert f"・`{live.m.name}` 買い 22:31→23:01 **+1,200 円**（+1.2 R、利確）" in text
    assert "この日 +1.0 R（3 回、+1,000 円）｜通算 +1.0 R（3 回）: 想定の範囲内（-1.3〜+3.1 R）" in text
    # its trades +1.2, +0.3, -0.5 R: 9 R less the 0.5 R it is below its best; the trial's money first (2026-12-25)
    assert "試用の損失の枠まで あと 16,000 円（3/30 回）｜外す基準まで 8.5 R" in text
    assert "見送り 3 回: スプレッドの広がり 2、試用中のリスク上限 1" in text
    assert "途中の決済 1 回: 指標発表の前 1" in text and "操作: 03:00 新規だけ停止" in text
    assert "12/29（火）の指標: カレンダーを読めませんでした" in text and "入出金" not in text and "⚠" not in text
    assert LR.read_days(live.root)[-1]["balance"] == 301000


def test_the_way_left_counts_from_where_the_version_is_now(live):
    """It fell by 2 R and came back to 0.5 R below its best: 8.5 of its 9 R are left, not 7."""
    for at, net in (("10:00", 1000.0), ("12:00", -2000.0), ("15:31", 1500.0)):
        _trade(live, MON, at, net)
    assert "｜外す基準まで 8.5 R" in _run(live, TUE, **_money(300500))[0]["text"]


def test_the_next_days_releases_are_named_in_japan_time(live, monkeypatch):
    times = ("2026-12-29 13:30", "2026-12-29 19:00", "2026-12-30 15:00")
    ts = [pd.Timestamp(t, tz="UTC").timestamp() * 1000 for t in times]
    cal = pd.DataFrame({"ts": ts, "currency": "USD", "time_mode": 0, "importance": 3,
                        "event_code": ["consumer-price-index", "x", "y"], "name": ["CPI", "FOMC 議事要旨", "翌日の指標"]})
    monkeypatch.setattr("botterter.fx.gold.releases.load", lambda cfg: (cal.astype({"ts": "int64"}), time.time()))
    text = _run(live, TUE, **_money(300000))[0]["text"]
    assert "12/29（火）の指標: 22:30 CPI（22:00〜23:30 は建玉なし）、04:00 FOMC 議事要旨（03:45〜04:15 は建玉なし）" in text
    assert "翌日の指標" not in text


def test_a_day_without_trades_is_short(live):
    text = _run(live, TUE, **_money(300000))[0]["text"]
    assert "⚪ **取引なし**" in text and "残高 **300,000 円**" in text and f"・`{live.m.name}` まだ決済なし" in text
    assert "**モジュール**（通算は、この口座で動き始めてから）" in text
    assert "**取引**" not in text and len(text) < 500


def test_it_waits_for_the_new_day_and_for_the_hosts_answer(live):
    _trade(live, MON, "15:31", 1200.0)
    assert _run(live, MON, 23, 58, **_money(301200)) == []
    assert _run(live, TUE, 0, 1, status_ago=90, **_money(301200)) == []            # its last status is from Monday
    assert len(_run(live, TUE, 0, 3, **_money(301200))) == 1
    assert _run(live, TUE, 0, 5, **_money(301200)) == [] and _run(live, TUE, 12, **_money(301200)) == []     # once
    # MT5 is down at the next change of the date: told half an hour later, with what is known
    _trade(live, TUE, "10:00", -700.0, "sl")
    assert _run(live, WED, 0, 1, status_ago=7200, **_money(300500)) == []
    text = _run(live, WED, 0, 32, status_ago=7200 + 31 * 60, **_money(300500))[0]["text"]
    assert "🔴 **-700 円**" in text and "分応答がありません" in text and live.state == {}


def test_nothing_is_told_before_the_account_is_funded(live):
    LR.days_path(live.root).unlink()
    assert _run(live, TUE, **_money(0)) == [] and LR.read_days(live.root) == []
    assert _run(live, TUE, 15, **_money(300000)) == []              # paid in on Tuesday afternoon
    assert [d["day"] for d in LR.read_days(live.root)] == [MON.isoformat()]
    text = _run(live, WED, **_money(300000))[0]["text"]
    assert "日報　12/29（火）" in text and "入出金" not in text


def test_a_deposit_is_not_a_profit(live):
    _run(live, TUE, **_money(300000))
    _trade(live, TUE, "15:31", 1200.0)
    text = _run(live, WED, **_money(401200, week_net="1200"))[0]["text"]
    assert "🟢 **+1,200 円**（+1.2 R、+0.40%）" in text and "入出金など（EA の取引以外の増減）: +100,000 円" in text
    text = _run(live, THU, **_money(351200, week_net="1200"))[0]["text"]
    assert "⚪ **取引なし**" in text and "増減）: -50,000 円" in text and "通算 +1,200 円" in text
    assert [(d["other"], d["net"]) for d in LR.read_days(live.root)][1:] == [(0, 0), (100000, 1200), (-50000, 0)]


def test_a_trade_that_reaches_the_log_late_is_told_with_the_next_day(live):
    _run(live, TUE, **_money(300000))
    _trade(live, MON, "23:00", -900.0, "sl")                       # MT5 was down when the server closed it
    _trade(live, TUE, "15:31", 1200.0)
    text = _run(live, WED, **_money(300300, week_net="300"))[0]["text"]
    assert "**+1,200 円**（+1.2 R、+0.40%）" in text and "前回の報告のあとに記録された決済: -900 円" in text
    assert "入出金" not in text and "通算 +300 円" in text
    d = LR.read_days(live.root)[-1]
    assert (d["late"], d["other"], d["total_net"], d["balance"]) == (-900, 0, 300, 300300)


def test_days_ops_missed_come_in_one_post_with_todays_trades_left_out(live):
    _run(live, TUE, **_money(300000))
    _trade(live, TUE, "15:31", 1200.0)
    _trade(live, WED, "15:31", -400.0, "sl")
    _trade(live, THU, "09:00", 5000.0)                              # today: tomorrow's report
    assert _run(live, THU, 9, 31, **_money(305800, week_net="5800")) == []       # it closed a minute ago: not settled
    posts = _run(live, THU, 9, 40, **_money(305800, week_net="5800"))
    assert len(posts) == 1 and "12/29（火）〜12/30（水）（2 日分）" in posts[0]["text"]
    assert "**+800 円**" in posts[0]["text"] and "残高 **300,800 円**" in posts[0]["text"]
    assert "日ごと: 12/29 +1,200 円・12/30 -400 円" in posts[0]["text"]
    assert [d["balance"] for d in LR.read_days(live.root)][1:] == [300000, 301200, 300800]


def test_the_log_is_checked_against_the_eas_own_count(live):
    _trade(live, MON, "15:31", 1200.0)
    text = _run(live, TUE, **_money(300700, week_net="700"))[0]["text"]
    assert "⚠ EA が数えた今週の決済と取引の記録に -500 円の差があります" in text
    s = {"server_time": str(LR._server_s(TUE)), "week_net": "0", "login": "123"}
    trades = LR.host_trades(live.g, "live-")
    f = L.host_dir(live.g) / "resume_123.txt"
    f.write_text(str(LR._server_s(MON) + 20 * 3600), encoding="utf-8")          # 再開 after the trade: counted from then
    assert LR.week_gap(live.g, s, trades) == 0.0
    f.write_text("0", encoding="utf-8")                                          # not stamped by the EA yet
    assert LR.week_gap(live.g, s, trades) is None


def test_after_a_resume_the_results_stay_and_the_limits_say_since_when_they_count(live):
    """(2026-12-25) The EA counts its limits from a 再開 on. The panel called those figures 今週 / 今月: beside the loss of
    the day that had stopped the account stood a week of +0, and the daily report told another week."""
    _trade(live, MON, "15:31", 1000.0)
    assert len(_run(live, TUE, **_money(301000, week_net="1000"))) == 1
    _trade(live, TUE, "15:31", -24000.0, "halt")
    f = L.host_dir(live.g) / "resume_123.txt"
    seen = {}
    for name, stamp in (("asked", "0"), ("resumed", str(LR._server_s(TUE) + 18 * 3600))):
        f.write_text(stamp, encoding="utf-8")
        _status(live.g, **_money(277000, week_net="0", month_net="0", day_start_equity="301000"))
        seen[name] = P.panel_text(P.snapshot(live.cfg, live.g, live.root, _clock(live, TUE, 19)))
        assert "今日 -24,000 円・今週 -23,000 円・今月 -23,000 円" in seen[name]
        assert "・今週 22,160 円・今月 41,550 円・" in seen[name]                      # 8 % and 15 % of 277,000: anew
    assert "再開から" not in seen["asked"]                                          # the EA has not carried it out yet
    assert "-# 「今日」のほかの上限は、12/30 01:00 の再開から数えています" in seen["resumed"]
    text = _run(live, WED, **_money(277000, week_net="0", month_net="0"))[0]["text"]
    assert "｜今週 -23,000 円｜今月 -23,000 円｜" in text and "差があります" not in text
    assert "-# 最高値と損失の上限は、12/30 01:00 の再開から数えています" in text
    january = _clock(live, date(2027, 1, 4), 12)
    assert P.counted_from(live.g, L.live_status(live.g), january) == ""             # not said for ever
    f.unlink()
    assert L.resumed_at(live.g, "123") == 0.0 and P.counted_from(live.g, L.live_status(live.g), january) == ""


def test_a_module_that_left_and_a_stopped_account_are_named(live):
    _trade(live, MON, "15:31", -2000.0, "sl", magic=78050, module="gold_gone")
    halt = "week_loss: -8100 this week (-8.1% of 100000)\t2026.12.28 17:31:00\n"
    (L.host_dir(live.g) / "halt_123.txt").write_text(halt, encoding="utf-8")
    text = _run(live, TUE, **_money(298000, week_net="-2000"))[0]["text"]
    assert "`gold_gone`（外したモジュール） -2.0 R（1 回、-2,000 円）" in text and "⛔ **自動停止中**: 今週の損失が上限を" in text


def test_a_rehearsal_keeps_its_own_records(live):
    before = LR.read_days(live.root)
    _trade(live, MON, "15:31", 1200.0)
    _trade(live, MON, "16:31", 700.0, build="rehearse-1")
    demo = {"build": "rehearse-1", "trade_mode": "demo"}
    assert _run(live, MON, 9, **_money(300000, **demo)) == []          # the build of a rehearsal that is over
    mark = RH.folder(live.root) / RH.MARK
    write_json(mark, {"started": 1.0, "events_from": 0, "modules": 1, "limits": {}})
    assert _run(live, MON, 9, **_money(300000)) == [] and not LR.read_days(live.root)      # the old build still runs
    assert _run(live, MON, 9, **_money(300000, **demo)) == [] and len(LR.read_days(live.root)) == 1
    text = _run(live, TUE, **_money(300700, **demo))[0]["text"]
    assert "GOLD リハーサル（デモ口座）の日報" in text and "**+700 円**" in text
    assert LR.read_days(live.root)[-1]["net"] == 700
    mark.unlink()
    assert LR.read_days(live.root) == before
    _run(live, TUE, **_money(300700, trade_mode="demo"))                # the live build on a demo account: no books
    assert LR.read_days(live.root) == before


# ---------------------------------------------------------------- the week and the month
def test_weeks_and_months_end_with_their_last_trading_day():
    fri = date(2027, 1, 15)
    assert LR.periods([WED], THU) == []
    assert LR.periods([THU], date(2027, 1, 1)) == [("week", MON, THU), ("month", date(2026, 12, 1), THU)]
    assert LR.periods([fri], fri + timedelta(days=1)) == [("week", date(2027, 1, 11), fri)]
    days = LR.weekdays(date(2027, 1, 14), date(2027, 1, 27))                       # ops was down for two weeks
    assert LR.periods(days, date(2027, 1, 27)) == [("week", date(2027, 1, 18), date(2027, 1, 22))]
    assert LR.periods([date(2027, 1, 29)], date(2027, 1, 30))[1] == ("month", date(2027, 1, 1), date(2027, 1, 29))


def test_the_weeks_post_and_its_files(live):
    for d, nets in ((MON, (1200.0, -500.0)), (TUE, (-900.0,)), (WED, ()), (THU, (2500.0, 300.0))):
        for i, net in enumerate(nets):
            _trade(live, d, f"{12 + 3 * i}:00", net, "tp" if net > 0 else "sl")
    balance = 300000
    for d, net in ((MON, 700), (TUE, -900), (WED, 0), (THU, 2800)):
        balance += net
        posts = _run(live, d + timedelta(days=1), **_money(balance, week_net=str(balance - 300000)))
    assert [p.get("period", ("day",))[0] for p in posts] == ["day", "week", "month"]
    week, month = posts[1]["text"], posts[2]["text"]
    assert "GOLD 本番の週報　12/28〜12/31" in week and "🟢 **+2,600 円**（+2.6 R、+0.87%）　取引 5 回（3 勝 2 敗）、PF 2.86" in week
    assert "残高 300,000 円 → **302,600 円**｜通算 +2,600 円" in week and "日ごと: 月 +700・火 -900・水 +0・木 +2,800 円" in week
    assert "GOLD 本番の月報　2026年12月" in month
    made = LR.render(*posts[1]["period"], live.root, "live-", live.g)
    md = open(made["md"], encoding="utf-8").read()
    assert "| 12/28（月） | +700 | +0.7 | 2 | 1 | +0 | 300,700 |" in md and md.count("| 利確 |") == 3
    assert open(made["png"], "rb").read(4) == b"\x89PNG"


def test_a_close_that_was_booked_late_is_no_money_in_or_out(live):
    """(2026-12-25) The week called it 入出金など, as the app did, and began with a balance the account never had."""
    _trade(live, MON, "15:31", 700.0)
    _run(live, TUE, **_money(300700, week_net="700"))
    _trade(live, MON, "23:00", -900.0, "sl")                       # MT5 was down when the server closed it
    _run(live, WED, **_money(299800, week_net="-200"))
    _run(live, THU, **_money(399800, week_net="-200"))             # a deposit
    posts = _run(live, date(2027, 1, 1), **_money(399800, week_net="-200"))
    week = next(p for p in posts if p.get("period", ("",))[0] == "week")
    assert "残高 300,000 円 → **399,800 円**（入出金など +100,000 円を含む）" in week["text"]
    assert "**-200 円**（-0.2 R、-0.07%）" in week["text"] and "遅れた" not in week["text"]
    md = open(LR.render(*week["period"], live.root, "live-", live.g)["md"], encoding="utf-8").read()
    assert "| 12/29（火） | +0 | +0.0 | 0 | 0 | +0 | 299,800 |" in md and "| +100,000 | 399,800 |" in md
    assert "12/29（火）の残高には、それより前の日の決済で記録が遅れた分 -900 円が入っています。" in md


def test_a_close_of_the_week_before_is_named_apart_from_the_deposits(live):
    fri, mon = date(2027, 1, 8), date(2027, 1, 11)
    _run(live, mon, **_money(300000))
    _trade(live, fri, "23:00", -900.0, "sl")                       # known only after that week's report
    for d in range(1, 5):
        _run(live, mon + timedelta(days=d), **_money(299100, week_net="0"))
    _trade(live, date(2027, 1, 15), "15:31", 400.0)
    posts = _run(live, date(2027, 1, 16), **_money(299500, week_net="400"))
    week = next(p["text"] for p in posts if p.get("period", ("",))[0] == "week")
    assert "**+400 円**" in week and "入出金" not in week
    assert "残高 300,000 円 → **299,500 円**（前の期間の決済で記録が遅れた分 -900 円を含む）" in week


def test_the_watch_posts_each_report_once(live, monkeypatch):
    from botterter.ops.gold_watch import GoldWatch

    monkeypatch.setattr("botterter.fx.settings.load_fx_settings", lambda root=None: live.cfg)
    monkeypatch.setattr(LR, "render_child", lambda k, a, b, root, prefix: {"png": f"{k}.png", "md": f"{k}.md"})
    _trade(live, THU, "15:31", 1200.0)
    now = _clock(live, THU + timedelta(days=1), 0, 1)
    monkeypatch.setattr("botterter.ops.gold_watch.time", SimpleNamespace(time=lambda: now, strftime=time.strftime))
    _status(live.g, ts_utc=str(int(now)), server_time=str(LR._server_s(THU) + 86395), **_money(301200, week_net="1200"))
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=live.root)
    w._gold_settings = lambda: live.g
    asyncio.run(w.check_live_report())
    asyncio.run(w.check_live_report())
    sent = _drain(events)
    assert [(e["kind"], e.get("image")) for e in sent] == [("gold_result", None), ("gold_result", "week.png"),
                                                           ("gold_result", "month.png")]
    assert w.state.get("live_report_wait") is None


def test_research_cannot_draw_the_live_results(monkeypatch, capsys):
    monkeypatch.setenv("BOTTERTER_RESEARCH_SESSION", "1")
    monkeypatch.setattr("botterter.data.query.research_cutoff_ms", lambda *a, **k: 1)
    assert LR.main(["week", "2026-12-28", "2026-12-31", "live-", "--root", str(ROOT)]) == 2
