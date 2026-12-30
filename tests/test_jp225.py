"""The Nikkei 225 research lane (2026-12-27): what is hidden, what a trade costs, the check against looking ahead, the
count of trials and the stop conditions."""
import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import date, datetime, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from botterter.agent import jp225_run
from botterter.agent import research as R
from botterter.data.query import connect, jp225_visible_end_ms
from botterter.fx.jp225 import bars, lab, registry
from botterter.fx.jp225 import market as mk
from botterter.fx.jp225.holidays import tse_open
from botterter.fx.jp225.registry import RUN_ENV, Jp225Registry, Refused
from botterter.fx.jp225.settings import load_jp225_settings
from botterter.fx.settings import load_fx_settings
from botterter.ops.jp225_watch import Jp225Watch

J = load_jp225_settings(load_fx_settings())
DAY = 86_400_000
IDEA = '''
import numpy as np
import pandas as pd
NAME = "{name}"
KIND = "lunch"
REASON = "Somebody has to buy at half past twelve every day, so the price should rise then."
def signals(m):
    at = m.jp[(m.jp.hm == 1229) & m.jp.cash_day]
    return pd.DataFrame({{"ts": at.ts.to_numpy() + 60_000, "dir": np.where(at.day.dt.day % 2 == 0, 1, -1), "stop": {stop}, "target": np.nan, "hold_min": 60}})
'''


def ms(text: str) -> int:
    return int(pd.Timestamp(text, tz="UTC").timestamp() * 1000)


def tape(start: str, days: int, lift: float = 0.0, seed: int = 0, base: float = 30_000.0) -> pd.DataFrame:
    """M1 bars from 00:00 to 20:59 UTC on weekdays; between 12:30 and 13:30 Tokyo time the price rises by `lift`
    points on even days of the month and falls by as much on odd ones."""
    rng = np.random.default_rng(seed)
    first = ms(start) // DAY
    ts = np.concatenate([d * DAY + np.arange(1260) * 60_000 for d in range(first, first + days) if (d + 3) % 7 < 5])
    step = rng.normal(0, 4, len(ts))
    minute = ts // 60_000 % 1440
    even = pd.DatetimeIndex(pd.to_datetime(ts, unit="ms")).day.to_numpy() % 2 == 0
    step += np.where((minute >= 210) & (minute < 270), np.where(even, lift, -lift) / 60, 0.0)
    c = base + np.cumsum(step - step.mean())
    o = np.append(base, c[:-1])
    return pd.DataFrame({"ts": ts, "open": o, "high": np.maximum(o, c) + 2, "low": np.minimum(o, c) - 2, "close": c,
                         "tick_volume": 10, "spread": 6})


def lake(root, lift: float = 0.0, days: int = 260):
    """A data folder with 2019, 2022 and 2024 of every market."""
    for i, start in enumerate(("2019-01-07", "2022-01-10", "2024-01-08")):
        for j, sym in enumerate(("JP225Cash#", "US500Cash#", "US100Cash#", "USDJPY#")):
            d = tape(start, days, lift if j == 0 else 0.0, seed=10 * i + j).assign(symbol=sym)
            p = root / bars.dataset(sym, "JP225Cash#")
            p.mkdir(parents=True, exist_ok=True)
            d.to_parquet(p / f"{start[:7]}.parquet", index=False)
    (root / "fx_calendar").mkdir()
    pd.DataFrame({"ts": [ms("2015-01-21 03:00"), ms("2019-03-15 03:00"), ms("2022-03-18 03:00"), ms("2024-03-19 03:30")], "currency": "JPY",
                  "event_code": "boj-interest-rate-decision", "importance": 3, "actual": 0.1, "forecast": 0.1,
                  "prev": 0.0}).to_parquet(root / "fx_calendar" / "calendar.parquet", index=False)
    return root


def idea_file(tmp_path, name="jp_noon", stop=150, body=None):
    p = tmp_path / f"{name}.py"
    p.write_text(body or IDEA.format(name=name, stop=stop), encoding="utf-8")
    return p


# ------------------------------------------------------------------ what is hidden
def test_a_run_of_the_lane_has_no_other_source_of_the_hidden_days(tmp_path, monkeypatch):
    """XM's daily and hourly bars showed the Nikkei of the sealed years and of the newest days (until 2026-12-30)."""
    pd.DataFrame({"ts": [ms("2022-05-02")], "rate": [128.0]}).to_parquet(tmp_path / "usdjpy.parquet")
    places = {"fx_bars": "fx_bars/exchange=xm/date=2022-05-02", "fx_quotes": "fx_quotes/exchange=xm/date=2022-05-02",
              "fx_duka": "fx_duka/tf=H1/symbol=USDJPY", "fx_majors_m1": "fx_majors_m1/USDJPY",
              "fx_jp225_ctx": "fx_jp225_ctx/USDJPY", "fx_calendar": "fx_calendar"}
    for d in places.values():
        (tmp_path / d).mkdir(parents=True)
        pd.DataFrame({"ts": [ms("2019-05-02")], "close": [1.0]}).to_parquet(tmp_path / d / "calendar.parquet")
    names = lambda **k: {r[0] for r in connect(tmp_path, dedup=False, **k).execute("show tables").fetchall()}  # noqa: E731
    assert {"usdjpy", *places} <= names()
    monkeypatch.setenv(RUN_ENV, "r1")
    assert {"usdjpy", *places} & names() == {"fx_jp225_ctx", "fx_calendar"}
    assert "fx_bars" in names(respect_cutoff=False)


def test_views_hide_the_sealed_years_and_the_newest_days(tmp_path):
    now = int(time.time() * 1000)
    ts = [ms("2020-12-31 23:59"), ms("2021-01-01"), ms("2023-12-31 23:59"), ms("2024-01-01"),
          jp225_visible_end_ms() - 60_000, jp225_visible_end_ms(), now]
    for d in ("fx_jp225_m1", "fx_jp225_ctx/US500Cash"):
        (tmp_path / d).mkdir(parents=True)
        pd.DataFrame({"ts": ts, "symbol": "x"}).to_parquet(tmp_path / d / "a.parquet")
    for view in ("fx_jp225_m1", "fx_jp225_ctx"):
        seen = connect(tmp_path).execute(f"select ts from {view} order by ts").df().ts.tolist()
        assert seen == [ts[0], ts[3], ts[4]]           # also without a research run's environment
        assert connect(tmp_path, respect_cutoff=False).execute(f"select count(*) from {view}").fetchone()[0] == 7
    assert jp225_visible_end_ms(now) % DAY == 0 and now - jp225_visible_end_ms(now) >= 90 * DAY


def test_load_refuses_the_sealed_era(tmp_path):
    with pytest.raises(ValueError, match="sealed"):
        mk.load("sealed", tmp_path)
    m = mk.load("new", lake(tmp_path))
    assert m.jp.ts.min() >= ms("2024-01-01") and m.events.ts.tolist() == [ms("2024-03-19 03:30")]


# ------------------------------------------------------------------ Tokyo's clock
def test_tokyo_clock_and_the_later_close():
    t = mk.tokyo(np.array([ms("2024-11-01 00:00"), ms("2024-11-05 00:00"), ms("2024-11-05 21:30"), ms("2024-11-05 22:00")]))
    assert t.hm.tolist() == [900, 900, 630, 700] and t.cash_close.tolist() == [1500, 1530, 1530, 1530]
    assert [str(d.date()) for d in t.day] == ["2024-11-01", "2024-11-05", "2024-11-05", "2024-11-06"]


@pytest.mark.parametrize("day,is_open", [
    ("2024-01-03", False), ("2024-01-04", True), ("2024-02-12", False), ("2024-02-23", False), ("2024-03-20", False),
    ("2024-05-06", False), ("2024-09-16", False), ("2024-09-23", False), ("2024-11-04", False), ("2024-12-31", False),
    ("2019-04-30", False), ("2019-05-02", False), ("2019-05-06", False), ("2019-10-22", False), ("2019-12-23", True),
    ("2020-07-24", False), ("2020-08-10", False), ("2020-10-12", True), ("2021-08-09", False), ("2018-12-24", False),
    ("2026-09-22", False), ("2025-05-06", False), ("2025-11-24", False), ("2025-12-30", True)])
def test_tse_holidays(day, is_open):
    assert tse_open(date.fromisoformat(day)) is is_open


# ------------------------------------------------------------------ trades
def flat_tape(n=10, spread=6.0, slip=1.0, **over):
    a = {k: np.full(n, 1000.0) for k in ("o", "h", "lo", "c")}
    for k, changes in over.items():
        for i, v in changes.items():
            a[k][i] = v
    return lab.Tape(ts=np.arange(n) * 60_000, spread=np.full(n, spread), slip=np.full(n, slip), end=np.full(n, n - 1), **a)


def test_a_round_trip_costs_the_spread_and_two_slippages_both_ways():
    t = flat_tape()
    assert lab.trade(t, 0, 1, 50, np.nan, 5) == (4, -8.0) and lab.trade(t, 0, -1, 50, np.nan, 5) == (4, -8.0)
    assert lab.trade(t, 0, 1, 50, np.nan, 5, cost=1.5) == (4, -12.0)


def test_the_stop_comes_first_and_a_gap_fills_worse():
    both = flat_tape(h={2: 1100.0}, lo={2: 900.0})
    assert lab.trade(both, 0, 1, 50, 50, 9) == (2, -51.0) and lab.trade(both, 0, -1, 50, 50, 9) == (2, -51.0)
    gap = flat_tape(o={3: 900.0}, lo={3: 890.0})
    assert lab.trade(gap, 0, 1, 50, np.nan, 9) == (3, 900.0 - 1007.0 - 1.0)
    assert lab.trade(flat_tape(h={2: 1100.0}), 0, 1, 50, 50, 9) == (2, 50.0)


def test_positions_end_before_the_daily_break():
    ts = np.array([ms("2024-01-10 20:59"), ms("2024-01-10 21:49"), ms("2024-01-10 21:50"), ms("2024-01-10 23:00"),
                   ms("2024-01-11 00:30")])
    assert mk.session_ends(ts, "eet").tolist() == [1, 1, 2, 3, 4]


def test_costs_are_todays_share_of_the_range_in_the_old_years():
    jp = pd.concat([d := tape("2019-01-07", 20), mk.tokyo(d.ts.to_numpy())], axis=1).assign(spread=12)
    old, slip = mk.spread_and_slippage(jp, J["costs"], "old")
    new, _ = mk.spread_and_slippage(jp, J["costs"], "new")
    noon, open_ = (jp.hm == 1200).to_numpy(), (jp.hm == 900).to_numpy()
    assert old[noon][-1] < 12 and new[noon][-1] == 12 and new[open_][-1] == pytest.approx(12 * 1.15)
    assert old[noon][-1] / slip[noon][-1] == pytest.approx(0.083 / 0.013)


# ------------------------------------------------------------------ the idea file
@pytest.mark.parametrize("line", ["import os", "from pathlib import Path", "import pandas.io.parquet", "x = open('a')",
                                  "d = pd.read_parquet('data')", "x = np.load('a')", "x = pd.io", "x = ().__class__",
                                  "from botterter.data.query import connect", "x = pd.eval('1')"])
def test_an_idea_cannot_reach_files_or_other_data(tmp_path, line):
    with pytest.raises(lab.IdeaError):
        lab.load_idea(idea_file(tmp_path, body=IDEA.format(name="jp_noon", stop=1) + line + "\n"))


def test_an_idea_needs_its_name_and_a_reason(tmp_path):
    with pytest.raises(lab.IdeaError, match="NAME"):
        lab.load_idea(idea_file(tmp_path, body=IDEA.format(name="jp_other", stop=1)))
    with pytest.raises(lab.IdeaError, match="REASON"):
        lab.load_idea(idea_file(tmp_path, body=IDEA.format(name="jp_noon", stop=1).replace("Somebody has to buy at", "")
                                .replace("half past twelve every day, so ", "")))


def test_looking_ahead_is_found_and_not_counted(tmp_path):
    ahead = IDEA.replace('"dir": np.where(at.day.dt.day % 2 == 0, 1, -1),', '"dir": np.where(m.jp.close.shift(-30)[at.index].to_numpy() > at.close, 1, -1),')
    idea = lab.load_idea(idea_file(tmp_path, body=ahead.format(name="jp_noon", stop=150)))
    with Jp225Registry(tmp_path) as reg:
        with pytest.raises(lab.IdeaError, match="future"):
            reg.test(idea, "", J, lake(tmp_path / "data"))
        assert reg.trials() == []


def test_releases_before_the_first_bar_are_left_out(tmp_path):
    """Found 2026-12-27 on the real calendar, which begins in 2015: the holiday table does not."""
    assert mk.load("old", lake(tmp_path)).events.ts.tolist() == [ms("2019-03-15 03:00")]


def test_hourly_bars_among_the_minutes_are_left_out(tmp_path):
    """Found 2026-12-28: USDJPY of 2018-05 .. 2018-09. At 12:30 the bar of 12:00 already told the price of 12:59."""
    m1 = tape("2019-01-07", 10)
    a, b = ms("2019-01-09 10:00"), ms("2019-01-11 15:00")
    mixed = m1[(m1.ts < a) | (m1.ts >= b) | (m1.ts % 3_600_000 == 0)].reset_index(drop=True)
    assert mk.minutes_only(mixed).ts.tolist() == m1[(m1.ts < a) | (m1.ts > b)].ts.tolist()       # b: an hour or a minute?
    pd.testing.assert_frame_equal(mk.minutes_only(m1), m1)        # the daily break and the weekend are no such stretch

    lake(tmp_path)
    p = tmp_path / "fx_jp225_ctx" / "USDJPY" / "2019-01.parquet"
    d = pd.read_parquet(p)
    d[(d.ts < a) | (d.ts >= b) | (d.ts % 3_600_000 == 0)].to_parquet(p, index=False)
    seen = mk.load("old", tmp_path).usdjpy.ts
    assert not seen.between(a, b).any() and seen.max() == d.ts.max()


def test_a_day_told_by_its_first_bar_is_left_out(tmp_path):
    """Found 2026-12-28: eight sessions of USDJPY in 2018-01 .. 2018-03 began with a bar of the whole session, and the
    minutes after it had no tick."""
    lake(tmp_path)
    p = tmp_path / "fx_jp225_ctx" / "USDJPY" / "2019-01.parquet"
    d = pd.read_parquet(p)
    a, b = ms("2019-01-09 00:00"), ms("2019-01-09 20:59")
    d.loc[d.ts.between(a, b), "tick_volume"] = 0
    d.loc[d.ts == a, ["close", "tick_volume"]] = [d.close[d.ts == b].item(), 45_431]
    d.to_parquet(p, index=False)
    assert mk.load("old", tmp_path).usdjpy.ts.tolist() == d.ts[~d.ts.between(a, b)].tolist()


def test_a_release_is_unknown_before_its_time_but_its_day_is_known(tmp_path):
    m = mk.load("new", lake(tmp_path))
    before = m.until(ms("2024-03-19 03:29"))
    assert before.events.empty and before.jp.ts.max() == ms("2024-03-19 03:28") and len(before.schedule) == 1


# ------------------------------------------------------------------ verdicts
def test_a_real_edge_passes_and_noise_does_not(tmp_path):
    idea = lab.load_idea(idea_file(tmp_path))
    good = lab.test_idea(idea, J, lake(tmp_path / "good", lift=60))
    assert good["passed"], good
    assert good["eras"]["old"]["trades"] > 100 and good["mean_r"] > good["us500_r"]
    noise = lab.test_idea(idea, J, lake(tmp_path / "noise"))
    assert not noise["passed"] and noise["mean_r"] < 0.05


def test_the_same_trade_every_day_is_no_idea(tmp_path):
    """Buying at the same minute every day earns what any other day gives: the market's drift, not a rule."""
    body = IDEA.format(name="jp_noon", stop=150).replace("np.where(at.day.dt.day % 2 == 0, 1, -1)", "1")
    r = lab.test_idea(lab.load_idea(idea_file(tmp_path, body=body)), J, lake(tmp_path / "data", lift=60))
    assert r["placebo"] < 0.9 and not r["passed"]


def test_a_stop_inside_the_costs_is_no_trade(tmp_path):
    r = lab.test_idea(lab.load_idea(idea_file(tmp_path, stop=2)), J, lake(tmp_path / "data", lift=60))
    assert r["trades"] == 0 and not r["passed"]


# ------------------------------------------------------------------ records and limits
def fake(name="jp_a", version="00000001"):
    return lab.Idea(name, "lunch", "r", version, lambda m: None)


@pytest.fixture
def judged(monkeypatch):
    """The judge replaced by a fixed answer; the calls it got."""
    calls = []
    monkeypatch.setattr(lab, "test_idea", lambda idea, j, d=None: calls.append(idea.version) or {"passed": True})
    monkeypatch.setattr(lab, "seal_idea", lambda idea, j, d=None: calls.append(f"seal {idea.version}") or False)
    return calls


def test_each_version_is_measured_once_and_counts(tmp_path, judged, monkeypatch):
    monkeypatch.setenv(RUN_ENV, "r1")
    with Jp225Registry(tmp_path) as reg:
        assert reg.test(fake(), "src", J) == ({"passed": True}, True)
        assert reg.test(fake(), "src", J) == ({"passed": True}, False)
        for i in (2, 3):
            reg.test(fake(version=f"0000000{i}"), "", J)
        with pytest.raises(Refused, match="1 回の上限"):
            reg.test(fake(version="00000009"), "", J)
        assert judged == ["00000001", "00000002", "00000003"] and [r["run_id"] for r in reg.trials()] == ["r1"] * 3


def test_ideas_measured_at_the_same_time_keep_to_the_limits(tmp_path, monkeypatch):
    """Started together, seven ideas passed the limit of three a run, and six versions of one idea were all sealed."""
    monkeypatch.setenv(RUN_ENV, "r1")
    monkeypatch.setattr(lab, "test_idea", lambda *a: time.sleep(0.05) or {"passed": True})
    monkeypatch.setattr(lab, "seal_idea", lambda *a: time.sleep(0.05) or False)

    def each(what, n):
        def go(i):
            with Jp225Registry(tmp_path) as reg:
                try:
                    what(reg, fake(version=f"0000000{i}"))
                    return "done"
                except Refused:
                    return "refused"
        with ThreadPoolExecutor(n) as pool:
            return sorted(pool.map(go, range(n)))
    assert each(lambda reg, i: reg.test(i, "", J), 7) == ["done"] * 3 + ["refused"] * 4
    assert each(lambda reg, i: reg.seal(i, J), 7) == ["done"] + ["refused"] * 6
    with Jp225Registry(tmp_path) as reg:
        assert (len(reg.trials()), len(reg.seals())) == (3, 1)


def test_a_measurement_that_dies_leaves_the_lane_free(tmp_path, judged, monkeypatch):
    with Jp225Registry(tmp_path) as reg, Jp225Registry(tmp_path) as other:
        monkeypatch.setattr(registry, "MEASURE_WAIT_S", 0.1)
        with reg._alone(), pytest.raises(Refused, match="測っている途中"):
            other.test(fake(), "", J)
        monkeypatch.setattr(lab, "test_idea", lambda *a: 1 / 0)
        with pytest.raises(ZeroDivisionError):
            reg.test(fake(), "", J)
        monkeypatch.setattr(lab, "test_idea", lambda *a: {"passed": False})
        assert other.test(fake(), "", J)[1]


def test_only_a_passed_version_is_sealed_and_only_once_per_idea(tmp_path, judged):
    with Jp225Registry(tmp_path) as reg:
        with pytest.raises(Refused, match="合格した版だけ"):
            reg.seal(fake(), J)
        reg.test(fake(), "", J)
        reg.test(fake(version="00000002"), "", J)
        assert reg.seal(fake(), J) is False and reg.seal(fake(), J) is False
        with pytest.raises(Refused, match="別の版"):
            reg.seal(fake(version="00000002"), J)
        assert [c for c in judged if c.startswith("seal")] == ["seal 00000001"] and len(reg.seals()) == 1


def test_a_crash_on_the_sealed_years_tells_nothing_and_is_not_counted(tmp_path, judged, monkeypatch):
    def crash(*a):
        raise ValueError("on 2022-03-18 the price was 26827")

    monkeypatch.setattr(lab, "seal_idea", crash)
    with Jp225Registry(tmp_path) as reg:
        reg.test(fake(), "", J)
        with pytest.raises(Refused) as e:
            reg.seal(fake(), J)
        assert "2022" not in str(e.value) and "ValueError" in str(e.value) and reg.seals() == []


def test_the_seal_prints_nothing_of_the_idea(tmp_path, capsys, monkeypatch):
    idea = lab.load_idea(idea_file(tmp_path))
    loud = lab.Idea(idea.name, idea.kind, idea.reason, idea.version, lambda m: print("26827") or idea.signals(m))
    assert lab.seal_idea(loud, J, lake(tmp_path / "data", lift=60)) is True
    assert capsys.readouterr().out == ""


def test_the_lane_stops_at_each_limit(tmp_path, judged):
    lim = {"tests_per_run": 3, "tests": 2, "weeks": 8, "seals": 1}
    with Jp225Registry(tmp_path) as reg:
        assert reg.stop_reason(lim) is None
        reg.test(fake(), "", {"limits": lim})
        assert reg.stop_reason(lim) is None and "8 週間" in reg.stop_reason(lim, time.time() + 57 * 86400)
        reg.seal(fake(), {"limits": lim})
        assert "封印期間" in reg.stop_reason(lim)
        reg.test(fake(version="00000002"), "", {"limits": {**lim, "seals": 5}})
        assert "2 件" in reg.stop_reason(lim)
        with pytest.raises(Refused):
            reg.test(fake(version="00000003"), "", {"limits": lim})


def test_settings_have_no_silent_default():
    cfg = load_fx_settings()
    with pytest.raises(ValueError, match="seals"):
        load_jp225_settings({"jp225": {**cfg["jp225"], "limits": {"tests": 60, "weeks": 8, "tests_per_run": 3}}})
    with pytest.raises(ValueError):
        load_jp225_settings({})


# ------------------------------------------------------------------ the bars
class Terminal:
    def __init__(self):
        self.asked, self.dropped, self.short = [], [], set()
        self.mt5 = SimpleNamespace(symbol_select=lambda s, on: self.dropped.append((s, on)))

    def rates(self, sym, a, b):
        self.asked.append((sym, a))
        t = np.arange(a, b + 60, 86400)                  # a bar a day
        if (sym, str(pd.Timestamp(a, unit="s").date())) in self.short:
            t = t[-10:]
        return [dict(time=x, open=1.0, high=1.0, low=1.0, close=1.0, tick_volume=1, spread=6) for x in t]


def test_bars_are_read_once_and_the_symbols_put_back(tmp_path, monkeypatch):
    monkeypatch.setattr(bars, "load_gold_settings", lambda cfg: {"tester": {"terminal": "T", "min_free_mb": 1,
                                                                           "timeout_min": 1}})
    t, j = Terminal(), {**J, "history_from": "2026-01-01"}
    idle = SimpleNamespace(running=lambda p: False, free_mb=lambda: 9999.0)
    kw = dict(root=tmp_path, opener=lambda p: nullcontext(t), launcher=idle)
    assert bars.age_days(tmp_path) is None
    said = bars.update({}, j, tmp_path, now_ms=ms("2026-04-10"), **kw)
    assert "400 bars" in said and len(t.asked) == 16 and (tmp_path / "fx_jp225_ctx/USDJPY/2026-01.parquet").exists()
    assert t.dropped == [("JP225Cash#", False), ("US500Cash#", False), ("US100Cash#", False)]      # GOLD's stay
    assert bars.age_days(tmp_path, ms("2026-04-12") / 1000) == pytest.approx(2)
    t.asked.clear()
    bars.update({}, j, tmp_path, now_ms=ms("2026-04-11"), **kw)
    assert len(t.asked) == 8                           # the current and the previous month of each symbol
    t.asked.clear()
    bars.update({}, j, tmp_path, now_ms=ms("2026-08-05"), **kw)        # after a pause: April was only half there
    asked = {str(pd.Timestamp(a, unit="s").date()) for s, a in t.asked if s == "JP225Cash#"}
    assert asked == {f"2026-0{m}-01" for m in (4, 5, 6, 7, 8)}
    t.asked.clear()
    t.short.add(("USDJPY#", "2026-02-01"))                             # the terminal gives only the end of February
    f = tmp_path / "fx_jp225_ctx/USDJPY/2026-02.parquet"
    pd.read_parquet(f).tail(7).to_parquet(f)
    later = ms("2026-08-12")
    said = bars.update({}, j, tmp_path, now_ms=later, **kw)
    assert "only a part of USDJPY# 2026-02" in said and bars.age_days(tmp_path, later / 1000) == pytest.approx(7)
    assert "only a part" not in bars.update({}, j, tmp_path, now_ms=later, **kw)      # the same again: there is no more
    assert bars.age_days(tmp_path, later / 1000) == 0
    t.asked.clear()
    bars.update({}, j, tmp_path, now_ms=later, **kw)
    assert len(t.asked) == 8 and ("USDJPY#", "2026-02-01") not in {(s, str(pd.Timestamp(a, unit="s").date())) for s, a in t.asked}
    busy = SimpleNamespace(running=lambda p: True, free_mb=lambda: 9999.0)
    assert "open" in bars.update({}, j, tmp_path, **{**kw, "launcher": busy})


# ------------------------------------------------------------------ the research run
def test_the_lane_has_its_own_prompt_log_and_report():
    jp = R.domain_cfg("jp225")
    for k in ("prompt", "runs_log", "report_file", "report_dir", "skips_log"):
        assert all(jp[k] != R.domain_cfg(d)[k] for d in ("hl", "eq", "fx", "gold")), k
    p = R.render_prompt("RID", 1, domain="jp225")
    assert "jp225-RID" in p and "research/jp225_daily_report.md" in p and "at most 3 a run" in p


def test_a_stopped_lane_starts_no_agent_and_says_so_once(tmp_path, monkeypatch):
    monkeypatch.setattr(jp225_run, "stop_reason", lambda root=None: "60 件に達しました")
    log = tmp_path / "skips.jsonl"
    assert jp225_run.stopped(log, tmp_path) and jp225_run.stopped(log, tmp_path)
    assert len(log.read_text(encoding="utf-8").splitlines()) == 1
    monkeypatch.setattr(jp225_run, "stop_reason", lambda root=None: None)
    assert not jp225_run.stopped(log, tmp_path)


def test_a_run_reports_its_own_trials(tmp_path, judged, monkeypatch):
    with Jp225Registry(tmp_path) as reg:
        monkeypatch.setenv(RUN_ENV, "earlier")
        reg.test(fake(), "", J)
        monkeypatch.setenv(RUN_ENV, "now")
        reg.test(fake("jp_b", "00000002"), "", J)
        reg.seal(fake("jp_b", "00000002"), J)
    rec = R.RunRecord(run_id="now", started=0.0)
    jp225_run.after(rec, tmp_path)
    assert [(s["name"], s["to"]) for s in rec.strategies] == [("jp_b", "seal failed")]
    assert rec.candidates_touched == {"jp225_tests": 1, "jp225_total": 2}
    assert rec.warnings == ["wiki page missing: wiki/jp225/jp_b.md"]


def test_posts_go_to_the_gold_channel_and_name_the_nikkei(tmp_path):
    st = tmp_path / "state"
    st.mkdir()
    q: asyncio.Queue = asyncio.Queue()
    w = Jp225Watch(q, tmp_path)
    at = datetime(2026, 12, 28, tzinfo=timezone.utc).timestamp()
    run = {"run_id": "r", "started": at, "finished": at + 300, "warnings": [], "strategies": [
        {"name": "jp_a", "to": "test failed"}], "candidates_touched": {"jp225_tests": 1, "jp225_total": 7}}
    (st / "jp225_agent_runs.jsonl").write_text(json.dumps(run) + "\n", encoding="utf-8")
    (st / "jp225_agent_skips.jsonl").write_text(json.dumps({"scheduled": at, "reason": "上限"}) + "\n", encoding="utf-8")
    asyncio.run(w.tick())
    asyncio.run(w.tick())
    a, b = q.get_nowait(), q.get_nowait()
    assert q.empty() and a["domain"] == b["domain"] == "gold" and "日経225" in a["text"] and "日経225" in b["text"]
    assert "合計 7 件" in a["text"] and "jp_a: 不合格" in a["text"]
