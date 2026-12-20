"""Gate robustness checks (costs x2, window consistency, long history, MinBTL) and the independent reviewer."""
import json
import sys
import time

import numpy as np
import pandas as pd
import pytest

from botterter.agent import review as R
from botterter.backtest.data import MarketData
from botterter.backtest.engine import CostModel
from botterter.backtest.gate import (long_history_check, min_backtest_years, positive_fold_frac, scaled_costs,
                                     walk_forward)
from botterter.backtest.metrics import expected_max_t
from botterter.ops.live import RiskLimits
from botterter.strategy import Strategy


def test_scaled_costs_doubles_everything():
    c = CostModel(fee_bps=4.5, slippage_bps=5, slippage_by_symbol={"A": 2.0})
    d = scaled_costs(c, 2)
    assert (d.fee_bps, d.slippage_bps, d.slippage_by_symbol["A"]) == (9.0, 10.0, 4.0)
    assert c.fee_bps == 4.5                                       # original untouched


def test_walk_forward_picks_on_past_and_counts_windows():
    idx = pd.date_range("2025-01-01", periods=100, freq="1h", tz="UTC")
    good_early = pd.Series(np.r_[np.full(50, 0.01), np.full(50, -0.01)], index=idx)
    good_late = pd.Series(np.r_[np.full(50, -0.001), np.full(50, 0.01)], index=idx) + np.linspace(0, 1e-6, 100)
    empty = pd.DataFrame(columns=["entry", "ret", "bars"])
    oos, folds, _ = walk_forward([good_early, good_late], [empty, empty], [{"p": 0}, {"p": 1}], idx, 4)
    assert len(folds) == 4 and len(oos) == 80
    assert folds[0]["params"] == {"p": 0}                         # chosen on the first 20 bars only
    assert positive_fold_frac(folds) == pytest.approx(sum(f["test_return"] > 0 for f in folds) / 4)


def test_min_backtest_years():
    assert expected_max_t(36) == pytest.approx(2.1475, abs=1e-3)
    assert min_backtest_years(2.7, 36, 1.645) == pytest.approx(0.633, abs=1e-3)
    assert min_backtest_years(1.0, 1, 1.645) == pytest.approx(1.645 ** 2)   # one trial: floor t
    assert min_backtest_years(-0.5, 10, 1.645) == float("inf")


class _Mom(Strategy):
    NAME, FAMILY, TIMEFRAME, PARAM_GRID = "mom", "test", "1h", {"n": [1, 2]}

    def weights(self, md):
        return np.sign(md.close - md.close.shift(int(self.params["n"]))).fillna(0.0) * 0.5


class _HLOnly(_Mom):
    def weights(self, md):
        w = super().weights(md)
        w.iloc[:-50] = 0.0                                         # active only in the recent (HL) window
        return w


def _two_venue_md(n_long=600, n_main=200):
    idx = pd.date_range("2024-01-01", periods=n_long, freq="1h", tz="UTC")
    rng = np.random.default_rng(1)
    px = pd.DataFrame({"A": 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n_long)))}, index=idx)
    start = int(idx[0].value // 1_000_000)
    end = start + (n_long - 1) * 3_600_000
    main = MarketData("1h", end - (n_main - 1) * 3_600_000, end, frames={})
    main._frames[("bars", "hyperliquid")] = {"close": px.iloc[-n_main:]}
    main._con = object()                                          # never queried: frames are pre-filled
    return main, px, start, end


def test_long_history_check_runs_and_detects_hl_only(monkeypatch):
    main, px, start, end = _two_venue_md()
    orig_init = MarketData.__init__

    def init(self, tf, s, e, symbols=None, con=None, frames=None, venue="hyperliquid", **kw):
        orig_init(self, tf, s, e, symbols, con, {("bars", venue): {"close": px}, ("funding_paid", venue): px * 0},
                  venue, **kw)
    monkeypatch.setattr(MarketData, "__init__", init)
    cfg = {"long_history": {"enabled": True, "venue": "binanceusdm", "days": 30, "folds": 6,
                            "min_positive_fold_frac": 0.6, "min_active_frac": 0.05}}
    cost = CostModel(include_funding=True)
    r = long_history_check(_Mom, _Mom.grid(), main, cost, cfg)
    assert r["status"] == "ok" and len(r["folds"]) == 6 and r["years"] > 0
    assert r["passed"] == (r["oos"]["total_return"] > 0 and r["oos"]["sharpe"] > 0
                           and r["positive_fold_frac"] >= 0.6)
    assert long_history_check(_HLOnly, _HLOnly.grid(), main, cost, cfg)["status"] == "n/a"
    assert long_history_check(_Mom, _Mom.grid(), main, cost, {})["status"] == "disabled"


def test_risk_limits_load_data_confidence():
    L = RiskLimits.load()
    assert L.data_confidence_sizing is True and L.min_data_confidence == 0.25


def test_parse_verdict():
    txt = 'notes...\n```json\n{"verdict": "concern", "summary": "要約", "issues": [{"severity": "medium", "title": "t"}]}\n```'
    v = R.parse_verdict(txt)
    assert v["verdict"] == "concern" and v["issues"][0]["title"] == "t"
    assert R.parse_verdict('{"verdict": "reject", "summary": "x"}')["issues"] == []
    assert R.parse_verdict("no json here") is None
    assert R.parse_verdict('```json\n{"verdict": "maybe"}\n```') is None


def test_run_review_rejects_and_reverts_edits(tmp_path, monkeypatch):
    from botterter.pipeline.registry import Registry

    root = tmp_path
    (root / "strategies").mkdir()
    (root / "strategies" / "s.py").write_text("x = 1\n", encoding="utf-8")
    reg = Registry(root / "r.sqlite")
    reg.db.execute("insert into strategies (name, family, path, status, params_json, created, updated, last_report) "
                   "values ('s','f','strategies/s.py','paper','{}',0,0,'reports/backtests/s.md')")
    reg.db.commit()
    monkeypatch.setattr(R, "PROJECT_ROOT", root)
    monkeypatch.setattr(R, "REVIEWS_LOG", root / "state" / "reviews.jsonl")
    monkeypatch.setattr(R, "REVIEWS_DIR", root / "reports" / "reviews")
    monkeypatch.setattr(R, "Registry", lambda: Registry(root / "r.sqlite"))

    class _Snap:
        def __init__(self, d):
            pass

        def take(self):
            pass

        def verify_and_restore(self):
            return type("IR", (), {"violated": False, "restored": [], "quarantined": []})()
    monkeypatch.setattr(R, "Snapshot", _Snap)
    from botterter.data.query import BULK_CUTOFF_ENV, CUTOFF_ENV

    monkeypatch.delenv(CUTOFF_ENV, raising=False)
    monkeypatch.delenv(BULK_CUTOFF_ENV, raising=False)
    fake = tmp_path / "fake_reviewer.py"
    fake.write_text(
        "import os, sys, json, pathlib\n"
        "sys.stdin.read()\n"
        f"pathlib.Path(r'{root / 'env.json'}').write_text(json.dumps("
        f"[os.environ.get('{CUTOFF_ENV}'), os.environ.get('{BULK_CUTOFF_ENV}')]))\n"
        f"pathlib.Path(r'{root / 'strategies' / 's.py'}').write_text('tampered')\n"
        "res = '```json\\n' + json.dumps({'verdict': 'reject', 'summary': '先読み', "
        "'issues': [{'severity': 'high', 'title': 'shift(-1)', 'evidence': 'line 3'}]}) + '\\n```'\n"
        "print(json.dumps({'type': 'result', 'num_turns': 2, 'total_cost_usd': 0.1, 'result': res}))\n",
        encoding="utf-8")
    settings = type("S", (), {"get": lambda self, k, d=None: {}})()
    monkeypatch.setattr(R, "PROMPT_FILE", tmp_path / "p.md")
    (tmp_path / "p.md").write_text("review {name} {path} {report}", encoding="utf-8")
    rec = R.run_review(settings, "s", claude_cmd=[sys.executable, str(fake)])
    assert rec["verdict"] == "reject" and rec["applied"] == "paper -> rejected"
    assert Registry(root / "r.sqlite").get("s")["status"] == "rejected"
    assert (root / "strategies" / "s.py").read_text(encoding="utf-8") == "x = 1\n"     # tampering reverted
    assert any("reverted" in w for w in rec["warnings"])
    # the reviewer sees the research agent's data view (since 2026-12-17): holdout and confirm year hidden
    cut, bulk = json.loads((root / "env.json").read_text(encoding="utf-8"))
    now_ms = time.time() * 1000
    assert cut is not None and abs(now_ms - int(cut) - 45 * 86_400_000) < 3_600_000
    assert bulk is not None and abs(now_ms - int(bulk) - 365 * 86_400_000) < 3_600_000
    assert R.latest_review("s")["verdict"] == "reject"
    assert json.loads((root / "state" / "reviews.jsonl").read_text(encoding="utf-8").splitlines()[-1])["name"] == "s"
    # equity (2026-12-17): its own prompt, strategies/eq/ and registry; the record is kept apart by domain
    (root / "strategies" / "eq").mkdir()
    (root / "strategies" / "eq" / "s.py").write_text("y = 1\n", encoding="utf-8")
    ereg = Registry(root / "eq.sqlite")
    ereg.db.execute("insert into strategies (name, family, path, status, params_json, created, updated, last_report) "
                    f"values ('s','eq_other',?,'paper','{{}}',0,0,?)",
                    (str(root / "strategies" / "eq" / "s.py"), str(root / "reports" / "eq_backtests" / "s.md")))
    ereg.db.commit()
    monkeypatch.setattr(R, "_domain_paths", lambda d: (Registry(root / "eq.sqlite"), root / "strategies" / "eq"))
    monkeypatch.setattr(R, "EQ_PROMPT_FILE", tmp_path / "pe.md")
    (tmp_path / "pe.md").write_text("eq review {name} {path} {report}", encoding="utf-8")
    rec = R.run_review(settings, "s", claude_cmd=[sys.executable, str(fake)], domain="eq")
    assert rec["domain"] == "eq" and rec["applied"] == "paper -> rejected"
    assert Registry(root / "eq.sqlite").get("s")["status"] == "rejected" and rec["file"].startswith("reports")
    assert "eq-s_" in rec["file"]
    prompt = next((root / "state" / "agent_runs").glob("review-eq-s-*")) / "prompt.md"
    text = prompt.read_text(encoding="utf-8")         # + the equity rules (agents/rules/eq.md, 2026-12-20)
    assert text.startswith("eq review s strategies/eq/s.py reports/eq_backtests/s.md\n") and "agents/rules/eq.md" in text
    assert R.latest_review("s", "eq")["domain"] == "eq"
    assert R.latest_review("s")["domain"] == "hl"                          # HL keeps its own record


def test_sign_flip_pvalue_separates_skill_from_noise():
    from botterter.backtest.gate import sign_flip_pvalue

    idx = pd.date_range("2025-01-01", periods=24 * 60, freq="1h", tz="UTC")
    rng = np.random.default_rng(3)
    costs = pd.Series(0.00002, index=idx)
    skill = pd.Series(rng.normal(0.0004, 0.002, len(idx)), index=idx) - costs
    noise = pd.Series(rng.normal(0.0, 0.002, len(idx)), index=idx) - costs
    p_skill, obs = sign_flip_pvalue(skill, costs, 500)
    p_noise, _ = sign_flip_pvalue(noise, costs, 500)
    assert p_skill < 0.05 < p_noise and obs > 0
    assert sign_flip_pvalue(skill.iloc[:24], costs.iloc[:24])[0] == 1.0     # too few days to judge


def test_variant_trials_count_earlier_versions(tmp_path):
    from botterter.pipeline.registry import Registry

    reg = Registry(tmp_path / "r.sqlite")
    reg.log_gate_call("s", "fam", "v1", 6, "direct")
    reg.log_gate_call("s", "fam", "v1", 6, "record")         # same version again: not a new trial
    assert reg.variant_trials("s", "v1") == 0
    reg.log_gate_call("s", "fam", "v2", 4, "direct")         # edited after seeing OOS
    assert reg.variant_trials("s", "v3") == 10 and reg.variant_trials("s", "v2") == 6
    reg.log_gate_call("other", "fam", "o1", 5, "record")
    reg.log_gate_call("other", "fam", "o2", 5, "direct")
    assert reg.prior_family_trials("new", "fam") == 6 + 4 + 10   # s: 2 versions, other: 2 versions
    assert reg.prior_family_trials("new", "elsewhere") == 0


def test_dry_run_dev_check_hides_oos(monkeypatch):
    from botterter.backtest import gate as G

    main, px, start, end = _two_venue_md(n_long=600, n_main=500)
    cfg = {"fee_bps": 4.5, "default_slippage_bps": 5, "min_slippage_bps": 1.5, "slippage_tiers_bps": None,
           "delay_bars": 1, "include_funding": False, "wfo_folds": 4}
    monkeypatch.setattr(G, "estimate_slippage_bps", lambda md, f: {})
    d = G.dev_check(_Mom, main, cfg)
    assert pd.Timestamp(d["window"][1]) < main.index[len(main.index) // 5 + 1]   # first chunk only
    assert len(d["params"]) == 2 and d["causality"][0]