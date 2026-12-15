"""moomoo equity domain, stage 2: data access, costs, gate and hypothesis screens on synthetic data (2026-12-15)."""
import textwrap

import numpy as np
import pandas as pd
import pytest

from botterter.equity import costs, klines
from botterter.equity import gate as eqgate
from botterter.equity import screen
from botterter.equity.data import EqMarketData
from botterter.equity.settings import MoomooLimits
from botterter.pipeline.registry import Registry
from botterter.strategy import Strategy

N_SYM = 30
N_DAYS = 1500
MCFG = {
    "costs": {"commission_bps": 13.2, "fx_bps": 0, "spread_tiers_bps": [[1e9, 1], [2e8, 2], [5e7, 4], [0, 8]],
              "borrow_annual": 0.015},
    "gate": {"delay_bars": 1, "wfo_folds": 6, "benchmark": "US.SPY", "min_day_dollar_volume": 2e7, "max_gross": 1.0,
             "min_trades_oos": 30, "min_oos_sharpe": 0.0, "min_dsr": 0.5, "max_oos_drawdown": 0.5,
             "cost_stress_mult": 2.0, "min_positive_fold_frac": 0.67, "holdout_days": 365, "sign_flip_n": 200,
             "sign_flip_max_p": 0.05},
    "research": {"confirm_days": 365, "confirm_e": 20, "min_explore_t": 2.0, "horizons_days": [1, 5, 21]},
}
LONG_ONLY = MoomooLimits(100000, False, "SIMULATE", "botterter", allow_short=False)


def synth(tmp_path, reversal=0.5, seed=0):
    """Business days from 2019; each stock = beta x market + eps_t - reversal x eps_{t-2} (a lag-2 reversal that a
    one-day-delayed trade can capture). US.SPY = the market."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2019-01-01", periods=N_DAYS)
    mkt = rng.normal(0.0004, 0.01, N_DAYS)
    rows = []
    for j in range(N_SYM + 1):
        if j == N_SYM:
            sym, r = "US.SPY", mkt
        else:
            sym = f"US.S{j:02d}"
            eps = rng.normal(0, 0.02, N_DAYS)
            r = 1.0 * mkt + eps - reversal * np.r_[0, 0, eps[:-2]]
        px = 100 * np.cumprod(1 + r)
        d = pd.DataFrame({"date": dates.strftime("%Y-%m-%d"), "symbol": sym, "market": "US",
                          "open": px, "high": px, "low": px, "close": px, "volume": 1e6, "turnover": 5e8,
                          "adj_factor": 1.0})
        d["ts"] = (pd.to_datetime(d["date"], utc=True) + pd.Timedelta(hours=14, minutes=30)).dt.as_unit("ms").astype("int64")
        d["ts_close"] = d["ts"] + 6 * 3_600_000 + 1_800_000
        rows.append(d)
    klines.write(tmp_path, "1d", pd.concat(rows, ignore_index=True)[klines.COLS])
    return EqMarketData.load(tmp_path, respect_cutoff=False)


@pytest.fixture(scope="module")
def md(tmp_path_factory):
    return synth(tmp_path_factory.mktemp("eq"))


@pytest.fixture(scope="module")
def md_noise(tmp_path_factory):
    return synth(tmp_path_factory.mktemp("eqn"), reversal=0.0, seed=1)


# --- data ----------------------------------------------------------------------------------------------------------

def test_load_adjusts_prices_and_keeps_raw(tmp_path):
    d = pd.DataFrame({"date": ["2025-01-06", "2025-01-07"], "symbol": "US.X", "market": "US", "open": 10.0,
                      "high": 10.0, "low": 10.0, "close": [10.0, 5.0], "volume": 1.0, "turnover": 1e8,
                      "adj_factor": [1.0, 2.0], "ts": [1, 2], "ts_close": [1, 2]})            # a 2:1 split
    klines.write(tmp_path, "1d", d[klines.COLS])
    m = EqMarketData.load(tmp_path, respect_cutoff=False)
    assert m.close["US.X"].tolist() == [10.0, 10.0] and m.raw_close["US.X"].tolist() == [10.0, 5.0]
    assert m.returns()["US.X"].iloc[-1] == 0.0


def test_load_respects_research_cutoff(md, tmp_path, monkeypatch):
    synth(tmp_path)
    cut = int(pd.Timestamp("2020-01-01", tz="UTC").value // 10**6)
    monkeypatch.setenv("BOTTERTER_BULK_CUTOFF_MS", str(cut))
    m = EqMarketData.load(tmp_path)
    assert m.index[-1] < pd.Timestamp("2020-01-01", tz="UTC")
    assert EqMarketData.load(tmp_path, respect_cutoff=False).index[-1] > pd.Timestamp("2024-01-01", tz="UTC")


def test_truncated_and_fx_shift(md):
    t = md.truncated(md.index[99])
    assert len(t.index) == 100 and t.close.shape[1] == md.close.shape[1]
    fx = pd.Series([150.0, 151.0], index=pd.to_datetime(["2019-01-01", "2019-01-02"], utc=True))
    m = EqMarketData(dict(md._p), fx)
    s = m.fx()
    assert s.loc["2019-01-02"] == 150.0          # day D's rate is only known from D+1
    assert s.loc["2019-01-03"] == 151.0


# --- costs ---------------------------------------------------------------------------------------------------------

def test_tier_bps_point_in_time():
    dv = pd.DataFrame({"A": [2e9, 1e8, np.nan]})
    assert costs.tier_bps(dv, [[1e9, 1], [2e8, 2], [5e7, 4], [0, 8]])["A"].tolist() == [1, 4, 8]


def test_borrow_charged_on_shorts_by_calendar_days():
    idx = pd.to_datetime(["2025-01-09", "2025-01-10", "2025-01-13"], utc=True)          # Thu, Fri, Mon
    pos = pd.DataFrame({"A": [-1.0, -1.0, -1.0], "B": [1.0, 1.0, 1.0]}, index=idx)
    b = costs.borrow_per_bar(pos, 0.036)
    assert b.iloc[1] == pytest.approx(0.036 / 360) and b.iloc[2] == pytest.approx(3 * 0.036 / 360)


# --- gate ----------------------------------------------------------------------------------------------------------

class Reversal(Strategy):
    NAME = "eq_test_reversal"
    FAMILY = "eq_cross_section"
    TIMEFRAME = "1d"
    PARAM_GRID = {"k": [5]}

    def weights(self, md):
        r = md.returns()
        rank = (-r).rank(axis=1, ascending=False)
        pick = (rank <= self.params["k"]).astype(float)
        return pick.div(pick.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)


class ShortReversal(Reversal):
    NAME = "eq_test_short"

    def weights(self, md):
        w = super().weights(md)
        return w - w.mean(axis=1).values[:, None]


class Peeker(Reversal):
    NAME = "eq_test_peek"

    def weights(self, md):
        r = md.returns().shift(-2)                     # look-ahead
        pick = (r.rank(axis=1, ascending=False) <= 5).astype(float)
        return pick.div(pick.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)


def test_gate_passes_planted_long_only_alpha(md, tmp_path):
    reg = Registry(tmp_path / "eq_registry.sqlite")
    rep = eqgate.evaluate_equity(Reversal, md, MCFG, LONG_ONLY, reg, code_hash="h1")
    for c in ("causality", "shorting", "oos_alpha", "deflated_sharpe", "costs_stressed", "window_consistency",
              "holdout", "sign_flip"):
        assert rep.checks[c][0], (c, rep.checks[c])
    assert abs(rep.oos["beta"] - 1.0) < 0.3          # long-only: carries the market, judged on alpha
    assert reg.db.execute("select count(*) from gate_calls").fetchone()[0] == 1


def test_gate_rejects_noise(md_noise, tmp_path):
    rep = eqgate.evaluate_equity(Reversal, md_noise, MCFG, LONG_ONLY, Registry(tmp_path / "r.sqlite"), "h")
    assert not rep.passed and not rep.checks["oos_alpha"][0]


def test_gate_refuses_shorts_while_not_allowed(md, tmp_path):
    rep = eqgate.evaluate_equity(ShortReversal, md, MCFG, LONG_ONLY, Registry(tmp_path / "r.sqlite"), "h")
    assert not rep.checks["shorting"][0] and not rep.passed
    allowed = MoomooLimits(100000, False, "SIMULATE", "botterter", allow_short=True)
    rep = eqgate.evaluate_equity(ShortReversal, md, MCFG, allowed, Registry(tmp_path / "r2.sqlite"), "h")
    assert rep.checks["shorting"][0]


def test_gate_detects_look_ahead(md, tmp_path):
    rep = eqgate.evaluate_equity(Peeker, md, MCFG, LONG_ONLY, Registry(tmp_path / "r.sqlite"), "h")
    assert not rep.checks["causality"][0]


def test_gate_rejects_wrong_family(md, tmp_path):
    class Bad(Reversal):
        FAMILY = "funding_oi"
    with pytest.raises(ValueError):
        eqgate.evaluate_equity(Bad, md, MCFG, LONG_ONLY, Registry(tmp_path / "r.sqlite"), "h")


def test_dev_check_shows_only_the_first_chunk(md):
    d = eqgate.dev_check(Reversal, md, MCFG)
    end = pd.Timestamp(d["dev_window"][1], tz="UTC")
    assert end < md.index[int(len(md.index) / 7) + 1] and d["causality"][0]


def test_strategy_path_confined_to_strategies_eq(tmp_path):
    with pytest.raises(ValueError):
        eqgate.strategy_path("strategies/funding_carry.py")
    with pytest.raises(ValueError):
        eqgate.strategy_path("strategies/eq/_template.py")


# --- screens -------------------------------------------------------------------------------------------------------

HEADER = '''
KIND = "{kind}"
HORIZONS = [1, 5]
QUANTILE = 0.2
BOOK = "{book}"
CONFIRM = {{"horizon_days": 1, "side": "follow"}}
MECHANISM = {{"counterparty": "x", "why_they_lose": "x", "why_not_arbitraged": "x", "cost_budget_bps": "30",
             "kill_rule": "x"}}
'''


def hyp(root, name, body, kind="cross", book="long_only"):
    d = root / "hypotheses" / "eq"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{name}.py").write_text(HEADER.format(kind=kind, book=book) + textwrap.dedent(body), encoding="utf-8")
    return f"hypotheses/eq/{name}.py"


REV = '''
def scores(md):
    return -md.returns()
'''
NOW = int(pd.Timestamp("2024-10-01", tz="UTC").value // 10**6)       # the synthetic data ends 2024-10-01


def test_screen_explore_then_confirm_once(md, tmp_path):
    p = hyp(tmp_path, "rev", REV)
    txt, res = screen.explore(p, MCFG, md=md, now_ms=NOW, root=tmp_path)
    st = res["horizons"]["1"]["follow"]
    assert st["net_bps"] > 0 and st["t"] > 2 and st["e"] > 20 and "CONFIRM" in txt
    assert res["explore_end"] == "2023-10-02"
    _, res2 = screen.explore(p, MCFG, md=md, now_ms=NOW + 30 * 86_400_000, root=tmp_path)
    assert res2["explore_end"] == res["explore_end"]                    # fixed by the first exploration
    txt, det = screen.confirm(p, MCFG, md=md, root=tmp_path)
    assert "PASSED" in txt and det["confirm"]["e"] >= 20
    with pytest.raises(ValueError, match="already confirmed"):
        screen.confirm(p, MCFG, md=md, root=tmp_path)
    assert "rev" in screen.status_text(tmp_path)


def test_screen_noise_is_not_eligible(md_noise, tmp_path):
    p = hyp(tmp_path, "noise", REV)
    _, res = screen.explore(p, MCFG, md=md_noise, now_ms=NOW, root=tmp_path)
    assert res["horizons"]["1"]["follow"]["e"] < 20
    with pytest.raises(ValueError, match="not eligible"):
        screen.confirm(p, MCFG, md=md_noise, root=tmp_path)


def test_screen_long_short_and_event(md, tmp_path):
    p = hyp(tmp_path, "rev_ls", REV, book="long_short")
    _, res = screen.explore(p, MCFG, md=md, now_ms=NOW, root=tmp_path)
    ls = res["horizons"]["1"]
    assert ls["follow"]["net_bps"] > 0 > ls["fade"]["net_bps"]
    ev = '''
    def events(md):
        r = md.returns()
        z = r / r.rolling(60, min_periods=20).std().shift(1)
        return (z < -1.5).astype(float)
    '''
    p = hyp(tmp_path, "drop", ev, kind="event")
    _, res = screen.explore(p, MCFG, md=md, now_ms=NOW, root=tmp_path)
    assert res["horizons"]["1"]["follow"]["net_bps"] > 0 and res["horizons"]["1"]["follow"]["e"] > 20


def test_screen_refuses_look_ahead_and_missing_preregistration(md, tmp_path):
    p = hyp(tmp_path, "peek", '''
    def scores(md):
        return md.returns().shift(-2)
    ''')
    with pytest.raises(ValueError, match="look-ahead"):
        screen.explore(p, MCFG, md=md, now_ms=NOW, root=tmp_path)
    d = tmp_path / "hypotheses" / "eq"
    (d / "noconf.py").write_text("KIND = 'cross'\nCONFIRM = None\ndef scores(md):\n    return -md.returns()\n",
                                 encoding="utf-8")
    with pytest.raises(ValueError, match="CONFIRM"):
        screen.explore("hypotheses/eq/noconf.py", MCFG, md=md, now_ms=NOW, root=tmp_path)


def test_records_are_append_only_guarded():
    from botterter.agent.integrity import APPEND_ONLY

    assert APPEND_ONLY["state/eq_hypotheses.sqlite"] == {"screens": "id", "confirmations": "seq"}
    assert APPEND_ONLY["state/eq_registry.sqlite"] == {"gate_calls": "id"}


def test_templates_are_valid(md, tmp_path):
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    for name in ("_template_cross", "_template_event"):
        src = (root / "hypotheses" / "eq" / f"{name}.py").read_text(encoding="utf-8")
        src = src.replace("CONFIRM = None", 'CONFIRM = {"horizon_days": 5, "side": "follow"}')
        p = tmp_path / "hypotheses" / "eq"
        p.mkdir(parents=True, exist_ok=True)
        (p / f"t{name}.py").write_text(src, encoding="utf-8")
        screen.explore(f"hypotheses/eq/t{name}.py", MCFG, md=md, now_ms=NOW, root=tmp_path)
    import importlib.util
    spec = importlib.util.spec_from_file_location("t", root / "strategies" / "eq" / "_template.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    w = m.EqTemplate().weights(md)
    assert w.shape == md.close.shape and (w.sum(axis=1) <= 1 + 1e-9).all()
