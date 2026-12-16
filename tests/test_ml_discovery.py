"""Combination family (discovery/combo.py, discovery/ml.py): member rule, look-ahead refusal, purged training rows,
frozen model pinning, costs, PBO."""
from __future__ import annotations

import json
import sqlite3
import textwrap
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from botterter.discovery import combo, cross
from botterter.discovery import ml as ML

DAY = 86_400_000


def _panel(days: int = 260, coins: int = 30, seed: int = 0, signal: float = 0.0) -> dict[str, pd.DataFrame]:
    """1h synthetic panel with every cross field. signal > 0 plants a predictable 7-day drift in `quote_volume`
    rank (a feature the factor library sees as size_liquidity)."""
    rng = np.random.default_rng(seed)
    T = days * 24
    idx = pd.date_range("2024-01-01", periods=T, freq="1h", tz="UTC")
    cols = [f"C{i}" for i in range(coins)]
    size = rng.uniform(0, 1, coins)
    drift = signal * (size - 0.5) / (24 * 7)
    lr = rng.normal(0, 0.01, (T, coins)) + drift
    close = pd.DataFrame(100 * np.exp(np.cumsum(lr, axis=0)), index=idx, columns=cols)
    qv = pd.DataFrame(np.exp(17 + 2 * size + rng.normal(0, 0.3, (T, coins))), index=idx, columns=cols)
    p = {"open": close.shift(1).fillna(close), "high": close * 1.002, "low": close * 0.998, "close": close,
         "volume": qv / close, "quote_volume": qv, "trades": qv / 1000, "taker_buy_quote_volume": qv / 2,
         "oi_usd": qv * 2, "ls_accounts": close * 0 + 1.0, "top_ls_accounts": close * 0 + 1.0,
         "premium": close * 0, "funding_h": close * 0 + 1e-5, "kimchi": close * np.nan, "kimchi_mkt": close * np.nan,
         "age_days": pd.DataFrame(np.tile(np.arange(T)[:, None] / 24 + 400, (1, coins)), index=idx, columns=cols)}
    return p


def _cfg(**kw) -> ML.MLConfig:
    base = dict(horizon_min=1440 * 7, train_end_ms=int(pd.Timestamp("2024-05-15", tz="UTC").value // 1e6),
                features=("mom_7d", "size_liquidity", "low_vol"), retrain_days=14, min_train_days=60,
                rounds=20, params={**ML.LGB_PARAMS, "min_data_in_leaf": 50}, min_rows=300)
    base.update(kw)
    return ML.MLConfig(**base)


# ------------------------------------------------------------------------------------------------ member rule
def _root(tmp_path: Path) -> Path:
    (tmp_path / "hypotheses").mkdir()
    (tmp_path / "strategies").mkdir()
    (tmp_path / "state").mkdir()
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "settings.yaml").write_text("data_dir: data\nlog_dir: logs\n", encoding="utf-8")
    return tmp_path


def _hyp(root: Path, name: str, side: str = "follow", family: str = "other", mech: bool = True) -> str:
    m = ('{"counterparty": "a", "why_they_lose": "b", "why_not_arbitraged": "c", "cost_budget_bps": "d", '
         '"kill_rule": "e"}') if mech else "None"
    src = textwrap.dedent(f'''\
        """Test hypothesis {name}: ranks coins by their 3-day return; the other side is a test counterparty."""
        NAME = "{name}"
        KIND = "cross"
        FAMILY = "{family}"
        BAR_MINUTES = 60
        HORIZONS = [10080]
        CONFIRM = {{"horizon": 10080, "side": "{side}"}}
        MECHANISM = {m}


        def scores(panel):
            c = panel["close"]
            return c / c.shift(72) - 1
        ''')
    f = root / "hypotheses" / f"{name}.py"
    f.write_text(src, encoding="utf-8")
    from botterter.discovery.screen import load_hypothesis

    return load_hypothesis(f, root).version


def _db(root: Path, screens: list[tuple], confirmations: list[tuple] = ()) -> Path:
    from botterter.discovery.screen import HypothesisLedger

    p = root / "state" / "hypotheses.sqlite"
    HypothesisLedger(p).db.close()                  # current schema (incl. confirmations.tier)
    db = sqlite3.connect(p)
    for ts, name, version, side, t, subset in screens:
        res = {"kind": "cross", "subset": subset,
               "table": [{"horizon": 10080, "side": side, "t_day": t}, {"horizon": 10080,
                         "side": "fade" if side == "follow" else "follow", "t_day": -t}]}
        db.execute("insert into screens (ts, name, version, mode, family, window_start, window_end, n_events, "
                   "result_json, report) values (?,?,?,?,?,?,?,?,?,?)",
                   (ts, name, version, "explore", "other", 0, 1, 100, json.dumps(res), ""))
    for ts, name in confirmations:
        db.execute("insert into confirmations (ts, name, version, horizon, side, e_value, threshold, passed, "
                   "n_events, mean_net_bps, tier) values (?,?,?,?,?,?,?,?,?,?,?)",
                   (ts, name, "v", 10080, "follow", 1.0, 20.0, 0, 10, 1.0, "fail"))
    db.commit()
    db.close()
    return p


def test_member_rule_is_fixed_by_date_threshold_and_seen_results(tmp_path):
    root = _root(tmp_path)
    before = pd.Timestamp("2026-12-10", tz="UTC").timestamp()
    after = pd.Timestamp("2026-12-20", tz="UTC").timestamp()
    v = {n: _hyp(root, n) for n in ("good", "weak", "late", "confirmed", "gated", "subset_only", "changed")}
    v["fade_side"] = _hyp(root, "fade_side", side="fade")
    v["combo"] = _hyp(root, "combo", family="ml")
    v["nomech"] = _hyp(root, "nomech", mech=False)
    db = _db(root, [
        (before, "good", v["good"], "follow", 2.5, False),
        (before, "fade_side", v["fade_side"], "fade", 2.1, False),
        (before, "weak", v["weak"], "follow", 1.9, False),
        (after, "late", v["late"], "follow", 3.0, False),
        (before, "confirmed", v["confirmed"], "follow", 3.0, False),
        (before, "gated", v["gated"], "follow", 3.0, False),
        (before, "subset_only", v["subset_only"], "follow", 3.0, True),
        (before, "changed", "oldversion", "follow", 3.0, False),
        (before, "combo", v["combo"], "follow", 3.0, False),
        (before, "nomech", v["nomech"], "follow", 3.0, False),
    ], [(before, "confirmed")])
    (root / "strategies" / "s.py").write_text('"""hypothesis: gated gate-direct (unconfirmed)"""\n', encoding="utf-8")
    got = combo.members_by_rule("2026-12-16", 2.0, root, db)
    assert set(got) == {"good", "fade_side"}
    assert got["fade_side"]["side"] == "fade"
    pinned = {n: {"version": got[n]["version"], "side": got[n]["side"]} for n in got}
    assert combo.pin_problems(pinned, "2026-12-16", 2.0, root, db) == []
    assert combo.pin_problems({"good": pinned["good"]}, "2026-12-16", 2.0, root, db)


def test_composite_signs_ranks_and_refuses_changed_members(tmp_path):
    root = _root(tmp_path)
    v = _hyp(root, "mom")
    panel = _panel(days=40)
    s_follow = combo.composite(panel, {"mom": {"version": v, "side": "follow"}}, root)
    s_fade = combo.composite(panel, {"mom": {"version": v, "side": "fade"}}, root)
    ok = s_follow.notna() & s_fade.notna()
    assert ok.to_numpy().sum() > 0
    np.testing.assert_allclose(s_follow[ok].to_numpy(), -s_fade[ok].to_numpy(), equal_nan=True)
    assert float(s_follow.max().max()) <= 0.5
    with pytest.raises(ValueError, match="changed"):
        combo.composite(panel, {"mom": {"version": "deadbeef", "side": "follow"}}, root)


def test_composite_is_causal_under_truncation(tmp_path):
    root = _root(tmp_path)
    v = _hyp(root, "mom")
    panel = _panel(days=40)
    mod = SimpleNamespace(scores=lambda p: combo.composite(p, {"mom": {"version": v, "side": "follow"}}, root))
    assert cross.causality_violations(mod, panel) == []


# ------------------------------------------------------------------------------------------------ ML lane
def test_training_rows_are_purged_and_capped_at_train_end():
    panel = _panel(days=200)
    cfg = _cfg()
    d = ML.design(panel, cfg)
    for r in (d.t_close[80], d.t_close[150], d.t_close[-1]):
        m = ML.training_mask(d, r, cfg)
        assert m.any()
        assert (d.label_end[m] <= r - cfg.embargo_ms).all()          # label ended an embargo before the fit
        assert (d.label_end[m] <= cfg.train_end_ms).all()            # never past TRAIN_END
    # after TRAIN_END + embargo the training set stops growing: the model is frozen
    late = [ML.training_mask(d, r, cfg).sum() for r in d.t_close if r > cfg.train_end_ms + cfg.embargo_ms]
    assert len(set(late)) == 1


def test_ml_scores_are_causal_and_a_planted_look_ahead_is_refused(monkeypatch):
    panel = _panel(days=200, signal=0.05)
    cfg = _cfg()
    mod = SimpleNamespace(scores=lambda p: ML.scores(p, cfg))
    s = mod.scores(panel)
    assert s.notna().to_numpy().sum() > 0
    assert s.iloc[[i for i in range(len(s)) if i not in set(ML.daily_rows(s.index))]].isna().all().all()
    assert cross.causality_violations(mod, panel) == []
    # a feature that peeks one day ahead must be caught by the screen's truncation check
    bad = dict(ML.FACTORS)
    bad["peek"] = ("other", "future return", lambda p: p["close"].shift(-24) / p["close"] - 1)
    monkeypatch.setattr(ML, "FACTORS", bad)
    cfg_bad = _cfg(features=("mom_7d", "peek"))
    mod_bad = SimpleNamespace(scores=lambda p: ML.scores(p, cfg_bad))
    assert cross.causality_violations(mod_bad, panel)


def test_ml_learns_a_planted_signal_and_purged_cv_reports_it():
    panel = _panel(days=260, signal=0.25, seed=3)
    cfg = _cfg(train_end_ms=int(pd.Timestamp("2024-09-01", tz="UTC").value // 1e6))
    d = ML.design(panel, cfg)
    cv = ML.purged_cv(d, cfg, k=3)
    assert cv and np.nanmean([c["ic"] for c in cv]) > 0.1
    for c in cv:                                                        # purge + embargo around each test block
        assert c["train_rows"] < len(d.t_close)


def test_ml_horizon_under_one_day_is_refused():
    with pytest.raises(ValueError, match="1 day"):
        ML.design(_panel(days=40), _cfg(horizon_min=240))


def test_ml_screen_charges_costs_on_turnover():
    panel = _panel(days=200, signal=0.05)
    cfg = _cfg()
    first = panel["close"]
    nmin = panel["close"] * 0 + 60
    mod = SimpleNamespace(BAR_MINUTES=60, QUANTILE=0.2, MIN_COINS=10, WEIGHTING="equal",
                          scores=lambda p: ML.scores(p, cfg))
    lo = int(panel["close"].index[0].value // 1e6)
    hi = int(panel["close"].index[-1].value // 1e6)
    cost = {c: 20.0 for c in panel["close"].columns}
    p = cross.periods(mod, panel, first, nmin, [10080], lo, hi, cost)
    act = p[p["active"]]
    assert len(act) > 0
    np.testing.assert_allclose(act["cost"], act["turnover"] * 10.0)    # one-way = half of the 20 bps round trip


def test_pinned_model_hash_is_enforced(tmp_path):
    lgb = pytest.importorskip("lightgbm")
    rng = np.random.default_rng(0)
    X, y = rng.normal(size=(500, 3)), rng.normal(size=500)
    m = lgb.train({"objective": "regression", "verbose": -1, "deterministic": True, "num_threads": 1},
                  lgb.Dataset(X, label=y), num_boost_round=5)
    f = tmp_path / "m.lgb.txt"
    f.write_text(m.model_to_string(), encoding="utf-8", newline="\n")
    import hashlib

    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    assert ML.load_pinned_model(f, sha).num_trees() == 5
    with pytest.raises(ValueError, match="sha256"):
        ML.load_pinned_model(f, "0" * 64)


def test_pbo_separates_noise_from_a_dominant_candidate():
    rng = np.random.default_rng(1)
    noise = pd.DataFrame(rng.normal(0, 1, (400, 8)))
    assert 0.25 < ML.pbo(noise)["pbo"] < 0.75
    strong = noise.copy()
    strong[0] += 0.5
    assert ML.pbo(strong)["pbo"] < 0.1


def test_gate_knows_the_combination_family_and_skips_in_sample_long_history():
    from botterter.backtest import gate

    assert "ml" in gate.FAMILIES
    cls = type("S", (), {"TRAINED_UNTIL_MS": int(time.time() * 1000)})
    out = gate.long_history_check(cls, [{}], None, None, {"long_history": {"enabled": True}})
    assert out["status"] == "n/a" and "in-sample" in out["reason"]


def test_frozen_model_scores_a_short_confirm_panel_and_matches_the_final_model(tmp_path):
    """The confirmation panel holds only WARMUP_DAYS of history: rows after TRAIN_END + embargo must be scored by
    the pinned frozen model, which equals the final walk-forward model of the full history."""
    import hashlib

    panel = _panel(days=220, signal=0.2, seed=5)
    cfg = _cfg()
    model, d = ML.final_model(panel, cfg)
    f = tmp_path / "strategies" / "models" / "m.lgb.txt"
    f.parent.mkdir(parents=True)
    f.write_text(model.model_to_string(), encoding="utf-8", newline="\n")
    pin = _cfg(model_file="strategies/models/m.lgb.txt", model_sha256=hashlib.sha256(f.read_bytes()).hexdigest())
    full = ML.scores(panel, pin, tmp_path)
    free = ML.scores(panel, cfg, tmp_path)
    late = full.index[full.index.as_unit("ms").asi8 + 3_600_000 > cfg.train_end_ms + cfg.embargo_ms]
    np.testing.assert_allclose(full.loc[late].to_numpy(), free.loc[late].to_numpy(), equal_nan=True)
    # a confirm-like panel: only the last 60 days -> no walk-forward model can be fitted, the pinned one scores
    short = {k: v.iloc[-60 * 24:] for k, v in panel.items()}
    s_short = ML.scores(short, pin, tmp_path)
    assert s_short.notna().to_numpy().sum() > 0
    assert ML.scores(short, cfg, tmp_path).isna().all().all()
    with pytest.raises(ValueError, match="sha256"):
        ML.scores(short, _cfg(model_file="strategies/models/m.lgb.txt", model_sha256="0" * 64), tmp_path)
