"""Ideas born from a look at the demo or at gold's newest 90 days (human decision 2026-12-29): the header's SEEN: yes. The
gate stays the same, but for a live candidacy only the version's own trades on the forward demo count, not the holdout."""
from __future__ import annotations

import json
from datetime import date, timedelta
from types import SimpleNamespace

import pandas as pd
import pytest

from botterter.fx.gold import forward as FW
from botterter.fx.gold import gate as G
from botterter.fx.gold.mql import LintError, load_module, load_pinned, pin_module, pinned_dir
from botterter.fx.gold.registry import GoldRegistry
from botterter.ops.gold_report import gate_text
from botterter.ops.gold_watch import _evidence_text
from gold_helpers import gold_cfg, make_root, module_text, synthetic_trades, write_ideas
from test_fx_gold_lane import FakeBridge, _AcctBridge, _enter, _forward_data, _fwd_cfg, _srv_s

F, TO, H = date(2025, 1, 1), date(2026, 12, 24), date(2026, 9, 25)
MARK = "見て生まれた案"


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = make_root(tmp_path)
    monkeypatch.setattr("botterter.fx.gold.settings.PROJECT_ROOT", r)
    return r


def _write(root, mark: str | None, name="gold_look"):
    p = root / "strategies" / "gold" / f"{name}.mqh"
    text = module_text(name)
    p.write_text(text if mark is None else text.replace("TIMEFRAME: M5\n", f"TIMEFRAME: M5\n{mark}\n", 1), encoding="utf-8")
    return p


def _graded(root, m) -> list[dict]:
    with GoldRegistry(root=root) as reg:
        return [json.loads(e["detail_json"]) for e in reg.forward_events(m.name, m.version) if e["event"] == FW.GRADED]


# ---- the mark
def test_the_mark_is_read_from_the_header_and_is_part_of_the_version(root):
    plain, no, yes = (load_module(_write(root, x), root) for x in (None, "SEEN: no", "SEEN: yes"))
    assert (plain.seen, no.seen, yes.seen) == (False, False, True) and len({m.version for m in (plain, no, yes)}) == 3
    pin_module(yes, root)
    assert load_pinned(yes.name, yes.version, root).seen


@pytest.mark.parametrize("bad, why", [("SEEN: maybe", "SEEN must be yes or no"), ("SEEN:", "SEEN must be yes or no"),
                                      ("SEEN: 1", "SEEN must be yes or no"), ("Seen: yes", "in capitals"),
                                      ("seen: yes", "in capitals")])
def test_a_mark_that_cannot_be_read_is_refused_and_never_taken_for_no(root, bad, why):
    p = _write(root, bad)
    with pytest.raises(LintError, match=why):
        load_module(p, root)
    import hashlib

    raw = p.read_bytes()
    v = hashlib.sha256(raw).hexdigest()[:12]
    pinned_dir(root).mkdir(parents=True, exist_ok=True)
    (pinned_dir(root) / f"gold_look_{v}.mqh").write_bytes(raw)
    with pytest.raises(LintError, match=why):                 # so grade_passes leaves it ungraded: no candidacy
        load_pinned("gold_look", v, root)


# ---- the gate and the grading
def _through_the_gate(tmp_path, root, monkeypatch, mark):
    """The same trades through the gate's own code and the grading, with this header."""
    _cfg, g = gold_cfg(tmp_path, root, gold={"holdout_days": 90})
    write_ideas(root, 50)
    m = load_module(_write(root, mark), root)
    pin_module(m, root)
    results = [SimpleNamespace(trades=synthetic_trades(F, TO, 0.3, seed=i), quality=1.0, mismatch=None, report_html=None,
                               spec=SimpleNamespace(params=p), stats={"trades": 1, "net": 1.0}, summary={})
               for i, p in enumerate(m.grid())]
    for mod in (G, FW):
        monkeypatch.setattr(mod, "job_results", lambda job, mod, gg, tester: results)
    with GoldRegistry(root=root) as reg:
        jid = reg.request_gate(m.name, m.version, m.family, len(m.grid()), None)
        reg.update_job(jid, "running", {"window": [F.isoformat(), TO.isoformat()], "holdout_start": H.isoformat()})
        assert G.finish_job(reg, reg.job(jid), m, g, root, None) == "done"
        res = dict(reg.gate_result(m.name, m.version))
    _enter(root, m, 1.0)
    return g, m, res, results


@pytest.mark.parametrize("mark", [None, "SEEN: no", "SEEN: yes"])
def test_the_gate_is_the_same_and_only_a_marked_version_loses_its_holdout_as_evidence(tmp_path, root, monkeypatch, mark):
    g, m, res, results = _through_the_gate(tmp_path, root, monkeypatch, mark)
    s, seen = json.loads(res["summary_json"]), mark == "SEEN: yes"
    assert res["passed"] == 1 and json.loads(res["checks_json"])["holdout"][0] and s["holdout_net"] > 0
    assert s.get("seen", "not there") == (True if seen else "not there")
    assert ("SEEN: yes" in G.full_report_path(m.name, m.version, root).read_text(encoding="utf-8")) == seen
    assert ("フォワードの取引だけで計算します" in gate_text(res, root)) == seen

    out = FW.grade_passes(g, root)
    assert len(out) == 1 and "FAILED" not in out[0], out
    d, = _graded(root, m)
    h = results[s["chosen"]].trades
    h = h[h["close_time"] >= pd.Timestamp(H)]
    assert len(h) > 50 and h["r"].sum() > 0
    if seen:
        assert d["seen"] is True and d["unseen"] == {"n": 0, "r": 0.0}
    else:                                                     # as before the mark existed, to the last key
        assert set(d) == {"dsr", "n_eff", "n_ideas", "was", "unseen", "live_rule", "trials", "tier"}
        assert d["unseen"] == {"n": len(h), "r": pytest.approx(h["r"].sum())}
    assert FW.grade_passes(g, root) == []                     # nobody is graded again because of the mark


def test_the_tier_does_not_depend_on_the_mark(tmp_path, root, monkeypatch):
    a, b = (_graded(root, m)[0] for m in [_pair(tmp_path, root, monkeypatch, x) for x in (None, "SEEN: yes")])
    assert a["tier"] == b["tier"] and a["dsr"] == pytest.approx(b["dsr"], abs=0.05)


def _pair(tmp_path, root, monkeypatch, mark):
    g, m, *_ = _through_the_gate(tmp_path, root, monkeypatch, mark)
    FW.grade_passes(g, root)
    return m


def test_a_grading_done_again_keeps_the_mark(tmp_path, root, monkeypatch):
    g, m, *_ = _through_the_gate(tmp_path, root, monkeypatch, "SEEN: yes")
    FW.grade_passes(g, root)
    for name, value in (("LIVE_RULE", "another rule"), ("TRIALS", "something else")):
        monkeypatch.setattr(FW, name, value)
        assert len(FW.grade_passes(g, root)) == 1
        assert _graded(root, m)[-1]["unseen"] == {"n": 0, "r": 0.0} and _graded(root, m)[-1]["seen"] is True


def test_a_marked_version_whose_file_is_gone_stays_ungraded(tmp_path, root, monkeypatch):
    g, m, *_ = _through_the_gate(tmp_path, root, monkeypatch, "SEEN: yes")
    (pinned_dir(root) / f"{m.name}_{m.version}.mqh").unlink()
    assert FW.grade_passes(g, root)[0].startswith("FAILED gold_look") and _graded(root, m) == []
    with GoldRegistry(root=root) as reg:
        assert FW.unseen_t(FW._gate_summary(reg, m.name, m.version).get("unseen"), 200, 90.0, 1.0) is None


# ---- the forward demo
def _on_the_demo(tmp_path, root, monkeypatch, seen: bool, edge: float, n_days=25, days_on=40):
    cfg, g = _fwd_cfg(tmp_path, root)
    m = load_module(_write(root, "SEEN: yes" if seen else None), root)
    pin_module(m, root)
    with GoldRegistry(root=root) as reg:
        jid = reg.request_gate(m.name, m.version, m.family, len(m.grid()), None)
        s = {"params": m.grid()[0], "tester_slippage": 0.15, "avg_r_per_trade": 0.3, "sd_r_per_trade": 1.0,
             "oos_max_dd_r": -30.0, **({"seen": True} if seen else {})}
        reg.record_gate_result(jid, m.name, m.version, m.family, True, {"x": (True, "")}, s, "r.md")
        reg.forward_event(m.name, m.version, FW.GRADED,       # a strong holdout, which only an unmarked version has
                          {"seen": True, "unseen": {"n": 0, "r": 0.0}} if seen else {"unseen": {"n": 60, "r": 20.0}})
    start = date(2026, 9, 1)
    magic = _enter(root, m, _srv_s(start, 6) - 3 * 3600)
    deals, trades = _forward_data(start, n_days, magic, edge, seed=1)
    trades = trades.assign(risk_money=1000.0, lots=0.01)
    monkeypatch.setattr(FW, "host_trades", lambda g: trades)
    now = _srv_s(start + timedelta(days=days_on))
    FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=now)
    row = json.loads(FW.forward_state_path(root).read_text(encoding="utf-8"))["rows"][0]
    text = FW.forward_status_text(cfg, g, root, bridge=_AcctBridge(deals), now_s=now)
    return m, g, row, (root / "reports" / "fx_gold" / "forward.md").read_text(encoding="utf-8"), text


@pytest.mark.parametrize("seen", [False, True])
def test_the_strength_of_a_marked_version_comes_from_the_demo_alone(tmp_path, root, monkeypatch, seen):
    m, g, row, report, text = _on_the_demo(tmp_path, root, monkeypatch, seen, 0.05)
    own = row["live_r"] / row["live_closes"] ** 0.5
    both = (20.0 + row["live_r"]) / (60 + row["live_closes"]) ** 0.5
    assert row["seen"] is seen and row["unseen_t"] == pytest.approx(own if seen else both) and own < both
    table = report.split("| module |")[1]
    assert (MARK in table) == seen and f"{row['unseen_t']:.2f}" not in table
    line = next(x for x in text.splitlines() if x.startswith(f"- `{m.name}`"))
    assert (f"（{MARK}）" in line, "（フォワードの取引だけ）" in line) == (seen, seen)
    assert any(MARK in x and "フォワードの取引だけ" in x for x in FW.rules_ja(g))


def test_no_trade_on_the_demo_yet_is_no_evidence(tmp_path, root, monkeypatch):
    m, g, row, *_ = _on_the_demo(tmp_path, root, monkeypatch, True, 0.3, n_days=0)
    fw = FW.rules_for(False, g["forward"])
    assert row["unseen_t"] is None and FW.look_due(row, fw) is None and FW.decide(row, g) == (None, "")
    good = {**row, "days": 40, "closes": 90, "live_closes": 90, "live_r": 9.0, "r": 9.0, "cost_ratio": 1.0, "e_short": 0.0,
            "dd_r": 0.0}
    assert FW.decide(good, g) == (None, "") and FW.decide({**good, "unseen_t": 2.1}, g)[0] == "alarm"


@pytest.mark.parametrize("seen", [False, True])
def test_the_question_says_what_the_strength_was_counted_on(tmp_path, root, monkeypatch, seen):
    m, g, row, *_ = _on_the_demo(tmp_path, root, monkeypatch, seen, 0.5)
    with GoldRegistry(root=root) as reg:
        d = json.loads([e for e in reg.forward_events() if e["event"] == "alarm"][0]["detail_json"])
    text = _evidence_text(d)
    assert f"t = {row['unseen_t']:.1f}" in text and ("フォワードの取引だけで計算した強さ" in text) == seen
    assert ("ゲートの最終確認期間とフォワード" in text) != seen and ("最終確認期間は数えていません" in text) == seen
