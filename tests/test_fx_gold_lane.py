"""GOLD EA lane (2026-12-20) around the gate: the forward host and its evaluation, approvals and the live build,
the human's Discord comments, routing, the `--domain gold` research wiring, protection, reports, the bridge's deals."""
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from gold_helpers import ROOT, FakeLauncher, gold_cfg, make_root, write_module

from botterter.fx.gold import comments as C
from botterter.fx.gold import forward as FW
from botterter.fx.gold.gate import GoldRefused
from botterter.fx.gold.mql import load_module, pin_module
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import paths


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = make_root(tmp_path)
    monkeypatch.setattr("botterter.fx.gold.settings.PROJECT_ROOT", r)       # paths() without a root -> tmp
    for k in ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_BULK_CUTOFF_MS", "BOTTERTER_GOLD_RUN"):
        monkeypatch.delenv(k, raising=False)
    return r


def _passed(root, name="gold_ema_cross", params=None, summary=None, **kw) -> tuple:
    """A module version that passed the gate (records written as the worker would)."""
    m = load_module(write_module(root, name, **kw), root)
    pin_module(m, root)
    with GoldRegistry(root=root) as reg:
        jid = reg.request_gate(m.name, m.version, m.family, len(m.grid()), None)
        s = {"params": params or m.grid()[0], "tester_slippage": 0.15, "avg_r_per_trade": 0.3, "sd_r_per_trade": 1.0,
             "oos_max_dd_r": -10.0, "unseen": {"n": 60, "r": 9.0}, **(summary or {})}
        reg.record_gate_result(jid, m.name, m.version, m.family, True, {"x": (True, "")}, s,
                               f"reports/fx_gold/gate/{m.name}_{m.version}.md")
    return m


def _fwd_cfg(tmp_path, root):
    term = tmp_path / "FWD"
    term.mkdir()
    (term / "terminal64.exe").write_text("", encoding="utf-8")
    (term / "MetaEditor64.exe").write_text("", encoding="utf-8")
    bridges = {"xm_gold_fwd": {"terminal": str(term / "terminal64.exe"), "role": "ea_host", "port": 18804}}
    return gold_cfg(tmp_path, root, gold={"forward_bridge": "xm_gold_fwd"}, bridges=bridges)


# ---------------------------------------------------------------- the host
def test_host_renders_each_version_with_its_own_class_magic_and_params(root):
    a = _passed(root)
    b = load_module(write_module(root, slow_grid=(60, 120)), root)
    assert a.name == b.name and a.version != b.version
    entries = [{"name": a.name, "version": a.version, "module": a, "params": a.grid()[1], "magic": 78001},
               {"name": b.name, "version": b.version, "module": b, "params": b.grid()[0], "magic": 78002}]
    text = FW.render_host(entries, "fwd-x", "forward", root)
    assert "{{" not in text and "#define BOTTERTER_GOLD_LIVE" not in text
    assert f"new CGoldEmaCross_{a.version}()" in text and f"new CGoldEmaCross_{b.version}()" in text
    assert '"slow", 100.0' in text and ", 78001, false))" in text and ", 78002, false))" in text
    assert f"CGoldEmaCross_{a.version}" in FW.host_module_text(a) and "class CGoldEmaCross " not in \
        FW.host_module_text(a)
    live = FW.render_host(entries, "live-x", "live", root)
    assert "#define BOTTERTER_GOLD_LIVE" in live.split("#include <Botterter/Gold/Framework.mqh>")[0]
    assert FW.build_hash(entries, root) == FW.build_hash(list(reversed(entries)), root)
    # the kill switch is also checked on a timer, without ticks (2026-12-20)
    assert "EventSetTimer(5)" in live and "g_fw.Timer();" in live and "EventKillTimer();" in live
    fw = (root / "mql5" / "Include" / "Botterter" / "Gold" / "Framework.mqh").read_text(encoding="utf-8")
    assert "void              Timer(void)" in fw and fw.count("CheckKill()") == 3 and "bool              CheckKill(void)" in fw   # Tick, Timer, Init
    with pytest.raises(ValueError):
        FW.render_host([{**entries[0], "magic": 78000}], "x", "forward", root)


def test_update_host_enters_passes_once_and_respects_the_research_lock(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root)
    fl = FakeLauncher(root, tmp_path / "common")
    paths(root).research_lock.parent.mkdir(parents=True, exist_ok=True)
    paths(root).research_lock.write_text("r", encoding="utf-8")
    assert "waits" in FW.update_host(cfg, g, root, launcher=fl)
    paths(root).research_lock.unlink()
    out = FW.update_host(cfg, g, root, launcher=fl)
    assert "1 entered" in out, out
    mq5 = tmp_path / "FWD" / "MQL5" / "Experts" / "Botterter" / "Gold" / "GoldHostFwd.mq5"
    assert mq5.exists() and mq5.with_suffix(".ex5").exists()
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "forward"
        ev = [e for e in reg.forward_events() if e["event"] == "entered"]
        assert len(ev) == 1 and json.loads(ev[0]["detail_json"])["magic"] == 78001
    assert "up to date" in FW.update_host(cfg, g, root, launcher=fl)
    st = json.loads(FW.host_state_path(root).read_text(encoding="utf-8"))
    assert st["modules"][0]["magic"] == 78001 and st["build_id"].startswith("fwd-")


def test_the_host_holds_at_most_max_modules(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    g["forward"]["max_modules"] = 1
    _passed(root, "gold_one_aa")
    second = _passed(root, "gold_two_bb")
    FW.update_host(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    with GoldRegistry(root=root) as reg:
        assert reg.status(second.name, second.version) == "waiting"


# ---------------------------------------------------------------- evaluation
class FakeBridge:
    def __init__(self, deals):
        self.d = deals
        self.calls = 0

    def deals(self, f, t, mn=None, mx=None):
        self.calls += 1
        return [x for x in self.d if f <= x["time"] <= t and (mn is None or x["magic"] >= mn)
                and (mx is None or x["magic"] <= mx)]


def _srv_s(d: date, h: int = 12) -> int:
    return int(datetime(d.year, d.month, d.day, h, tzinfo=timezone.utc).timestamp())


def _forward_data(start: date, days: int, magic: int, r_mean: float, seed: int = 0, slip: float = 0.15):
    rng = np.random.default_rng(seed)
    deals, rows, d = [], [], start
    n = 0
    while n < days:
        d += timedelta(days=1)
        if d.weekday() >= 5:
            continue
        n += 1
        for k in range(3):
            r = float(rng.normal(r_mean, 1.0))
            t = _srv_s(d, 9 + 3 * k)
            deals.append({"ticket": len(deals), "position_id": len(deals), "time": t - 600, "entry": 0, "magic": magic,
                          "profit": 0.0, "commission": 0.0, "swap": 0.0, "fee": 0.0, "volume": 0.1, "price": 2000.0})
            deals.append({"ticket": len(deals), "position_id": len(deals), "time": t, "entry": 1, "magic": magic,
                          "profit": r * 1000.0, "commission": 0.0, "swap": 0.0, "fee": 0.0, "volume": 0.1,
                          "price": 2001.0})
            ct = datetime.fromtimestamp(t, tz=timezone.utc).replace(tzinfo=None)
            rows.append({"run_id": "fwd-abc", "magic": magic, "side": "buy", "signal_bid": 2000.0, "signal_ask": 2000.3,
                         "open_price": 2000.15 + slip, "close_time": pd.Timestamp(ct), "r": r, "net": r * 1000.0,
                         "risk_money": 1000.0, "lots": 0.1, "conviction": 1.0})
    return deals, pd.DataFrame(rows)


def _enter(root, m, ts):
    with GoldRegistry(root=root) as reg:
        magic = reg.slot(m.name, m.version)
        reg.db.execute("insert into forward_events (ts, name, version, event, detail_json) values (?, ?, ?, ?, ?)",
                       (ts, m.name, m.version, "entered", json.dumps({"magic": magic})))
        reg.db.commit()
    return magic


def test_a_strong_forward_raises_one_alarm(tmp_path, root, monkeypatch):
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root)
    start = date(2026, 9, 1)
    magic = _enter(root, m, _srv_s(start, 6) - 3 * 3600)
    deals, trades = _forward_data(start, 40, magic, 0.6)
    monkeypatch.setattr(FW, "host_trades", lambda g: trades)
    now = _srv_s(start + timedelta(days=70), 12)
    out = FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=now)
    assert any("alarm" in x for x in out), out
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "candidate"
    assert FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=now) == []          # once a day
    FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=now, force=True)
    with GoldRegistry(root=root) as reg:
        assert sum(e["event"] == "alarm" for e in reg.forward_events()) == 1
    rep = (root / "reports" / "fx_gold" / "forward.md").read_text(encoding="utf-8")
    assert m.name in rep and "net" not in rep.lower().split("候補の条件")[0]


def test_costs_far_above_the_tester_block_the_alarm(tmp_path, root, monkeypatch):
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root)
    start = date(2026, 9, 1)
    magic = _enter(root, m, _srv_s(start, 6) - 3 * 3600)
    deals, trades = _forward_data(start, 40, magic, 0.6, slip=1.0)
    monkeypatch.setattr(FW, "host_trades", lambda g: trades)
    out = FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=_srv_s(start + timedelta(days=70)))
    assert not any("alarm" in x for x in out)
    st = json.loads(FW.forward_state_path(root).read_text(encoding="utf-8"))
    assert st["rows"][0]["cost_ratio"] > 1.5


def test_a_forward_far_below_its_backtest_is_removed(tmp_path, root, monkeypatch):
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root)
    start = date(2026, 9, 1)
    magic = _enter(root, m, _srv_s(start, 6) - 3 * 3600)
    deals, trades = _forward_data(start, 30, magic, -0.5, seed=3)
    monkeypatch.setattr(FW, "host_trades", lambda g: trades)
    out = FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=_srv_s(start + timedelta(days=50)))
    assert any("removed" in x for x in out), out
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "removed"


def test_the_forward_confirms_the_gate_in_weeks_without_an_e_value_proof(tmp_path, root, monkeypatch):
    """(human decision 2026-12-22) a modest edge like the backtest's becomes a candidate after ~4 weeks and 30 closes
    although its e-value is far from 20."""
    cfg, g = _fwd_cfg(tmp_path, root)
    assert (g["forward"]["min_days"], g["forward"]["min_trades"], g["forward"]["confirm_e_short_max"]) == (20, 30, 5)
    m = _passed(root, summary={"avg_r_per_trade": 0.1, "oos_max_dd_r": -15.0, "unseen": {"n": 60, "r": 20.0},
                               "old_years": {"hidden": {"t": 1.2}}})
    start = date(2026, 9, 1)
    magic = _enter(root, m, _srv_s(start, 6) - 3 * 3600)
    deals, trades = _forward_data(start, 15, magic, 0.1, seed=1)
    monkeypatch.setattr(FW, "host_trades", lambda g: trades)
    out = FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=_srv_s(start + timedelta(days=25)))
    assert not any("alarm" in x for x in out)                                   # 15 business days < 20
    deals, trades = _forward_data(start, 22, magic, 0.1, seed=1)
    monkeypatch.setattr(FW, "host_trades", lambda g: trades)
    out = FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=_srv_s(start + timedelta(days=40)),
                              force=True)
    assert any("alarm" in x for x in out), out
    row = json.loads(FW.forward_state_path(root).read_text(encoding="utf-8"))["rows"][0]
    assert row["e_edge"] < 20 and row["closes"] >= 30
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "candidate"


def test_the_confirmation_needs_cost_drawdown_and_no_shortfall():
    from botterter.fx.gold.settings import _DEFAULTS

    g = {"forward": dict(_DEFAULTS["forward"])}
    ok = {"removed": False, "status": "forward", "gate_dd_r": -10.0, "dd_r": -3.0, "e_short": 1.0, "days": 20,
          "closes": 30, "cost_ratio": 1.0, "r": 4.0, "calendar_days": 28, "live_closes": 30, "live_r": 4.0,
          "unseen_t": 1.5, "need_t": 1.5}
    assert FW.decide(ok, g)[0] == "alarm"
    for change in ({"days": 19}, {"closes": 29}, {"cost_ratio": 1.6}, {"cost_ratio": None}, {"dd_r": -11.0},
                   {"e_short": 5.0}, {"live_closes": 29}, {"live_r": 0.0}, {"unseen_t": 1.49}, {"unseen_t": None},
                   {"r": 0.0, "days": 19}, {"r": -2.0, "days": 19}):
        assert FW.decide({**ok, **change}, g) == (None, ""), change
    assert FW.decide({**ok, "gate_dd_r": None}, g)[0] == "alarm"
    assert FW.decide({**ok, "dd_r": -21.0}, g)[0] == "removed"                  # 2 x the gate's: removed
    assert FW.decide({**ok, "status": "candidate"}, g) == (None, "")             # one alarm per version


@pytest.mark.parametrize("recorded, shown", [
    ("drawdown -30.0 R beyond 2 x the gate's -9.2 R", "下落 -30.0 R が、ゲートの -9.2 R の 2 倍を超えました"),
    ("e(far below the backtest) 21.3 >= 20", "バックテストを大きく下回っています"),
    ("21 days, 33 closes, e 22.1, e-BH at 0.1, cost 1.05 x the tester's",
     "21 営業日・決済 33 回。取引コストはバックテストの 1.05 倍"),
    ("21 days, 33 closes, +2.0 R, cost 1.05 x the tester's, drawdown -3.1 R (gate -9.2 R), e(far below) 0.4",
     "21 営業日・決済 33 回・+2.0 R。取引コストはバックテストの 1.05 倍、下落 -3.1 R（ゲートでは -9.2 R）"),
    ("標準・取引が少ない戦略: 40 days, 12 closes, +4.0 R, cost 1.00 x the tester's, drawdown -0.0 R (gate +nan R), "
     "e(far below) 1.0", "標準・取引が少ない戦略: 40 営業日・決済 12 回・+4.0 R。取引コストはバックテストの 1.00 倍、下落 -0.0 R"),
    ("no live candidacy after 120 days", "120 日たっても本番候補になりませんでした"),
    ("no live candidacy after 120 days (12 of 30 trades fit the live trial, unseen t 0.80)",
     "120 日たっても本番候補になりませんでした（本番でも取れる取引 12/30 回、強さ t 0.80）"),
    ("no live candidacy after 180 days (0 of 0 trades fit the live account, unseen t n/a)",
     "180 日たっても本番候補になりませんでした（本番でも取れる取引 0/0 回、強さ t は未計算）"),
    ("forward net -0.5 R <= 0 after 20 business days (31 closes; early removal after 20)",
     "20 営業日たっても R が 0 以下でした（-0.5 R、決済 31 回）"),
    ("every slot is taken, and forward net +0.0 R <= 0 after 40 business days (31 closes; early removal after 20)",
     "枠が満員で、40 営業日たっても R が 0 以下でした（+0.0 R、決済 31 回）"),
    ("declined by a human on Discord", "見送りと答えました"),
    ("[independent reviewer 20261225-040000] 未来の足を見ている; コストが足りない",
     "独立レビューで却下されました: 未来の足を見ている; コストが足りない"),
    ("[independent reviewer 20261225-040000] ", "独立レビューで却下されました"),
    ("人間の判断で `gold_b` v1 に入れ替えます", "人間の判断で `gold_b` v1 に入れ替えます"), ("", ""), (None, None)])
def test_an_old_record_says_its_reason_in_japanese(recorded, shown):
    """The records of the forward lane are kept as they were written: in English until 2026-12-25."""
    assert FW.reason_ja(recorded) == shown
    assert FW.reason_ja(shown) == shown                                         # and those since then stay as they are


def test_the_reasons_of_the_forward_lane_are_those_of_the_old_records():
    from botterter.fx.gold.settings import _DEFAULTS

    g = {"forward": dict(_DEFAULTS["forward"])}
    row = {"removed": False, "status": "forward", "gate_dd_r": -9.2, "dd_r": -3.1, "e_short": 0.4, "days": 21,
           "closes": 33, "cost_ratio": 1.05, "r": 2.0, "calendar_days": 29, "live_closes": 33, "live_r": 2.0,
           "r_trades": 33, "unseen_t": 1.6, "need_t": 1.5}
    met = "標準: 21 営業日・決済 33 回・+2.0 R。取引コストはバックテストの 1.05 倍、下落 -3.1 R"
    late = {**row, "unseen_t": 0.8, "calendar_days": 120, "live_closes": 12}
    for change, want in (({}, ("alarm", met + "（ゲートでは -9.2 R）")), ({"gate_dd_r": None}, ("alarm", met)),
                         ({"dd_r": -30.0}, ("removed", "下落 -30.0 R が、ゲートの -9.2 R の 2 倍を超えました")),
                         ({"e_short": 21.3}, ("removed", "バックテストを大きく下回っています")),
                         (late, ("removed", "120 日たっても本番候補になりませんでした（本番でも取れる取引 12/33 回、強さ t 0.80）")),
                         ({**late, "unseen_t": None}, ("removed", "120 日たっても本番候補になりませんでした（本番でも取れる取引 "
                                                                  "12/33 回、強さ t は未計算）"))):
        assert FW.decide({**row, **change}, g) == want, change


def test_a_forward_version_not_positive_after_20_business_days_leaves_a_full_host():
    """(human decision 2026-12-23) early removal: own net in R <= 0 after early_remove_days business days. Since
    2026-12-25 only while every slot is taken."""
    from botterter.fx.gold.settings import _DEFAULTS

    g = {"forward": dict(_DEFAULTS["forward"])}
    assert g["forward"]["early_remove_days"] == 20
    row = {"removed": False, "status": "forward", "gate_dd_r": -10.0, "dd_r": -3.0, "e_short": 1.0, "days": 20,
           "closes": 12, "cost_ratio": 1.0, "r": -0.5, "calendar_days": 28}
    ev, why = FW.decide(row, g, full=True)
    assert ev == "removed" and why == "枠が満員で、20 営業日たっても R が 0 以下でした（-0.5 R、決済 12 回）"
    assert FW.decide(row, g) == (None, "")                                      # a slot is free: nobody waits for it
    assert FW.decide({**row, "r": 0.0}, g, full=True)[0] == "removed"
    assert FW.decide({**row, "days": 19}, g, full=True) == (None, "")           # too early
    assert FW.decide({**row, "r": 0.3}, g, full=True) == (None, "")             # positive, too few closes: waits
    assert FW.decide({**row, "status": "candidate"}, g, full=True) == (None, "")      # candidates are not removed by it
    g0 = {"forward": {**g["forward"], "early_remove_days": 0}}
    assert FW.decide(row, g0, full=True) == (None, "")                          # 0 = off


def test_early_remove_days_must_not_be_negative(tmp_path, root):
    with pytest.raises(ValueError, match="early_remove_days"):
        gold_cfg(tmp_path, root, gold={"forward": {"early_remove_days": -1}})


def test_e_bh_spans_every_forward_version():
    rows = [{"e_edge": 25.0}, {"e_edge": 1.0}, {"e_edge": 1.0}, {"e_edge": 1.0}]
    from botterter.discovery.estats import e_bh

    assert e_bh([r["e_edge"] for r in rows], 0.10) == [False, False, False, False]     # 25 < 4 / 0.1
    assert e_bh([25.0], 0.10) == [True]


# ---------------------------------------------------------------- approvals
def test_only_journaled_approvals_count(root):
    m = _passed(root)
    _enter(root, m, time.time() - 86400)
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, "alarm", {"why": "test"})
        mx = reg.max_id("approvals")
        # a row written straight into the table (not by the ops service) is not trusted
        reg.db.execute("insert into approvals (ts, name, version, decision, user_id, module_hash) values (?, ?, ?, ?, "
                       "?, ?)", (time.time(), m.name, m.version, "approve", "1", m.sha256))
        reg.db.commit()
        assert reg.status(m.name, m.version) == "candidate" and reg.approved() == []
        assert reg.delete_after("approvals", mx) == 1
    with GoldRegistry(root=root) as reg:
        reg.approve(m.name, m.version, "approve", 42, m.sha256)
        assert reg.status(m.name, m.version) == "approved" and len(reg.approved()) == 1
        assert reg.delete_after("approvals", mx) == 0          # journaled: kept
    assert (root / "secrets" / "gold_approvals.jsonl").exists()


def test_a_decline_frees_the_slot(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root)
    _enter(root, m, time.time() - 86400)
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, "alarm", {})
        reg.approve(m.name, m.version, "decline", 42, m.sha256)
        assert reg.status(m.name, m.version) == "declined"
    out = FW.evaluate_forward(cfg, g, root, bridge=FakeBridge([]), now_s=time.time(), force=True)
    assert any("declined" in x for x in out)
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "removed"
        assert json.loads(reg.forward_events(m.name, m.version)[-1]["detail_json"]) == {"reason": "見送りと答えました"}


def test_the_status_says_in_japanese_why_an_old_record_left(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root)
    _enter(root, m, time.time() - 86400)
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, "removed", {"why": "no live candidacy after 120 days"})
    text = FW.forward_status_text(cfg, g, root, bridge=_AcctBridge([]))
    gone = text.partition("日に外れた戦略")[2]
    assert "120 日たっても本番候補になりませんでした" in gone and "candidacy" not in text


# ---------------------------------------------------------------- comments
def test_comments_are_stored_once_linked_to_runs_and_answered(root):
    C.record_post(111, "20261220-010000", "daily", root)
    cid = C.ingest(500, 9, 7, "trader", "アジア時間のレンジ抜けは NY で戻されやすい", reply_to=111,
                   attachments=["reports/fx_gold/comments/att/500_0_chart.png"], root=root)
    assert cid == 1 and C.ingest(500, 9, 7, "trader", "dup", root=root) is None
    C.ingest(501, 9, 7, "trader", "ロンドンフィックス前後は？", root=root)
    md = (root / "reports" / "fx_gold" / "comments.md").read_text(encoding="utf-8")
    assert "未回答（2 件）" in md and "研究 20261220-010000 への返信" in md and "500_0_chart.png" in md
    assert C.attachment_path(500, 0, "chart.png", root).name == "500_0_chart.png"
    assert C.attachment_path(500, 1, "evil.exe", root) is None
    (root / "research" / C.ANSWERS_FILE).write_text(json.dumps({"answered": [{"id": 1, "summary": "確認した"}, 99]}),
                                                    encoding="utf-8")
    out = C.record_answers("RUN2", root)
    assert out["recorded"] == [1] and out["unknown"] == [99] and not (root / "research" / C.ANSWERS_FILE).exists()
    assert [int(r["id"]) for r in C.open_comments(root)] == [2]
    md = (root / "reports" / "fx_gold" / "comments.md").read_text(encoding="utf-8")
    assert "未回答（1 件）" in md and "回答: 研究 RUN2" in md


# ---------------------------------------------------------------- Discord
def test_gold_events_go_to_the_gold_channels_only():
    from botterter.ops.discord_bot import gold_intents, route

    full = {"alerts": 1, "daily": 2, "fx": 3, "gold": 4, "gold_strategy": 5}
    assert route({"kind": "daily", "domain": "gold"}, full) == "gold"
    assert route({"kind": "gold_candidate", "domain": "gold"}, full) == "gold"
    assert route({"kind": "strategy", "domain": "gold"}, full) == "gold_strategy"
    assert route({"kind": "alert", "domain": "gold"}, {"alerts": 1, "daily": 2}) is None
    assert route({"kind": "strategy", "domain": "gold"}, {"gold": 4}) == "gold"
    assert route({"kind": "backtest", "domain": "gold"}, {**full, "gold_backtest": 6}) == "gold_backtest"
    assert route({"kind": "backtest", "domain": "gold"}, full) is None       # no backtest channel: not posted
    assert route({"kind": "daily", "domain": "mt5"}, full) == "fx" and route({"kind": "alert"}, full) == "alerts"
    assert gold_intents({"DISCORD_CHANNEL_GOLD": "4"}).message_content
    assert not gold_intents({}).message_content
    assert not gold_intents({"DISCORD_CHANNEL_GOLD": "4"}, comments=False).message_content


def test_the_watch_posts_gate_results_manual_requests_alarms_and_taints(tmp_path, root):
    from botterter.ops.gold_watch import GoldWatch

    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    m = _passed(root)
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, "alarm", {"why": "e 25"})
        reg.taint("gold_x", "0123456789ab", "journal")
        jid = reg.request_gate("gold_y", "aaaaaaaaaaaa", "gold_other", 1, None)
        reg.update_job(jid, "manual", {"manual_reason": "no tester", "manual_dir": str(tmp_path)})
    asyncio.run(w.tick())
    evs = []
    while not events.empty():
        evs.append(events.get_nowait())
    assert evs and all(e["domain"] == "gold" for e in evs)
    kinds = {e["kind"] for e in evs}
    assert "gold_candidate" in kinds and "alert" in kinds
    assert all(e["kind"] == "gate" for e in evs if "GOLD ゲート" in e["text"] or "手動" in e["text"])
    cand = next(e for e in evs if e["kind"] == "gold_candidate")
    assert cand["strategy"] == f"{m.name}@{m.version}"
    texts = "\n".join(e["text"] for e in evs)
    assert "✅ **GOLD ゲート 合格" in texts and "手動" in texts and "無効" in texts
    asyncio.run(w.tick())
    assert events.empty()                                   # nothing twice


def test_the_gate_post_separates_required_checks_from_the_shown_ones(tmp_path, monkeypatch):
    from botterter.ops import gold_watch

    def row(i, passed, checks):
        return {"id": i, "name": "gold_a", "version": "0123456789ab", "passed": passed, "report": None,
                "checks_json": json.dumps({k: [ok, ""] for k, ok in checks.items()}),
                "summary_json": json.dumps({"required": ["holdout"]})}

    rows = [row(1, 1, {"holdout": True, "deflated_sharpe": False}),
            row(2, 0, {"holdout": False, "deflated_sharpe": False})]
    monkeypatch.setattr(gold_watch, "_rows_after", lambda *a: rows)
    events: asyncio.Queue = asyncio.Queue()
    w = gold_watch.GoldWatch(SimpleNamespace(), events, root=tmp_path)
    asyncio.run(w.check_gate())
    ok, bad = events.get_nowait()["text"], events.get_nowait()["text"]
    assert ok.startswith("✅ **GOLD ゲート 合格") and "不合格" not in ok and "フォワード用ホスト" in ok
    need, shown = ok.split("**参考")
    assert "✅ 最終確認期間" in need and "DSR" not in need and "△ 偶然でない確からしさ（DSR）" in shown
    assert bad.startswith("❌ **GOLD ゲート 不合格** `gold_a`\n") and "❌ 最終確認期間" in bad
    assert "フォワード用" not in bad


def test_the_watch_posts_each_research_test_to_the_backtest_channel(tmp_path, root):
    from botterter.ops.gold_watch import GoldWatch

    with GoldRegistry(root=root) as reg:
        reg.record_run({"run_id": "t-old", "kind": "test", "name": "gold_a", "version": "v0", "status": "done"})
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)          # runs before the watch started are not posted
    rep = root / "reports" / "fx_gold" / "tests" / "gold_a_t-1.md"
    rep.parent.mkdir(parents=True, exist_ok=True)
    rep.write_text("report", encoding="utf-8")
    with GoldRegistry(root=root) as reg:
        reg.record_run({"run_id": "t-1", "kind": "test", "name": "gold_a", "version": "v1", "params_json": {"x": 1},
                        "from_date": "2025-01-02", "to_date": "2025-06-30", "research_run": "gold-R1",
                        "status": "done", "trades": 42, "net": 1234.0, "net_r": 3.5, "quality": 1.0,
                        "result_json": {"symbol": "GOLD_DK", "stats": {"pf": 1.31, "win_rate": 0.45,
                                                                       "max_dd": 2100.0}}})
        reg.record_run({"run_id": "g-1", "kind": "gate", "name": "gold_a", "version": "v1", "status": "done"})
        reg.record_run({"run_id": "t-2", "kind": "test", "name": "gold_b", "version": "v1", "status": "error",
                        "result_json": {"message": "timeout"}})
    asyncio.run(w.tick())
    evs = []
    while not events.empty():
        evs.append(events.get_nowait())
    bt = [e for e in evs if e["kind"] == "backtest"]
    assert len(bt) == 2 and all(e["domain"] == "gold" for e in bt)
    assert "gold_a" in bt[0]["text"] and "GOLD_DK" in bt[0]["text"] and "+1,234 円" in bt[0]["text"]
    assert "PF 1.31" in bt[0]["text"] and "研究 `gold-R1`" in bt[0]["text"] and bt[0]["file"] == str(rep)
    assert "error" in bt[1]["text"] and "timeout" in bt[1]["text"] and "file" not in bt[1]
    asyncio.run(w.tick())
    assert events.empty()


# ---------------------------------------------------------------- research wiring
def test_the_gold_domain_is_wired_through_the_research_wrapper(root):
    from botterter.agent import research, review

    dc = research.domain_cfg("gold")
    assert dc["report_dir"].as_posix().endswith("reports/fx_gold/daily")
    assert dc["runs_log"].name == "gold_agent_runs.jsonl" and dc["report_file"].name == "gold_daily_report.md"
    p = research.render_prompt("RID", 2, 8, 2, domain="gold")
    assert "gold-RID" in p and "{max" not in p and "gold_answers.json" in p and "fx gold gate" in p
    reg, d = review._domain_paths("gold")
    assert isinstance(reg, review.GoldReviewRegistry) and d.as_posix().endswith("strategies/gold")
    assert review.prompt_file("gold").name == "reviewer_gold.md"
    env = research._gold_env("RID", {})
    assert env["BOTTERTER_GOLD_RUN"] == "RID"
    assert int(env["BOTTERTER_BULK_CUTOFF_MS"]) <= int(time.time() * 1000) - 364 * 86_400_000


def test_the_reviewer_sees_a_gold_version_as_paper_and_a_reject_removes_it(root):
    from botterter.agent.review import GoldReviewRegistry

    m = _passed(root)
    rr = GoldReviewRegistry(root)
    row = rr.get(f"{m.name}@{m.version}")
    assert row["status"] == "paper" and row["path"].endswith(f"{m.name}_{m.version}.mqh")
    rr.transition(f"{m.name}@{m.version}", "rejected", "gate", "look-ahead")
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "removed"
    assert rr.get("gold_none@aaaaaaaaaaaa") is None


def test_after_a_gold_run_worker_records_are_removed_and_comments_checked(root, monkeypatch):
    from botterter.agent import research

    monkeypatch.setattr("botterter.agent.research.PROJECT_ROOT", root)
    C.ingest(1, 9, 7, "trader", "質問 A", root=root)
    C.ingest(2, 9, 7, "trader", "質問 B", root=root)
    ctx = research._gold_before("RUN1")
    assert paths(root).research_lock.exists()
    ctx["started"] -= 60
    m = _passed(root)                                          # "written by the agent" during the run
    (root / "research" / C.ANSWERS_FILE).write_text(json.dumps({"answered": [1]}), encoding="utf-8")
    rec = research.RunRecord(run_id="RUN1", started=ctx["started"])
    monkeypatch.setattr("botterter.fx.gold.gate.scan_taints", lambda g, root=None: [])
    research._gold_after(SimpleNamespace(get=lambda *a, **k: {}), {"reviewer_enabled": False}, rec, ctx, set())
    with GoldRegistry(root=root) as reg:
        assert reg.gate_result(m.name, m.version) is None              # the worker-only row is gone
        assert reg.gate_called(m.name, m.version)                      # the gate call stays (insert-only record)
    w = "\n".join(rec.warnings)
    assert "REMOVED" in w and "[2]" in w
    assert [s["name"] for s in rec.strategies] == [m.name]


def test_the_journal_scan_after_a_gold_run_waits_for_the_tester(root, monkeypatch):
    """Found 2026-12-25: a gate job's run in progress is not recorded yet; the scan would have tainted its version."""
    from botterter.agent import research

    monkeypatch.setattr("botterter.agent.research.PROJECT_ROOT", root)
    monkeypatch.setattr("botterter.fx.gold.gate.scan_taints", lambda g, root=None: ["gold_x v1: not recorded"])

    def warnings():
        rec = research.RunRecord(run_id="RUN1", started=0.0)
        research._gold_after(SimpleNamespace(get=lambda *a, **k: {}), {"reviewer_enabled": False}, rec,
                             research._gold_before("RUN1"), set())
        return "\n".join(rec.warnings)
    lock = paths(root).tester_lock
    lock.parent.mkdir(parents=True, exist_ok=True)
    lock.write_text("1", encoding="utf-8")
    assert "TAINTED" not in warnings()
    lock.unlink()
    assert "TAINTED" in warnings()


def test_a_module_taken_out_on_discord_during_a_gold_run_stays_out(root, monkeypatch):
    """Found 2026-12-24: the clean-up after the run deleted the human's live_retired event: the module was live."""
    from botterter.agent import research
    from botterter.fx.gold.live import retire_by_human

    monkeypatch.setattr("botterter.agent.research.PROJECT_ROOT", root)
    monkeypatch.setattr("botterter.fx.gold.gate.scan_taints", lambda g, root=None: [])
    m, other = _passed(root), _passed(root, "gold_other_x")
    with GoldRegistry(root=root) as reg:
        for x in (m, other):
            reg.forward_event(x.name, x.version, "entered", {"magic": reg.slot(x.name, x.version)})
            reg.approve(x.name, x.version, "approve", 42, x.sha256)
            reg.forward_event(x.name, x.version, "live_entered", {})
    ctx = research._gold_before("RUN1")
    ctx["started"] -= 60
    assert retire_by_human(m.name, m.version, 42, "x", root) == "retired"
    with GoldRegistry(root=root) as reg:                       # the same event, not written by the ops service
        reg.forward_event(other.name, other.version, "live_retired", {"why": "x", "user_id": "42"})
    rec = research.RunRecord(run_id="RUN1", started=ctx["started"])
    research._gold_after(SimpleNamespace(get=lambda *a, **k: {}), {"reviewer_enabled": False}, rec, ctx, set())
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "retired" and reg.status(other.name, other.version) == "live"
    assert retire_by_human(m.name, m.version, 42, "x", root) == "already retired"
    assert any("1 rows of forward_events" in w for w in rec.warnings)


def test_a_human_replaces_a_forward_version_by_a_waiting_one(tmp_path, root):
    """2026-12-24: gold_level_break_vol -> its break-even version; without the command both would have run."""
    cfg, g = _fwd_cfg(tmp_path, root)
    g["forward"]["max_modules"] = 1
    fl = FakeLauncher(root, tmp_path / "common")
    old = _passed(root, "gold_old_aa")
    FW.update_host(cfg, g, root, launcher=fl)
    strong = _passed(root, "gold_strong_bb", summary={"oos_net": 9.0, "oos_r": 9.0, "dsr": 0.9, "positive_folds": 5})
    new = _passed(root, "gold_new_cc", summary={"oos_net": 1.0, "oos_r": 1.0, "dsr": 0.3, "positive_folds": 3})
    lock = paths(root).research_lock
    lock.write_text("r", encoding="utf-8")
    with pytest.raises(GoldRefused, match="research run"):
        FW.replace_version("gold_old_aa:gold_new_cc", root)
    lock.unlink()
    for bad in ("gold_old_aa", "gold_old_aa:", "a:b:c", "gold_new_cc:gold_old_aa", "gold_old_aa:gold_none",
                f"gold_old_aa:gold_new_cc@{old.version}"):
        with pytest.raises(GoldRefused):
            FW.replace_version(bad, root)
    with GoldRegistry(root=root) as reg:
        assert reg.status(old.name, old.version) == "forward"          # a refusal changes nothing
    assert new.version in FW.replace_version("gold_old_aa:gold_new_cc", root)
    out = FW.update_host(cfg, g, root, launcher=fl)
    assert "1 modules (1 entered)" in out, out
    with GoldRegistry(root=root) as reg:
        assert [reg.status(m.name, m.version) for m in (old, new, strong)] == ["removed", "forward", "waiting"]
        ev = [e for e in reg.forward_events(old.name) if e["event"] == "removed"]
        assert len(ev) == 1 and "gold_new_cc" in json.loads(ev[0]["detail_json"])["why"]
    assert [m["name"] for m in json.loads(FW.host_state_path(root).read_text(encoding="utf-8"))["modules"]] == \
        ["gold_new_cc"]
    with pytest.raises(GoldRefused, match="removed"):
        FW.replace_version("gold_old_aa:gold_strong_bb", root)


# ---------------------------------------------------------------- protection, reports, CLI
def test_protection_covers_the_gold_lane():
    from botterter.agent.fixer import FIX_DENY
    from botterter.agent.gitlog import AGENT_PATHS
    from botterter.agent.integrity import APPEND_ONLY, PROTECTED_GLOBS

    assert "config/fx_gold_risk_limits.yaml" in PROTECTED_GLOBS and "mql5/**/*" in PROTECTED_GLOBS
    gold = APPEND_ONLY["state/fx/gold/registry.sqlite"]
    assert {"tester_runs", "gate_calls", "gate_results", "forward_events", "approvals", "taints"} <= set(gold)
    assert APPEND_ONLY["state/fx/gold/comments.sqlite"] == {"comments": "id", "answers": "id"}
    for f in ("src/botterter/fx/gold/gate.py", "src/botterter/fx/gold/tester.py", "src/botterter/fx/gold/forward.py"):
        assert f in FIX_DENY
    assert any("strategies/gold/x.mqh".startswith(p) for p in AGENT_PATHS)
    assert any("reports/fx_gold/daily/x.md".startswith(p) for p in AGENT_PATHS)
    deny = json.loads((ROOT / "agents" / "agent_settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
    assert "Write(**/config/fx_gold_risk_limits.yaml)" in deny and "Read(**/state/fx/gold/**)" in deny
    assert "Read(**/MT5/**)" in deny
    rdeny = json.loads((ROOT / "agents" / "reviewer_settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
    assert "Read(**/state/fx/gold/**)" in rdeny


def test_gold_daily_report_and_strategy_status(tmp_path, root, monkeypatch):
    from botterter.agent import report as report_mod
    from botterter.agent import strategy_status as SS
    from botterter.agent.research import RunRecord

    m = _passed(root)
    monkeypatch.setattr(report_mod, "PROJECT_ROOT", root)
    rec = RunRecord(run_id="R", started=time.time(), finished=time.time() + 60,
                    strategies=[{"name": m.name, "version": m.version, "from": None, "to": "gate queued",
                                 "report": None}],
                    warnings=["strategies/gold/gold_x.mqh was written but never run through `botterter fx gold test`"])
    p = report_mod.write_daily_report(rec, tmp_path / "daily", domain="gold")
    text = p.read_text(encoding="utf-8")
    assert "GOLD EA" in text.splitlines()[0] and "ゲート待ち" in text and "テスターで一度も試していません" in text
    assert "全体の状況（GOLD EA）" in text and "未回答のコメント" in text
    assert "ゲート検証 1 本、合格 1 本" in text and "`None`" not in text       # the pass comes after the run's record
    s = SS.build("gold", root)
    assert "GOLD EA（MT5・XM KIWAMI極）" in s and m.name in s and "合格（フォワード待ち）" in s


def test_cli_parses_gold_actions_and_refuses_operating_commands_in_research(root, monkeypatch, capsys):
    from botterter import cli
    from botterter.fx.gold import cli as gcli

    src = (ROOT / "src" / "botterter" / "cli.py").read_text(encoding="utf-8")
    assert '"sweep", "lab",\n                                       "gold", "jp225", "majors"]' in src
    assert '"--domain", choices=["hl", "eq", "fx", "gold", "jp225", "majors"]' in src
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", "1")
    args = SimpleNamespace(arg="worker", arg2=None)
    with pytest.raises(SystemExit, match="operating PC"):
        gcli.run(args, {"bridges": {}, "server_time": "ny_close", "gold": {}})
    with pytest.raises(SystemExit, match="usage"):
        gcli.run(SimpleNamespace(arg="nope", arg2=None), {})
    out = gcli.lint_text(str(root / "strategies" / "gold" / "_template.mqh"), root)
    assert out.startswith("OK gold_template")


def test_install_scripts_take_the_gold_lane():
    ps = (ROOT / "scripts" / "install_agent_task.ps1").read_text(encoding="utf-8")
    assert '"hl", "eq", "fx", "gold"' in ps and '"gold" = @("01:00", "13:00", "19:00")' in ps
    fx = (ROOT / "scripts" / "install_fx_tasks.ps1").read_text(encoding="utf-8")
    assert "[switch]$Gold" in fx and '"fx gold worker"' in fx and "botterter-fx-gold-worker" in fx
    assert '$role -eq "ea_host" -and -not $Gold' in fx
    # a task a human disabled stays disabled when the script runs again (2026-12-20)
    assert fx.count("$wasDisabled = Test-Disabled") == 3 and fx.count("Restore-Disabled ") == 3
    sec = (ROOT / "scripts" / "setup_secrets.ps1").read_text(encoding="utf-8")
    assert "DISCORD_CHANNEL_GOLD=" in sec and "DISCORD_CHANNEL_GOLD_STRATEGY=" in sec


# ---------------------------------------------------------------- the bridge's deals
def test_the_bridge_serves_deals_read_only_filtered_by_magic():
    from botterter.fx.bridge import MT5Terminal

    D = SimpleNamespace
    deals = [D(_asdict=lambda m=m: {"ticket": m, "order": 0, "position_id": m, "time": 100 + m, "time_msc": 0,
                                    "type": 0, "entry": 1, "reason": 3, "symbol": "GOLD", "volume": 0.1, "price": 1.0,
                                    "commission": 0.0, "swap": 0.0, "fee": 0.0, "profit": 1.0, "magic": m,
                                    "comment": "bg:x"}) for m in (5, 78001, 78002)]

    class Fake:
        def initialize(self, **k):
            return True

        def terminal_info(self):
            return D(_asdict=lambda: {"connected": True})

        def history_deals_get(self, f, t):
            return deals

        def last_error(self):
            return (0, "")

    term = MT5Terminal("x", mt5=Fake())
    out = term.deals(0, 1000, 78001, 78999)
    assert [d["magic"] for d in out] == [78001, 78002] and set(out[0]) >= {"profit", "entry", "position_id"}
    with pytest.raises(ValueError):
        term.deals(0, 100 * 86400)


# ---------------------------------------------------------------- Python data cut of GOLD research runs (2026-12-20)
def test_gold_runs_see_xauusd_and_the_calendar_up_to_the_holdout(tmp_path, monkeypatch):
    import pandas as pd
    from botterter.data.query import GOLD_CUTOFF_ENV, connect

    def ms(s):
        return int(pd.Timestamp(s, tz="UTC").value // 1_000_000)

    for sym in ("XAUUSD", "EURUSD"):
        d = tmp_path / "fx_duka" / "tf=M1" / f"symbol={sym}"
        d.mkdir(parents=True)
        pd.DataFrame({"ts": [ms("2025-06-01"), ms("2026-03-01"), ms("2026-08-01")], "bid_close": [1.0, 2.0, 3.0]}
                     ).to_parquet(d / "2026-01.parquet", index=False)
    (tmp_path / "fx_calendar").mkdir()
    pd.DataFrame({"ts": [ms("2025-06-01"), ms("2026-03-01"), ms("2026-08-01")], "event": ["a", "b", "c"]}
                 ).to_parquet(tmp_path / "fx_calendar" / "calendar.parquet", index=False)
    monkeypatch.delenv("BOTTERTER_RESEARCH_CUTOFF_MS", raising=False)
    monkeypatch.setenv("BOTTERTER_BULK_CUTOFF_MS", str(ms("2025-12-20")))
    monkeypatch.delenv(GOLD_CUTOFF_ENV, raising=False)
    con = connect(tmp_path)                                   # any other run: the bulk cut for everything
    assert con.execute("select count(*) from fx_duka where symbol = 'XAUUSD'").fetchone()[0] == 1
    assert con.execute("select count(*) from fx_calendar").fetchone()[0] == 1
    monkeypatch.setenv(GOLD_CUTOFF_ENV, str(ms("2026-07-13") - 3 * 3_600_000))
    con = connect(tmp_path)                                   # a GOLD run: XAUUSD and the calendar to the holdout
    assert con.execute("select count(*) from fx_duka where symbol = 'XAUUSD'").fetchone()[0] == 2
    assert con.execute("select count(*) from fx_duka where symbol = 'EURUSD'").fetchone()[0] == 1
    assert con.execute("select count(*) from fx_calendar").fetchone()[0] == 2
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", str(ms("2026-01-01")))
    con = connect(tmp_path)                                   # never past the HL research cut either
    assert con.execute("select count(*) from fx_duka where symbol = 'XAUUSD'").fetchone()[0] == 1


def test_the_gold_research_env_carries_the_python_cut():
    from botterter.agent import research
    from botterter.data.query import GOLD_CUTOFF_ENV

    from datetime import datetime, timedelta, timezone

    env = research._gold_env("RID", {})
    d = datetime.now(timezone.utc).date() - timedelta(days=90)     # rolling holdout (human decision 2026-12-21)
    assert int(env[GOLD_CUTOFF_ENV]) == int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp()
                                            * 1000) - 3 * 3_600_000
    assert GOLD_CUTOFF_ENV not in research._fx_env("RID", {}) if hasattr(research, "_fx_env") else True


# ---------------------------------------------------------------- is the new host build running? (2026-12-22)
def _host_log(term: Path, day: str, lines: list[str]) -> None:
    d = term / "MQL5" / "Logs"
    d.mkdir(parents=True, exist_ok=True)
    body = "".join(f"FN\t0\t19:00:06.979\tGoldHostFwd (GOLD#,M1)\t{x}\r\n" for x in lines)
    (d / f"{day}.log").write_bytes(b"\xff\xfe" + body.encode("utf-16-le"))      # MT5 writes UTF-16 LE with a BOM


def _host_built(root, build_id: str, n: int, ts: float) -> None:
    p = FW.host_state_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"build_id": build_id, "ts": ts, "modules": [{}] * n}), encoding="utf-8")


def test_the_worker_says_when_the_forward_ea_did_not_load_the_new_build(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    term = tmp_path / "FWD"
    now = time.time()
    assert FW.check_host_loaded(cfg, g, root, now) == "no host build yet"
    _host_log(term, "20261220", ["botterter gold: 0 module(s), run fwd-ffff8941fbfb, limits x, live chart"])
    _host_log(term, "20261221", ["something else"])
    _host_built(root, "fwd-7d96a623e3f3", 1, now - 600)
    assert FW.loaded_host(term) == {"build_id": "fwd-ffff8941fbfb", "modules": 0, "file": "20261220.log"}
    assert FW.check_host_loaded(cfg, g, root, now).startswith("waiting for the forward EA to load fwd-7d96a623e3f3")
    msg = FW.check_host_loaded(cfg, g, root, now + 3600)
    assert msg.startswith("FAILED the forward EA still runs fwd-ffff8941fbfb (0 modules), not fwd-7d96a623e3f3")
    assert "attach it again" in msg
    _host_log(term, "20261222", ["botterter gold: 0 module(s), run fwd-ffff8941fbfb, limits x, live chart",
                                 "botterter gold: 1 module(s), run fwd-7d96a623e3f3, limits x, live chart"])
    assert FW.check_host_loaded(cfg, g, root, now + 3600) == "the forward EA runs fwd-7d96a623e3f3 (1 modules)"


def test_the_worker_restarts_the_forward_terminal_once_per_build_it_did_not_load(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    g = {**g, "forward": {**g["forward"], "restart": True}}
    term, now, calls = tmp_path / "FWD", time.time(), []
    restarter = lambda t: calls.append(t) or "forward terminal restarted"  # noqa: E731
    _host_log(term, "20261222", ["botterter gold: 1 module(s), run fwd-7d96a623e3f3, limits x, live chart"])
    _host_built(root, "fwd-7ff10b49a025", 1, now - 3 * 3600)        # built hours ago, never loaded
    msg = FW.check_host_loaded(cfg, g, root, now, restarter=restarter)
    assert msg == "the forward EA did not run fwd-7ff10b49a025 yet: forward terminal restarted" and calls == [term]
    # the grace counts from the restart, and there is no second restart for the same build
    assert "waiting for the forward EA to load fwd-7ff10b49a025 (restarted 10 min ago)" in \
        FW.check_host_loaded(cfg, g, root, now + 600, restarter=restarter)
    msg = FW.check_host_loaded(cfg, g, root, now + 3600, restarter=restarter)
    assert msg.startswith("FAILED the forward EA still runs fwd-7d96a623e3f3") and "restart: forward terminal restarted" \
        in msg and "attach it again" in msg and calls == [term]
    _host_log(term, "20261223", ["botterter gold: 1 module(s), run fwd-7ff10b49a025, limits x, live chart"])
    assert FW.check_host_loaded(cfg, g, root, now + 3600, restarter=restarter) == \
        "the forward EA runs fwd-7ff10b49a025 (1 modules)"
    # a new build gets its own restart; one that loaded needs none
    _host_built(root, "fwd-bbbbbbbbbbbb", 2, now + 4000)
    FW.check_host_loaded(cfg, g, root, now + 4000, restarter=restarter)
    assert len(calls) == 2
    # a restart that raises is reported and not repeated
    _host_built(root, "fwd-cccccccccccc", 2, now + 5000)
    boom = lambda t: (_ for _ in ()).throw(OSError("no window"))  # noqa: E731
    assert "FAILED the forward terminal was not restarted" in FW.check_host_loaded(cfg, g, root, now + 5000,
                                                                                  restarter=boom)
    assert FW.check_host_loaded(cfg, g, root, now + 5100, restarter=boom).startswith("waiting")


def _fwd_status(g, positions: int, age_s: float = 0.0, login: str = "75648079") -> None:
    from botterter.fx.gold import live as L

    d = L.host_dir(g)
    d.mkdir(parents=True, exist_ok=True)
    s = {"kind": "forward", "build": "fwd-old", "ts_utc": str(int(time.time() - age_s)), "positions": str(positions),
         "end": "1"}
    (d / f"status_{login}.txt").write_text("".join(f"{k}={v}\n" for k, v in s.items()), encoding="utf-8")


def test_the_forward_restart_waits_until_the_host_is_flat(tmp_path, root):
    """(human decision 2026-12-23) a position adopted after a restart is logged without its stop distance (R = 0)."""
    cfg, g = _fwd_cfg(tmp_path, root)
    g = {**g, "forward": {**g["forward"], "restart": True}}
    calls, now = [], time.time()
    restarter = lambda t: calls.append(t) or "forward terminal restarted"  # noqa: E731
    _host_built(root, "fwd-aaaaaaaaaaaa", 2, now - 3600)
    _fwd_status(g, positions=1)
    msg = FW.check_host_loaded(cfg, g, root, now, restarter=restarter)
    assert msg.startswith("waiting until the forward host is flat (1 position(s))") and calls == []
    assert "FAILED" not in msg                                           # no alert while it waits, past the grace
    _fwd_status(g, positions=0)
    assert "forward terminal restarted" in FW.check_host_loaded(cfg, g, root, now, restarter=restarter)
    assert len(calls) == 1
    # a stale status (an older build, a terminal that is down) does not hold the restart
    _host_built(root, "fwd-bbbbbbbbbbbb", 2, now - 60)
    _fwd_status(g, positions=2, age_s=3600)
    assert "forward terminal restarted" in FW.check_host_loaded(cfg, g, root, now, restarter=restarter)
    # a host that never gets flat is restarted anyway FLAT_WAIT_MAX_S after the build
    _host_built(root, "fwd-cccccccccccc", 2, now - FW.FLAT_WAIT_MAX_S - 60)
    _fwd_status(g, positions=1)
    assert "forward terminal restarted" in FW.check_host_loaded(cfg, g, root, now, restarter=restarter)
    assert len(calls) == 3


def test_the_forward_evaluation_counts_the_entry_day_after_the_entry_and_skips_unrisked_rows(tmp_path, root,
                                                                                            monkeypatch):
    """(human decision 2026-12-23) the day a version entered counts, with what closed after it entered; a trade the
    host logged without a stop distance (adopted after a restart) stays out of R, one without a signal out of costs."""
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root)
    day = date(2026, 9, 1)                                                # a Tuesday
    srv_entry = _srv_s(day, 10)                                           # the entry at 10:00 server time
    rule = g.get("server_time", "ny_close")
    from botterter.fx.servertime import utc_to_server_ms
    off_s = int(utc_to_server_ms(np.array([srv_entry * 1000], dtype="int64"), rule)[0]) // 1000 - srv_entry
    magic = _enter(root, m, srv_entry - off_s)                            # real epoch of 10:00 server time

    def deal(t, entry, profit):
        return {"ticket": t, "position_id": t, "time": t, "entry": entry, "magic": magic, "profit": profit,
                "commission": 0.0, "swap": 0.0, "fee": 0.0, "volume": 0.01, "price": 2000.0}
    deals = [deal(_srv_s(day, 8), 0, 0.0), deal(_srv_s(day, 9), 1, -500.0),         # before the entry: not counted
             deal(_srv_s(day, 11), 0, 0.0), deal(_srv_s(day, 12), 1, 700.0),
             deal(_srv_s(day, 14), 0, 0.0), deal(_srv_s(day, 15), 1, -300.0)]

    def row(h, r, risk, bid):
        ct = pd.Timestamp(datetime.fromtimestamp(_srv_s(day, h), tz=timezone.utc).replace(tzinfo=None))
        return {"run_id": "fwd-abc", "magic": magic, "side": "buy", "signal_bid": bid, "lots": 0.1, "conviction": 1.0, "signal_ask": bid + 0.3 if bid
                else 0.0, "open_price": 2000.25, "close_time": ct, "r": r, "net": r * 1000.0, "risk_money": risk}
    trades = pd.DataFrame([row(9, -0.5, 1000.0, 2000.0), row(12, 0.7, 1000.0, 2000.0), row(15, 0.0, 0.0, 0.0)])
    monkeypatch.setattr(FW, "host_trades", lambda g: trades)
    FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=_srv_s(day + timedelta(days=1), 12) - off_s)
    r = json.loads(FW.forward_state_path(root).read_text(encoding="utf-8"))["rows"][0]
    assert r["entered"] == "2026-09-01" and r["days"] == 1
    assert r["closes"] == 2 and r["net"] == 400.0                       # 11:00 and 14:00, not the 09:00 one
    assert r["log_trades"] == 2 and r["r"] == 0.7                       # the unrisked 15:00 row is out of R
    assert abs(r["slippage"] - 0.1) < 1e-9                              # only the row with a signal


def test_the_forward_evaluation_counts_skips_per_module_and_the_report_shows_the_shared_ones(tmp_path, root,
                                                                                          monkeypatch):
    """(2026-12-23) the host logs each skipped entry signal per module; the open-risk cap and the account's daily stop
    are skips caused by the other modules on the shared demo account."""
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root)
    start = date(2026, 9, 1)
    magic = _enter(root, m, _srv_s(start, 6) - 3 * 3600)
    deals, trades = _forward_data(start, 3, magic, 0.3)
    monkeypatch.setattr(FW, "host_trades", lambda g: trades)
    d = Path(g["tester"]["common_files"]) / "botterter_gold"
    d.mkdir(parents=True, exist_ok=True)
    lines = ["run_id,module,version,magic,time,reason",
             f"fwd-abc,{m.name},{m.version},{magic},2026.09.02 10:00:00,open_risk",
             f"fwd-abc,{m.name},{m.version},{magic},2026.09.02 11:00:00,open_risk",
             f"fwd-abc,{m.name},{m.version},{magic},2026.09.03 10:00:00,account_loss",
             f"fwd-abc,{m.name},{m.version},{magic},2026.09.03 12:00:00,news",
             f"fwd-abc,{m.name},{m.version},{magic + 1},2026.09.03 12:00:00,open_risk",      # another module
             f"live-abc,{m.name},{m.version},{magic},2026.09.03 12:00:00,trial_risk",       # the live host
             f"fwd-abc,{m.name},{m.version},{magic},2026.08.31 12:00:00,news"]              # before it entered
    (d / "skips_777.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert len(FW.host_skips(g)) == 6 and len(FW.host_skips(g, "live-")) == 1
    FW.evaluate_forward(cfg, g, root, bridge=FakeBridge(deals), now_s=_srv_s(start + timedelta(days=10)))
    r = json.loads(FW.forward_state_path(root).read_text(encoding="utf-8"))["rows"][0]
    assert r["skips"] == {"open_risk": 2, "account_loss": 1, "news": 1} and r["skips_shared"] == 3
    rep = (root / "reports" / "fx_gold" / "forward.md").read_text(encoding="utf-8")
    assert "見送り（うち共有口座）" in rep and "| 4（3） |" in rep
    (d / "skips_777.csv").write_text("garbage\n\x00\x01", encoding="utf-8")                # unreadable: no skips
    assert FW.host_skips(g).empty


def test_the_forward_terminal_is_never_restarted_when_disabled_or_in_research(tmp_path, root, monkeypatch):
    cfg, g = _fwd_cfg(tmp_path, root)
    calls = []
    _host_built(root, "fwd-aaaaaaaaaaaa", 2, time.time() - 60)
    assert FW.check_host_loaded(cfg, g, root, restarter=calls.append).startswith("waiting")    # restart: False
    g = {**g, "forward": {**g["forward"], "restart": True}}
    monkeypatch.setattr(FW, "research_session", lambda: True)
    assert FW.check_host_loaded(cfg, g, root, restarter=calls.append).startswith("waiting") and calls == []


def test_restart_terminal_names_the_terminal_it_restarts(tmp_path, monkeypatch):
    from botterter.fx.gold import live as L

    monkeypatch.setattr(L, "START_CHECK_S", 0)
    monkeypatch.setattr(L, "START_RETRY_S", 0)
    starts, dies = [], [1]                          # the first start dies at once (2026-12-23), the second one stays
    monkeypatch.setattr(L.subprocess, "Popen", lambda *a, **k: starts.append(a))
    monkeypatch.setattr(L, "terminal_pids", lambda exe: [7] if len(starts) > dies[0] else [])
    assert L.restart_terminal(tmp_path / "FWD", label="forward") == "forward terminal restarted" and len(starts) == 2
    starts.clear()
    dies[0] = 9
    assert "was started 3 times and does not run" in L.restart_terminal(tmp_path / "FWD", label="forward")
    assert len(starts) == 3                        # 2026-12-24: three tries, START_RETRY_S apart
    monkeypatch.setattr(L, "terminal_pids", lambda exe: [4242])
    monkeypatch.setattr(L, "_ps", lambda cmd, timeout_s=60: "")
    assert L.restart_terminal(tmp_path / "FWD", close_wait_s=0.01, label="forward").startswith(
        "FAILED the forward terminal did not close")


def test_a_host_that_never_printed_is_reported_too(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    _host_built(root, "fwd-aaaaaaaaaaaa", 2, time.time() - 7200)
    assert "still runs no botterter build, not fwd-aaaaaaaaaaaa (2 modules" in FW.check_host_loaded(cfg, g, root)


# ---------------------------------------------------------------- forward channel (human request 2026-12-23)
class _AcctBridge(FakeBridge):
    def account(self):
        return {"balance": 3_001_234.0, "equity": 3_000_500.0}


def test_the_forward_status_lists_each_version_with_trades_and_pnl(tmp_path, root, monkeypatch):
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root)
    start = date(2026, 9, 1)
    magic = _enter(root, m, _srv_s(start, 6) - 3 * 3600)
    deals, trades = _forward_data(start, 5, magic, 0.5)
    monkeypatch.setattr(FW, "host_trades", lambda g: trades)
    last = max(x["time"] for x in deals)
    now = last + 3600
    text = FW.forward_status_text(cfg, g, root, bridge=_AcctBridge(deals), now_s=now)
    pos = [x for x in deals if x["entry"] == 1]
    net = sum(x["profit"] for x in pos)
    wins = sum(x["profit"] > 0 for x in pos)
    assert f"- `{m.name}`：" in text and f"決済 {len(pos)} 回（勝ち {wins}）" in text
    assert f"{net:+,.0f} 円" in text and "口座残高 3,001,234 円" in text and "動いている戦略 1 本（枠 1/30）" in text
    assert re.search(r" 回・強さ t [-\d.]+/2\.0\n  📝 M5：順張り", text)                       # what it does, under its figures (here from the header)
    today = [x for x in pos if FW.server_date(x["time"], g.get("server_time", "ny_close"))
             == FW.server_date(now, g.get("server_time", "ny_close"))]
    assert today and f"、今日 {sum(x['profit'] for x in today):+,.0f} 円" in text   # today's closes count here
    assert f"最初の判定まで 5/{g['forward']['min_days']} 営業日・決済" in text      # entry day + 4 days; today not counted
    p = FW.write_forward_status(now, cfg, g, root, bridge=_AcctBridge(deals), now_s=now)
    assert p.parent == root / "state" / "fx" / "gold" / "forward_status" and p.read_text(encoding="utf-8") == text
    with GoldRegistry(root=root) as reg:                     # read-only: no events, no state
        assert [e["event"] for e in reg.forward_events()] == ["entered"]
    assert not (root / "state" / "fx" / "gold" / "forward_state.json").exists()


def test_the_forward_status_survives_a_bridge_that_is_down_and_an_empty_host(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    assert "まだありません" in FW.forward_status_text(cfg, g, root, bridge=FakeBridge([]))

    class Down:
        def deals(self, *a):
            raise OSError("bridge down")

    m = _passed(root)
    _enter(root, m, _srv_s(date(2026, 9, 1), 6))
    assert "読めませんでした（bridge down）" in FW.forward_status_text(cfg, g, root, bridge=Down(),
                                                                      now_s=_srv_s(date(2026, 9, 10)))


def test_the_watch_posts_the_forward_status_after_the_daily_report(root):
    from botterter.ops.discord_bot import route
    from botterter.ops.gold_watch import GoldWatch

    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    started = 1_798_000_000.0
    p = FW.forward_status_path(started, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("📈 forward", encoding="utf-8")
    runs = root / "state" / "gold_agent_runs.jsonl"
    with open(runs, "a", encoding="utf-8") as f:
        f.write(json.dumps({"run_id": "gold-R9", "started": started, "finished": started + 60}) + "\n")
    asyncio.run(w.check_agent_runs())
    evs = []
    while not events.empty():
        evs.append(events.get_nowait())
    fw = [e for e in evs if e["kind"] == "forward"]
    assert len(fw) == 1 and fw[0]["text"] == "📈 forward" and fw[0]["domain"] == "gold"
    full = {"gold": 1, "gold_strategy": 2}
    assert route(fw[0], {**full, "gold_forward": 7}) == "gold_forward"
    assert route(fw[0], full) is None                          # no forward channel: not posted


def test_gate_posts_go_to_the_gate_channel_or_else_the_gold_channel():
    from botterter.ops.discord_bot import route

    ev = {"kind": "gate", "domain": "gold"}
    assert route(ev, {"gold": 1, "gold_gate": 8}) == "gold_gate"
    assert route(ev, {"gold": 1}) == "gold"                                      # not set: the GOLD channel
    assert route({"kind": "gate"}, {"gold_gate": 8, "alerts": 3}) == "alerts"    # never for other domains' events


def test_the_gate_evidence_sets_the_forward_length():
    """(human decision 2026-12-23) evidence tiers: strong gate passes reach a live candidacy after 10 business days and
    20 closes, weak ones (the whole walk-forward lost, or DSR < 0.2) only after 40 and 60; the rest 20 and 30."""
    from botterter.fx.gold.settings import _DEFAULTS

    fw = dict(_DEFAULTS["forward"])
    strong = {"oos_net": 119663.0, "oos_r": 80.6, "dsr": 0.857, "positive_folds": 5}      # gold_level_break_vol
    assert FW.evidence_tier(strong, fw) == "strong"
    assert FW.evidence_tier({**strong, "positive_folds": 3}, fw) == "standard"
    assert FW.evidence_tier({**strong, "dsr": 0.41}, fw) == "standard"                   # gold_level_break_hv
    assert FW.evidence_tier({**strong, "oos_r": -12.7, "oos_net": -23873.0}, fw) == "weak"  # gold_lowvol_fade
    assert FW.evidence_tier({**strong, "oos_r": 6.5, "oos_net": -19513.0}, fw) == "weak"   # JPY and R both count
    assert FW.evidence_tier({**strong, "dsr": 0.05}, fw) == "weak"
    assert FW.evidence_tier({}, fw) == "standard"                                        # no figures: as before
    assert FW.tier_needs("strong", fw) == (10, 20) and FW.tier_needs("weak", fw) == (40, 60)
    assert FW.tier_needs(None, fw) == FW.tier_needs("standard", fw) == (20, 30)

    g = {"forward": fw}
    row = {"removed": False, "status": "forward", "gate_dd_r": -10.0, "dd_r": -3.0, "e_short": 1.0, "days": 10,
           "closes": 20, "cost_ratio": 1.0, "r": 2.0, "calendar_days": 14, "live_closes": 80, "live_r": 2.0, "unseen_t": 1.6,
           "need_t": 1.5}
    ev, why = FW.decide({**row, "tier": "strong"}, g)
    assert ev == "alarm" and why.startswith("強い合格")
    assert FW.decide({**row, "tier": "strong", "closes": 19}, g) == (None, "")
    assert FW.decide({**row, "tier": "standard"}, g) == (None, "")                       # needs 20 / 30
    assert FW.decide(row, g) == (None, "")                                                 # no tier: standard
    weak = {**row, "tier": "weak", "days": 39, "closes": 80, "calendar_days": 55}
    assert FW.decide(weak, g) == (None, "")
    assert FW.decide({**weak, "days": 40, "closes": 59}, g) == (None, "")
    assert FW.decide({**weak, "days": 40, "closes": 60}, g)[0] == "alarm"
    assert FW.decide({**weak, "days": 20, "r": -1.0}, g, full=True)[0] == "removed"      # early removal applies to all


def test_waiting_versions_enter_the_forward_host_strongest_first(tmp_path):
    """(human decision 2026-12-23) when slots are short, the gate's evidence decides who enters, not the pass order."""
    from botterter.fx.gold.settings import _DEFAULTS

    fw = dict(_DEFAULTS["forward"])
    summ = {("a", "1"): {"oos_net": -1.0, "oos_r": -2.0, "dsr": 0.01, "positive_folds": 1},   # weak, passed first
            ("b", "1"): {"oos_net": 5.0, "oos_r": 3.0, "dsr": 0.3, "positive_folds": 4},     # standard
            ("c", "1"): {"oos_net": 9.0, "oos_r": 9.0, "dsr": 0.8, "positive_folds": 5},     # strong
            ("d", "1"): {"oos_net": 6.0, "oos_r": 7.0, "dsr": 0.6, "positive_folds": 4}}     # strong, smaller DSR
    order = sorted(summ, key=lambda k: FW._priority(summ[k], fw))
    assert order == [("c", "1"), ("d", "1"), ("b", "1"), ("a", "1")]
