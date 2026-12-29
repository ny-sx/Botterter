"""The renewal of the GOLD live account (human decision 2026-12-29, fx/gold/renewal.py): every 20 business days a live
version's last 13 weeks on the forward demo are added up; below 0 R it goes to the bench, its demo goes on, and a human
can put it back without a new gate once a later look is above 0."""
from __future__ import annotations

import asyncio
import time
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pandas as pd
import pytest

from botterter.fx.gold import control as C
from botterter.fx.gold import forward as FW
from botterter.fx.gold import live as L
from botterter.fx.gold import renewal as RN
from botterter.fx.gold.gate import GoldRefused
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import _DEFAULTS
from botterter.ops import gold_panel as P
from botterter.ops.gold_app.views import Views
from botterter.ops.gold_watch import GoldWatch
from gold_helpers import FakeLauncher, gold_cfg, make_root
from test_fx_gold_live import _approved, _drain, _live_cfg, _status

LV = _DEFAULTS["live"]
G = {"live": LV, "forward": _DEFAULTS["forward"], "server_time": "eet"}
ENTERED = date(2027, 1, 25)                             # a Monday
LOOK = date(2027, 2, 22)                                # 20 business days later


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = make_root(tmp_path)
    monkeypatch.setattr("botterter.fx.gold.settings.PROJECT_ROOT", r)
    monkeypatch.setattr(L, "nonportable_pids", lambda term: [])
    for k in ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_BULK_CUTOFF_MS", "BOTTERTER_GOLD_RUN"):
        monkeypatch.delenv(k, raising=False)
    return r


def _s(d: date, hour: int = 12) -> float:
    return datetime(d.year, d.month, d.day, hour, tzinfo=timezone.utc).timestamp()


def _demo(until: date, r: float, n: int, magic: int = 78001, every_days: int = 2, risk: float = 1000.0) -> pd.DataFrame:
    """n closes of r each, the last one the day before `until`."""
    rows = []
    for k in range(n):
        d = until - timedelta(days=1 + every_days * (n - 1 - k))
        t = pd.Timestamp(datetime(d.year, d.month, d.day, 10))
        rows.append({"run_id": "fwd-x", "module": "gold_ema_cross", "version": "v", "magic": magic,
                     "position_id": k + 1,
                     "side": "buy", "signal_time": t, "open_time": t, "signal_bid": 2000.0, "signal_ask": 2000.2,
                     "open_price": 2000.1, "close_time": t, "close_price": 2001.0, "close_reason": "tp", "lots": 0.01,
                     "conviction": 1.0, "risk_money": risk, "r": r, "net": r * 1000})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- when, and over what
def test_the_looks_come_every_20_business_days_after_going_live():
    assert RN.look_days(ENTERED, ENTERED, 20) == (None, LOOK)
    assert RN.look_days(ENTERED, LOOK - timedelta(days=1), 20) == (None, LOOK)          # Sunday: not yet
    assert RN.look_days(ENTERED, LOOK - timedelta(days=2), 20) == (None, LOOK)
    assert RN.look_days(ENTERED, LOOK, 20) == (LOOK, date(2027, 3, 22))
    assert RN.look_days(ENTERED, date(2027, 3, 21), 20) == (LOOK, date(2027, 3, 22))
    assert RN.look_days(ENTERED, date(2027, 5, 1), 20)[0] == date(2027, 4, 19)          # missed ones: only the newest
    assert RN.look_days(date(2027, 12, 6), date(2028, 1, 10), 20)[0] == date(2028, 1, 3)       # without 25 Dec
    for k in range(400):                                                                # one series, no gap, no repeat
        day, after = RN.look_days(ENTERED, ENTERED + timedelta(days=k), 20)
        assert after > ENTERED + timedelta(days=k) >= (day or ENTERED)


def test_the_weeks_that_count_and_the_longer_time_of_a_rare_one():
    s = RN.demo_sum(_demo(LOOK, 0.5, 100, every_days=1), LOOK, LV)
    assert (s["weeks"], s["closes"], s["r"]) == (13, 91, 45.5)                          # 13 weeks before the look day
    t = _demo(LOOK + timedelta(days=5), -1.0, 5, every_days=1)                          # on the look day and after it
    assert RN.demo_sum(t, LOOK, LV)["closes"] == 0
    rare = _demo(LOOK, -0.5, 12, every_days=14)
    assert RN.demo_sum(rare, LOOK, LV) == {"weeks": 26, "closes": 12, "r": -6.0}
    assert RN.demo_sum(pd.DataFrame(), LOOK, LV) == {"weeks": 26, "closes": 0, "r": 0.0}


def _look(root, demo, today=LOOK):
    with GoldRegistry(root=root) as reg:
        name, version = next(iter(reg.slots().values()))
        return RN.look(reg.forward_events(name, version), demo, today, G, today)


def _went_live(root, day: date = ENTERED) -> None:
    with GoldRegistry(root=root) as reg:
        reg.db.execute("update forward_events set ts = ? where event in ('entered', 'alarm')",
                       (_s(day - timedelta(days=60)),))
        reg.db.execute("update forward_events set ts = ? where event = 'live_entered'", (_s(day),))
        reg.db.commit()


def test_below_zero_goes_to_the_bench_and_nothing_else_does(tmp_path, root):
    _, g = _live_cfg(tmp_path, root)
    _approved(root)
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    _went_live(root)
    assert RN.verdict(_look(root, _demo(LOOK, -0.1, 20))) == "定期点検で、デモの直近 13 週が -2.0R（決済 20 回）でした"
    assert RN.verdict(_look(root, _demo(LOOK, 0.1, 20))) is None
    assert RN.verdict(_look(root, _demo(LOOK, -0.1, 20), LOOK - timedelta(days=3))) is None      # between two looks
    few = _look(root, _demo(LOOK, -1.0, 7))
    assert few["due"] and not few["enough"] and RN.verdict(few) is None                  # 7 closes in 26 weeks
    unread = _look(root, pd.DataFrame())
    assert not unread["due"] and RN.verdict(unread) is None                              # nothing is recorded of it


# ---------------------------------------------------------------- from the live account to the bench and back
def _forward_runs(g, now: float, **kw) -> None:
    """The status file of the forward host, at work now."""
    _status(g, login="999", **{"kind": "forward", "build": "fwd-x", "trade_mode": "demo", "ts_utc": str(int(now)),
                               "server_time": str(int(now)), **kw})


def _run(monkeypatch, g, root, demo, day: date, launcher, **fwd) -> list[str]:
    """One worker cycle on that day: its live steps. fwd: what the forward host's status file says else."""
    monkeypatch.setattr(L, "host_trades", lambda g, prefix="fwd-": demo if prefix == "fwd-" else pd.DataFrame())
    now = _s(day)
    monkeypatch.setattr(time, "time", lambda: now)
    _forward_runs(g, now, **fwd)
    out = L.evaluate_live(g, root, now_s=now)
    st = L.live_state(root)
    if st:
        _status(g, build=st["build_id"], ts_utc=str(int(now)), server_time=str(int(now)))
    out.append(L.update_live_host(g, root, launcher=launcher, now_s=now))
    st = L.live_state(root)
    _status(g, build=st["build_id"], ts_utc=str(int(now)), server_time=str(int(now)))
    return out


def _state(root, m) -> tuple[str, list[str]]:
    with GoldRegistry(root=root) as reg:
        return reg.status(m.name, m.version), [e["event"] for e in reg.forward_events(m.name, m.version)]


def test_a_live_version_is_renewed_benched_and_put_back_by_a_human(tmp_path, root, monkeypatch):
    _, g = _live_cfg(tmp_path, root)
    fl, day = FakeLauncher(root, tmp_path / "common"), ENTERED
    monkeypatch.setattr(time, "time", lambda: _s(day))
    m = _approved(root)
    key = f"{m.name}@{m.version}"
    assert "1 modules" in _run(monkeypatch, g, root, _demo(day, 0.2, 20), day, fl)[-1]
    assert _state(root, m)[0] == "live"
    # the first look: above 0, it stays, once
    out = _run(monkeypatch, g, root, _demo(LOOK, 0.2, 20), LOOK, fl)
    assert "live_renewed (デモの直近 13 週が +4.0R（決済 20 回）)" in out[0] and "up to date" in out[-1]
    assert "live_renewed" not in str(_run(monkeypatch, g, root, _demo(LOOK, 0.2, 20), LOOK, fl))
    # the second one, two days late: judged on the trades before its day
    second = date(2027, 3, 22)
    bad = pd.concat([_demo(second, -0.3, 20), _demo(second + timedelta(days=2), 9.0, 1)])
    out = _run(monkeypatch, g, root, bad, second + timedelta(days=2), fl)
    assert "live_benched" in out[0] and "-6.0R" in out[0] and "0 modules" in out[-1]
    assert C.read_control(g)["stops"][0]["name"] == m.name                               # stopped at once
    st, evs = _state(root, m)
    assert st == "bench" and "live_retired" not in evs and evs.count("live_benched") == 1
    with GoldRegistry(root=root) as reg:                                                 # its demo goes on, in no slot
        assert [e["name"] for e in FW.plan_host(reg, g, root)[0]] == [m.name] and "bench" not in FW.IN_A_SLOT
    # still below: no question, and the button does nothing
    third = date(2027, 4, 19)
    out = _run(monkeypatch, g, root, _demo(third, -0.1, 20), third, fl)
    assert "bench_waits" in out[0] and _state(root, m)[0] == "bench" and not C.read_control(g)["stops"]
    with pytest.raises(GoldRefused, match="本番の控え"):
        P.decide(g, key, True, "app:1", root)
    # above 0: the human is asked, cannot decline, and puts it back without a gate
    fourth = date(2027, 5, 17)
    assert "bench_ready" in _run(monkeypatch, g, root, _demo(fourth, 0.1, 20), fourth, fl)[0]
    assert _state(root, m)[0] == "bench ready" and "控えから本番に戻します" in P.promote_question(key, root)
    with pytest.raises(GoldRefused, match="見送る操作は要りません"):
        P.decide(g, key, False, "app:1", root)
    monkeypatch.setattr(time, "time", lambda: _s(fourth, 13))
    assert "控えから本番に戻しました" in P.decide(g, key, True, "app:1", root)
    assert _state(root, m)[0] == "approved"
    out = _run(monkeypatch, g, root, _demo(fourth, 0.1, 20), fourth + timedelta(days=1), fl)
    assert "1 modules" in out[-1] and _state(root, m)[0] == "live"
    # a new series of looks from the day it came back
    row = L.judge_live(g, root, _s(fourth + timedelta(days=2)), pd.DataFrame())[0]
    assert row["renewal"]["next"] == date(2027, 6, 15) and row["since"] == ENTERED.isoformat()


def test_a_look_waits_until_the_forward_host_has_run_on_its_day(tmp_path, root, monkeypatch):
    """The terminal was down over the look day: the EA logs what closed meanwhile only after its next start. Until
    2026-12-30 the first cycle recorded the look without that loss, and it was never made again."""
    _, g = _live_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    monkeypatch.setattr(time, "time", lambda: _s(ENTERED))
    m = _approved(root)
    _run(monkeypatch, g, root, _demo(ENTERED, 0.2, 20), ENTERED, fl)
    short = _demo(LOOK, 0.02, 20)
    before = str(int(_s(LOOK - timedelta(days=3))))
    for off in ({"ts_utc": before, "server_time": before}, {"server_time": before}, {"connected": "0"}):
        _run(monkeypatch, g, root, short, LOOK, fl, **off)
        assert _state(root, m) == ("live", ["entered", "alarm", "live_entered"]), off
    late = pd.concat([short, _demo(LOOK, -1.0, 1).assign(position_id=99)])
    assert "live_benched" in _run(monkeypatch, g, root, late, LOOK, fl)[0]
    assert _state(root, m)[0] == "bench"


def test_a_stop_by_a_look_is_recorded_as_one_when_the_figures_have_changed(tmp_path, root, monkeypatch):
    """ops stops it, then a trade is excluded: recorded as staying, it would be live and stopped for good."""
    _, g = _live_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    monkeypatch.setattr(time, "time", lambda: _s(ENTERED))
    m = _approved(root)
    _run(monkeypatch, g, root, _demo(ENTERED, 0.2, 20), ENTERED, fl)
    _forward_runs(g, _s(LOOK))
    L.stop_due(g, L.judge_live(g, root, _s(LOOK), pd.DataFrame(), _demo(LOOK, -0.1, 20)))
    assert C.read_control(g)["stops"]
    # the control file cannot be read: nothing is recorded, the next cycle does it
    with monkeypatch.context() as mp:
        mp.setattr(C, "read_control", lambda g: (_ for _ in ()).throw(PermissionError(13, "in use")))
        mp.setattr(L, "host_trades", lambda g, prefix="fwd-": _demo(LOOK, 0.1, 20))
        assert "FAILED" in str(L.evaluate_live(g, root, _s(LOOK), pd.DataFrame())) and _state(root, m)[0] == "live"
    out = _run(monkeypatch, g, root, _demo(LOOK, 0.1, 20), LOOK, fl)
    assert "live_benched" in out[0] and "-2.0R" in out[0] and _state(root, m)[0] == "bench"
    _run(monkeypatch, g, root, _demo(LOOK, 0.1, 20), LOOK, fl)
    assert not C.read_control(g)["stops"]


def test_it_is_not_put_back_while_a_newer_look_is_still_to_be_made(tmp_path, root, monkeypatch):
    _, g = _live_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    m = _benched(tmp_path, root, monkeypatch, g, fl)
    third, fourth = date(2027, 3, 22), date(2027, 4, 19)
    _run(monkeypatch, g, root, _demo(third, 0.1, 20), third, fl)
    monkeypatch.setattr(time, "time", lambda: _s(fourth, 5))
    with pytest.raises(GoldRefused, match="04/19 の定期点検がまだ"):
        P.decide(g, f"{m.name}@{m.version}", True, "app:1", root)
    _run(monkeypatch, g, root, _demo(fourth, 0.1, 20), fourth, fl)
    assert "控えから本番に戻しました" in P.decide(g, f"{m.name}@{m.version}", True, "app:1", root)


def test_a_question_goes_away_when_the_next_look_is_below_zero(tmp_path, root, monkeypatch):
    _, g = _live_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    m = _benched(tmp_path, root, monkeypatch, g, fl)
    third, fourth = date(2027, 3, 22), date(2027, 4, 19)
    _run(monkeypatch, g, root, _demo(third, 0.1, 20), third, fl)
    assert _state(root, m)[0] == "bench ready"
    _run(monkeypatch, g, root, _demo(fourth, -0.1, 20), fourth, fl)
    assert _state(root, m)[0] == "bench"


def _benched(tmp_path, root, monkeypatch, g, fl):
    monkeypatch.setattr(time, "time", lambda: _s(ENTERED))
    m = _approved(root)
    _run(monkeypatch, g, root, _demo(ENTERED, 0.2, 20), ENTERED, fl)
    _run(monkeypatch, g, root, _demo(LOOK, -0.1, 20), LOOK, fl)
    assert _state(root, m)[0] == "bench"
    return m


def test_a_version_still_in_the_build_that_stopped_it_is_not_put_back(tmp_path, root, monkeypatch):
    _, g = _live_cfg(tmp_path, root)
    m = _benched(tmp_path, root, monkeypatch, g, FakeLauncher(root, tmp_path / "common"))
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, "bench_ready", {"look": "2027-03-22"})
    assert C.read_control(g)["stops"]                                                    # the next cycle forgets it
    with pytest.raises(GoldRefused, match="まだ外し終わっていません"):
        P.decide(g, f"{m.name}@{m.version}", True, "app:1", root)
    assert _state(root, m)[0] == "bench ready"


def test_the_other_ways_off_the_live_account_stay_final(tmp_path, root, monkeypatch):
    """A fall beyond the limit on the day of a look: retired, not benched. A human's removal too."""
    _, g = _live_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    monkeypatch.setattr(time, "time", lambda: _s(ENTERED))
    m = _approved(root)
    _run(monkeypatch, g, root, _demo(ENTERED, 0.2, 20), ENTERED, fl)
    lost = _demo(LOOK, -1.0, 16, every_days=1).assign(run_id="live-x")
    monkeypatch.setattr(L, "host_trades", lambda g, prefix="fwd-": _demo(LOOK, -0.1, 20))
    monkeypatch.setattr(time, "time", lambda: _s(LOOK))
    _forward_runs(g, _s(LOOK))
    out = L.evaluate_live(g, root, now_s=_s(LOOK), trades=lost)
    assert len(out) == 1 and "live_retired" in out[0] and _state(root, m)[0] == "retired"


def test_losses_before_the_bench_still_count_after_it(tmp_path, root, monkeypatch):
    """Coming back gives no new room: the fall in R is measured from the first live close on."""
    _, g = _live_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    m = _benched(tmp_path, root, monkeypatch, g, fl)
    back = date(2027, 3, 22)
    _run(monkeypatch, g, root, _demo(back, 0.1, 20), back, fl)
    monkeypatch.setattr(time, "time", lambda: _s(back, 13))
    P.decide(g, f"{m.name}@{m.version}", True, "app:1", root)
    _run(monkeypatch, g, root, _demo(back, 0.1, 20), back + timedelta(days=1), fl)
    old, new = _demo(LOOK, -1.0, 9, every_days=1), _demo(back + timedelta(days=9), -1.0, 6, every_days=1)
    why = L.judge_live(g, root, _s(back + timedelta(days=9)), pd.concat([old, new]))[0]["why"]
    assert why and "15.0R" in why
    assert L.judge_live(g, root, _s(back + timedelta(days=9)), new)[0]["why"] is None


def test_the_bench_ends_after_the_longest_time_on_the_demo_and_with_the_demo_s_own_removal(tmp_path, root, monkeypatch):
    _, g = _live_cfg(tmp_path, root)
    m = _benched(tmp_path, root, monkeypatch, g, FakeLauncher(root, tmp_path / "common"))
    day = RN.look_days(ENTERED, LOOK + timedelta(days=395), 20)[0]
    with GoldRegistry(root=root) as reg:
        assert "removed" in RN.judge_bench(reg, _demo(day, -0.1, 20), day, g, day)[0]
        assert reg.status(m.name, m.version) == "removed"
    row = {"removed": False, "status": "bench", "gate_dd_r": -10.0, "dd_r": -21.0, "e_short": 1.0}
    assert FW.decide(row, G)[0] == "removed" and FW.decide({**row, "dd_r": -5.0}, G) == (None, "")


def test_a_trade_that_a_human_closed_and_one_without_a_risk_do_not_count(tmp_path, root, monkeypatch):
    _, g = _live_cfg(tmp_path, root)
    monkeypatch.setattr(time, "time", lambda: _s(ENTERED))
    m = _approved(root)
    _run(monkeypatch, g, root, _demo(ENTERED, 0.2, 20), ENTERED, FakeLauncher(root, tmp_path / "common"))
    demo = pd.concat([_demo(LOOK, 0.1, 20), _demo(LOOK, -9.0, 1).assign(position_id=99),
                      _demo(LOOK, -9.0, 1, risk=0.0).assign(position_id=98)])
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, "excluded", {"position": 99, "net": -9000.0, "r": -9.0})
    _forward_runs(g, _s(LOOK))
    row = L.judge_live(g, root, _s(LOOK), pd.DataFrame(), demo)[0]
    assert row["why"] is None and row["renewal"]["closes"] == 20 and round(row["renewal"]["r"], 6) == 2.0


def test_during_a_research_run_it_is_stopped_and_recorded_after_it(tmp_path, root, monkeypatch):
    _, g = _live_cfg(tmp_path, root)
    monkeypatch.setattr(time, "time", lambda: _s(ENTERED))
    m = _approved(root)
    _run(monkeypatch, g, root, _demo(ENTERED, 0.2, 20), ENTERED, FakeLauncher(root, tmp_path / "common"))
    monkeypatch.setattr(L, "host_trades", lambda g, prefix="fwd-": _demo(LOOK, -0.1, 20))
    monkeypatch.setattr(time, "time", lambda: _s(LOOK))
    with monkeypatch.context() as mp:
        mp.setattr(L, "research_lock_held", lambda root=None: True)
        _forward_runs(g, _s(LOOK))
        assert "its record waits" in L.evaluate_live(g, root, now_s=_s(LOOK), trades=pd.DataFrame())[-1]
    assert _state(root, m)[0] == "live" and C.read_control(g)["stops"]
    _forward_runs(g, _s(LOOK + timedelta(days=1)))
    L.evaluate_live(g, root, now_s=_s(LOOK + timedelta(days=1)), trades=pd.DataFrame())
    assert _state(root, m)[0] == "bench"


# ---------------------------------------------------------------- what the human sees
def test_the_watch_tells_the_looks_and_asks_with_one_button(tmp_path, root, monkeypatch):
    _, g = _live_cfg(tmp_path, root)
    m = _benched(tmp_path, root, monkeypatch, g, FakeLauncher(root, tmp_path / "common"))
    q: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), q, root)
    monkeypatch.setattr(w, "_gold_settings", lambda: g)
    with GoldRegistry(root=root) as reg:
        for e in ("live_renewed", "live_benched", "bench_waits", "bench_ready"):
            reg.forward_event(m.name, m.version, e, {"why": "デモの直近 13 週が +1.0R（決済 20 回）", "next": "2027-04-19"})
    asyncio.run(w.check_forward())
    evs = _drain(q)
    assert [e["kind"] for e in evs] == ["gold_live", "gold_live", "gold_candidate"]   # nothing to say while it waits
    assert "本番を続けます" in evs[0]["text"] and "デモは続けます" in evs[1]["text"]
    assert "本番に戻しますか" in evs[2]["text"] and evs[2]["view"] == "return"

    from botterter.ops.discord_bot import GoldView

    async def labels(back):
        return [b.label for b in GoldView(None, "gold_x@v1", back=back).children]
    assert asyncio.run(labels(True)) == ["本番に戻す"] and asyncio.run(labels(False)) == ["本番に昇格", "見送り"]


def test_the_app_shows_the_bench_and_its_question(tmp_path, root, monkeypatch):
    cfg, g = _live_cfg(tmp_path, root)
    m = _benched(tmp_path, root, monkeypatch, g, FakeLauncher(root, tmp_path / "common"))
    v, ref = Views(root, lambda: (cfg, g), clock=lambda: _s(LOOK)), f"module/{m.name}@{m.version}"
    monkeypatch.setattr("botterter.ops.gold_app.views.AutofixStore",
                        lambda p: type("S", (), {"load": lambda self: {"pins": {}}})())
    assert v.todo() == [] and v.closed(ref)
    group = v.strategies()["groups"][0]
    assert group["key"] == "bench" and group["items"][0]["status_ja"].startswith("本番の控え")
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, "bench_ready", {"look": "2027-03-22", "why": "x"})
    t = v.todo()[0]
    assert t["back"] and "控えから本番に戻しますか" in t["title"] and not v.closed(ref)
    d = v.module(f"{m.name}@{m.version}")
    assert d["question"]["ref"] == ref and "本番から外して控えに回した" in [s["text"] for s in d["steps"]]


def test_the_settings_of_the_renewal_are_checked(tmp_path, root):
    assert [LV[f"renew_{k}"] for k in ("every_days", "weeks", "long_weeks", "min_closes")] == [20, 13, 26, 8]
    for bad in ({"renew_every_days": 0}, {"renew_long_weeks": 12}, {"renew_min_closes": 0}):
        with pytest.raises(ValueError, match="renew_"):
            gold_cfg(tmp_path, root, gold={"live": bad})
