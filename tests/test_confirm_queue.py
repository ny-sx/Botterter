"""Confirmation queue and mandatory pre-registration (review round 2, 2026-12-09)."""
from __future__ import annotations

import textwrap

import numpy as np
import pandas as pd
import pytest

from botterter.data.bulk import SCHEMAS, write_month
from botterter.discovery.queue import build_queue, check_row, DEFAULTS
from botterter.discovery.screen import DAY, MIN, HypothesisLedger, run_screen

NOW = 1_796_688_000_000
N_DAYS = 40
MEMO = ("{'counterparty': 'slow sellers', 'why_they_lose': 'they sell late', 'why_not_arbitraged': 'too small', "
        "'cost_budget_bps': 25, 'kill_rule': 'ledger net < 0 after 60 events'}")
SPIKE = """
med = bars["volume"].rolling(600, min_periods=100).median()
hit = bars["volume"] > 20 * med
return pd.DataFrame({"direction": 1}, index=bars.index[hit])
"""
SETTINGS = """data_dir: data
log_dir: logs
bulk:
  confirm_days: 10
discovery:
  screen_alpha: 0.1
  require_preregistration: true
  queue:
    enforce: true
    event: {t_day: 3.0, mean_net_bps: 5.0, coins_pos: 0.55, events: 30, coins: 1}
    rare_event: {events: 30, coins: 1}
    blocked:
      dropped_one: "placebo does as well"
    held:
      held_one: "human: not now"
"""


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "root"
    (r / "config").mkdir(parents=True)
    (r / "hypotheses").mkdir()
    (r / "config" / "settings.yaml").write_text(SETTINGS, encoding="utf-8")
    (r / "config" / "gate.yaml").write_text(
        "fee_bps: 4.5\ndefault_slippage_bps: 5\nslippage_tiers_bps:\n  - [50000000, 1]\n  - [0, 8]\n", encoding="utf-8")
    rng = np.random.default_rng(0)
    ts = np.arange(NOW - N_DAYS * DAY, NOW, MIN, dtype=np.int64)
    n = len(ts)
    btc = 100 * np.exp(np.cumsum(rng.normal(0, 4e-4, n)))
    r_aaa = rng.normal(0, 8e-4, n)
    vol = np.full(n, 10.0)
    spikes = rng.choice(np.arange(2000, n - 300), size=3 * N_DAYS, replace=False)
    vol[spikes] = 1000.0
    r_aaa[spikes + 2] += 0.008
    aaa = 10 * np.exp(np.cumsum(r_aaa) + np.log(btc / 100))
    for coin, px in (("BTC", btc), ("AAA", aaa)):
        df = pd.DataFrame({"ts": ts, "open": px, "high": px, "low": px, "close": px,
                           "volume": vol if coin == "AAA" else 10.0, "quote_volume": 1.0, "trades": 1,
                           "taker_buy_volume": 1.0, "taker_buy_quote_volume": 1.0}).assign(symbol=coin)
        month = pd.to_datetime(df["ts"], unit="ms", utc=True).dt.strftime("%Y-%m")
        for m, part in df.groupby(month):
            write_month(r / "data", "bn_klines", m, coin, part[[f.name for f in SCHEMAS["bn_klines"]]]
                        .reset_index(drop=True), merge=False)
    return r


def _hyp(root, name, confirm="{'horizon': 15, 'side': 'follow'}", mechanism=True, body=SPIKE):
    p = root / "hypotheses" / f"{name}.py"
    p.write_text(textwrap.dedent(f'''
        """Test hypothesis: volume spikes are followed by a move up; the other side is a slow seller."""
        import numpy as np
        import pandas as pd
        NAME = "{name}"
        FAMILY = "other"
        HORIZONS = [5, 15]
        REFRACTORY_MINUTES = 30
        WARMUP_DAYS = 1
        CONFIRM = {confirm}
        MECHANISM = {MEMO if mechanism else None}
        def events(bars):
        ''') + textwrap.indent(textwrap.dedent(body), "    "), encoding="utf-8")
    return p


def _run(root, p, led, **kw):
    return run_screen(p, data_dir=root / "data", ledger=led, now_ms=NOW, root=root, **kw)


def test_new_file_must_pre_register_before_the_first_explore(root):
    led = HypothesisLedger(root / "h.sqlite")
    with pytest.raises(ValueError, match="pre-register"):
        _run(root, _hyp(root, "no_confirm", confirm="None"), led)
    with pytest.raises(ValueError, match="pre-register"):
        _run(root, _hyp(root, "no_memo", mechanism=False), led)
    assert led.explore_count() == 0
    assert _run(root, _hyp(root, "registered"), led).mode == "explore"


def test_confirm_only_after_a_strong_explore_of_the_same_version(root):
    led = HypothesisLedger(root / "h.sqlite")
    p = _hyp(root, "vol_spike_up")
    with pytest.raises(PermissionError, match="not eligible"):          # never explored
        _run(root, p, led, confirm=True)
    assert led.next_threshold(0.1)[0] == 1                               # no slot spent
    _run(root, p, led)
    items = build_queue(root, led)
    assert items[0].name == "vol_spike_up" and items[0].eligible, items[0].reasons
    res = _run(root, p, led, confirm=True)
    assert res.confirm["seq"] == 1


def test_weak_pre_registered_side_is_not_eligible(root):
    led = HypothesisLedger(root / "h.sqlite")
    p = _hyp(root, "wrong_side", confirm="{'horizon': 15, 'side': 'fade'}")
    _run(root, p, led)
    it = {i.name: i for i in build_queue(root, led)}["wrong_side"]
    assert not it.eligible and any("t_day" in r or "median" in r for r in it.reasons)
    with pytest.raises(PermissionError):
        _run(root, p, led, confirm=True)
    assert led.next_threshold(0.1)[0] == 1


def test_blocked_and_legacy_files(root):
    led = HypothesisLedger(root / "h.sqlite")
    _run(root, _hyp(root, "dropped_one"), led)
    legacy = _hyp(root, "legacy", confirm="None")
    led.db.execute("insert into screens (ts, name, version, mode) values (0, 'legacy', 'old', 'explore')")
    led.db.commit()
    _run(root, legacy, led)                                              # grandfathered: has earlier screens
    items = {i.name: i for i in build_queue(root, led)}
    assert items["dropped_one"].status == "blocked" and not items["dropped_one"].eligible
    lg = items["legacy"]
    assert lg.status == "not pre-registered" and lg.post_hoc and lg.horizon and not lg.eligible


def test_held_is_listed_with_numbers_but_never_eligible(root):
    led = HypothesisLedger(root / "h.sqlite")
    p = _hyp(root, "held_one")
    _run(root, p, led)
    it = {i.name: i for i in build_queue(root, led)}["held_one"]
    assert it.status == "held" and not it.eligible and it.row is not None
    assert it.reasons[0].startswith("held by human")
    with pytest.raises(PermissionError, match="not eligible"):
        _run(root, p, led, confirm=True)
    assert led.next_threshold(0.1)[0] == 1


def _settings(root, extra: str):
    (root / "config" / "settings.yaml").write_text(SETTINGS + extra, encoding="utf-8")


def test_weak_explore_e_goes_to_the_gate_not_to_a_confirmation(root):
    """2026-12-12 review round 3: rule passes but explore e < gate_below_e -> gate-direct, never confirmed."""
    _settings(root, "    gate_below_e: 1.0e+300\n")
    led = HypothesisLedger(root / "h.sqlite")
    p = _hyp(root, "weak_e")
    _run(root, p, led)
    it = {i.name: i for i in build_queue(root, led)}["weak_e"]
    assert it.status == "gate-direct" and not it.eligible and "gate it" in it.reasons[0]
    with pytest.raises(PermissionError, match="not eligible"):
        _run(root, p, led, confirm=True)
    assert led.next_threshold(0.1)[0] == 1


def test_held_variants_gate_true_and_expiry(root):
    _settings(root, "      routed: {reason: 'human: gate it', gate: true}\n"
                    "      old_hold: {reason: 'wait', until: '2020-01-01'}\n"
                    "      new_hold: {reason: 'wait', until: '2999-01-01'}\n")
    led = HypothesisLedger(root / "h.sqlite")
    for n in ("routed", "old_hold", "new_hold"):
        _run(root, _hyp(root, n), led)
    items = {i.name: i for i in build_queue(root, led)}
    assert items["routed"].status == "gate-direct"
    assert items["old_hold"].status == "held (expired)" and "a human decides" in items["old_hold"].reasons[0]
    assert items["new_hold"].status == "held" and "until 2999-01-01" in items["new_hold"].reasons[0]
    assert not any(items[n].eligible for n in ("routed", "old_hold", "new_hold"))


def test_a_strategy_that_gates_a_hypothesis_ends_its_confirmation(root):
    led = HypothesisLedger(root / "h.sqlite")
    p = _hyp(root, "vol_spike_up")
    _run(root, p, led)
    assert {i.name: i for i in build_queue(root, led)}["vol_spike_up"].eligible
    (root / "strategies").mkdir()
    (root / "strategies" / "spike_bot.py").write_text(
        '"""hypothesis: vol_spike_up gate-direct (unconfirmed)"""\n', encoding="utf-8")
    it = {i.name: i for i in build_queue(root, led)}["vol_spike_up"]
    assert it.status == "gated" and not it.eligible and "spike_bot" in it.reasons[0]
    with pytest.raises(PermissionError, match="not eligible"):
        _run(root, p, led, confirm=True)


def test_re_explore_keeps_the_first_window(root):
    """2026-12-12: an unchanged file re-explores on the window of its first exploration."""
    led = HypothesisLedger(root / "h.sqlite")
    p = _hyp(root, "stable")
    a = _run(root, p, led)
    b = run_screen(p, data_dir=root / "data", ledger=led, now_ms=NOW + 3 * DAY, root=root)
    assert b.window == a.window and b.n_events == a.n_events
    p.write_text(p.read_text(encoding="utf-8") + "\n# new version\n", encoding="utf-8")
    c = run_screen(p, data_dir=root / "data", ledger=led, now_ms=NOW + 3 * DAY, root=root)
    assert c.window[1] > a.window[1]


def test_regime_rule_uses_only_the_years_since_the_change():
    row = {"t_day": 4.0, "median_net": 10, "mean_net": 50, "events": 400, "coins": 30, "coins_pos": 0.7,
           "years_pos": "1/2", "by_year": {"2024": -40.0, "2025": 300.0}, "horizon": 1440, "t_excess": 3.5}
    q = {**DEFAULTS}
    assert any("years positive" in r for r in check_row(row, "event", "other", None, q))
    assert check_row(row, "event", "other", {"since": "2025-01-01"}, q) == []
    assert check_row(row, "event", "other", {"since": "2024-01-01"}, q)
    no_years = {k: v for k, v in row.items() if k != "by_year"}
    assert any("per-year" in r for r in check_row(no_years, "event", "other", {"since": "2025-01-01"}, q))


def test_event_rule_needs_same_age_excess_from_one_hour():
    """2026-12-15: the raw net t alone lets alt bleed qualify; horizons >= 1 h also need the same-age excess t."""
    row = {"t_day": 4.0, "median_net": 10, "mean_net": 50, "events": 400, "coins": 30, "coins_pos": 0.7,
           "years_pos": "2/2", "horizon": 10080, "t_excess": 3.2}
    assert check_row(row, "event", "other", None, DEFAULTS) == []
    assert any("excess t +1.45" in r for r in check_row({**row, "t_excess": 1.45}, "event", "other", None, DEFAULTS))
    old = {k: v for k, v in row.items() if k != "t_excess"}
    assert any("explore this version again" in r for r in check_row(old, "event", "other", None, DEFAULTS))
    assert check_row({**old, "horizon": 30}, "event", "other", None, DEFAULTS) == []   # no excess below 1 h


def test_cross_rule_needs_both_legs():
    row = {"t_day": 4.0, "median_net": 5, "mean_net": 20, "events": 200, "coins": 20, "sharpe": 2.0,
           "years_pos": "3/3", "long_bps": -2.0, "short_bps": 22.0}
    assert any("one leg" in r for r in check_row(row, "cross", "other", None, DEFAULTS))
    assert check_row({**row, "long_bps": 3.0}, "cross", "other", None, DEFAULTS) == []
