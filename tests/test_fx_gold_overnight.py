"""GOLD overnight modules (human decision 2026-12-23): header OVERNIGHT: yes, refused while the human-only limit
overnight_max_hold_min is 0 (gated versions never refused later), passed to the framework by the test wrapper and the
forward / live host, the limit written into GoldRiskLimits.mqh, and the framework's own rules (MQL5 text checks)."""
from __future__ import annotations

import re

import pytest

from gold_helpers import make_root, module_text

from botterter.fx.gold import forward as FW
from botterter.fx.gold.mql import LintError, load_module, pin_module, render_test_wrapper
from botterter.fx.gold.settings import limits_hash, load_gold_limits, limits_path, render_limits_mqh


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = make_root(tmp_path)
    monkeypatch.setattr("botterter.fx.gold.settings.PROJECT_ROOT", r)
    return r


def _overnight_module(root, name="gold_ema_night", flag="yes"):
    text = module_text(name).replace("TIMEFRAME: M5\n", f"TIMEFRAME: M5\nOVERNIGHT: {flag}\n", 1)
    p = root / "strategies" / "gold" / f"{name}.mqh"
    p.write_text(text, encoding="utf-8")
    return p


def _set_limit(root, minutes):
    p = limits_path(root)
    t = p.read_text(encoding="utf-8")
    p.write_text(re.sub(r"(?m)^overnight_max_hold_min: .*$", f"overnight_max_hold_min: {minutes}", t), encoding="utf-8")


def test_the_limit_is_a_required_human_key_and_reaches_the_framework(root):
    lim = load_gold_limits(root)
    assert lim["overnight_max_hold_min"] > 0
    assert f"#define BG_OVERNIGHT_MAX_HOLD_MIN {lim['overnight_max_hold_min']}" in render_limits_mqh(lim, limits_hash(root))
    p = limits_path(root)
    p.write_text(re.sub(r"(?m)^overnight_max_hold_min: .*\n", "", p.read_text(encoding="utf-8")), encoding="utf-8")
    with pytest.raises(ValueError, match="overnight_max_hold_min"):
        load_gold_limits(root)


def test_an_overnight_module_reaches_the_test_wrapper_and_the_host(root):
    m = load_module(_overnight_module(root), root)
    assert m.overnight
    assert ", BG_MAGIC_BASE, true))" in render_test_wrapper(m, 0.01, root)
    day = load_module(root / "strategies" / "gold" / "_template.mqh", root, allow_template=True)
    assert not day.overnight and ", BG_MAGIC_BASE, false))" in render_test_wrapper(day, 0.01, root)
    host = FW.render_host([{"name": m.name, "version": m.version, "magic": 78001, "params": m.defaults(), "module": m}],
                          "b1", "forward", root)
    assert f'"{m.version}", PERIOD_M5, 78001, true))' in host


def test_overnight_is_refused_while_the_limit_is_zero_but_a_gated_version_still_loads(root):
    p = _overnight_module(root)
    m = load_module(p, root)
    pinned = pin_module(m, root)
    _set_limit(root, 0)
    with pytest.raises(LintError, match="overnight_max_hold_min"):
        load_module(p, root)
    assert load_module(pinned, root, pinned=True).overnight       # the framework flattens it like the rest


def test_overnight_must_be_yes_or_no(root):
    with pytest.raises(LintError, match="OVERNIGHT must be yes or no"):
        load_module(_overnight_module(root, flag="sometimes"), root)


def test_the_framework_keeps_only_overnight_slots_over_the_break(root):
    fw = (root / "mql5" / "Include" / "Botterter" / "Gold" / "Framework.mqh").read_text(encoding="utf-8")
    risk = (root / "mql5" / "Include" / "Botterter" / "Gold" / "Risk.mqh").read_text(encoding="utf-8")
    assert "m_slots[n].overnight = overnight && BG_OVERNIGHT_MAX_HOLD_MIN > 0;" in fw
    assert "(all || !m_slots[i].overnight)" in fw                   # intraday slots: flat before every break
    assert "HoldMinutes(s.entry.max_hold_min, s.overnight)" in fw
    body = risk[risk.index("bool              MustFlatOvernight"):]
    body = body[:body.index("\n     }\n")]
    assert "FridayFlat(t)" in body and "m_early_today" in body and "day_of_week == 0" in body
    assert "BG_OVERNIGHT_MAX_HOLD_MIN : BG_MAX_HOLD_MIN" in risk
