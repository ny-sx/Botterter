"""Survey follow-ups (2026-12-16): lifecycle (#6), portfolio layer (#7), TCA (#8), venue safety (#9), builder fills (#4)."""
from __future__ import annotations

import io
import time

import numpy as np
import pandas as pd
import pytest

from botterter.ops import live_monitor as LM
from botterter.ops import venue_watch as VW


# ------------------------------------------------------------------------------------------------ #6 lifecycle
def test_expected_hourly_haircut_halves_the_mean_only():
    oos = {"total_return": 0.2, "bars": 24 * 100, "ann_vol": 0.3}
    full, half = LM.expected_hourly(oos), LM.expected_hourly(oos, 0.5)
    assert half[0] == pytest.approx(full[0] / 2) and half[1] == pytest.approx(full[1])


def test_cusum_alarms_on_a_persistent_shortfall_but_not_on_noise():
    rng = np.random.default_rng(0)
    s = 0.0
    for r in rng.normal(0.001, 0.01, 200):                   # performing as expected
        s = LM.cusum_update(s, r, 0.001, 0.01, 0.5)
    assert s < 5
    s = 0.0
    for r in rng.normal(-0.01, 0.01, 30):                    # one daily sd below expectation, every day
        s = LM.cusum_update(s, r, 0.001, 0.01, 0.5)
    assert s > 5


def test_decide_uses_an_explicit_breach_flag():
    cfg = LM.MonitorConfig()
    st = {"warn_since": None}
    assert LM.decide(+3.0, 100, st, cfg, 0.0, below=True) == "shrink"
    assert LM.decide(-3.0, 100, st, cfg, 0.0, below=False) == "ok"
    assert LM.decide(-3.0, 100, st, cfg, 0.0) == "shrink"     # z rule when no flag


def test_monitor_cusum_advances_once_per_complete_day(tmp_path):
    class RT:
        monitor = None

    mon = LM.LiveMonitor(RT(), LM.MonitorConfig(), tmp_path / "m.json")
    s = {}
    exp = (0.0001, 0.002)                                     # hourly mean / sd
    t0 = 1_000_000.0
    assert mon.update_cusum(s, 0.0, 100.0, t0, exp) == 0.0
    v = mon.update_cusum(s, -0.5, 100.0, t0 + 3600, exp)      # less than a day: unchanged
    assert v == 0.0 and s["cusum_t"] == t0
    v = mon.update_cusum(s, -5.0, 100.0, t0 + 2 * 86400 + 10, exp)    # two days of -2.5 % each
    assert v > 0 and s["cusum_t"] == t0 + 2 * 86400 and s["cusum_pnl"] == -5.0


def test_hibernating_lists_only_recent_monitor_retirements(tmp_path):
    from botterter.config import Settings
    from botterter.ops.signals import hibernating
    from botterter.pipeline.registry import Registry

    reg = Registry(tmp_path / "r.sqlite")
    now = time.time()
    for name, actor, age, why in (("a", "monitor", 5, "x"), ("b", "human", 5, "x"), ("c", "monitor", 400, "x"),
                                  ("d", "monitor", 5, "retired on discord by 42")):   # a human decision is final
        reg.db.execute("insert into strategies (name, family, path, status, params_json, created, updated, last_report) "
                       "values (?,?,?,?,?,?,?,?)", (name, "other", f"strategies/{name}.py", "retired", "{}", now, now, ""))
        reg.db.execute("insert into transitions (name, ts, from_status, to_status, actor, reason) values (?,?,?,?,?,?)",
                       (name, now - age * 86400, "live", "retired", actor, why))
    reg.db.commit()
    s = Settings(raw={"paper": {"hibernate_days": 180}}, root=tmp_path)
    assert set(hibernating(s, reg, now)) == {"a"}
    assert hibernating(Settings(raw={"paper": {"hibernate_days": 0}}, root=tmp_path), reg, now) == {}


# ------------------------------------------------------------------------------------------------ #7 portfolio
def test_portfolio_factors_inverse_vol_clipped_and_cluster_shared():
    rng = np.random.default_rng(1)
    base = rng.normal(0, 0.01, 60)
    rets = {"calm": list(rng.normal(0, 0.005, 60)), "wild": list(rng.normal(0, 0.03, 60)),
            "twin1": list(base), "twin2": list(base + rng.normal(0, 0.0005, 60))}
    cfg = LM.MonitorConfig(portfolio_enabled=True)
    f = LM.portfolio_factors(rets, cfg)
    assert f["calm"] > f["wild"]
    assert all(cfg.portfolio_min <= v <= cfg.portfolio_max for v in f.values())
    assert f["twin1"] < LM.portfolio_factors({k: rets[k] for k in ("calm", "wild", "twin1")}, cfg)["twin1"] + 1e-9


def test_portfolio_factor_applies_only_when_enabled(tmp_path):
    class RT:
        monitor = None

    off = LM.LiveMonitor(RT(), LM.MonitorConfig(), tmp_path / "a.json")
    off.state = {"_portfolio": {"factors": {"x": 0.6}}, "x": {"mult": 0.5}}
    assert off.multiplier("x") == 0.5
    on = LM.LiveMonitor(RT(), LM.MonitorConfig(portfolio_enabled=True), tmp_path / "b.json")
    on.state = {"_portfolio": {"factors": {"x": 0.6}}, "x": {"mult": 0.5}}
    assert on.multiplier("x") == pytest.approx(0.3)


# ------------------------------------------------------------------------------------------------ #9 venue safety
def test_agent_expiry_alarm():
    now = 1_800_000_000_000
    ag = [{"address": "0xAbC", "name": "bot", "validUntil": now + 5 * 86_400_000}]
    assert VW.agent_expiry_problems(ag, "0xabc", now, 14)
    assert not VW.agent_expiry_problems(ag, "0xabc", now, 3)
    assert "not among" in VW.agent_expiry_problems([], "0xabc", now, 14)[0]


def test_venue_changes_report_each_change_once():
    uni = [{"name": "AAA", "maxLeverage": 10, "isDelisted": False}, {"name": "BBB", "maxLeverage": 5}]
    m, seen = VW.venue_changes(uni, {"AAA", "BBB"}, {}, set())
    assert m == []
    uni2 = [{"name": "AAA", "maxLeverage": 5, "isDelisted": True}, {"name": "BBB", "maxLeverage": 5}]
    m, seen = VW.venue_changes(uni2, {"AAA", "BBB"}, seen, {"BBB"})
    assert any("DELISTED" in x for x in m) and any("leverage cut" in x for x in m) and any("cap" in x for x in m)
    m, _ = VW.venue_changes(uni2, {"AAA", "BBB"}, seen, {"BBB"})
    assert m == []


def test_stop_limit_option_reaches_the_order_type():
    from botterter.ops.live import HyperliquidClient

    sent = {}
    c = HyperliquidClient.__new__(HyperliquidClient)
    c._post = lambda coin, size, px, ot, ro: sent.update(ot=ot) or None
    c.stop("BTC", -1, 100.0, 99.0)
    assert sent["ot"]["trigger"]["isMarket"] is True
    c.stop("BTC", -1, 100.0, 99.0, is_market=False)
    assert sent["ot"]["trigger"]["isMarket"] is False


# ------------------------------------------------------------------------------------------------ #8 TCA
def test_tca_compares_measured_one_way_cost_with_the_model():
    from botterter.ops.tca import summarize

    f = pd.DataFrame({"ts": [1, 2], "strategy": ["s", "s"], "symbol": ["BTC", "BTC"], "qty": [1, -1],
                      "px": [100, 100], "mid": [100, 100], "fee": [0.045, 0.045], "slip_bps": [2.0, 4.0],
                      "notional": [100.0, 100.0]})
    t = summarize(f, {"BTC": 20.0})
    r = t.iloc[0]
    assert r["slip_bps"] == pytest.approx(3.0) and r["fee_bps"] == pytest.approx(4.5)
    assert r["model_one_way_bps"] == 10.0 and r["ratio"] == pytest.approx(0.75)


# ------------------------------------------------------------------------------------------------ #4 builder fills
def test_builder_fills_url_and_parse():
    import lz4.frame

    from botterter.data import builder_fills as bf

    assert bf.url("0x" + "AB" * 20, "20250101").endswith("/0x" + "ab" * 20 + "/20250101.csv.lz4")
    with pytest.raises(ValueError):
        bf.url("0x123", "20250101")
    csv = "time,user,coin,side,px,sz,builder_fee\n1735689600123,0xu,BTC,B,95000.5,0.01,0.1\n"
    df = bf.parse(lz4.frame.compress(csv.encode()), "2025-01-01", "app")
    assert df.loc[0, "ts"] == 1735689600123 and df.loc[0, "px"] == pytest.approx(95000.5)
    assert df.loc[0, "builder"] == "app"
    iso = ("time,user,coin,side,px,sz\n2026-12-14T00:00:03Z,0xu,BTC,Ask,47566.0,0.1\n"
           "2026-12-14T01:00:00Z,0xu,SOL,Bid,57.4,1\n")
    di = bf.parse(lz4.frame.compress(iso.encode()), "2026-12-14", "app")
    assert list(di["ts"]) == [1797206403000, 1797210000000]
    nod = bf.parse(lz4.frame.compress(b"coin,px\nETH,1\n"), "2025-01-01", "app")
    assert nod.loc[0, "ts"] == int(pd.Timestamp("2025-01-01", tz="UTC").value // 1_000_000)


def test_builder_fills_view_uses_the_research_holdout_not_the_bulk_year(tmp_path, monkeypatch):
    from botterter.data import query

    d = tmp_path / "builder_fills" / "builder=x"
    d.mkdir(parents=True)
    now = int(time.time() * 1000)
    pd.DataFrame({"ts": [now - 200 * 86_400_000, now - 10 * 86_400_000], "coin": ["BTC", "ETH"]}).to_parquet(d / "a.parquet")
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", str(now - 45 * 86_400_000))
    monkeypatch.setattr(query, "bulk_cutoff_ms", lambda: now - 365 * 86_400_000)
    assert query.connect(tmp_path).execute("select count(*) from builder_fills").fetchone()[0] == 1
    assert query.connect(tmp_path, respect_cutoff=False).execute("select count(*) from builder_fills").fetchone()[0] == 2
