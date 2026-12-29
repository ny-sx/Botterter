"""The major currencies research lane (2026-12-28): what is hidden, bars that are no minutes, costs, the judgement of a
group, the count of trials and the stop conditions. Every price here is made up."""
import asyncio
import json
import time
from contextlib import nullcontext
from datetime import date, datetime, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from botterter.agent import fixer, integrity, majors_run
from botterter.agent import research as R
from botterter.data.query import MAJORS_RUN_ENV, connect, majors_visible_end_ms
from botterter.fx.jp225.lab import IdeaError
from botterter.fx.jp225.registry import Jp225Registry
from botterter.fx.majors import bars, lab
from botterter.fx.majors import market as mk
from botterter.fx.majors.registry import MajorsRegistry, Refused
from botterter.fx.majors.settings import check, load_majors_settings
from botterter.ops.majors_watch import MajorsWatch

J = load_majors_settings()
DAY = 86_400_000
MIN = 60_000
STARTS = {"sealed_2015": "2015-02-02", "old": "2019-01-07", "sealed_2021": "2022-01-10", "new": "2024-01-08"}
IDEA = '''
import numpy as np
import pandas as pd
NAME = "{name}"
KIND = "{kind}"
REASON = "Somebody has to buy euros at nine in the morning on even days, so the euro should rise then."
PAIRS = {pairs}
def signals(m):
    out = []
    for p in PAIRS:
        at = m.bars[p][m.bars[p].ldn == 859]
        out.append(pd.DataFrame({{"pair": p, "ts": at.ts.to_numpy() + 60_000, "dir": np.where(at.day.dt.day % 2 == 0, 1, -1), "stop_bps": 30.0, "target_bps": np.nan, "hold_min": 60}}))
    return pd.concat(out, ignore_index=True)
'''


def ms(text: str) -> int:
    return int(pd.Timestamp(text, tz="UTC").timestamp() * 1000)


def walks(start: str, days: int, lift: dict[str, float], seed: int) -> dict[str, pd.DataFrame]:
    """M1 bars from 06:00 to 14:59 UTC on weekdays. From 09:00 to 10:00 in London a currency in `lift` gains so many bp
    on even days of the month and loses them on odd ones."""
    rng = np.random.default_rng(seed)
    first = ms(start) // DAY
    ts = np.concatenate([d * DAY + (360 + np.arange(540)) * MIN for d in range(first, first + days) if (d + 3) % 7 < 5])
    c = mk.clocks(ts)
    side = np.where((c.ldn >= 900) & (c.ldn < 1000), np.where(c.day.dt.day % 2 == 0, 1, -1), 0) / 60 / 1e4
    level = {x: np.cumsum(rng.normal(0, 0.3e-4, len(ts)) + side * lift.get(x, 0.0)) for x in ("USD", "EUR", "GBP", "JPY", "CHF", "CAD")}
    base = {"USD": 1.0, "EUR": 1.1, "GBP": 1.3, "JPY": 0.01, "CHF": 1.0, "CAD": 0.75}
    out = {}
    for p in (*J["pairs"], *J["material"]):
        close = base[p[:3]] / base[p[3:]] * np.exp(level[p[:3]] - level[p[3:]])
        o = np.append(close[0], close[:-1])
        out[p] = pd.DataFrame({"ts": ts, "symbol": p + "#", "open": o, "high": np.maximum(o, close) * 1.00001,
                               "low": np.minimum(o, close) * 0.99999, "close": close, "tick_volume": 50, "spread": 5})
    return out


def lake(root, lift=None, days: int = 220, eras=("old", "new")):
    """A data folder with some months of every pair in each era. lift: by era, or the same for all."""
    for i, era in enumerate(eras):
        own = (lift or {}).get(era, {}) if any(k in STARTS for k in lift or {}) else (lift or {})
        for p, d in walks(STARTS[era], days, own, seed=i).items():
            f = bars.path(root, p, date.fromisoformat(STARTS[era]))
            f.parent.mkdir(parents=True, exist_ok=True)
            d.to_parquet(f, index=False)
    calendar(root, [("2019-03-15 12:30", "USD", 3, 0), ("2024-03-19 03:30", "JPY", 3, 3), ("2024-03-21 00:00", "EUR", 3, 1),
                    ("2022-03-18 03:00", "JPY", 3, 0)])
    return root


def calendar(root, rows):
    (root / "fx_calendar").mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{"ts": ms(t), "currency": c, "event_code": f"{c}-x", "importance": i, "time_mode": mode, "actual": 0.1,
                   "forecast": 0.1, "prev": 0.0} for t, c, i, mode in rows]).to_parquet(
        root / "fx_calendar" / "calendar.parquet", index=False)


@pytest.fixture(scope="module")
def euro(tmp_path_factory):
    """The euro has an edge at nine in every era."""
    return lake(tmp_path_factory.mktemp("euro"), {"EUR": 10.0}, eras=tuple(STARTS))


@pytest.fixture(scope="module")
def noise(tmp_path_factory):
    return lake(tmp_path_factory.mktemp("noise"))


def idea_file(tmp_path, name="mj_euro", kind="residual", pairs=("EURUSD", "EURJPY"), body=None):
    p = tmp_path / f"{name}.py"
    p.write_text(body or IDEA.format(name=name, kind=kind, pairs=tuple(pairs)), encoding="utf-8")
    return p


def idea(tmp_path, **k):
    return lab.load_idea(idea_file(tmp_path, **k), J)


# ------------------------------------------------------------------ what is hidden
def test_views_show_the_research_years_only(tmp_path, monkeypatch):
    now = int(time.time() * 1000)
    ts = [ms("2016-05-02"), ms("2017-05-02"), ms("2018-09-30 23:59"), ms("2018-10-01"), ms("2020-12-31 23:59"), ms("2021-01-01"),
          ms("2023-12-31 23:59"), ms("2024-01-01"), majors_visible_end_ms() - MIN, majors_visible_end_ms(), now]
    for d in ("fx_majors_m1/USDJPY", "fx_majors_sealed/USDJPY"):
        (tmp_path / d).mkdir(parents=True)
        pd.DataFrame({"ts": ts, "symbol": "USDJPY#"}).to_parquet(tmp_path / d / "a.parquet")
    con = connect(tmp_path)                             # also without a research run's environment
    assert con.execute("select ts from fx_majors_m1 order by ts").df().ts.tolist() == [ts[3], ts[4], ts[7], ts[8]]
    assert "fx_majors_sealed" not in {r[0] for r in con.execute("show tables").fetchall()}
    assert connect(tmp_path, respect_cutoff=False).execute("select count(*) from fx_majors_sealed").fetchone()[0] == 11
    assert majors_visible_end_ms(now) % DAY == 0 and now - majors_visible_end_ms(now) >= 90 * DAY


def test_a_run_of_the_lane_has_no_other_source_of_currency_prices(tmp_path, monkeypatch):
    pd.DataFrame({"ts": [ms("2022-05-02")], "rate": [128.0]}).to_parquet(tmp_path / "usdjpy.parquet")
    for d in ("fx_jp225_ctx/USDJPY", "fx_duka/tf=H1/symbol=EURUSD"):
        (tmp_path / d).mkdir(parents=True)
        pd.DataFrame({"ts": [ms("2019-05-02")], "close": [1.0]}).to_parquet(tmp_path / d / "a.parquet")
    names = lambda **k: {r[0] for r in connect(tmp_path, **k).execute("show tables").fetchall()}  # noqa: E731
    assert {"usdjpy", "fx_jp225_ctx", "fx_duka"} <= names()
    monkeypatch.setenv(MAJORS_RUN_ENV, "r1")
    assert not {"usdjpy", "fx_jp225_ctx", "fx_duka"} & names()


def test_load_refuses_the_sealed_eras_and_shows_no_spread(noise, euro):
    for era in mk.SEALED:
        with pytest.raises(ValueError, match="sealed"):
            mk.load(era, J, euro)
    m = mk.load("new", J, noise, ("CHFJPY",))
    assert set(m.bars) == {*J["pairs"], "CHFJPY"} and all("spread" not in f for f in m.bars.values())
    assert min(f.ts.min() for f in m.bars.values()) >= ms("2024-01-01")
    with pytest.raises(ValueError, match="no bars"):
        mk._load("sealed_2015", J, noise)


# ------------------------------------------------------------------ bars that are no minutes
def minute_bars(start: str, days: int, price: float = 100.0) -> pd.DataFrame:
    """Every minute of the server's weekdays (winter: its day begins at 22:00 UTC), 50 ticks each."""
    first = ms(start) // DAY
    ts = np.concatenate([(d * DAY - 2 * 3_600_000) + np.arange(1440) * MIN for d in range(first, first + days)
                         if (d + 3) % 7 < 5])
    return pd.DataFrame({"ts": ts, "symbol": "USDJPY#", "open": price, "high": price, "low": price, "close": price,
                         "tick_volume": 50, "spread": 5})


def test_a_day_among_the_minutes_takes_its_whole_day_out():
    """The bar at the server's midnight tells the day's close (110) 24 hours early; the bars after it are made up."""
    m1 = minute_bars("2016-01-11", 5)
    day = (m1.ts >= ms("2016-01-12 22:00")) & (m1.ts < ms("2016-01-13 22:00"))
    mixed = m1.copy()
    mixed.loc[day, "tick_volume"] = 0
    mixed.loc[day.idxmax(), ["high", "close", "tick_volume"]] = [111.0, 110.0, 90_000]
    left = mk.minutes_only(mixed, "eet")
    assert left.ts.tolist() == m1.ts[~day].tolist() and left.close.max() == 100.0
    real_rest = mixed.assign(tick_volume=np.where(day & (mixed.close == 100), 50, mixed.tick_volume))      # GBPJPY 2017
    assert mk.minutes_only(real_rest, "eet").ts.tolist() == left.ts.tolist()
    from_midnight = mixed[mixed.ts >= ms("2016-01-13")]          # an era that begins two hours into such a day
    assert mk.minutes_only(from_midnight, "eet").ts.min() == ms("2016-01-13 22:00")


def test_the_sunday_hour_and_hourly_stretches_are_left_out():
    m1 = minute_bars("2016-03-14", 5)
    sunday = m1.iloc[:61].assign(ts=[ms("2016-03-12 22:00"), *(ms("2016-03-13 21:00") + np.arange(60) * MIN)])
    sunday.loc[0, "tick_volume"] = 3000
    mixed = pd.concat([sunday, m1], ignore_index=True)
    assert mk.minutes_only(mixed, "eet").ts.min() == m1.ts.min()
    a, b = ms("2016-03-15 10:00"), ms("2016-03-17 15:00")
    hourly = m1[(m1.ts < a) | (m1.ts >= b) | (m1.ts % 3_600_000 == 0)].reset_index(drop=True)
    assert not mk.minutes_only(hourly, "eet").ts.between(a, b).any()


def test_real_minutes_stay_as_they_are():
    m1 = minute_bars("2016-01-11", 12)
    pd.testing.assert_frame_equal(mk.minutes_only(m1, "eet"), m1)
    busy = m1.copy()                                     # the busiest first minute of a day since 2018-10 had 9 % of it
    busy.loc[busy.ts == ms("2016-01-12 22:00"), "tick_volume"] = 7_000
    assert len(mk.minutes_only(busy, "eet")) == len(m1)


def test_the_window_takes_mixed_bars_out_before_an_idea_sees_them(tmp_path):
    lake(tmp_path, days=30)
    p = bars.path(tmp_path, "GBPJPY", date(2019, 1, 7))
    d = pd.read_parquet(p)
    day = d.ts // DAY == ms("2019-01-16") // DAY
    d.loc[day.idxmax(), ["close", "high", "tick_volume"]] = [d.close[day].iloc[-1] * 1.05, d.close.max() * 1.05, 80_000]
    d.to_parquet(p, index=False)
    m = mk.load("old", J, tmp_path)
    assert not (m.bars["GBPJPY"].ts // DAY == ms("2019-01-16") // DAY).any()
    c = m.closes(60).loc[ms("2019-01-16 07:00"):ms("2019-01-16 15:00")]
    assert c.GBPJPY.isna().all() and c.EURJPY.notna().all()


# ------------------------------------------------------------------ clocks and what is known when
def test_clocks_follow_each_citys_summer_time():
    c = mk.clocks(np.array([ms("2024-01-10 14:00"), ms("2024-03-20 14:00"), ms("2024-07-10 14:30"), ms("2024-07-10 21:00")]))
    assert c.tk.tolist() == [2300, 2300, 2330, 600] and c.ldn.tolist() == [1400, 1400, 1530, 2200]
    assert c.ny.tolist() == [900, 1000, 1030, 1700]
    assert [str(d.date()) for d in c.day] == ["2024-01-10", "2024-03-20", "2024-07-10", "2024-07-11"]
    days = mk.currency_day(np.array([ms("2024-01-10 21:59"), ms("2024-01-10 22:00"), ms("2024-07-10 21:00")]))
    assert mk.day_start(days).tolist() == [ms("2024-01-09 22:00"), ms("2024-01-10 22:00"), ms("2024-07-10 21:00")]


def test_a_price_is_known_after_its_minute_and_goes_stale(noise):
    m = mk.load("new", J, noise)
    f = m.bars["EURUSD"].set_index("ts")
    c = m.closes(60)
    at = ms("2024-03-20 09:00")
    assert c.EURUSD[at] == f.close[at - MIN] and c.EURUSD[ms("2024-03-20 15:00")] == f.close[ms("2024-03-20 14:59")]
    assert ms("2024-03-20 16:00") not in c.index          # no bars since 14:59
    cut = m.until(at)
    assert cut.bars["EURUSD"].ts.max() == at - MIN
    pd.testing.assert_series_equal(cut.closes(60).iloc[-1], c.loc[at])


def test_releases_are_known_at_their_time_and_dates_without_a_time_only_as_a_day(noise):
    m = mk.load("new", J, noise)
    assert m.events.ts.tolist() == [ms("2024-03-19 03:30")] and m.until(ms("2024-03-19 03:29")).events.empty
    assert [(str(d.date()), c) for d, c in zip(m.schedule.day, m.schedule.currency)] == [("2024-03-19", "JPY"), ("2024-03-21", "EUR")]
    assert len(m.until(ms("2024-03-01")).schedule) == 2 and mk.releases(m).tolist() == [ms("2024-03-19 03:30")]


# ------------------------------------------------------------------ costs and trades
def test_costs_follow_new_york_the_recorded_spread_and_releases():
    ts = np.array([ms(f"2024-07-10 {t}") for t in ("12:00", "12:30", "21:00", "21:45", "22:15")]
                  + [ms("2024-01-10 21:00"), ms("2024-01-10 22:00")])
    f = pd.concat([pd.DataFrame({"ts": ts, "open": 150.0, "spread": 5}), mk.clocks(ts)], axis=1)
    spread, slip = mk.spread_and_slippage("USDJPY", f, np.array([ms("2024-07-10 12:30")]), J["costs"])
    assert (spread / 0.015).round(4).tolist() == [0.8, round(0.8 * 1.7, 4), 6.05, 4.37, 1.39, 0.8, 6.05]
    assert slip == pytest.approx(0.15 * spread)
    wide, _ = mk.spread_and_slippage("USDJPY", f.assign(spread=40), np.array([], dtype="int64"), J["costs"])
    assert wide[0] == pytest.approx(0.040 * 1.31) and wide[2] == pytest.approx(6.05e-4 * 150)


def book(price=100.0, days=3, at=(), start="2024-01-10"):
    """Every pair flat at the same price."""
    ts = ms(start) + np.arange(days * 1440) * MIN
    f = pd.concat([pd.DataFrame({"ts": ts, "open": price, "high": price, "low": price, "close": price, "tick_volume": 9,
                                 "spread": 0}), mk.clocks(ts)], axis=1)
    e = pd.DataFrame({"ts": [ms(x) for x in at], "importance": 3})
    return lab.Book.of(mk.Market({p: f for p in J["pairs"]}, e, e), J)


def sig(*rows):
    return pd.DataFrame([(p, ms(t), d, 40.0, np.nan, hold) for p, t, d, hold in rows], columns=lab.COLUMNS)


def test_a_round_trip_costs_the_spread_and_two_slippages_and_pairs_do_not_wait_for_each_other():
    tr = lab.simulate(book(), sig(("USDJPY", "2024-01-10 09:00", 1, 60), ("EURUSD", "2024-01-10 09:00", -1, 60),
                                  ("USDJPY", "2024-01-10 09:30", 1, 60), ("USDJPY", "2024-01-10 10:00", 1, 60)))
    assert tr.pair.tolist() == ["EURUSD", "USDJPY", "USDJPY"]          # the one at 09:30 finds a position open
    assert tr.r.tolist() == pytest.approx([-1.3 * 0.94 / 40, -1.3 * 0.80 / 40, -1.3 * 0.80 / 40])
    hard = lab.simulate(book(), sig(("USDJPY", "2024-01-10 09:00", 1, 60)), 1.5)
    assert hard.r[0] == pytest.approx(-1.95 * 0.80 / 40)


@pytest.mark.parametrize("at,taken", [("2024-01-10 21:59", True), ("2024-01-10 22:00", False), ("2024-01-10 23:59", False),
                                      ("2024-01-11 00:00", True), ("2024-01-11 13:24", True), ("2024-01-11 13:26", False),
                                      ("2024-01-11 13:30", False), ("2024-01-11 13:34", False), ("2024-01-11 13:35", True),
                                      ("2024-01-12 08:00", True)])
def test_no_entry_at_new_yorks_roll_and_around_a_release(at, taken):
    tr = lab.simulate(book(at=["2024-01-11 13:30"]), sig(("GBPUSD", at, 1, 60)))
    assert len(tr) == int(taken)


def test_no_position_outlives_its_era():
    """The bars end at midnight: cut there, a position would close at a time its rule did not choose."""
    assert len(lab.simulate(book(), sig(("GBPUSD", "2024-01-12 21:30", 1, 150)))) == 1
    assert len(lab.simulate(book(), sig(("GBPUSD", "2024-01-12 21:30", 1, 151)))) == 0


def test_a_position_may_stay_overnight_and_pays_no_swap():
    tr = lab.simulate(book(), sig(("USDJPY", "2024-01-10 09:00", 1, 1440)))
    assert tr.x[0] - tr.e[0] == 1439 and tr.r[0] == pytest.approx(-1.3 * 0.80 / 40)


def test_luck_is_measured_with_the_days_trades_kept_together():
    """Five pairs that move as one: moved one by one, their chance results would shrink like five independent bets."""
    b = book(days=120)
    rng = np.random.default_rng(1)
    c = 100 * np.exp(np.cumsum(rng.normal(0, 1e-4, 120 * 1440)))
    t = b.tapes["USDJPY"]
    same = lab.Tape(t.ts, np.append(100, c[:-1]), c, c, c, t.spread * 0, t.slip * 0, t.end)
    b = lab.Book({p: same for p in b.tapes}, b.allowed, b.day)
    when = [d for d in pd.date_range("2024-01-11", periods=60, freq="D").strftime("%Y-%m-%d 09:00")]
    one = lab.simulate(b, sig(*(("USDJPY", d, 1, 60) for d in when)))
    five = lab.simulate(b, sig(*((p, d, 1, 60) for d in when for p in J["pairs"])))
    width = [np.std(s / n) for s, n in (lab.placebo(b, one, 7), lab.placebo(b, five, 7))]
    assert width[1] == pytest.approx(width[0], rel=0.15)


def test_trades_that_overlap_across_days_are_one_bet():
    b = book(days=60)
    held = lab.simulate(b, sig(("USDJPY", "2024-01-15 09:00", 1, 4000), ("EURJPY", "2024-01-16 09:00", 1, 2000),
                               ("GBPJPY", "2024-01-17 09:00", 1, 60), ("USDJPY", "2024-01-22 09:00", 1, 60),
                               ("EURJPY", "2024-01-22 11:00", 1, 60), ("USDJPY", "2024-01-23 09:00", 1, 60)))
    first = held["day"].iat[0]
    assert (lab.bets(b, held) - first).tolist() == [0, 0, 0, 7, 7, 8]
    chain = lab.simulate(b, sig(*((p, f"{d:%Y-%m-%d} 09:00", 1, 2000) for k, d in enumerate(
        pd.date_range("2024-01-11", periods=40)) for p in (J["pairs"][k % 2],))))
    assert np.unique(np.diff(np.unique(lab.bets(b, chain)))).tolist() == [lab.CHAIN_DAYS]      # never flat: cut, not one


def test_luck_moves_a_bet_of_several_days_as_one():
    """Three yen pairs entered on Monday, Tuesday and Wednesday and held on: their chance results are as wide as one
    trade's, and no trade of them falls on a weekend."""
    b = book(days=200)
    c = 100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 1e-4, 200 * 1440)))
    t = b.tapes["USDJPY"]
    same = lab.Tape(t.ts, np.append(100, c[:-1]), c, c, c, t.spread * 0, t.slip * 0, t.end)
    b = lab.Book({p: same for p in b.tapes}, b.allowed, b.day)
    mondays = pd.date_range("2024-01-15", periods=25, freq="7D")
    rows = [(p, f"{d + pd.Timedelta(days=k):%Y-%m-%d} 09:00", 1, 5760 - 1440 * k) for d in mondays
            for k, p in enumerate(("USDJPY", "EURJPY", "GBPJPY"))]
    one, three = lab.simulate(b, sig(*rows[::3])), lab.simulate(b, sig(*rows))
    width = [np.std(s / n) for s, n in (lab.placebo(b, one, 7), lab.placebo(b, three, 7))]
    assert width[1] > 0.75 * width[0]                    # moved day by day: about 0.5


# ------------------------------------------------------------------ the idea file
@pytest.mark.parametrize("old,new,why", [
    ("mj_euro", "mj_other", "NAME"), ("residual", "luck", "KIND"), ("('EURUSD', 'EURJPY')", "()", "PAIRS"),
    ("('EURUSD', 'EURJPY')", "('EURUSD', 'CHFJPY')", "PAIRS"), ("import numpy as np", "import os", "import"),
    ("PAIRS =", "MATERIAL = ('EURGBP',)\nPAIRS =", "MATERIAL"), ("Somebody has to buy euros at nine in the morning on even days, so t", "T", "REASON")])
def test_an_idea_names_its_pairs_and_reason_and_reaches_no_files(tmp_path, old, new, why):
    body = IDEA.format(name="mj_euro", kind="residual", pairs=("EURUSD", "EURJPY"))
    assert old in body
    with pytest.raises(IdeaError, match=why):
        idea(tmp_path, body=body.replace(old, new, 1))


def test_signals_outside_the_named_pairs_or_too_long_are_refused(tmp_path, noise):
    body = IDEA.format(name="mj_euro", kind="residual", pairs=("EURUSD", "EURJPY"))
    m = mk.load("new", J, noise)
    with pytest.raises(IdeaError, match="PAIRS does not name"):
        lab.signals(idea(tmp_path, body=body.replace("for p in PAIRS", "for p in m.bars")), m, 10080)
    with pytest.raises(IdeaError, match="hold_min"):
        lab.signals(idea(tmp_path, body=body.replace('"hold_min": 60', '"hold_min": 20000')), m, 10080)


def test_looking_ahead_is_found_and_not_counted(tmp_path, noise):
    ahead = IDEA.replace("np.where(at.day.dt.day % 2 == 0, 1, -1)", "np.where(m.bars[p].close.shift(-30)[at.index] > at.close, 1, -1)")
    with MajorsRegistry(tmp_path) as reg:
        with pytest.raises(IdeaError, match="future"):
            reg.test(idea(tmp_path, body=ahead.format(name="mj_euro", kind="residual", pairs=("EURUSD", "EURJPY"))), "", J, noise)
        assert reg.trials() == []


def test_the_template_runs_and_does_not_look_ahead(noise):
    src = (R.PROJECT_ROOT / "strategies" / "majors" / "_template.py")
    ns = {}
    exec(src.read_text(encoding="utf-8"), ns)
    t = lab.Idea("mj_t", ns["KIND"], ns["REASON"], ns["PAIRS"], ns["MATERIAL"], "00000001", ns["signals"])
    m = mk.load("new", J, noise)
    s = lab.signals(t, m, 10080)
    assert set(s.pair) == {"EURJPY", "GBPJPY"}
    lab.check_no_future(t, m, s, 10080)


# ------------------------------------------------------------------ verdicts
def failed(r):
    return [k for k, ok in r["checks"].items() if not ok]


def test_a_real_edge_passes_and_noise_does_not(tmp_path, euro, noise):
    i = idea(tmp_path)
    good = lab.test_idea(i, J, euro)
    assert good["passed"], failed(good)
    assert good["days"] == good["trades"] / 2 and set(good["basket_r"]) == {"USD", "JPY"}
    assert good["eras"]["old"]["mean_r"] == pytest.approx((10 - 1.3 * 1.1) / 30, abs=0.06)      # the lift less the costs
    bad = lab.test_idea(i, J, noise)
    assert not bad["passed"] and bad["mean_r"] < 0.05


def test_one_good_pair_is_no_group(tmp_path, euro):
    """The euro's edge sold as a rule for all five: the pairs without a euro add only costs, and nothing hides that."""
    r = lab.test_idea(idea(tmp_path, pairs=("EURUSD", "USDJPY", "GBPUSD")), J, euro)
    assert r["best_pair"] == "EURUSD" and r["without_best_r"] < 0 and "above 0 without its best pair" in failed(r)
    alone = lab.test_idea(idea(tmp_path, pairs=("EURUSD",)), J, euro)          # declared as one pair from the start
    assert "above 0 without its best pair" not in alone["checks"]


def test_a_bet_on_the_whole_dollar_is_no_residual(tmp_path):
    data = lake(tmp_path / "d", {"USD": -10.0})
    r = lab.test_idea(idea(tmp_path, pairs=("EURUSD", "GBPUSD")), J, data)
    assert failed(r) == ["better than holding all dollar or all yen the same way"]
    f = lab.test_idea(idea(tmp_path, kind="fixing", pairs=("EURUSD", "GBPUSD")), J, data)      # its reason is the dollar
    assert f["passed"]


def test_the_same_trade_every_day_is_no_idea(tmp_path, euro):
    body = IDEA.replace("np.where(at.day.dt.day % 2 == 0, 1, -1)", "1").format(name="mj_euro", kind="residual", pairs=("EURUSD", "EURJPY"))
    r = lab.test_idea(idea(tmp_path, body=body), J, euro)
    assert r["placebo"] < 0.9 and not r["passed"]


def test_an_idea_without_trades_fails_and_does_not_crash(tmp_path, noise):
    body = IDEA.replace("30.0", "0.5").format(name="mj_euro", kind="residual", pairs=("EURUSD", "EURJPY"))
    r = lab.test_idea(idea(tmp_path, body=body), J, noise)                      # stops inside the costs
    assert r["trades"] == 0 and not r["passed"]


def test_the_seal_needs_both_stretches_and_only_the_first_for_kinds_seen_before(tmp_path, euro):
    both, seen = idea(tmp_path), idea(tmp_path, name="mj_seen", kind="seen_h1")
    assert lab.seal_idea(both, J, euro) and lab.seal_idea(seen, J, euro)
    half = lake(tmp_path / "d", {"sealed_2015": {"EUR": 10.0}, "sealed_2021": {"EUR": -2.0}}, eras=mk.SEALED)
    assert not lab.seal_idea(both, J, half) and lab.seal_idea(seen, J, half)


def test_the_seal_prints_nothing_of_the_idea(tmp_path, euro, capsys):
    i = idea(tmp_path)
    loud = lab.Idea(i.name, i.kind, i.reason, i.pairs, i.material, i.version, lambda m: print("1.1034") or i.signals(m))
    assert lab.seal_idea(loud, J, euro) is True
    assert capsys.readouterr().out == ""


# ------------------------------------------------------------------ records and limits
def fake(name="mj_a", version="00000001"):
    return lab.Idea(name, "residual", "r", ("EURUSD",), (), version, lambda m: None)


@pytest.fixture
def judged(monkeypatch):
    calls = []
    monkeypatch.setattr(lab, "test_idea", lambda i, j, d=None: calls.append(i.version) or {"passed": True})
    monkeypatch.setattr(lab, "seal_idea", lambda i, j, d=None: calls.append(f"seal {i.version}") or False)
    return calls


def test_the_lane_counts_its_own_trials_two_a_run(tmp_path, judged, monkeypatch):
    monkeypatch.setenv(MAJORS_RUN_ENV, "r1")
    with MajorsRegistry(tmp_path) as reg, Jp225Registry(tmp_path) as jp:
        assert reg.test(fake(), "src", J) == ({"passed": True}, True)
        assert reg.test(fake(), "src", J) == ({"passed": True}, False)
        reg.test(fake(version="00000002"), "", J)
        with pytest.raises(Refused, match="1 回の上限"):
            reg.test(fake(version="00000003"), "", J)
        assert judged == ["00000001", "00000002"] and [r["run_id"] for r in reg.trials()] == ["r1", "r1"]
        assert jp.trials() == [] and (tmp_path / "state" / "majors" / "registry.sqlite").exists()


def test_the_seal_is_once_per_idea_and_its_crash_tells_nothing(tmp_path, judged, monkeypatch):
    with MajorsRegistry(tmp_path) as reg:
        with pytest.raises(Refused, match="合格した版だけ"):
            reg.seal(fake(), J)
        reg.test(fake(), "", J)
        reg.test(fake(version="00000002"), "", J)
        monkeypatch.setattr(lab, "seal_idea", lambda *a: 1 / 0)
        with pytest.raises(Refused) as e:
            reg.seal(fake(), J)
        assert "ZeroDivisionError" in str(e.value) and "by zero" not in str(e.value) and reg.seals() == []
        monkeypatch.setattr(lab, "seal_idea", lambda *a: True)
        assert reg.seal(fake(), J) is True
        with pytest.raises(Refused, match="別の版"):
            reg.seal(fake(version="00000002"), J)


def test_the_lane_stops_at_each_limit(tmp_path, judged):
    with MajorsRegistry(tmp_path) as reg:
        assert reg.stop_reason(J["limits"]) is None
        reg.test(fake(), "", J)
        assert "8 週間" in reg.stop_reason(J["limits"], time.time() + 57 * 86400)
        assert "1 件" in reg.stop_reason({**J["limits"], "tests": 1})
        reg.seal(fake(), J)
        assert "封印期間" in reg.stop_reason({**J["limits"], "seals": 1})
    assert (J["limits"]["tests"], J["limits"]["weeks"], J["limits"]["seals"], J["limits"]["tests_per_run"]) == (40, 8, 4, 2)


@pytest.mark.parametrize("section,key", [("limits", "seals"), ("costs", "slippage_share"), ("entries", "closed_ny"), ("bars", "min_t")])
def test_settings_have_no_silent_default(section, key):
    with pytest.raises(ValueError, match=key):
        check({**J, section: {k: v for k, v in J[section].items() if k != key}})
    with pytest.raises(ValueError, match="traded pairs"):
        check({**J, "pairs": [*J["pairs"], "AUDUSD"]})


# ------------------------------------------------------------------ the bars
class Terminal:
    def __init__(self):
        self.asked, self.dropped, self.short = [], [], set()
        self.mt5 = SimpleNamespace(symbol_select=lambda s, on: self.dropped.append((s, on)))

    def rates(self, sym, a, b):
        self.asked.append((sym, pd.Timestamp(a, unit="s"), pd.Timestamp(b, unit="s")))
        have = (*range(a, b, 86400), b)                  # a bar a day
        if (sym, str(self.asked[-1][1].date())) in self.short:
            have = have[-5:]
        return [dict(time=x, open=1.0, high=1.0, low=1.0, close=1.0, tick_volume=1, spread=6) for x in have]


def test_the_terminal_is_never_asked_for_hidden_or_unused_days(tmp_path, monkeypatch):
    monkeypatch.setattr(bars, "load_gold_settings", lambda cfg: {"tester": {"terminal": "T", "min_free_mb": 1, "timeout_min": 1}})
    t = Terminal()
    idle = SimpleNamespace(running=lambda p: False, free_mb=lambda: 9999.0)
    kw = dict(root=tmp_path, opener=lambda p: nullcontext(t), launcher=idle)
    assert "read" in bars.update({}, J, tmp_path, now_ms=ms("2024-06-10"), **kw)
    last = pd.Timestamp("2024-03-12")
    for _, a, b in t.asked:                              # server time: at most three hours ahead of UTC
        assert b < last + pd.Timedelta(hours=3) and not pd.Timestamp("2017-01-02") < a < pd.Timestamp("2018-10-01")
    have = {p.relative_to(tmp_path).as_posix() for p in tmp_path.glob("fx_majors_*/USDJPY/*.parquet")}
    assert {"fx_majors_sealed/USDJPY/2015-01.parquet", "fx_majors_sealed/USDJPY/2023-12.parquet",
            "fx_majors_m1/USDJPY/2018-10.parquet", "fx_majors_m1/USDJPY/2024-03.parquet"} <= have and len(have) == 60 + 27 + 3
    assert ("USDJPY#", False) not in t.dropped and ("EURUSD#", False) in t.dropped      # GOLD's list stays
    assert bars.age_days(tmp_path, ms("2024-06-12") / 1000) == pytest.approx(2)
    t.asked.clear()
    bars.update({}, J, tmp_path, now_ms=ms("2024-08-20"), **kw)                         # after a pause: March is completed
    assert sorted({str(a.date()) for s, a, _ in t.asked if s == "USDJPY#"}) == ["2024-03-01", "2024-04-01", "2024-05-01"]
    t.asked.clear()
    f = bars.path(tmp_path, "EURUSD", date(2022, 5, 1))
    pd.read_parquet(f).tail(5).to_parquet(f)             # a part that an earlier version took for the month
    t.short.add(("EURUSD#", "2022-05-01"))
    assert "only a part of EURUSD 2022-05" not in bars.update({}, J, tmp_path, now_ms=ms("2024-08-21"), **kw)
    assert ("EURUSD#", pd.Timestamp("2022-05-01 03:00")) in {x[:2] for x in t.asked}          # asked once more, no more there
    busy = SimpleNamespace(running=lambda p: True, free_mb=lambda: 9999.0)
    assert "open" in bars.update({}, J, tmp_path, **{**kw, "launcher": busy})


# ------------------------------------------------------------------ the research run
def test_the_lane_has_its_own_prompt_log_report_and_protection():
    mine = R.domain_cfg("majors")
    for k in ("prompt", "runs_log", "report_file", "report_dir", "skips_log"):
        assert all(mine[k] != R.domain_cfg(d)[k] for d in ("hl", "eq", "fx", "gold", "jp225")), k
    p = R.render_prompt("RID", 1, domain="majors")
    assert "majors-RID" in p and "research/majors_daily_report.md" in p and "at most 2 a run" in p
    assert "state/majors/registry.sqlite" in integrity.APPEND_ONLY and "config/fx_majors.yaml" in integrity.PROTECTED_GLOBS
    assert not fixer.path_allowed("src/botterter/fx/majors/lab.py") and not fixer.path_allowed("src/botterter/agent/majors_run.py")


def test_a_stopped_lane_starts_no_agent_and_says_so_once(tmp_path, monkeypatch):
    monkeypatch.setattr(majors_run, "stop_reason", lambda root=None: "40 件に達しました")
    log = tmp_path / "skips.jsonl"
    assert majors_run.stopped(log, tmp_path) and majors_run.stopped(log, tmp_path)
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1 and "主要通貨" in lines[0]
    monkeypatch.setattr(majors_run, "stop_reason", lambda root=None: None)
    assert not majors_run.stopped(log, tmp_path)


def test_a_run_hides_other_prices_and_reports_its_own_trials(tmp_path, judged, monkeypatch):
    monkeypatch.setattr(majors_run, "load_settings", lambda: SimpleNamespace(data_dir=tmp_path))
    monkeypatch.setattr(majors_run.bars, "age_days", lambda d: 1.0)
    env, said = majors_run.before("now", {"A": "b"})
    assert env == {"A": "b", MAJORS_RUN_ENV: "now"} and said == []
    with MajorsRegistry(tmp_path) as reg:
        monkeypatch.setenv(MAJORS_RUN_ENV, "earlier")
        reg.test(fake(), "", J)
        monkeypatch.setenv(MAJORS_RUN_ENV, "now")
        reg.test(fake("mj_b", "00000002"), "", J)
    rec = R.RunRecord(run_id="now", started=0.0)
    majors_run.after(rec, tmp_path)
    assert [(s["name"], s["to"]) for s in rec.strategies] == [("mj_b", "test passed")]
    assert rec.candidates_touched == {"majors_tests": 1, "majors_total": 2}
    assert rec.warnings == ["wiki page missing: wiki/majors/mj_b.md"]


def test_posts_go_to_the_gold_channel_and_name_the_currencies(tmp_path):
    st = tmp_path / "state"
    st.mkdir()
    q: asyncio.Queue = asyncio.Queue()
    w = MajorsWatch(q, tmp_path)
    at = datetime(2026, 12, 28, tzinfo=timezone.utc).timestamp()
    run = {"run_id": "r", "started": at, "finished": at + 300, "warnings": [], "strategies": [
        {"name": "mj_a", "to": "test failed"}], "candidates_touched": {"majors_tests": 1, "majors_total": 7}}
    (st / "majors_agent_runs.jsonl").write_text(json.dumps(run) + "\n", encoding="utf-8")
    (st / "majors_agent_skips.jsonl").write_text(json.dumps({"scheduled": at, "reason": "上限"}) + "\n", encoding="utf-8")
    asyncio.run(w.tick())
    asyncio.run(w.tick())
    a, b = q.get_nowait(), q.get_nowait()
    assert q.empty() and a["domain"] == b["domain"] == "gold" and "主要通貨" in a["text"] and "主要通貨" in b["text"]
    assert "合計 7 件" in a["text"] and "mj_a: 不合格" in a["text"]
    assert a["ref"] == "report/majors-r" and "run_id" not in a         # the app opens it; GOLD's comments do not get it
