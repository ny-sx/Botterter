"""The evidence behind a live candidate (human decision 2026-12-24): every gate trial of the lane counts in the deflated
Sharpe, since 2026-12-25 every research idea too, the forward modules are graded again from their recorded gate logs, and
a candidacy needs the trades no research run saw to be strong enough together, on the trades the live account can take."""
from __future__ import annotations

import json
from datetime import date, timedelta
from types import SimpleNamespace

import pandas as pd
import pytest

from botterter.fx.gold import forward as FW
from botterter.fx.gold import gate as G
from botterter.fx.gold.mql import load_module, pin_module
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import load_gold_limits, load_gold_settings
from botterter.ops.gold_watch import _evidence_text
from gold_helpers import gold_cfg, make_root, synthetic_trades, write_ideas, write_module
from test_fx_gold_lane import FakeBridge, _enter, _forward_data, _fwd_cfg, _passed, _srv_s

F, TO, H = date(2025, 1, 1), date(2026, 12, 24), date(2026, 9, 25)


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = make_root(tmp_path)
    monkeypatch.setattr("botterter.fx.gold.settings.PROJECT_ROOT", r)
    return r


def _status(root, m) -> str:
    with GoldRegistry(root=root) as reg:
        return reg.status(m.name, m.version)


def _graded(root, m) -> list[dict]:
    with GoldRegistry(root=root) as reg:
        return [json.loads(e["detail_json"]) for e in reg.forward_events(m.name, m.version) if e["event"] == FW.GRADED]


def test_the_trials_of_every_family_count(root):
    with GoldRegistry(root=root) as reg:
        reg.request_gate("gold_a", "a1", "gold_trend", 4, None)
        reg.request_gate("gold_a", "a2", "gold_trend", 2, None)
        reg.request_gate("gold_b", "b1", "gold_session", 8, None)
        assert reg.lane_trials("gold_a", "a1") == 10          # its own grid is added by the gate, not counted twice
        assert reg.lane_trials("gold_b", "b1") == 6
        assert reg.lane_trials("gold_new", "") == 14


def test_every_idea_counts_and_the_number_never_falls(root):
    """Research writes the list: a shorter one must not make the evidence of its modules look better."""
    with GoldRegistry(root=root) as reg:
        assert G.research_ideas(reg, root) == 0
        write_ideas(root, 7)
        assert G.research_ideas(reg, root) == 7                                          # only the lines `- gold:`
        reg.forward_event("gold_a", "a1", FW.GRADED, {"dsr": 0.4, "n_ideas": 7})
        write_ideas(root, 3)
        assert G.research_ideas(reg, root) == 7
        reg.record_gate_result(1, "gold_b", "b1", "gold_trend", False, {}, {"n_ideas": 9}, "r.md")
        assert G.research_ideas(reg, root) == 9
        write_ideas(root, 12)
        assert G.research_ideas(reg, root) == 12
        (root / "wiki" / "hypotheses.md").unlink()
        with pytest.raises(FileNotFoundError):                                # no list = no grading, not "no ideas"
            G.research_ideas(reg, root)


def test_unseen_t_adds_the_holdout_and_the_forward():
    assert FW.unseen_t({"n": 75, "r": 6.0}, 25, 4.0, 1.0) == pytest.approx(1.0)
    assert FW.unseen_t({"n": 75, "r": 6.0}, 25, 3.9, 1.0) == pytest.approx(0.99)
    assert FW.unseen_t({"n": 75, "r": -9.0}, 25, 4.0, 1.0) == pytest.approx(-0.5)
    for bad in ((None, 25, 4.0, 1.0), ({"n": 0, "r": 0.0}, 0, 0.0, 1.0), ({"n": 9, "r": 1.0}, 5, 1.0, None)):
        assert FW.unseen_t(*bad) is None


def test_a_small_balance_keeps_no_trade_from_counting(root):
    """(human decision 2026-12-24) the live account takes with the minimum lot what its balance is too small for."""
    lim, g = load_gold_limits(root), {"tester": {"deposit": 300000}}
    assert lim["risk_per_trade_pct"] == 1.0
    # the loss at the stop of 0.01 lot: 700 (0.04 lots fit into 1 %), 2,000, 4,000 and 7,000 (above 1 %), unknown; the
    # last asks for less than half of the size: the gate does not trade it either
    t = pd.DataFrame({"risk_money": [700.0, 2000.0, 4000.0, 7000.0, 0.0, 7000.0], "lots": 0.01,
                      "conviction": [1.0, 1.0, 1.0, 0.5, 1.0, 0.4], "r": [0.25, 1.5, 5.0, 9.0, 2.0, 50.0]})
    x = FW.live_risk(t, 300000, lim)
    assert list(x["live_risk"]) == pytest.approx([28 / 30, 20 / 30, 40 / 30, 70 / 30, 70 / 30])
    assert list(x["live_traded"]) == [True, True, True, True, False]
    assert FW._taken(t, g, lim) == (4, 15.75)
    assert FW._taken(t.iloc[:0], g, lim) == (0, 0.0) and FW._taken(pd.DataFrame(), g, lim) == (0, 0.0)


def _gated(root, monkeypatch, name="gold_graded", other_trials=0, risk=1000.0):
    """A pass with recorded results of the gate, evaluated as before 2026-12-24 (its family's trials only)."""
    _cfg, g = gold_cfg(root.parent, root)
    m = load_module(write_module(root, name), root)
    pin_module(m, root)
    grid = m.grid()
    results = []
    for i, p in enumerate(grid):
        t = synthetic_trades(F, TO, 0.15, seed=i, risk=risk)
        results.append(SimpleNamespace(trades=t, spec=SimpleNamespace(params=p), quality=1.0, mismatch=None))
    ok, checks, s = G.evaluate(results, grid, g, 0, F, TO, H)
    with GoldRegistry(root=root) as reg:
        jid = reg.request_gate(m.name, m.version, m.family, len(grid), None)
        reg.record_gate_result(jid, m.name, m.version, m.family, True, checks, s, "r.md")
        if other_trials:
            reg.request_gate("gold_other", "o1", "gold_session", other_trials, None)
    monkeypatch.setattr(FW, "job_results", lambda job, mod, gg, tester: results)
    return g, m, s, results


def test_a_pass_is_graded_once_with_the_lanes_trials_and_its_status_stays(root, monkeypatch):
    g, m, s, results = _gated(root, monkeypatch, other_trials=400)
    _enter(root, m, 1.0)
    write_ideas(root, 300)
    out = FW.grade_passes(g, root)
    assert len(out) == 1 and "FAILED" not in out[0], out
    d, = _graded(root, m)
    assert d["n_eff"] == len(m.grid()) + 400 + 300 and d["n_ideas"] == 300
    assert d["dsr"] < s["dsr"] and d["was"]["dsr"] == pytest.approx(s["dsr"])
    write_ideas(root, 900)                                    # what research tries later says nothing about this version
    h = results[s["chosen"]].trades
    h = h[h["close_time"] >= pd.Timestamp(H)]
    assert d["unseen"] == {"n": len(h), "r": pytest.approx(h["r"].sum())}
    assert _status(root, m) == "forward" and FW.grade_passes(g, root) == [] and len(_graded(root, m)) == 1
    with GoldRegistry(root=root) as reg:
        assert json.loads(reg.gate_result(m.name, m.version)["summary_json"])["dsr"] == pytest.approx(s["dsr"])
        now = FW._gate_summary(reg, m.name, m.version)
    assert now["dsr"] == d["dsr"] and now["params"] == s["params"] and now["oos_max_dd_r"] == s["oos_max_dd_r"]


def test_a_new_live_rule_counts_the_holdout_once_more_and_keeps_the_first_grading(root, monkeypatch):
    g, m, s, results = _gated(root, monkeypatch, other_trials=400, risk=4000.0)          # 0.01 lot: above 1 %
    _enter(root, m, 1.0)
    first = {"dsr": 0.61, "n_eff": 460, "n_ideas": 400, "trials": FW.TRIALS, "tier": "strong",
             "was": {"dsr": 0.9, "n_eff": 3, "tier": "strong"}}
    write_ideas(root, 500)
    with GoldRegistry(root=root) as reg:                      # graded while live refused what was too large for it
        reg.forward_event(m.name, m.version, FW.GRADED, {**first, "unseen": {"n": 0, "r": 0.0}})
    out = FW.grade_passes(g, root)
    assert len(out) == 1 and "FAILED" not in out[0], out
    d = _graded(root, m)[-1]
    h = results[s["chosen"]].trades
    h = h[h["close_time"] >= pd.Timestamp(H)]
    assert d["unseen"] == {"n": len(h), "r": pytest.approx(h["r"].sum())} and len(h) > 0
    assert {k: d[k] for k in first} == first                  # the lane's later trials do not count against it
    assert FW.grade_passes(g, root) == [] and len(_graded(root, m)) == 2


def test_a_version_graded_before_the_ideas_counted_is_graded_once_more(root, monkeypatch):
    """(human decision 2026-12-25) what was tried in Python counts as well; the modules already on the forward too."""
    g, m, s, results = _gated(root, monkeypatch, other_trials=40)
    _enter(root, m, 1.0)
    h = results[s["chosen"]].trades
    h = h[h["close_time"] >= pd.Timestamp(H)]
    first = {"dsr": 0.61, "n_eff": 60, "was": {"dsr": 0.9, "n_eff": 3, "tier": "strong"}, "tier": "strong",
             "unseen": {"n": len(h), "r": float(h["r"].sum())}, "live_rule": FW.LIVE_RULE}
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, FW.GRADED, first)
    write_ideas(root, 355)
    out = FW.grade_passes(g, root)
    assert len(out) == 1 and out[0].startswith(f"{m.name} v{m.version}: strong -> "), out
    d = _graded(root, m)[-1]
    assert d["n_eff"] == len(m.grid()) + 40 + 355 and d["n_ideas"] == 355
    assert d["was"] == {"dsr": 0.61, "n_eff": 60, "tier": "strong"}                      # what held until now
    assert d["unseen"] == {"n": len(h), "r": pytest.approx(h["r"].sum())} and _status(root, m) == "forward"
    write_ideas(root, 700)
    assert FW.grade_passes(g, root) == [] and len(_graded(root, m)) == 2


def test_the_tier_follows_the_grading(root, monkeypatch):
    g, m, s, _ = _gated(root, monkeypatch)
    fw = g["forward"]
    with GoldRegistry(root=root) as reg:
        assert FW.evidence_tier(FW._gate_summary(reg, m.name, m.version), fw) == "strong"
        reg.forward_event(m.name, m.version, FW.GRADED, {"dsr": 0.3, "n_eff": 60, "unseen": {"n": 1, "r": 0.0}})
        assert FW.evidence_tier(FW._gate_summary(reg, m.name, m.version), fw) == "standard"


def test_a_grading_that_cannot_be_trusted_is_not_recorded(root, monkeypatch):
    g, m, s, results = _gated(root, monkeypatch)
    monkeypatch.setattr(FW, "job_results", lambda *a: results[::-1])      # the logs now choose another point
    out = FW.grade_passes(g, root)
    assert len(out) == 1 and out[0].startswith("FAILED gold_graded") and _graded(root, m) == []


def test_no_grading_during_a_research_run(root, monkeypatch):
    g, m, _s, _r = _gated(root, monkeypatch)
    monkeypatch.setattr(FW, "research_lock_held", lambda root: True)
    assert "waits" in FW.grade_passes(g, root)[0] and _graded(root, m) == []


def _forward(tmp_path, root, monkeypatch, unseen, risk=1000.0):
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root, summary={"unseen": unseen})
    start = date(2026, 9, 1)
    magic = _enter(root, m, _srv_s(start, 6) - 3 * 3600)
    deals, trades = _forward_data(start, 25, magic, 0.3, seed=1)
    trades = trades.assign(risk_money=risk, lots=0.01)
    monkeypatch.setattr(FW, "host_trades", lambda g: trades)
    out = FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals),
                              now_s=_srv_s(start + timedelta(days=40)))
    row = json.loads(FW.forward_state_path(root).read_text(encoding="utf-8"))["rows"][0]
    return m, out, row, (root / "reports" / "fx_gold" / "forward.md").read_text(encoding="utf-8")


def test_a_weak_holdout_keeps_a_good_forward_from_candidacy(tmp_path, root, monkeypatch):
    m, out, row, report = _forward(tmp_path, root, monkeypatch, {"n": 90, "r": -16.789})
    assert row["r"] > 0 and row["unseen_t"] < 1 and _status(root, m) == "forward"
    # research runs read this report: neither the holdout nor what it can be worked out from
    assert "16.7" not in report and f"{row['unseen_t']:.1f}" not in report.split("| module |")[1]


def test_trades_above_the_risk_per_trade_make_a_candidate_too(tmp_path, root, monkeypatch):
    m, out, row, report = _forward(tmp_path, root, monkeypatch, {"n": 60, "r": 20.0}, risk=4000.0)
    assert row["r"] > 0 and row["r_trades"] == row["live_closes"] == 75 and _status(root, m) == "candidate"
    assert "| 75/75 |" in report


def test_a_candidate_carries_its_evidence_into_the_question(tmp_path, root, monkeypatch):
    m, out, row, _ = _forward(tmp_path, root, monkeypatch, {"n": 60, "r": 9.0})
    assert _status(root, m) == "candidate", out
    with GoldRegistry(root=root) as reg:
        d = json.loads([e for e in reg.forward_events() if e["event"] == "alarm"][0]["detail_json"])
    text = _evidence_text(d)
    assert f"t = {row['unseen_t']:.1f}" in text and "75 回のうち 75 回" in text
    assert _evidence_text({"why": "an old record"}) == ""


def test_min_unseen_t_is_checked(tmp_path, root):
    cfg, g = gold_cfg(tmp_path, root)
    assert g["forward"]["min_unseen_t"] == 1.5                 # (human decision 2026-12-25) was 1.0
    cfg["gold"]["forward"] = {**(cfg["gold"].get("forward") or {}), "min_unseen_t": -1}
    with pytest.raises(ValueError, match="min_unseen_t"):
        load_gold_settings(cfg, root)
