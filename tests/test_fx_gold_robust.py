"""The stability part of the research bar (human decision 2026-12-28, fx/gold/robust.py), on made-up trades."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from botterter.fx.gold.robust import day_t, half_years, robust

BARS = pd.DataFrame({"st": pd.date_range("2020-01-01", "2026-09-25", freq="h")})


def frame(per_half: dict[str, tuple[int, float]]) -> pd.DataFrame:
    """A simulate() frame: {"2024H1": (trades, R of each)}, a trade a day from the fifth day of the half year."""
    e, r = [], []
    for k, (n, x) in per_half.items():
        t = pd.date_range(f"{k[:4]}-{'01' if k.endswith('1') else '07'}-05 10:00", periods=n, freq="D")
        e += list(np.searchsorted(BARS["st"].to_numpy(), t.to_numpy()))
        r += [x] * n
    return pd.DataFrame({"e": e, "R": r})


HALVES = ("2024H1", "2024H2", "2025H1", "2025H2", "2026H1", "2026H2")


def halves(*r: float, n: int = 10) -> pd.DataFrame:
    return frame({k: (n, x) for k, x in zip(HALVES, r)})


GOOD = {f"n{i}": halves(0.2, 0.1, 0.2, 0.1, 0.2, 0.1) for i in range(4)}
FLAT = halves(0.1, -0.1, 0.1, -0.1, 0.1, -0.1)


@pytest.mark.parametrize("r, ok", [
    ((0.1, 0.1, -0.5, 0.1, 0.1, -0.5), True),                       # 4 of 6: exactly two thirds
    ((0.9, 0.9, -0.1, 0.9, -0.1, -0.1), False),                     # half, however high
    ((0.1, 0.0, 0.1, 0.1, 0.1, 0.0), True),                         # 0 is not above 0
    ((0.1, 0.0, 0.0, 0.1, 0.1, 0.0), False)])
def test_two_thirds_of_the_half_years(r, ok, capsys):
    assert robust(halves(*r), GOOD, BARS) is ok
    out = capsys.readouterr().out
    assert f"of 6 above 0" in out and ("half years" in out.splitlines()[0]) and f"robust: {'PASS' if ok else 'FAIL'}" in out


def test_a_half_year_needs_5_trades_and_4_of_them_must_count(capsys):
    r = frame({"2024H1": (5, 0.1), "2024H2": (4, -9.0), "2025H1": (5, 0.1), "2025H2": (5, 0.1), "2026H1": (5, 0.1)})
    assert robust(r, GOOD, BARS) and "4 of 4 above 0" in capsys.readouterr().out
    assert "2024H2:-36.0/4 (not counted)" in (robust(r, GOOD, BARS), capsys.readouterr().out)[1]
    assert not robust(frame({k: (20, 0.5) for k in HALVES[:3]}), GOOD, BARS)          # good, but too young to say
    assert half_years(r, BARS)["2024H1"] == (5, pytest.approx(0.5))


def test_the_neighbours_are_averaged_without_the_idea(capsys):
    idea = halves(0.5, 0.5, 0.5, 0.5, 0.5, 0.5)
    assert day_t(idea, BARS) > 5 and day_t(FLAT, BARS) == pytest.approx(0.0)
    assert not robust(idea, {f"n{i}": FLAT for i in range(4)}, BARS)                  # a lonely peak
    out = capsys.readouterr().out
    assert "mean t +0.00 (needed: above 0.5) FAIL" in out and "6 of 6 above 0" in out
    # one very good neighbour carries the mean only as far as an average does; one without a trade counts with 0
    ts = [day_t(x, BARS) for x in (GOOD["n0"], FLAT, None, FLAT)]
    assert ts[2] == 0.0
    assert robust(idea, {"a": GOOD["n0"], "b": FLAT, "c": None, "d": FLAT}, BARS) is (float(np.mean(ts)) > 0.5)


def test_the_mean_must_be_above_the_line():
    one = frame({"2024H1": (1, 1.0)})                                                 # one day: t = 1
    assert day_t(one, BARS) == pytest.approx(1.0)
    idea = halves(*[0.1] * 6)
    assert not robust(idea, {"a": one, "b": one.copy(), "c": None, "d": FLAT}, BARS)  # exactly 0.5
    assert robust(idea, {"a": one, "b": one.copy(), "c": one.copy(), "d": FLAT}, BARS)


def test_the_trades_of_a_day_count_as_one():
    e = np.searchsorted(BARS["st"].to_numpy(), pd.to_datetime(["2024-03-04 10:00", "2024-03-04 15:00"]).to_numpy())
    assert day_t(pd.DataFrame({"e": e, "R": [1.0, 1.0]}), BARS) == pytest.approx(1.0)


def test_the_years_before_2024_do_not_count():
    old = frame({f"{y}H{h}": (20, 1.0) for y in (2020, 2021) for h in (1, 2)})
    assert half_years(old, BARS) == {} and day_t(old, BARS) == 0.0 and not robust(old, GOOD, BARS)
    assert not robust(old.iloc[:0], GOOD, BARS)


def test_the_neighbours_are_4_to_6_others():
    idea = halves(*[0.1] * 6)
    for n in (3, 7):
        with pytest.raises(ValueError, match="4 to 6 neighbours"):
            robust(idea, {f"n{i}": FLAT for i in range(n)}, BARS)
    with pytest.raises(ValueError, match="itself"):
        robust(idea, {**{f"n{i}": FLAT for i in range(3)}, "same": idea}, BARS)
