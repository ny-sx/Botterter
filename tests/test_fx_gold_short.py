"""The short lane of the GOLD forward demo (human decision 2026-12-29, fx/gold/short.py): modules for the market of now
in five slots of the demo, out again by a look every 20 business days, by their own end or after 13 weeks, judged once
as a whole, and with no way to the real account."""
from __future__ import annotations

import asyncio
import json
import time
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from botterter.fx.gold import forward as FW
from botterter.fx.gold import gate as G
from botterter.fx.gold import live as L
from botterter.fx.gold import short as S
from botterter.fx.gold.cli import run as cli_run
from botterter.fx.gold.gate import GoldRefused
from botterter.fx.gold.mql import LintError, load_module
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.tester import Tester
from botterter.ops.gold_app.views import Views
from botterter.ops.gold_watch import GoldWatch
from gold_helpers import FakeLauncher, gold_cfg, make_root, module_text, synthetic_trades, write_module
from test_fx_gold_live import _drain

WHY = "WHY_NOW: 金利の発表が続き、欧州の朝に同じ向きへ動く日が増えているため\n"
ENDS = "ENDS_WHEN: 欧州の朝の値幅が、2 週続けて普段の大きさに戻ったら終わり\n"
DAY0 = date(2027, 1, 11)                                # a Monday
NAMES = [f"gold_short_{x}" for x in ("a1", "b1", "c1", "d1", "e1", "f1")]


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = make_root(tmp_path)
    (r / "strategies" / "gold_short").mkdir()
    monkeypatch.setattr("botterter.fx.gold.settings.PROJECT_ROOT", r)
    for k in ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_BULK_CUTOFF_MS", "BOTTERTER_GOLD_RUN"):
        monkeypatch.delenv(k, raising=False)
    return r


@pytest.fixture
def world(root, tmp_path, monkeypatch):
    """cfg, g, a tester whose result the test sets (w.trades), and a clock that starts on DAY0 (w.go)."""
    class World:
        trades = staticmethod(lambda p, f, t: synthetic_trades(f, t, 0.3, spread_cost=30.0))

        def go(self, day: date, hour: int = 12) -> None:
            self.now = datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc).timestamp()

        def add(self, name: str = NAMES[0], **kw) -> str:
            tester = Tester(self.cfg, self.g, root, self.launcher)
            return S.add(module(root, name, **kw), self.cfg, self.g, root, tester)

        def host(self) -> str:
            return FW.update_host(self.cfg, self.g, root, self.launcher)
    w = World()
    term = tmp_path / "FWD"
    (term / "MQL5").mkdir(parents=True)
    for exe in ("terminal64.exe", "MetaEditor64.exe"):
        (term / exe).write_text("")
    w.cfg, w.g = gold_cfg(tmp_path, root, gold={"forward_bridge": "xm_fwd", "server_time": "eet"},
                          bridges={"xm_fwd": {"role": "ea_host", "port": 8795,
                                              "terminal": str(term / "terminal64.exe")}})
    w.launcher = FakeLauncher(root, tmp_path / "common", trades_fn=lambda p, f, t: w.trades(p, f, t))
    w.demo = pd.DataFrame()
    w.go(DAY0)
    monkeypatch.setattr(time, "time", lambda: w.now)
    monkeypatch.setattr(S, "today", lambda: datetime.fromtimestamp(w.now, tz=timezone.utc).date())
    monkeypatch.setattr(FW, "host_trades", lambda g, prefix="fwd-": w.demo)
    return w


def module(root, name: str = NAMES[0], head: str = f"SHORT: yes\nSEEN: yes\n{WHY}{ENDS}", folder: str = "gold_short",
           grid: tuple = (50,)):
    p = root / "strategies" / folder / f"{name}.mqh"
    p.write_text(module_text(name, slow_grid=grid).replace("PARAMS:\n", head + "PARAMS:\n", 1), encoding="utf-8")
    return p


def closes(magic: int, first: date, rs: list[float], every_days: int = 1) -> pd.DataFrame:
    rows = []
    for k, r in enumerate(rs):
        t = pd.Timestamp(first + timedelta(days=k * every_days)) + pd.Timedelta(hours=16)
        rows.append({"run_id": "fwd-x", "module": "m", "version": "v", "magic": magic, "position_id": magic * 1000 + k,
                     "side": "buy", "open_time": t, "close_time": t, "close_reason": "tp", "risk_money": 1000.0,
                     "lots": 0.01, "conviction": 1.0, "sl_dist": 5.0, "spread_cost": 30.0, "hold_min": 0.0, "r": r,
                     "net": r * 1000})
    return pd.DataFrame(rows)


def kinds(root, name: str = NAMES[0]) -> list[str]:
    with GoldRegistry(root=root) as reg:
        return [e["event"] for e in reg.forward_events(name)]


# ---------------------------------------------------------------- the file
def test_a_module_of_the_lane_says_why_now_and_what_ends_it(root):
    m = load_module(module(root, head=f"SHORT: yes\nSEEN: yes\n{WHY}{ENDS}ENDS_ON: 2027-02-26\n"), root)
    assert m.short and m.seen and m.ends_on == date(2027, 2, 26)
    assert m.why_now.startswith("金利の発表") and m.ends_when.startswith("欧州の朝の値幅")
    assert not load_module(write_module(root), root).short


@pytest.mark.parametrize("kw, says", [
    ({"head": f"SHORT: yes\nSEEN: yes\n{ENDS}"}, "WHY_NOW is missing"),
    ({"head": f"SHORT: yes\nSEEN: yes\n{WHY}ENDS_WHEN: 未定\n"}, "ENDS_WHEN is missing or too short"),
    ({"head": f"SHORT: yes\n{WHY}{ENDS}"}, "SEEN: yes"),
    ({"head": f"SHORT: yes\nSEEN: yes\n{WHY}{ENDS}ENDS_ON: 来月\n"}, "ENDS_ON must be a day"),
    ({"head": f"SHORT: maybe\nSEEN: yes\n{WHY}{ENDS}"}, "SHORT must be yes or no"),
    ({"head": ""}, "all three or none"),
    ({"folder": "gold"}, "all three or none"),
    ({"name": "gold_ema_cross"}, "all three or none"),
    ({"grid": (50, 100)}, "one value per parameter")])
def test_a_module_that_lacks_a_part_of_it_is_refused(root, kw, says):
    with pytest.raises(LintError, match=says):
        load_module(module(root, **kw), root)


def test_nothing_leads_from_the_lane_to_the_gate_or_the_real_account(root, world):
    p = module(root)
    with pytest.raises(GoldRefused, match="never goes to the gate"):
        G.request_gate(p, world.g, root)
    with pytest.raises(GoldRefused, match="short lane"):
        G.run_test(p, None, None, None, world.cfg, world.g, root)
    world.add()
    world.host()
    world.demo = closes(78001, DAY0 + timedelta(days=1), [2.0] * 80)
    world.go(DAY0 + timedelta(days=60))
    S.step(world.g, root)
    with GoldRegistry(root=root) as reg:
        nv = next(iter(S.versions(reg)))
        assert S.versions(reg)[nv] == "running" and reg.status(*nv) == "not gated"
        assert FW.evaluate_versions(reg, FW.deals_frame([]), world.demo, world.g, DAY0 + timedelta(days=60)) == []
        assert FW.plan_host(reg, world.g, root)[0] == [] and reg.count_tests() == 0
    assert L.judge_live(world.g, root, world.now, pd.DataFrame()) == []


# ---------------------------------------------------------------- the check
def test_a_module_that_passes_goes_into_the_demo_at_the_next_build(root, world):
    said = world.add()
    assert "PASSED" in said and "hidden_use.md" in said and NAMES[0] in said
    run = world.launcher.runs[-1].read_text(encoding="utf-8")
    assert "FromDate=2026.07.13" in run                                 # 26 weeks before DAY0
    assert "1 modules" in world.host() and kinds(root) == ["short_checked", "short_entered"]
    assert "up to date" in world.host() and len(kinds(root)) == 2       # and only once
    with pytest.raises(GoldRefused, match="had its check already"):
        world.add()


@pytest.mark.parametrize("trades, wrong", [
    (lambda p, f, t: synthetic_trades(f, t, -0.2), "above 0"),
    (lambda p, f, t: synthetic_trades(f, t, 0.5).head(9), "trades"),
    (lambda p, f, t: synthetic_trades(f, t, 0.0, sd=0.0, spread_cost=30.0).assign(r=0.02, net=20.0, profit=20.0),
     "above 0 with one more spread")])
def test_a_module_that_fails_stays_out_for_good(root, world, trades, wrong):
    world.trades = trades
    said = world.add()
    assert "NOT PASSED" in said and f"NO  {wrong}" in said
    assert "0 modules" in world.host() and kinds(root) == ["short_checked"]
    with pytest.raises(GoldRefused, match="had its check already"):
        world.add()


def test_a_run_without_a_result_does_not_use_up_the_check(root, world):
    world.launcher.mode = "no_output"
    with pytest.raises(GoldRefused, match="not used up"):
        world.add()
    world.launcher.mode = "ok"
    assert "PASSED" in world.add()
    with GoldRegistry(root=root) as reg:                                # both runs are known: neither is a taint
        assert [r["kind"] for r in reg.runs()] == ["short", "short"]


def test_a_module_that_makes_the_trades_of_another_one_stays_out(root, world):
    world.add()
    assert "NO  trades of its own: at most 100% shared (gold_short_a1" in world.add(NAMES[1])
    world.trades = lambda p, f, t: synthetic_trades(f, t, 0.3).assign(
        open_time=lambda d: d["open_time"] + pd.Timedelta(hours=2))
    assert "NOT" not in world.add(NAMES[2])


def _gated(root, first: date, last: date, entered: date):
    """A version on the demo since `entered` whose gate log holds two trades a day from first to last."""
    m = load_module(write_module(root), root)
    log = root / "state" / "fx" / "gold" / "runs" / "g1" / "g1.csv"
    with GoldRegistry(root=root) as reg:
        job = reg.request_gate(m.name, m.version, m.family, 2, None)
        reg.update_job(job, "done", {"run_ids": ["g0", "g1"]})
        reg.record_gate_result(job, m.name, m.version, m.family, True, {}, {"chosen": 1}, "")
        reg.record_run({"run_id": "g1", "kind": "gate", "name": m.name, "version": m.version, "from_date": first.isoformat(),
                        "to_date": last.isoformat(), "status": "done"})
        reg.forward_event(m.name, m.version, "entered", {})
        reg.db.execute("update forward_events set ts = ?", (datetime(entered.year, entered.month, entered.day, tzinfo=timezone.utc).timestamp(),))
        reg.db.commit()
        magic = reg.slot(m.name, m.version)
    log.parent.mkdir(parents=True)
    t = synthetic_trades(first, last, 0.1)
    t.assign(**{c: t[c].dt.strftime("%Y.%m.%d %H:%M:%S") for c in ("signal_time", "open_time", "close_time")}).to_csv(
        log, index=False)
    return magic


def test_a_version_whose_gate_run_is_old_is_compared_on_its_demo_trades(root, world):
    """Until 2026-12-30 a log that ended before the 26 weeks counted as 0 % shared."""
    magic = _gated(root, date(2026, 1, 5), date(2026, 6, 1), date(2026, 6, 2))
    same = synthetic_trades(date(2026, 6, 2), DAY0, 0.1).assign(magic=magic, run_id="fwd-x")
    world.demo = same
    assert "NO  trades of its own: at most 100% shared (gold_ema_cross" in world.add()
    world.demo = same.assign(open_time=same["open_time"] + pd.Timedelta(hours=2))
    assert "at most 0% shared (gold_ema_cross" in world.add(NAMES[1])


def test_a_version_that_covers_too_few_of_the_days_is_unknown_and_no_check_is_used_up(root, world):
    _gated(root, date(2026, 1, 5), date(2026, 7, 14), DAY0)          # two of the module's trades, then nothing until today
    with pytest.raises(GoldRefused, match="not used up: too few days in common with gold_ema_cross"):
        world.add()
    assert kinds(root) == []
    world.trades = lambda p, f, t: synthetic_trades(f, t, 0.5).head(9)               # it fails for its number of trades alone
    assert "NOT PASSED" in world.add()


def test_the_trades_of_the_gated_versions_count_too(root, world):
    m = load_module(write_module(root), root)
    log = root / "state" / "fx" / "gold" / "runs" / "g1" / "g1.csv"
    with GoldRegistry(root=root) as reg:
        job = reg.request_gate(m.name, m.version, m.family, 2, None)
        reg.update_job(job, "done", {"run_ids": ["g0", "g1"]})
        reg.record_gate_result(job, m.name, m.version, m.family, True, {}, {"chosen": 1}, "")
        reg.forward_event(m.name, m.version, "entered", {})
    with pytest.raises(GoldRefused, match="cannot be measured"):        # unknown is no "no"
        world.add()
    log.parent.mkdir(parents=True)
    t = synthetic_trades(date(2026, 3, 2), date(2026, 12, 22), 0.1)
    t.assign(**{c: t[c].dt.strftime("%Y.%m.%d %H:%M:%S") for c in ("signal_time", "open_time", "close_time")}).to_csv(
        log, index=False)
    assert "100% shared (gold_ema_cross" in world.add()


def test_five_slots_and_no_second_version_of_a_running_one(root, world):
    for k, name in enumerate(NAMES[:5]):
        world.trades = lambda p, f, t, k=k: synthetic_trades(f, t, 0.3).assign(
            open_time=lambda d: d["open_time"] + pd.Timedelta(hours=k // 2, minutes=30 * (k % 2)))
        assert "NOT" not in world.add(name), name
    with pytest.raises(GoldRefused, match="all 5 slots are taken"):
        world.add(NAMES[5])
    S.end("gold_short_b1", "終わる条件が起きたため", root)
    with pytest.raises(GoldRefused, match="another version of gold_short_a1"):
        world.add(NAMES[0], head=f"SHORT: yes\nSEEN: yes\n{WHY}{ENDS}ENDS_ON: 2027-03-01\n")
    assert "5 modules" not in world.host() and kinds(root, "gold_short_b1") == ["short_checked", "short_ended"]


def test_neither_a_research_run_nor_one_that_goes_on_takes_part(root, world, monkeypatch):
    lock = root / "state" / "fx" / "gold" / "research.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("x")
    import os
    os.utime(lock, (world.now, world.now))
    for go in (world.add, lambda: S.end(NAMES[0], "終わる条件が起きたため", root)):
        with pytest.raises(GoldRefused, match="research run is going on"):
            go()
    lock.unlink()
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", "1")
    with pytest.raises(GoldRefused, match="not for research runs"):
        world.add()
    args = type("A", (), {"arg": "short", "arg2": "status"})
    with pytest.raises(SystemExit, match="not research sessions"):
        cli_run(args, world.cfg)


# ---------------------------------------------------------------- on the demo
def test_a_look_every_20_business_days_ends_what_is_below_0(root, world):
    world.add()
    world.host()
    first = DAY0 + timedelta(days=1)
    world.demo = closes(78001, first, [1.0, 0.5] + [0.0] * 25 + [-3.0] * 40)     # the losses come from the 8th on
    world.go(date(2027, 2, 7))
    assert S.step(world.g, root) == []                                  # not yet
    world.go(date(2027, 2, 10))                                         # the look was on Monday the 8th: made up for
    assert "short_looked" in S.step(world.g, root)[0] and S.step(world.g, root) == []
    with GoldRegistry(root=root) as reg:
        d = json.loads(reg.forward_events(NAMES[0])[-1]["detail_json"])
    assert (d["look"], d["next"], d["r"], d["closes"]) == ("2027-02-08", "2027-03-08", 1.5, 27)
    world.go(date(2027, 3, 8))
    assert "short_ended" in S.step(world.g, root)[0] and "0 modules" in world.host()
    assert S.step(world.g, root) == []


def test_a_look_counts_only_what_closed_before_its_day(root, world):
    world.add()
    world.host()
    world.demo = pd.concat([closes(78001, DAY0 + timedelta(days=1), [1.0]), closes(78001, date(2027, 2, 8), [-9.0])])
    world.go(date(2027, 2, 9))
    assert "short_looked" in S.step(world.g, root)[0]


def test_an_unread_log_ends_nothing_but_time_does(root, world):
    world.add()
    world.host()
    world.go(date(2027, 2, 9))
    assert S.step(world.g, root) == []                                  # no trade of any module: the log was not read
    world.go(DAY0 + timedelta(days=90))
    assert S.step(world.g, root) == []
    world.go(DAY0 + timedelta(days=91))
    assert "いちばん長い期間" in S.step(world.g, root)[0]


def test_its_own_day_ends_it_and_a_human_can_before(root, world):
    world.add(head=f"SHORT: yes\nSEEN: yes\n{WHY}{ENDS}ENDS_ON: 2027-01-29\n")
    world.host()
    world.demo = closes(78001, DAY0 + timedelta(days=1), [1.0] * 5)
    world.go(date(2027, 1, 28))
    assert S.step(world.g, root) == []
    world.go(date(2027, 1, 29))
    assert "先に決めた終わりの日" in S.step(world.g, root)[0]
    with pytest.raises(GoldRefused, match="no version of it"):
        S.end(NAMES[0], "終わる条件が起きたため", root)
    with pytest.raises(GoldRefused, match="has come already"):
        world.add(head=f"SHORT: yes\nSEEN: yes\n{WHY}{ENDS}ENDS_ON: 2027-01-29\nOVERNIGHT: no\n")


# ---------------------------------------------------------------- all of them together
def test_the_trades_of_one_day_are_one_draw():
    t = closes(1, DAY0, [1.0, -0.5, 1.0, -0.5, 1.0])
    mean, tt = S.clustered_t(t)
    assert mean == pytest.approx(0.4) and tt == pytest.approx(0.4 / (t["r"].std(ddof=1) / 5 ** 0.5))
    twice = pd.concat([t, t])                                           # the same days again: no more evidence
    assert S.clustered_t(twice) == (pytest.approx(mean), pytest.approx(tt))
    assert S.clustered_t(t[:1])[1] is None and S.clustered_t(t[:0]) == (0.0, None)


@pytest.mark.parametrize("rs, passed", [([1.0, -0.4] * 60, True), ([0.6, -0.6] * 60, False), ([-1.0, 0.4] * 60, False)])
def test_they_are_judged_once_after_26_weeks(root, world, rs, passed):
    world.add()
    world.host()
    day = DAY0 + timedelta(weeks=26)
    world.demo = pd.concat([closes(78001, DAY0 + timedelta(days=1), rs), closes(78001, day, [50.0])])
    world.go(day - timedelta(days=3))
    S.step(world.g, root)
    assert S.overview(world.g, root)["judged"] is None and "まとめての判定は 2027-07-12" in S.status_text(world.g, root)
    world.go(day)
    assert ("the short lane is judged: " + ("passed" if passed else "not passed")) in S.step(world.g, root)
    p = S.overview(world.g, root)["judged"]
    assert p["passed"] is passed and p["closes"] == 120                 # not the one of the day itself
    assert S.step(world.g, root) == []                                  # once
    with pytest.raises(GoldRefused, match="the human decides"):
        world.add(NAMES[1])


# ---------------------------------------------------------------- what the human sees
def test_the_posts_and_the_page_of_the_app(root, world):
    q: asyncio.Queue = asyncio.Queue()
    watch = GoldWatch(None, q, root)
    views = Views(root=root, settings=lambda: (world.cfg, world.g), autofix=root / "autofix", clock=lambda: world.now)
    assert views.forward()["short"] is None
    world.add()
    world.host()
    asyncio.run(watch.check_forward())
    ev, = _drain(q)
    assert "本番には出ません" in ev["text"] and "金利の発表" in ev["text"] and ev["ref"] == "page/forward"
    world.demo = closes(78001, DAY0 + timedelta(days=1), [0.5] * 60)
    world.go(date(2027, 2, 9))
    S.step(world.g, root)
    s = views.forward()["short"]
    json.dumps(s)
    assert s["slots"] == [1, 5] and s["judge_on"] == "2027-07-12" and s["judged"] is None
    assert s["items"][0]["next"] == "2027-03-08" and s["items"][0]["state_ja"] == "稼働中"
    S.end(NAMES[0], "欧州の朝の値幅が戻ったため", root)
    world.go(DAY0 + timedelta(weeks=26))
    S.step(world.g, root)
    asyncio.run(watch.check_forward())
    looked, ended, judged = [e["text"] for e in _drain(q)]
    assert "終わる条件: 欧州の朝の値幅" in looked and "次の点検は 2027-03-08" in looked
    assert "値幅が戻ったため" in ended and "まとめての判定" in judged and "本番には何も起きません" in judged
    assert "決済 60 回" in views.forward()["short"]["judged"]
