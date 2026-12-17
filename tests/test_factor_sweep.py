"""Factor sweep, broader library (2026-12-17, cross-domain adoption #4): BH q, the candidate rule, market features
and the BTC / ETH timing engine. The end-to-end run is in test_cross_screen.py."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from botterter.discovery import cross
from botterter.discovery import factors as F

HOUR = 3_600_000
DAY = 24 * HOUR
T0 = 1_780_000_000_000 - 1_780_000_000_000 % DAY          # a UTC midnight


def test_bh_matches_the_textbook_definition():
    rng = np.random.default_rng(0)
    p = rng.uniform(0, 1, 50) ** 3
    q = F.bh(list(p))
    n = len(p)
    brute = [min(1.0, min(p[j] * n / (sorted(p).index(p[j]) + 1) for j in range(n) if p[j] >= p[i])) for i in range(n)]
    assert np.allclose(q, brute)
    assert F.bh([]).size == 0
    assert F.p_one_sided(0.0) == pytest.approx(0.5)
    assert F.p_one_sided(1.6449) == pytest.approx(0.05, abs=1e-4)
    assert F.p_one_sided(float("nan")) == 1.0 and F.p_one_sided(None) == 1.0


def _row(**kw):
    r = {"kind": "single", "q": 0.01, "t_day": 4.0, "sharpe": 1.5, "years_pos": "2/2", "long_bps": 5.0,
         "short_bps": 3.0, "mean_net": 4.0, "median_net": 2.0}
    r.update(kw)
    return r


def test_candidate_rule_uses_q_and_keeps_the_stability_rules():
    assert F.is_candidate(_row())
    assert not F.is_candidate(_row(q=0.2))                         # q above Q_MAX
    assert F.is_candidate(_row(q=0.09, t_day=2.8))                 # q decides, not a fixed t
    assert not F.is_candidate(_row(years_pos="1/2"))
    assert not F.is_candidate(_row(short_bps=-1.0))                # a cross book needs both legs
    assert F.is_candidate(_row(kind="timing", short_bps=-1.0))     # a timing book has one position
    assert not F.is_candidate(_row(median_net=-0.1))
    assert not F.is_candidate(_row(sharpe=0.9))
    assert F.is_candidate(_row(q=None, t_day=3.6)) and not F.is_candidate(_row(q=None, t_day=3.0))   # old rows


def _panel(n_days=50, n_coins=25, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.date_range(pd.Timestamp(T0, unit="ms", tz="UTC"), periods=n_days * 24, freq="h")
    cols = ["BTC"] + [f"C{i:02d}" for i in range(n_coins)]
    lr = rng.normal(0, 0.01, (len(idx), len(cols)))
    close = pd.DataFrame(100 * np.exp(np.cumsum(lr, axis=0)), idx, cols)

    def noise(scale):
        return pd.DataFrame(rng.normal(0, scale, close.shape), idx, cols)

    return {"close": close, "high": close * 1.002, "low": close * 0.998, "open": close.shift(1),
            "quote_volume": noise(1).abs() * 1e7 + 1e6, "funding_h": noise(1e-5), "premium": noise(1e-4),
            "oi_usd": (noise(1).abs() + 1) * 1e8, "age_days": pd.DataFrame(400.0, idx, cols)}


def test_market_features_are_causal():
    p = _panel()
    liquid = pd.DataFrame(True, p["close"].index, p["close"].columns)
    full = F.market_features(p, liquid)
    cut = len(p["close"]) - 7 * 24 - 5
    short = F.market_features({k: v.iloc[:cut] for k, v in p.items()}, liquid.iloc[:cut])
    assert set(full) == {"breadth_7d", "mean_funding_1d", "dispersion_1d", "mean_premium_1d", "oi_change_3d_mkt",
                         "alt_vs_btc_7d", "btc_vol_ratio", "weekend_hold"}
    for k in full:
        a, b = full[k].iloc[:cut].to_numpy(dtype=float), short[k].to_numpy(dtype=float)
        assert np.allclose(a, b, equal_nan=True), k
        b = k in F.BINARY_FEATURES
        sa, sb = F._signal(full[k], b).iloc[:cut].to_numpy(dtype=float), F._signal(short[k], b).to_numpy(dtype=float)
        assert np.allclose(sa, sb, equal_nan=True), k
    assert set(F._signal(full["weekend_hold"], True).dropna().unique()) == {-1.0, 1.0}
    # a continuous feature with only two distinct values so far is still judged against its median, not as 0 / 1
    two = pd.Series(np.where(np.arange(len(full["breadth_7d"])) % 2, 0.4, 0.6), full["breadth_7d"].index)
    assert set(F._signal(two).dropna().unique()) <= {-1.0, 0.0, 1.0} and F._signal(two).iloc[-1] != 2 * 0.6 - 1
    # breadth is NaN until the 7-day mean exists (not 0), weekend_hold marks Fri-Sun closes
    assert full["breadth_7d"].iloc[:24].isna().all()
    wk = full["weekend_hold"]
    assert set(wk.unique()) == {0.0, 1.0}
    assert (wk == 1.0).equals(pd.Series((p["close"].index + pd.Timedelta(hours=1)).day_of_week >= 4, wk.index))


def test_timing_periods_planted_signal_costs_and_funding():
    """BTC's next-day move from the decision close's next-bar entry is +-1 % with the sign of the signal: follow earns
    100 bps a period minus 2 bps on each sign change; funding is paid by the position."""
    n_days = 40
    rng = np.random.default_rng(7)
    d = rng.choice([-1.0, 1.0], n_days + 2)
    idx = pd.date_range(pd.Timestamp(T0, unit="ms", tz="UTC"), periods=n_days * 24, freq="h")
    t = np.arange(len(idx))
    k, j = t // 24, t % 24
    level = np.concatenate([[0.0], np.cumsum(0.01 * d)])
    close = pd.DataFrame({"BTC": np.exp(level[k] + 0.01 * d[k] * j / 24)}, idx)
    first = close.copy()                            # entry = first minute of the next bar = that bar's level here
    sig = pd.Series(d[(t + 1) // 24], idx)          # the bar closing at day k's 00:00 knows d_k
    lo, hi = T0, int(idx[-1].timestamp() * 1000) + HOUR    # the data ends with the last bar
    zero = pd.DataFrame(0.0, idx, ["BTC"])
    p = F.timing_periods(sig, "BTC", first, close, [1440], lo, hi, {"BTC": 4.0}, zero)
    assert len(p) > 30 and p["active"].all()
    assert np.allclose(p["gross"], 100.0)
    s = d[1:1 + len(p)]
    turn = np.abs(s - np.concatenate([[0.0], s[:-1]]))
    assert np.allclose(p["cost"], 2.0 * turn) and np.allclose(p["turnover"], turn)
    assert np.allclose(p["long"] + p["short"], p["gross"])
    tab = cross.summarize(p).set_index("side")
    assert tab.loc["follow", "mean_net"] > 90 and tab.loc["fade", "mean_net"] < -100
    assert tab.loc["follow", "t_day"] > 10
    # funding: 1 bp per hour paid by longs -> -24 bps for a long period, +24 for a short one
    fund = pd.DataFrame(1e-4, idx, ["BTC"])
    pf = F.timing_periods(sig, "BTC", first, close, [1440], lo, hi, {"BTC": 4.0}, fund)
    assert np.allclose(pf["funding"], -24.0 * s) and np.allclose(pf["gross"], 100.0 - 24.0 * s)
    # a flat signal is inactive and costs nothing
    p0 = F.timing_periods(sig * 0, "BTC", first, close, [1440], lo, hi, {"BTC": 4.0}, zero)
    assert not p0["active"].any() and (p0["cost"] == 0).all()
    assert cross.summarize(p0).empty
    # going flat pays the exit (2026-12-17: summarize used to drop that row with the inactive ones)
    flat = sig.copy()
    flat.iloc[10 * 24:15 * 24] = 0.0
    pf2 = F.timing_periods(flat, "BTC", first, close, [1440], lo, hi, {"BTC": 4.0}, zero)
    exits = pf2[~pf2["active"] & (pf2["turnover"] > 0)]
    assert len(exits) == 1 and exits["cost"].iloc[0] == pytest.approx(2.0)
    t2 = cross.summarize(pf2).set_index("side")
    kept = pf2[pf2["active"] | (pf2["turnover"] > 0)]
    assert t2.loc["follow", "events"] == len(kept) == int(pf2["active"].sum()) + 1
    assert t2.loc["follow", "mean_net"] == pytest.approx(float((kept["gross"] - kept["cost"]).mean()))


def test_runtime_factors_use_only_runtime_fields():
    """The HL factor watch follows RUNTIME_FACTORS on panels rebuilt from MarketData (ml.panel_from_md): every one
    must be computable with the research-only fields missing."""
    from botterter.discovery.ml import DEFAULT_FEATURES, RUNTIME_FIELDS

    assert set(DEFAULT_FEATURES) <= set(F.RUNTIME_FACTORS) <= set(F.FACTORS)
    p = {k: v for k, v in _panel(n_days=40).items() if k in RUNTIME_FIELDS}
    nan = p["close"] * np.nan
    for f in ("ls_accounts", "top_ls_accounts", "kimchi", "korea_share_24h", "taker_buy_quote_volume", "trades"):
        p[f] = nan
    for name in F.RUNTIME_FACTORS:
        s = F.FACTORS[name][2](p)
        assert s.iloc[-1].notna().sum() > 20, name
    for name in set(F.FACTORS) - set(F.RUNTIME_FACTORS):
        assert F.FACTORS[name][2](p).iloc[-1].notna().sum() == 0, name
    assert set(F.CONDITIONERS.values()) <= set(F.RUNTIME_FACTORS)
