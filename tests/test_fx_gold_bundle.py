"""The frozen GOLD bundle's score (human decision 2026-12-27): equal kinds, judged only at its looks, gold's move out."""
from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest

from botterter.fx.gold import bundle as B
from botterter.fx.gold.cli import ACTIONS, OPERATING_ONLY
from botterter.fx.gold.gate import GoldRefused

START = pd.Timestamp("2026-12-28")


@pytest.fixture
def b() -> dict:
    return B.load_bundle()


def _trades(b: dict, r_of_week, weeks: int, names=None) -> pd.DataFrame:
    """Every module closes one trade each Wednesday with r = its usual swing x r_of_week(week)."""
    rows = [{"module": n, "version": m["version"], "open_time": START + pd.Timedelta(days=7 * w + 2),
             "close_time": START + pd.Timedelta(days=7 * w + 2, hours=3), "r": m["sd"] * r_of_week(w),
             "risk_money": 900.0, "position_id": 1000 * i + w}
            for i, (n, m) in enumerate(B.members(b).items()) if names is None or n in names for w in range(weeks)]
    return pd.DataFrame(rows)


def _bars(weeks: int, seed: int = 1) -> pd.DataFrame:
    move = np.random.default_rng(seed).normal(0, 0.02, weeks + 1)
    return pd.DataFrame({"time": [START + pd.Timedelta(days=7 * w + 4) for w in range(-1, weeks)],
                         "close": 3600 * np.cumprod(1 + move)})


def test_the_frozen_bundle_has_five_kinds_and_twelve_modules(b):
    assert len(b["kinds"]) == 5 and len(B.members(b)) == 12
    assert (b["start"], b["look_every_weeks"], b["max_weeks"], b["pass_t"], b["stop_t"]) == \
        ("2026-12-28", 13, 104, 2.3, -1.5)


def test_each_kind_weighs_the_same_however_many_modules_it_has(b):
    for kind in b["kinds"].values():
        y = B.weekly_score(_trades(b, lambda w: 1.0, 1, names=kind["modules"]), b, 1)
        assert y[0] == pytest.approx(1 / kind["sd"] / 5 / b["bundle_sd"])


def test_only_frozen_versions_opened_since_the_start_with_a_known_risk_count(b):
    t = _trades(b, lambda w: 1.0, 1)
    full = B.weekly_score(t, b, 1)[0]
    extra = t.iloc[[0, 0, 0]].copy().reset_index(drop=True)
    extra.loc[0, "version"] = "another"
    extra.loc[1, "open_time"] = START - pd.Timedelta(hours=1)
    extra.loc[2, "risk_money"] = 0.0
    assert B.weekly_score(pd.concat([t, extra]), b, 1)[0] == pytest.approx(full)
    assert B.weekly_score(pd.DataFrame(), b, 2).tolist() == [0.0, 0.0]


def test_a_result_that_is_only_golds_move_is_no_edge():
    x = np.random.default_rng(3).normal(0.01, 0.02, 26)
    noise = np.random.default_rng(4).normal(0, 0.1, 26)
    noise -= noise.mean()
    assert abs(B.intercept_t(50 * x + noise, x)) < 1.5
    assert B.intercept_t(50 * x + noise + 1.0, x) > 5


def test_a_look_sees_only_its_own_weeks_and_the_first_verdict_stands(b):
    def good(w):
        return 1.0 + 0.1 * (w % 3)
    bars = _bars(30)
    first = B.judge(_trades(b, good, 30), bars, b, 13)
    assert first["verdict"] == "pass" and first["weeks"] == 13
    assert B.judge(_trades(b, lambda w: good(w) if w < 13 else -9.0, 30), bars, b, 26) == first
    assert B.judge(_trades(b, lambda w: -good(w), 30), bars, b, 30)["verdict"] == "stop"
    assert B.judge(_trades(b, good, 12), bars, b, 12) is None


def test_no_pass_at_the_last_look_ends_the_bundle(b):
    flat = _trades(b, lambda w: (-1.0) ** w, 104)
    assert B.judge(flat, _bars(104), b, 26)["verdict"] == "open"
    res = B.judge(flat, _bars(104), b, 200)
    assert (res["weeks"], res["verdict"]) == (104, "expired")


def test_between_the_looks_the_text_shows_counts_only(b):
    t = _trades(b, lambda w: 1.0 + 0.1 * (w % 3), 13)
    early = B.score_text(t, _bars(13), b, date(2027, 3, 28))            # the Sunday before the first look
    assert "12 週が終わりました" in early and "次の判定は 2027-03-29" in early and "（t " not in early
    assert "**合格**" in B.score_text(t, _bars(13), b, date(2027, 3, 29))


def test_a_missing_gold_week_refuses_instead_of_a_guess(b):
    with pytest.raises(GoldRefused, match="2027-01-11"):
        B.gold_moves(_bars(13).drop(index=3), b, 13)


def test_research_sessions_cannot_ask_for_the_score():
    assert "bundle" in ACTIONS and "bundle" in OPERATING_ONLY
