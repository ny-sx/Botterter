"""HL gate judged on market alpha (2026-12-17, cross-domain adoption of the equity gate's alpha): a book that only
rides BTC fails `market_alpha` even when its raw return passes; a market-neutral book is unaffected."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from botterter.backtest import gate as G
from botterter.backtest.data import MarketData
from botterter.pipeline.registry import Registry
from botterter.strategy import Strategy

HOUR = 3_600_000


def _md(cols: dict[str, np.ndarray], start="2025-01-01 00:00", con=None):
    n = len(next(iter(cols.values())))
    idx = pd.date_range(start, periods=n, freq="1h", tz="UTC")
    px = pd.DataFrame(cols, index=idx)
    s = int(idx[0].value // 1_000_000)
    md = MarketData("1h", s, s + (n - 1) * HOUR, frames={("bars", "hyperliquid"): {"close": px}}, min_day_usd=0)
    md._con = con
    return md


def _btc(n, drift, seed=0):
    rng = np.random.default_rng(seed)
    return 100 * np.exp(np.cumsum(rng.normal(drift, 0.005, n)))


def test_market_alpha_and_returns():
    n = 2000
    rng = np.random.default_rng(1)
    idx = pd.date_range("2025-01-01", periods=n, freq="1h", tz="UTC")
    m = pd.Series(rng.normal(0, 0.01, n), idx)
    eps = pd.Series(rng.normal(0, 0.001, n), idx)
    alpha, beta = G.market_alpha(0.6 * m + eps + 1e-4, m)
    assert beta == pytest.approx(0.6, abs=0.02)
    assert alpha.mean() == pytest.approx(1e-4, abs=5e-5)

    btc = _btc(300, 0.0)
    md = _md({"BTC": btc, "A": btc * 1.01})
    r, name = G.market_returns(md)
    assert name == "BTC" and r.iloc[0] == 0.0 and r.iloc[1:].to_numpy() == pytest.approx(btc[1:] / btc[:-1] - 1)
    md2 = _md({"A": btc, "B": btc[::-1].copy()})                       # no BTC, no connection: universe mean
    r2, name2 = G.market_returns(md2)
    assert name2 == "equal-weight market"
    assert r2.iloc[5] == pytest.approx(np.mean([btc[5] / btc[4] - 1, btc[::-1][5] / btc[::-1][4] - 1]))
    md2._con = object()                                                  # a broken connection falls back too
    assert G.market_returns(md2)[1] == "equal-weight market"
    assert G.market_returns(md, "market")[1] == "equal-weight market"


class _LongAll(Strategy):
    NAME, FAMILY, TIMEFRAME, PARAM_GRID = "synth_long_all", "other", "1h", {"k": [1]}

    def weights(self, md):
        return md.close.notna().astype(float) * 0.5


class _Spread(Strategy):
    NAME, FAMILY, TIMEFRAME, PARAM_GRID = "synth_spread", "other", "1h", {"k": [1]}

    def weights(self, md):
        w = md.close * 0.0
        w["A"], w["BTC"] = 0.5, -0.5
        return w.fillna(0.0)


def _cfg(**kw):
    cfg = G.load_gate_config()
    cfg.update({"long_history": {"enabled": False}, "holdout_days": 20, "slippage_tiers_bps": None})
    cfg.update(kw)
    return cfg


def test_beta_rider_fails_market_alpha_neutral_book_passes(tmp_path, monkeypatch):
    monkeypatch.setattr(G, "estimate_slippage_bps", lambda *a, **k: {})
    n = 24 * 120
    btc = _btc(n, 0.002)                                                 # a strong bull run
    md = _md({"BTC": btc, "A": btc * 2})
    md._frames[("funding_paid", "hyperliquid")] = md.close * 0.0 + 1e-5  # longs pay a little funding
    rep = G.evaluate(_LongAll, md, cfg=_cfg(), registry=Registry(tmp_path / "r.sqlite"))
    assert rep.checks["oos_return"][0]                                   # the raw return looks great
    assert not rep.checks["market_alpha"][0] and "alpha vs BTC" in rep.checks["market_alpha"][1]
    assert not rep.passed
    assert rep.oos["beta"] == pytest.approx(1.0, abs=0.01) and rep.oos["alpha_total"] < 0
    assert rep.oos["alpha_benchmark"] == "BTC" and rep.oos["holdout_alpha"] is not None

    # reference only: reported, not a reason to fail; disabled: not computed
    rep2 = G.evaluate(_LongAll, md, cfg=_cfg(alpha_check={"required": False}), registry=Registry(tmp_path / "r2.sqlite"))
    assert rep2.checks["market_alpha"][0] and rep2.checks["market_alpha"][1].startswith("reference only (FAIL)")
    rep3 = G.evaluate(_LongAll, md, cfg=_cfg(alpha_check={"enabled": False}), registry=Registry(tmp_path / "r3.sqlite"))
    assert rep3.checks["market_alpha"] == (True, "disabled") and "beta" not in rep3.oos

    # long A / short BTC, A drifting up against BTC: beta ~ 0, alpha ~ the return
    rng = np.random.default_rng(5)
    a = btc * np.exp(np.cumsum(rng.normal(0.0004, 0.002, n)))
    md4 = _md({"BTC": btc, "A": a})
    md4._frames[("funding_paid", "hyperliquid")] = md4.close * 0.0
    rep4 = G.evaluate(_Spread, md4, cfg=_cfg(), registry=Registry(tmp_path / "r4.sqlite"))
    assert rep4.checks["market_alpha"][0]
    assert abs(rep4.oos["beta"]) < 0.1
    assert rep4.oos["alpha_total"] == pytest.approx(float(rep4.oos_pnl.sum()), rel=0.2)
