"""How often the gate used the same hidden days (human decision 2026-12-28): a count in its report, no figures."""
from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest

from botterter.fx.gold import gate as G
from botterter.fx.gold.mql import load_module, pin_module
from botterter.fx.gold.registry import GoldRegistry
from gold_helpers import gold_cfg, make_root, synthetic_trades, write_ideas, write_module

START, END = date(2026, 9, 25), date(2026, 12, 24)               # 90 days


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


def _judged(reg: GoldRegistry, name: str, start: str, end: str, **more) -> None:
    s = {"window": ["2025-01-01", end], "holdout_start": start, "holdout_net": 1.0, **more}
    reg.record_gate_result(1, name, "v1", "gold_trend", False, {}, s, "")


def test_versions_judged_on_half_of_the_same_days_count(root):
    with GoldRegistry(root=root) as reg:
        assert reg.holdout_uses("gold_me", "v1", START, END) == 1                    # itself, before it is recorded
        _judged(reg, "gold_same", "2026-09-25", "2026-12-24")
        _judged(reg, "gold_long", "2026-07-13", "2026-12-21")                        # the fixed holdout of plan A
        _judged(reg, "gold_half", "2026-08-11", "2026-11-09")                        # 45 of 90 days
        assert reg.holdout_uses("gold_me", "v1", START, END) == 4
        _judged(reg, "gold_less", "2026-08-10", "2026-11-08")                        # 44
        _judged(reg, "gold_before", "2026-06-01", "2026-09-01")
        reg.record_gate_result(1, "gold_broken", "v1", "gold_trend", False, {}, {}, "")          # did not compile
        reg.record_gate_result(1, "gold_short", "v1", "gold_trend", False, {}, {                 # no holdout looked at
            "window": ["2026-09-01", "2026-12-24"], "holdout_start": "2026-09-25"}, "")
        assert reg.holdout_uses("gold_me", "v1", START, END) == 4
        _judged(reg, "gold_me", "2026-09-25", "2026-12-24")
        _judged(reg, "gold_same", "2026-09-25", "2026-12-24")
        assert reg.holdout_uses("gold_me", "v1", START, END) == 4                    # a version counts once


def test_the_gate_report_says_the_count_to_people_and_to_research(tmp_path, root, monkeypatch):
    _cfg, g = gold_cfg(tmp_path, root, gold={"holdout_days": 90})
    write_ideas(root, 1)
    m = load_module(write_module(root), root)
    pin_module(m, root)
    f, start = date(2025, 1, 1), "2026-09-25"
    results = [SimpleNamespace(trades=synthetic_trades(f, END, 0.3, seed=i), quality=1.0, mismatch=None, report_html=None,
                               spec=SimpleNamespace(params=p), stats={"trades": 1, "net": 1.0}, summary={})
               for i, p in enumerate(m.grid())]
    monkeypatch.setattr(G, "job_results", lambda job, mod, gg, tester: results)
    with GoldRegistry(root=root) as reg:
        _judged(reg, "gold_other", start, END.isoformat())
        jid = reg.request_gate(m.name, m.version, m.family, len(m.grid()), None)
        reg.update_job(jid, "running", {"window": [f.isoformat(), END.isoformat()], "holdout_start": start})
        assert G.finish_job(reg, reg.job(jid), m, g, root, None) == "done"
    line = "- use of the hidden days: 2 versions, this one included, have been judged so far on a holdout that overlaps"
    for p in (root / "reports" / "fx_gold" / "gate" / f"{m.name}_{m.version}.md", G.full_report_path(m.name, m.version, root)):
        assert p.read_text(encoding="utf-8").count(line) == 1
    text = G.report_text(m, 1, False, {}, {"holdout_start": start}, [], g, root)     # nothing judged: nothing said
    assert "use of the hidden days" not in text
