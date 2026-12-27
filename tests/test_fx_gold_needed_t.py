"""2021-2023 count once per version (2026-12-27): t >= 1 there keeps the unseen t of 1.5, everything else needs 2.0."""
from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from botterter.fx.gold import forward as FW
from botterter.fx.gold import old_years as O
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import _DEFAULTS, load_gold_settings
from gold_helpers import gold_cfg, make_root
from test_fx_gold_lane import FakeBridge, _enter, _forward_data, _fwd_cfg, _passed, _srv_s

FWD = _DEFAULTS["forward"]


def _old(t: float) -> dict:
    part = {"n": 400, "avg_r": 0.05, "t": t, "years": {}}
    return {"seen": part, "hidden": dict(part), "cost": 0.012}


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


@pytest.mark.parametrize("old, need", [
    (_old(1.0), 1.5), (_old(0.99), 2.0), (_old(-1.0), 2.0),
    (None, 2.0), ({}, 2.0), ({"failed": "no result"}, 2.0)])                # not measured: the stricter one
def test_the_needed_t_follows_2021_to_2023(old, need):
    assert FW.needed_t(old, FWD) == need


def test_a_row_without_the_needed_t_is_held_to_the_stricter_one():
    row = {"removed": False, "status": "forward", "gate_dd_r": -10.0, "dd_r": -3.0, "e_short": 1.0, "days": 20,
           "closes": 30, "cost_ratio": 1.0, "r": 4.0, "calendar_days": 28, "live_closes": 30, "live_r": 4.0}
    g = {"forward": FWD}
    assert FW.decide({**row, "unseen_t": 1.6}, g) == (None, "")
    assert FW.decide({**row, "unseen_t": 2.0}, g)[0] == "alarm"
    assert FW.decide({**row, "unseen_t": 1.6, "need_t": 1.5}, g)[0] == "alarm"
    assert FW.decide({**row, "unseen_t": 1.6, "need_t": 2.0}, g) == (None, "")


@pytest.mark.parametrize("old_t, status", [(1.2, "candidate"), (0.3, "forward"), (None, "forward")])
def test_the_same_forward_is_a_candidate_only_with_the_old_years_behind_it(tmp_path, root, monkeypatch, old_t, status):
    cfg, g = _fwd_cfg(tmp_path, root)
    start = date(2026, 9, 1)
    m = _passed(root, summary={"unseen": {"n": 60, "r": 0.0}})
    magic = _enter(root, m, _srv_s(start, 6) - 3 * 3600)
    deals, trades = _forward_data(start, 25, magic, 0.3, seed=1)
    net = float(trades["r"].sum())
    with GoldRegistry(root=root) as reg:                    # the holdout that makes the unseen t 1.75
        reg.forward_event(m.name, m.version, FW.GRADED,
                          {"unseen": {"n": 60, "r": 1.75 * (60 + len(trades)) ** 0.5 - net}})
        if old_t is not None:
            reg.forward_event(m.name, m.version, O.EVENT, _old(old_t))
    monkeypatch.setattr(FW, "host_trades", lambda g: trades)
    FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=_srv_s(start + timedelta(days=40)))
    row = json.loads(FW.forward_state_path(root).read_text(encoding="utf-8"))["rows"][0]
    assert row["unseen_t"] == pytest.approx(1.75, abs=0.05)
    assert row["need_t"] == (1.5 if status == "candidate" else 2.0) and row["status"] == status
    report = (root / "reports" / "fx_gold" / "forward.md").read_text(encoding="utf-8")
    assert "2 以上" in report and "need" not in report      # the rule, not which version it holds for


@pytest.mark.parametrize("bad, key", [({"min_unseen_t_recent": 1.0}, "min_unseen_t_recent"),
                                      ({"old_years_min_t": -1}, "old_years_min_t")])
def test_the_settings_are_checked(tmp_path, root, bad, key):
    cfg, _ = gold_cfg(tmp_path, root)
    cfg["gold"]["forward"] = {**(cfg["gold"].get("forward") or {}), **bad}
    with pytest.raises(ValueError, match=key):
        load_gold_settings(cfg, root)
