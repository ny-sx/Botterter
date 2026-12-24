"""GOLD gate weighted to the recent past and the rolling holdout (human decision 2026-12-21)."""
from __future__ import annotations

from datetime import date, timedelta

import pytest

from botterter.fx.gold import gate as G
from botterter.fx.gold import history as H
from botterter.fx.gold import tester as T
from botterter.fx.gold.mql import load_module

from gold_helpers import gold_cfg, make_root, synthetic_trades, write_module

F, TO = date(2021, 1, 4), date(2026, 12, 1)
LATE = date(2024, 1, 1)          # the last two of the six walk-forward windows and the holdout lie after it
RECENT = {"gate": {"recent_folds": 2,
                   "required": ["history", "log_matches_tester", "recent_windows", "recent_costs_stressed",
                                "holdout"]}}


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


@pytest.fixture(autouse=True)
def no_research_env(monkeypatch):
    for k in ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_BULK_CUTOFF_MS", "BOTTERTER_GOLD_CUTOFF_MS", G.RUN_ENV):
        monkeypatch.delenv(k, raising=False)


def _results(root, pts, quality=1.0):
    m = load_module(write_module(root), root)
    out = []
    for i, tr in enumerate(pts):
        r = T.RunResult(T.RunSpec("gate", m, m.grid()[i], F, TO), "done", trades=tr, quality=quality)
        r.stats = T.trade_stats(tr, 100000)
        out.append(r)
    return m, out


def _late_only(seed_a=21, seed_b=22, early=-0.15, late=0.3):
    """Loses in the older years, wins in the newest two windows and the holdout."""
    return [synthetic_trades(F, TO, early, seed=seed_a, late_edge=late, late_from=LATE),
            synthetic_trades(F, TO, early, seed=seed_b, late_edge=late * 0.8, late_from=LATE)]


def test_a_module_that_works_only_recently_fails_the_old_rule_and_passes_the_recent_one(root, tmp_path):
    _cfg, g_old = gold_cfg(tmp_path, root)
    m, rs = _results(root, _late_only())
    ok_old, checks_old, _s = G.evaluate(rs, m.grid(), g_old, 0, F, TO)
    assert not ok_old and not checks_old["window_consistency"][0]

    _cfg, g = gold_cfg(tmp_path, root, gold=RECENT)
    ok, checks, s = G.evaluate(rs, m.grid(), g, 0, F, TO)
    assert ok, {k: v for k, v in checks.items() if not v[0]}
    assert not checks["window_consistency"][0]                 # still computed and reported
    assert s["recent_folds"] == 2 and s["recent_net"] > 0 and s["recent_trades"] > 0
    assert "window_consistency" not in s["required"] and "holdout" in s["required"]


def test_the_recent_rule_still_fails_a_recent_loser_and_a_holdout_loser(root, tmp_path):
    _cfg, g = gold_cfg(tmp_path, root, gold=RECENT)
    m, rs = _results(root, _late_only(31, 32, early=0.3, late=-0.3))       # the reverse: good long ago only
    ok, checks, _s = G.evaluate(rs, m.grid(), g, 0, F, TO)
    assert not ok and not checks["recent_windows"][0] and not checks["recent_costs_stressed"][0]

    hold = TO - timedelta(days=365)
    m, rs = _results(root, [synthetic_trades(F, TO, 0.3, seed=33, late_edge=-0.6, late_from=hold),
                            synthetic_trades(F, TO, 0.25, seed=34, late_edge=-0.6, late_from=hold)])
    ok, checks, _s = G.evaluate(rs, m.grid(), g, 0, F, TO)
    assert not ok and not checks["holdout"][0] and checks["recent_windows"][0]


def test_the_recent_costs_check_fails_an_edge_smaller_than_one_more_spread(root, tmp_path):
    _cfg, g = gold_cfg(tmp_path, root, gold=RECENT)
    m, rs = _results(root, [synthetic_trades(F, TO, 0.02, seed=41, sd=0.05, spread_cost=60),
                            synthetic_trades(F, TO, 0.015, seed=42, sd=0.05, spread_cost=60)])
    ok, checks, _s = G.evaluate(rs, m.grid(), g, 0, F, TO)
    assert not ok and checks["recent_windows"][0] and not checks["recent_costs_stressed"][0]


def test_the_data_checks_and_the_holdout_are_always_required(root, tmp_path):
    _cfg, g = gold_cfg(tmp_path, root, gold={"gate": {"required": ["recent_windows"]}})
    assert {"history", "log_matches_tester", "holdout", "recent_windows"} <= G.required_checks(g)
    m, rs = _results(root, _late_only(), quality=0.6)
    ok, checks, _s = G.evaluate(rs, m.grid(), g, 0, F, TO)
    assert not ok and not checks["history"][0]


def test_unknown_required_checks_and_bad_recent_folds_are_refused(root, tmp_path):
    with pytest.raises(ValueError, match="required"):
        gold_cfg(tmp_path, root, gold={"gate": {"required": ["holdout", "lucky"]}})
    with pytest.raises(ValueError, match="recent_folds"):
        gold_cfg(tmp_path, root, gold={"gate": {"recent_folds": 7}})
    with pytest.raises(ValueError, match="holdout_days"):
        gold_cfg(tmp_path, root, gold={"holdout_days": 5})


def test_the_report_marks_the_checks_that_are_shown_only(root, tmp_path):
    _cfg, g = gold_cfg(tmp_path, root, gold=RECENT)
    m, rs = _results(root, _late_only())
    ok, checks, s = G.evaluate(rs, m.grid(), g, 0, F, TO)
    text = G.report_text(m, 1, ok, checks, s, rs, g, root)
    assert "| deflated_sharpe | shown only |" in text and "| recent_windows | yes |" in text
    assert "| holdout | yes |" in text


# ---------------------------------------------------------------- the rolling holdout
def _rolling(tmp_path, root, days=90):
    return gold_cfg(tmp_path, root, gold={"holdout_days": days,
                                          "history": {"source": "xm", "from": "2025-01-01", "xm_real_from": None}})


def test_without_a_fixed_day_the_holdout_is_the_newest_days_before_the_gate_day(tmp_path, root):
    _cfg, g = _rolling(tmp_path, root)
    assert H.plan(g, date(2026, 12, 22)) == {"segments": [("GOLD", date(2025, 1, 1), date(2026, 12, 22))],
                                             "holdout_start": date(2026, 9, 23)}
    assert H.holdout_start(g, date(2027, 1, 31)) == date(2026, 11, 2)
    assert "rolling" in H.status_text(g, root)


def test_a_fixed_day_still_wins_when_set(tmp_path, root):
    _cfg, g = gold_cfg(tmp_path, root, gold={"history": {"source": "xm", "from": "2025-01-01",
                                                         "xm_real_from": "2026-07-13"}})
    assert H.holdout_start(g, date(2026, 12, 22)) == date(2026, 7, 13)


def test_research_tests_end_at_todays_rolling_holdout_start(tmp_path, root, monkeypatch):
    _cfg, g = _rolling(tmp_path, root)
    monkeypatch.setattr(G, "today", lambda: date(2026, 12, 22))
    monkeypatch.setenv("BOTTERTER_BULK_CUTOFF_MS", "1766275200000")          # a research session (2025-12-21)
    monkeypatch.setenv("BOTTERTER_GOLD_CUTOFF_MS", str(1790121600000 - 3 * 3_600_000))   # 2026-09-23 - 3 h
    start, end, note, sym = G.test_window(g, None, None, root)
    assert end == date(2026, 9, 23) and note is None and sym == "GOLD"       # the default window ends at the cut
    start, end, note, _sym = G.test_window(g, date(2026, 8, 1), date(2026, 12, 1), root)
    assert end == date(2026, 9, 23) and start == date(2026, 8, 1) and "newest 90 days" in note
    monkeypatch.delenv("BOTTERTER_BULK_CUTOFF_MS")
    monkeypatch.delenv("BOTTERTER_GOLD_CUTOFF_MS")
    _s, end, note, _sym = G.test_window(g, date(2026, 8, 1), date(2026, 12, 1), root)
    assert end == date(2026, 12, 1) and note is None                         # outside research sessions: no cut


def test_the_research_env_cuts_python_at_the_rolling_holdout_start(monkeypatch):
    from datetime import datetime, timezone

    from botterter.agent import research
    from botterter.data.query import GOLD_CUTOFF_ENV
    from botterter.fx.gold.settings import load_gold_settings

    g = load_gold_settings()
    env = research._gold_env("RID", {})
    x = H.holdout_start(g, datetime.now(timezone.utc).date())
    want = int(datetime(x.year, x.month, x.day, tzinfo=timezone.utc).timestamp() * 1000) - 3 * 3_600_000
    assert int(env[GOLD_CUTOFF_ENV]) == want
    assert int(env["BOTTERTER_BULK_CUTOFF_MS"]) <= int(datetime.now(timezone.utc).timestamp() * 1000) - 364 * 86_400_000


def test_the_independent_reviewer_sees_gold_as_far_as_research_does(tmp_path, monkeypatch):
    """Found 2026-12-25: it saw GOLD only up to a year ago, not the months the gate weighs most."""
    from types import SimpleNamespace

    from botterter.agent import research, review
    from botterter.data.query import GOLD_CUTOFF_ENV

    seen = {}
    monkeypatch.delenv(GOLD_CUTOFF_ENV, raising=False)
    monkeypatch.setattr(review, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(review, "REVIEWS_LOG", tmp_path / "reviews.jsonl")
    monkeypatch.setattr(review, "REVIEWS_DIR", tmp_path / "reviews")
    monkeypatch.setattr(review, "Snapshot", lambda d: SimpleNamespace(
        take=lambda: None, verify_and_restore=lambda: SimpleNamespace(violated=False)))
    monkeypatch.setattr(research, "_run_claude", lambda cmd, prompt, t, d, env=None: seen.update(env) or (0, False, {}))
    row = {"path": "x.mqh", "last_report": "x.md", "status": "paper"}
    monkeypatch.setattr(review, "_domain_paths", lambda d: (SimpleNamespace(get=lambda n: row), tmp_path))
    for domain, cut in (("gold", research._gold_env("RID", {})[GOLD_CUTOFF_ENV]), ("fx", None)):
        seen.clear()
        review.run_review(SimpleNamespace(get=lambda *a: {}), "x", claude_cmd=["x"], domain=domain)
        assert seen.get(GOLD_CUTOFF_ENV) == cut and "BOTTERTER_GOLD_RUN" not in seen
