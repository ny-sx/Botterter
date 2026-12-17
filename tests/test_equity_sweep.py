"""Feature library, factor sweep and ML strategies (equity, 2026-12-15) on synthetic data."""
import numpy as np
import pandas as pd
import pytest

from botterter.equity import features as FT
from botterter.equity import sweep as SW
from botterter.equity.data import FIELDS, EqMarketData
from botterter.equity.ml import MLStrategy, label_frame


def _md(n=420, k=40, seed=1, signal=0.0):
    """k stocks + SPY + 3 sector ETFs; with signal > 0, stock returns load on yesterday's 'close_loc'-like noise."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2019-01-01", periods=n, freq="B", tz="UTC")
    cols = [f"US.S{i:02d}" for i in range(k)] + ["US.SPY", "US.XLK", "US.XLF", "US.QQQ"]
    m = rng.normal(0, 0.01, n)
    r = rng.normal(0, 0.015, (n, len(cols))) + m[:, None]
    z = rng.normal(0, 1, (n, len(cols)))
    r[1:] += signal * z[:-1]
    close = pd.DataFrame(100 * np.exp(np.cumsum(r, axis=0)), index=idx, columns=cols)
    opn = close.shift(1).fillna(close) * (1 + rng.normal(0, 0.003, close.shape))
    panel = {c: close.copy() for c in FIELDS}
    panel["open"] = opn
    panel["high"] = np.maximum(close, opn) * 1.01
    panel["low"] = np.minimum(close, opn) * 0.99
    panel["dollar_volume"] = pd.DataFrame(rng.uniform(5e8, 2e9, close.shape), index=idx, columns=cols)
    panel["volume"] = panel["dollar_volume"] / close
    md = EqMarketData(panel)
    md._z = pd.DataFrame(z, index=idx, columns=cols)
    return md


def test_every_feature_is_causal():
    md = _md(320)
    err = {}
    full = FT.build(md, errors=err)
    assert len(full) >= 50
    assert all(FT.FEATURES[n][0] in ("session", "fund", "event") for n in err)        # no SEC / 60m_ext data here
    for cut in (200, 260):
        part = FT.build(md.truncated(md.index[cut]))
        for n, f in part.items():
            a = full[n].iloc[cut - 2: cut + 1].to_numpy()
            b = f.iloc[cut - 2: cut + 1].to_numpy()
            assert np.allclose(np.nan_to_num(a, nan=-9), np.nan_to_num(b, nan=-9), atol=1e-9), n


def test_rank_ic_bh_and_nonoverlap():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(50, 40))
    assert np.allclose(SW.rank_ic(x, x * 3 + 1), 1.0)
    assert np.allclose(SW.rank_ic(x, -x), -1.0)
    y = x.copy()
    y[:, :15] = np.nan                                    # 25 names left < MIN_NAMES
    assert np.isnan(SW.rank_ic(x, y)).all()
    q = SW.bh([0.01, 0.04, 0.03, 0.5])
    assert q[0] == pytest.approx(0.04) and q[3] == pytest.approx(0.5) and q[1] == pytest.approx(0.04 * 4 / 3)
    s = pd.Series(np.r_[np.ones(30), np.full(30, np.nan)] + rng.normal(0, 0.1, 60))
    mu, t, n = SW.t_nonoverlap(s, 3)
    assert n == 10 and mu == pytest.approx(1.0, abs=0.1)


def test_sweep_finds_a_planted_signal_and_controls_noise():
    md = _md(500, 60, signal=0.004)
    planted = md._z
    FT.FEATURES["_planted"] = ("tech", "test", lambda x: planted.reindex(index=x.md.index, columns=x.md.symbols), None)
    try:
        res = SW.run({"costs": {"commission_bps": 0, "spread_tiers_bps": [[0, 0]]},
                      "gate": {"min_day_dollar_volume": 1e6}}, md=md, conditional=True, timing=True)
    finally:
        del FT.FEATURES["_planted"]
    rows = res["rows"]
    best = min((r for r in rows if r["feature"] == "_planted" and r["target"] == "rt_open_close"), key=lambda r: r["q"])
    assert best["q"] < 1e-6 and best["direction"] == "high"
    others = [r for r in rows if r["kind"] == "single" and r["feature"] not in ("_planted",)
              and r["target"] != "rt_open_close"]
    assert sum(r["q"] <= 0.05 for r in others) <= max(2, 0.05 * len(others))
    assert any(r["kind"] == "conditional" for r in rows) and any(r["kind"] == "timing" for r in rows)
    p = SW.write(res, root=__import__("pathlib").Path(__import__("tempfile").mkdtemp()))
    assert "Candidates" in p.read_text(encoding="utf-8")


def test_features_valid_only_at_their_points():
    assert FT.valid_at("pending_earn_pre", "pre") and not FT.valid_at("pending_earn_pre", "close")
    assert FT.valid_at("ret_1", "post")


class _ML(MLStrategy):
    NAME = "ml_test"
    FEATURES = ["ret_1", "ret_5", "vol_21", "close_loc", "gap_1", "dist_ma20"]
    MIN_TRAIN_DAYS = 120
    RETRAIN_EVERY = 40
    HORIZON = 1
    MIN_DOLLAR_VOLUME = 1e6
    ROUNDS = 20
    MODEL = {"learning_rate": 0.1, "num_leaves": 7, "min_data_in_leaf": 50}
    AFFORDABLE = False                   # synthetic prices are not real share prices (see test_ml_affordable_universe)


def test_ml_labels_never_leak_and_weights_are_causal():
    pytest.importorskip("lightgbm")
    from botterter.backtest.gate import check_causality

    md = _md(260, 30)
    lab = label_frame(md, 1)
    assert lab.iloc[-2:].isna().all().all()                # the last rows' outcomes are unknown
    w = _ML().weights(md)
    assert w.abs().sum(axis=1).max() == pytest.approx(1.0)
    assert (w.iloc[:120] == 0).all().all()
    ok, msg = check_causality(_ML(), md, w, n_checks=3)
    assert ok, msg

    class Leaky(_ML):
        def scores(self, md):                              # uses tomorrow's return: must be caught
            s = label_frame(md, 1)
            s.iloc[:120] = np.nan
            return s

    lw = Leaky().weights(md)
    ok, _ = check_causality(Leaky(), md, lw, n_checks=3)
    assert not ok


def test_ml_affordable_universe(monkeypatch):
    """Whole shares out of a small allotment: the universe keeps only names whose share fits one name's live slice."""
    from botterter.equity import settings as eqs

    md = _md(60, 6)
    lim = eqs.MoomooLimits(100000, False, "SIMULATE", "botterter")          # pilot_fraction 0.5, fx fallback 150
    monkeypatch.setattr(eqs, "load_moomoo_limits", lambda root=None: lim)
    px = md.raw_close
    budget4 = 100000 * 0.5 / 150.0 / 4
    a = md.affordable(4)
    assert a.equals(px.le(budget4) & px.notna())
    assert (md.affordable(4, min_shares=2) <= a).all().all()             # two shares: a subset
    assert md.affordable(10).sum().sum() <= a.sum().sum()                 # more names: smaller slices

    class Small(_ML):
        AFFORDABLE = True
        N_LONG, N_SHORT = 2, 2

    u = Small().universe(md)
    assert (u <= a).all().all()
    monkeypatch.setattr(eqs, "load_moomoo_limits",
                        lambda root=None: eqs.MoomooLimits(1.0, False, "SIMULATE", "botterter"))   # nothing fits
    assert not Small().universe(md).any().any()
