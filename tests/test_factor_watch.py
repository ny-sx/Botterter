"""HL factor watch (discovery/factor_watch.py) and paper leads (discovery/hl_leads.py), 2026-12-17."""
import time
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from botterter.discovery import factor_watch as FW
from botterter.discovery import hl_leads as HL
from botterter.pipeline.registry import Registry

H = 3_600_000


def _rows():
    base = {"mean_net": 5.0, "sharpe": 1.0, "net_sd": 100.0, "t_day": 1.0, "candidate": False}
    return [{**base, "factor": "mom_1d", "horizon": 1440, "side": "follow", "candidate": True},
            {**base, "factor": "mom_1d", "horizon": 1440, "side": "fade"},
            {**base, "factor": "mom_1d", "horizon": 4320, "side": "follow", "t_day": 2.5},
            {**base, "factor": "mom_1d", "horizon": 4320, "side": "fade"},
            {**base, "factor": "mom_1d", "horizon": 10080, "side": "follow"},           # horizon not watched
            {**base, "factor": "retail_contrarian", "horizon": 1440, "side": "follow"},  # not a runtime field
            {**base, "factor": "mom_3d", "horizon": 1440, "side": "follow", "net_sd": None}]   # SD from the Sharpe


def test_register_weights_and_scale():
    st = {}
    now = int(pd.Timestamp("2026-08-01", tz="UTC").value // 1_000_000)
    assert FW.register(st, _rows(), now, FW.DEFAULTS) == 5
    t = st["tests"]
    assert set(t) == {"mom_1d|1440|follow", "mom_1d|1440|fade", "mom_1d|4320|follow", "mom_1d|4320|fade",
                      "mom_3d|1440|follow"}
    assert t["mom_1d|1440|follow"]["w"] == 20 and t["mom_1d|4320|follow"]["w"] == 5 and t["mom_1d|1440|fade"]["w"] == 1
    assert t["mom_3d|1440|follow"]["sd"] == pytest.approx(5.0 * 365 ** 0.5)
    assert t["mom_1d|1440|follow"]["start_ms"] == now
    assert FW.register(st, _rows(), now + 86_400_000, FW.DEFAULTS) == 0          # registered once
    assert FW.prior_weight({"q": 0.01}) == 20 and FW.prior_weight({"q": 0.1}) == 5 and FW.prior_weight({"q": 0.5}) == 1


def _panel(drift: bool, days: int = 100, n: int = 40, seed: int = 1):
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-06-01", periods=days * 24, freq="1h", tz="UTC")
    coins = [f"C{i}" for i in range(n)]
    mu = (np.where(np.arange(n) % 2 == 0, 1.0, -1.0) * 0.0005) if drift else np.zeros(n)
    lr = rng.normal(0, 0.002, (len(idx), n)) + mu
    close = pd.DataFrame(100 * np.exp(np.cumsum(lr, axis=0)), index=idx, columns=coins)
    panel = {"close": close, "quote_volume": pd.DataFrame(1e7, index=idx, columns=coins),
             "age_days": pd.DataFrame(100.0, index=idx, columns=coins)}
    nmin = pd.DataFrame(60.0, index=idx, columns=coins)
    return panel, close, nmin, pd.DataFrame(0.0, index=idx, columns=coins), {c: 10.0 for c in coins}


def _watch(drift: bool):
    panel, first, nmin, fpaid, cost = _panel(drift)
    st = {}
    start = int(panel["close"].index[60 * 24].value // 1_000_000)
    rows = [r for r in _rows() if r["factor"] == "mom_1d" and r["horizon"] != 10080]
    rows = [{**r, "candidate": False, "t_day": 0.0} for r in rows]                # equal weights
    FW.register(st, rows, start, FW.DEFAULTS)
    return st, FW.evaluate(panel, first, nmin, fpaid, cost, st, "2026-09-08", FW.DEFAULTS), start


def test_planted_edge_alarms_after_registration_only():
    st, alarms, start = _watch(drift=True)
    ids = {a["id"] for a in alarms}
    assert "mom_1d|1440|follow" in ids and "mom_1d|1440|fade" not in ids
    a = next(a for a in alarms if a["id"] == "mom_1d|1440|follow")
    assert a["mean_bps"] > 0 and a["r"] >= a["a"] and a["n"] <= 40             # only the ~40 days after start
    assert st["stats"]["mom_1d|1440|follow"]["alarm"] == "2026-09-08"
    assert "mom_1d|1440|fade" not in st["stats"]                                # never alarmed: nothing stored
    # no re-alarm within REALARM_DAYS
    panel, first, nmin, fpaid, cost = _panel(True)
    assert FW.evaluate(panel, first, nmin, fpaid, cost, st, "2026-09-09", FW.DEFAULTS) == []


def test_no_edge_no_alarm():
    st, alarms, _ = _watch(drift=False)
    assert alarms == [] and st.get("stats", {}) == {}


def test_lead_weights_rebalance_on_the_horizon_and_are_causal(monkeypatch):
    panel, close, *_ = _panel(True, days=12)
    monkeypatch.setattr("botterter.discovery.ml.panel_from_md", lambda md, *a, **k: panel)
    md = SimpleNamespace(close=close, index=close.index)
    w = HL.lead_weights(md, "mom_1d", 1440, "follow")
    assert list(w.index) == list(close.index) and np.allclose(w.sum(axis=1).iloc[-1], 0.0)
    assert w.clip(lower=0).sum(axis=1).iloc[-1] == pytest.approx(0.5)
    changes = w.diff().abs().sum(axis=1)
    moved = close.index[changes > 1e-12]
    assert all(((t.value // 1_000_000) + H) % 86_400_000 == 0 for t in moved)   # only at daily closes
    cut = close.index[200]
    part = {k: v.loc[:cut] for k, v in panel.items()}
    monkeypatch.setattr("botterter.discovery.ml.panel_from_md", lambda md, *a, **k: part)
    w2 = HL.lead_weights(SimpleNamespace(close=close.loc[:cut], index=close.loc[:cut].index), "mom_1d", 1440, "follow")
    pd.testing.assert_frame_equal(w.loc[:cut], w2)


def _alarm(**kw):
    return {"id": "mom_1d|1440|follow", "factor": "mom_1d", "horizon": 1440, "side": "follow", "n": 30,
            "mean_bps": 42.0, "r": 500.0, "a": 200.0, "since": "2026-08-01", **kw}


def test_lead_created_once_paper_only_and_refused_by_the_gate(tmp_path):
    from botterter.backtest.gate import FAMILIES

    reg = Registry(tmp_path / "r.sqlite")
    name = HL.create(_alarm(), {"max_active_leads": 2}, tmp_path, reg)
    assert name == "lead_mom_1d_1d_follow" and reg.get(name)["status"] == "paper"
    assert reg.get(name)["family"] == "hl_lead" and "hl_lead" not in FAMILIES
    src = (tmp_path / "strategies" / f"{name}.py").read_text(encoding="utf-8")
    ns: dict = {}
    exec(compile(src, "lead", "exec"), ns)
    assert ns["Lead"].NAME == name and ns["Lead"].FAMILY == "hl_lead" and ns["Lead"].HORIZON_MIN == 1440
    assert HL.create(_alarm(), {"max_active_leads": 2}, tmp_path, reg) is None            # one lead per test
    assert HL.create(_alarm(side="fade"), {"max_active_leads": 2}, tmp_path, reg) == "lead_mom_1d_1d_fade"
    assert HL.create(_alarm(horizon=4320), {"max_active_leads": 2}, tmp_path, reg) is None  # slots full


def test_lead_lifecycle_qualifies_once_retires_stale_and_never_hibernates(tmp_path):
    from botterter.config import Settings
    from botterter.ops.signals import hibernating

    reg = Registry(tmp_path / "r.sqlite")
    good = HL.create(_alarm(), {}, tmp_path, reg)
    bad = HL.create(_alarm(side="fade"), {}, tmp_path, reg)
    rng = np.random.default_rng(0)
    stats = {good: {"days": 20, "daily_log_returns": list(0.01 + rng.normal(0, 0.001, 20))},
             bad: {"days": 61, "daily_log_returns": list(rng.normal(0, 0.01, 61))}}
    told: dict = {}
    cfg = {**FW.DEFAULTS}
    msgs = HL.lead_messages(stats.get, reg, told, cfg)
    assert any("基準を満たしました" in m and good in m for m in msgs) and good in told
    assert any("終了しました" in m and bad in m for m in msgs) and reg.get(bad)["status"] == "retired"
    assert HL.lead_messages(stats.get, reg, told, cfg) == []                    # told once
    stats[good]["days"] = 70                                                    # qualified: kept until 3 x 60 days
    assert HL.lead_messages(stats.get, reg, told, cfg) == [] and reg.get(good)["status"] == "paper"
    s = Settings(raw={"paper": {"hibernate_days": 180}}, root=tmp_path)
    assert hibernating(s, reg, time.time()) == {}                               # leads never hibernate


def test_run_end_to_end_posts_event_report_and_lead(tmp_path, monkeypatch):
    import json
    from datetime import datetime, timezone

    from botterter.config import Settings

    panel, first, nmin, fpaid, cost = _panel(True)
    (tmp_path / "state" / "discovery").mkdir(parents=True)
    rows = [{**r, "candidate": False, "t_day": 0.0} for r in _rows() if r["factor"] == "mom_1d" and r["horizon"] != 10080]
    (tmp_path / "state" / "discovery" / "factors.json").write_text(json.dumps({"rows": rows}), encoding="utf-8")
    upto = [pd.Timestamp("2026-07-31", tz="UTC")]                   # the data a run at that moment has
    monkeypatch.setattr(FW, "hl_panel", lambda md, data_dir=None: tuple(
        {k: v.loc[:upto[0]] for k, v in x.items()} if isinstance(x, dict) else x.loc[:upto[0]]
        for x in (panel, first, nmin, fpaid)))
    s = Settings(raw={"data_dir": "data", "discovery": {"factor_watch": {"max_active_leads": 1}}}, root=tmp_path)
    reg = Registry(tmp_path / "r.sqlite")
    kw = dict(root=tmp_path, md=object(), state_path=tmp_path / "fw.json", events_path=tmp_path / "ev.jsonl", reg=reg,
              cost=cost)
    first_run = FW.run(s, now=datetime(2026, 7, 31, tzinfo=timezone.utc), **kw)       # registers the tests
    assert first_run["added"] == 4 and first_run["alarms"] == 0
    upto[0] = pd.Timestamp("2026-09-08", tz="UTC")
    out = FW.run(s, now=datetime(2026, 9, 8, tzinfo=timezone.utc), **kw)
    assert out["alarms"] >= 1 and out["papered"] == ["lead_mom_1d_1d_follow"]
    ev = [json.loads(x) for x in (tmp_path / "ev.jsonl").read_text(encoding="utf-8").splitlines()]
    assert ev and "mom_1d" in ev[0]["text"] and "paper に入れました" in ev[0]["text"]
    rep = (tmp_path / "reports" / "factor_leads.md").read_text(encoding="utf-8")
    assert "| mom_1d | 1d | follow |" in rep and "never edit or gate" in rep
    assert FW.run(Settings(raw={"discovery": {"factor_watch": {"enabled": False}}}, root=tmp_path), **kw) == \
        {"enabled": False}
