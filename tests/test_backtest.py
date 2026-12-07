"""Hand-calculated checks of the backtest engine, metrics, causality check and registry."""
import math

import numpy as np
import pandas as pd
import pytest

from botterter.backtest.data import MarketData
from botterter.backtest.engine import CostModel, run_backtest
from botterter.backtest.gate import check_causality
from botterter.backtest.metrics import expected_max_sharpe, max_drawdown, probabilistic_sharpe
from botterter.pipeline.registry import Registry
from botterter.strategy import Strategy

IDX = pd.date_range("2025-01-01", periods=6, freq="1h", tz="UTC")


def test_engine_matches_hand_calculation():
    close = pd.DataFrame({"A": [100, 100, 110, 99, 99, 99]}, index=IDX, dtype=float)
    # decide long at close of bar 0, flat at close of bar 2
    w = pd.DataFrame({"A": [1.0, 1.0, 0.0, 0.0, 0.0, 0.0]}, index=IDX)
    cost = CostModel(fee_bps=5, slippage_bps=5, delay_bars=1, include_funding=False)
    r = run_backtest(w, close, cost)
    # delay 1: buy at close of bar 1 (100), held during bars 2,3; sell at close of bar 3 (99)
    assert list(r.positions["A"]) == [0, 0, 1, 1, 0, 0]
    expected = [0, -0.001, 0.10, 99 / 110 - 1 - 0.001, 0, 0]
    assert np.allclose(r.pnl.to_numpy(), expected)
    assert len(r.trades) == 1
    t = r.trades.iloc[0]
    assert t["side"] == 1 and t["bars"] == 2
    assert math.isclose(t["ret"], 0.10 + (99 / 110 - 1) - 0.002)


def test_engine_funding_short_receives():
    close = pd.DataFrame({"A": [100.0] * 6}, index=IDX)
    w = pd.DataFrame({"A": [-1.0] * 6}, index=IDX)
    fund = pd.DataFrame({"A": [0.001] * 6}, index=IDX)  # longs pay 10 bps per bar
    cost = CostModel(fee_bps=0, slippage_bps=0, delay_bars=0, include_funding=True)
    r = run_backtest(w, close, cost, fund)
    # pos from bar 1 onwards (delay 0 -> shift 1); short receives 0.001 per bar
    assert np.allclose(r.pnl.to_numpy(), [0, 0.001, 0.001, 0.001, 0.001, 0.001])


def test_prior_family_trials(tmp_path):
    import json
    import time as _t

    from botterter.pipeline.registry import Registry

    reg = Registry(tmp_path / "r.sqlite")

    def add(name, family, n, ts):
        reg.db.execute("insert or ignore into strategies (name, family, path, status, created, updated) values (?,?,?,?,?,?)",
                       (name, family, "x.py", "rejected", ts, ts))
        reg.db.execute("insert into runs (name, ts, passed, n_trials, params_json, oos_json, dsr_json, checks_json, report) "
                       "values (?,?,?,?,?,?,?,?,?)", (name, ts, 0, n, "{}", json.dumps({}), "{}", "{}", ""))

    add("a", "other", 6, 100)
    add("a", "other", 6, 150)          # re-run: counted once
    add("b", "other", 12, 200)
    add("c", "funding_oi", 6, 50)       # other family: ignored
    reg.db.commit()
    assert reg.prior_family_trials("a", "other") == 0          # first in its family
    assert reg.prior_family_trials("b", "other") == 6
    assert reg.prior_family_trials("new", "other") == 18        # untested: everything so far
    assert reg.prior_family_trials("new", "funding_oi") == 6


def test_gross_cap_scales_weights():
    close = pd.DataFrame({"A": [1.0] * 3, "B": [1.0] * 3}, index=IDX[:3])
    w = pd.DataFrame({"A": [3.0] * 3, "B": [-3.0] * 3}, index=IDX[:3])
    r = run_backtest(w, close, CostModel(max_gross=3.0, delay_bars=0))
    assert np.allclose(r.positions.iloc[-1].abs().sum(), 3.0)


def test_metrics():
    assert math.isclose(max_drawdown(pd.Series([0.1, -0.5, 0.2])), -0.5)
    assert expected_max_sharpe(1, 0.1) == 0.0
    assert expected_max_sharpe(100, 0.01) > expected_max_sharpe(10, 0.01) > 0
    assert probabilistic_sharpe(0.1, 0.0, 1000, 0, 3) > 0.99
    assert probabilistic_sharpe(0.0, 0.0, 1000, 0, 3) == pytest.approx(0.5)


class _Peeker(Strategy):
    NAME = "peeker"

    def weights(self, md):
        return np.sign(md.close.shift(-1) - md.close).fillna(0.0)  # uses next bar: look-ahead


class _Honest(Strategy):
    NAME = "honest"

    def weights(self, md):
        return np.sign(md.close - md.close.shift(1)).fillna(0.0)


def _synthetic_md(n=200):
    idx = pd.date_range("2025-01-01", periods=n, freq="1h", tz="UTC")
    rng = np.random.default_rng(0)
    close = pd.DataFrame({"A": 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))}, index=idx)
    start = int(idx[0].value // 1_000_000)
    md = MarketData("1h", start, start + (n - 1) * 3_600_000, frames={})
    md._frames[("bars", "hyperliquid")] = {"close": close}
    return md


def test_causality_check_catches_lookahead():
    md = _synthetic_md()
    s = _Peeker()
    ok, msg = check_causality(s, md, s.weights(md))
    assert not ok and "look-ahead" in msg
    h = _Honest()
    assert check_causality(h, md, h.weights(md))[0]


def test_registry_ladder(tmp_path):
    reg = Registry(tmp_path / "r.sqlite")

    class Rep:
        strategy, family, passed, n_trials = "s1", "other", True, 4
        final_params, oos, dsr, checks = {"a": 1}, {"sharpe": 1.0}, {"dsr": 0.9}, {"x": (True, "ok")}

        def failed_checks(self):
            return []

    assert reg.record_gate(Rep(), "strategies/s1.py", "r.md") == "paper"
    assert reg.total_trials() == 4
    with pytest.raises(PermissionError):
        reg.transition("s1", "live_small", "gate")  # only a human may go live
    reg.transition("s1", "live_small", "human", "approved")
    assert reg.get("s1")["status"] == "live_small"
