"""New GOLD ideas are asked for their overlap before their profit (fx/gold/lineage.py, human decision 2026-12-29)."""
from __future__ import annotations

import json

import pandas as pd
import pytest

from botterter.fx.gold import lineage as L

NOW = 1_800_000_000.0
BARS = pd.DataFrame({"ts": [i * 60_000 for i in range(90 * 1440 + 1)]})      # 90 days of minutes
TWO = {"old": BARS, "new": BARS}


def _frame(trades: list[tuple[int, int, int]], r: float = 1.0) -> pd.DataFrame:
    return pd.DataFrame([(e, x, d, r) for e, x, d in trades], columns=["e", "x", "dir", "R"])


def _both(trades: list[tuple[int, int, int]], r: float = 1.0) -> dict[str, pd.DataFrame]:
    return {k: _frame(trades, r) for k in L.ERAS}


def _forward(**modules: list[tuple[int, int, int]]) -> dict[str, dict[str, pd.DataFrame]]:
    return {k: {m: _frame(t) for m, t in modules.items()} for k in L.ERAS}


MODULE = [(100, 200, 1), (300, 400, -1)]
HALF = [(150, 160, 1), (350, 360, 1), (500, 510, 1), (600, 610, 1), (700, 710, 1)]       # 1 of 5 with MODULE


def _check(path, idea="a", trades=HALF, parent="new", family="gold_trend", now=NOW, **kw) -> bool:
    return L.precheck(idea, family, parent, _both(trades), kw.pop("forward", _forward(slow=MODULE)), TWO, path=path,
                      now=now, **kw)


@pytest.fixture
def path(tmp_path):
    return tmp_path / "wiki" / "fx_gold" / "lineage.jsonl"


def test_overlap_counts_only_open_trades_of_the_same_side():
    module = _frame(MODULE)
    assert L.overlap(_frame([(100, 110, 1), (199, 210, 1), (200, 210, 1), (99, 210, 1)]), module, 1000) == 0.5
    assert L.overlap(_frame([(150, 160, -1), (350, 360, -1)]), module, 1000) == 0.5
    assert L.overlap(_frame([]), module, 1000) == 0.0
    assert L.overlap(_frame([(150, 160, 1)]), _frame([]), 1000) == 0.0


def test_silent_hides_what_the_rule_prints(capsys):
    def rule(d, news):
        print("avgR=+0.5")
        return d + news

    assert L.silent(rule, 1, 2) == 3
    assert capsys.readouterr().out == ""


def test_a_new_trade_is_measured_and_the_same_trade_is_not(path, capsys):
    assert _check(path, "new one")
    assert not _check(path, "old one", [(150, 160, 1), (350, 360, -1), (500, 510, 1)])
    new, old = L.rows(path)
    assert (new["overlap"], new["module"], new["same_trades"], new["trades_90d"]) == (0.2, "slow", False, 5.0)
    assert (old["overlap"], old["same_trades"]) == (0.667, True)
    out = capsys.readouterr().out
    assert "SAME TRADES" in out and "NEW" in out
    assert "R" not in new and "above" not in new        # no result, in the record or on the screen


def test_the_larger_overlap_of_both_eras_counts(path):
    frames = {"old": _frame(MODULE), "new": _frame([(500, 510, 1)])}
    assert not L.precheck("a", "gold_trend", "new", frames, _forward(slow=MODULE), TWO, path=path)


def test_exactly_the_limit_is_still_measured(path):
    assert _check(path, trades=[(150, 160, 1), (350, 360, -1), (500, 510, 1), (600, 610, 1), (700, 710, 1)])


def test_an_improvement_may_repeat_only_the_module_it_improves(path):
    fwd = _forward(slow=MODULE, other=[(900, 950, 1)])
    assert not _check(path, "plain", MODULE, forward=fwd)
    assert _check(path, "better exit", MODULE, parent="slow", forward=fwd, improves="slow")
    assert not _check(path, "both", MODULE, forward=_forward(slow=MODULE, other=MODULE), improves="slow")
    with pytest.raises(ValueError, match="improves"):
        _check(path, "typo", forward=fwd, improves="slwo")


def test_a_changed_rule_needs_a_new_name(path):
    assert _check(path)
    assert _check(path)                                  # the script ran again: the same answer, no second line
    assert len(L.rows(path)) == 1
    with pytest.raises(ValueError, match="new name"):
        _check(path, trades=HALF[1:])


@pytest.mark.parametrize("change", [{"family": "trend"}, {"idea": " "}, {"parent": ""},
                                    {"forward": {"old": {}, "new": {}}},
                                    {"forward": {"old": {"a": _frame(MODULE)}, "new": {"b": _frame(MODULE)}}}])
def test_what_is_missing_is_refused(path, change):
    with pytest.raises(ValueError):
        _check(path, **change)
    assert not path.exists()


def test_one_era_is_not_enough(path):
    with pytest.raises(ValueError, match="both eras"):
        L.precheck("a", "gold_trend", "new", {"new": _frame(HALF)}, _forward(slow=MODULE), TWO, path=path)


def test_result_notes_once_on_which_eras_it_was_above_zero(path):
    with pytest.raises(ValueError, match="precheck"):
        L.result("a", _both(HALF), path=path)
    _check(path)
    L.result("a", {"old": _frame(HALF, -0.1), "new": _frame(HALF, 0.1)}, path=path)
    L.result("a", _both(HALF, 0.5), path=path)
    assert [r["above"] for r in L.rows(path) if r["kind"] == "result"] == [{"old": False, "new": True}]
    _check(path, "same", MODULE)
    with pytest.raises(ValueError, match="same trades"):
        L.result("same", _both(MODULE), path=path)


def test_counts_by_family_and_by_the_first_idea_of_a_line(path):
    _check(path, "root", now=NOW - 40 * 86_400)          # outside the 28 days, still the origin
    _check(path, "child", parent="root")
    _check(path, "grandchild", MODULE, parent="child")
    _check(path, "alone", family="gold_session")
    L.result("child", _both(HALF, 0.1), path=path, now=NOW)
    c = L.counts(L.rows(path), NOW)
    assert c["all"] == {"ideas": 3, "same": 1, "above": 1}
    assert c["families"]["gold_trend"] == {"ideas": 2, "same": 1, "above": 1}
    assert c["origins"] == {"root": {"ideas": 2, "same": 1, "above": 1}, "alone": {"ideas": 1, "same": 0, "above": 0}}
    assert L.origin("a", {"a": "b", "b": "a"}) == "b"    # a circle written by hand ends


def test_a_broken_line_is_left_out(path):
    _check(path)
    with path.open("a", encoding="utf-8") as f:
        f.write("not json\n[1]\n" + json.dumps({"kind": "check", "idea": "x"}) + "\n")
    assert [r["idea"] for r in L.rows(path)] == ["a"]


def test_the_report_warns_when_most_ideas_are_old_trades(tmp_path, path):
    assert L.report_lines("r1", tmp_path, NOW) == []
    for i in range(4):
        _check(path, f"n{i}")
    for i in range(3):
        _check(path, f"s{i}", MODULE, parent="n0")
    assert not any("⚠" in x for x in L.report_lines("r1", tmp_path, NOW))         # 7 ideas say nothing yet
    _check(path, "s3", MODULE, parent="n0")
    text = "\n".join(L.report_lines("r1", tmp_path, NOW))
    assert "8 本のうち 4 本" in text and "新しい案が足りません" in text and "トレンド" in text
    assert "「n0」から作った案" not in text               # 5 ideas of that line: too few


def test_ideas_without_the_check_are_counted_per_run(tmp_path, path, monkeypatch):
    monkeypatch.setenv("BOTTERTER_GOLD_RUN", "20261230-010000")
    _check(path)
    (tmp_path / "wiki" / "hypotheses.md").write_text(
        "- gold: 2026-12-30 (gold-20261230-010000; x) | a | b\n- gold: 2026-12-30 (gold-20261230-010000; y) | c | d\n"
        "- gold: 2026-12-29 (interactive; z) | like gold-20261230-010000 | e\n", encoding="utf-8")
    assert L.rows(path)[0]["run"] == "20261230-010000"
    assert "記録 2 行のうち、損益の前に重なりを確かめた案は 1 本" in L.report_lines("20261230-010000", tmp_path, NOW)[-1]


def test_every_family_has_a_japanese_name():
    assert set(L.FAMILY_JA) == set(L.FAMILIES)


def test_the_gold_report_shows_the_counts(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from botterter.agent import report

    asked = []
    monkeypatch.setattr(report, "_gold_pipeline_lines", lambda run_id="": asked.append(run_id) or ["- 案の新しさ"])
    rec = SimpleNamespace(run_id="20261230-010000", started=NOW, warnings=[], summary="x" * 300, strategies=[],
                          revalidation=[], reviews=[], minutes=1.0, num_turns=1, cost_usd_equiv=0.0)
    text = report.write_daily_report(rec, tmp_path, "gold").read_text(encoding="utf-8")
    assert asked == ["20261230-010000"] and "- 案の新しさ" in text
