"""The GOLD forward demo since 2026-12-24 (human decision: strong passes enter at once, one after another): 30 slots
that approved / live versions do not use, a strong pass takes the slot of a weaker version, the demo's own risk limits
so that no module stops another one, improved versions side by side on the demo but one of them live, and the evidence
preview that orders the research run's gate requests."""
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import yaml

from botterter.fx.gold import forward as FW
from botterter.fx.gold import gate as G
from botterter.fx.gold.mql import framework_hash, load_module
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import load_gold_limits, load_gold_settings, render_limits_mqh
from botterter.ops import gold_panel as P
from gold_helpers import ROOT, FakeLauncher, gold_cfg, make_root, synthetic_trades, write_ideas, write_module
from test_fx_gold_lane import _AcctBridge, _enter, _fwd_cfg, _host_built, _host_log, _passed, _srv_s
from test_fx_gold_panel import _press as press

STRONG = {"oos_net": 9e4, "oos_r": 40.0, "dsr": 0.8, "positive_folds": 5}
STANDARD = {"oos_net": 2e4, "oos_r": 10.0, "dsr": 0.3, "positive_folds": 4}
WEAK = {"oos_net": -1e4, "oos_r": -5.0, "dsr": 0.02, "positive_folds": 2}


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


def _state(root, r: list) -> None:
    """The last daily evaluation: the forward's own net in R per version."""
    p = FW.forward_state_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"rows": [{"name": m.name, "version": m.version, "r": x} for m, x in r]}),
                 encoding="utf-8")


def _status(root, *ms) -> list[str]:
    with GoldRegistry(root=root) as reg:
        return [reg.status(m.name, m.version) for m in ms]


def _event(root, m, event, detail=None) -> None:
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, event, detail or {})


# ---------------------------------------------------------------- slots
def test_approved_and_live_versions_run_on_without_taking_a_slot(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    g["forward"]["max_modules"] = 1
    fl = FakeLauncher(root, tmp_path / "common")
    a = _passed(root, "gold_one_aa", summary=STANDARD)
    FW.update_host(cfg, g, root, launcher=fl)
    b = _passed(root, "gold_two_bb", summary=STANDARD)
    _event(root, a, "alarm")
    assert "up to date" in FW.update_host(cfg, g, root, launcher=fl)      # a candidate still holds its slot
    with GoldRegistry(root=root) as reg:
        reg.approve(a.name, a.version, "approve", 42, a.sha256)
    assert "2 modules (1 entered)" in FW.update_host(cfg, g, root, launcher=fl)
    assert _status(root, a, b) == ["approved", "forward"]
    _event(root, a, "live_entered")
    assert "up to date" in FW.update_host(cfg, g, root, launcher=fl) and _status(root, a, b) == ["live", "forward"]


def test_a_strong_pass_takes_the_slot_of_the_weakest_version(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    g["forward"]["max_modules"] = 5
    fl = FakeLauncher(root, tmp_path / "common")
    s = _passed(root, "gold_s_strong", summary=STRONG)
    std = _passed(root, "gold_s_standard", summary=STANDARD)
    w_good = _passed(root, "gold_w_good", summary=WEAK)
    w_bad = _passed(root, "gold_w_bad", summary=WEAK)
    cand = _passed(root, "gold_w_candidate", summary=WEAK)
    assert "5 modules (5 entered)" in FW.update_host(cfg, g, root, launcher=fl)
    _event(root, cand, "alarm", {"why": "asked"})
    _state(root, [(s, -9.0), (std, -8.0), (w_good, 4.0), (w_bad, -2.0), (cand, -20.0)])
    # a weak or a standard pass waits
    late = _passed(root, "gold_late_standard", summary=STANDARD)
    assert "up to date" in FW.update_host(cfg, g, root, launcher=fl) and _status(root, late) == ["waiting"]
    # one strong pass: the weak version with the worst forward result leaves, not the standard one that lost more
    n1 = _passed(root, "gold_new_a", summary=STRONG)
    out = FW.update_host(cfg, g, root, launcher=fl)
    assert "5 modules (1 entered), 1 left for a stronger one" in out, out
    assert _status(root, n1, w_bad, w_good, std, s, cand, late) == \
        ["forward", "removed", "forward", "forward", "forward", "candidate", "waiting"]
    with GoldRegistry(root=root) as reg:
        ev = [e for e in reg.forward_events(w_bad.name) if e["event"] == "removed"]
        assert json.loads(reg.forward_events(n1.name)[0]["detail_json"])["tier"] == "strong"
    d = json.loads(ev[0]["detail_json"])
    assert len(ev) == 1 and d["displaced_by"] == f"gold_new_a@{n1.version}"
    assert "`gold_new_a`" in d["why"] and "弱い合格" in d["why"] and "-2.0R" in d["why"]
    # three more: the last weak one, then the standard one; the strong ones and the candidate stay, the third waits
    more = [_passed(root, f"gold_new_{c}", summary={**STRONG, "dsr": x})
            for c, x in (("b", 0.9), ("c", 0.7), ("d", 0.6))]
    assert "2 left for a stronger one" in FW.update_host(cfg, g, root, launcher=fl)
    assert _status(root, w_good, std, s, cand, n1, *more) == \
        ["removed", "removed", "forward", "candidate", "forward", "forward", "forward", "waiting"]
    assert "up to date" in FW.update_host(cfg, g, root, launcher=fl)
    names = [m["name"] for m in json.loads(FW.host_state_path(root).read_text(encoding="utf-8"))["modules"]]
    assert sorted(names) == ["gold_new_a", "gold_new_b", "gold_new_c", "gold_s_strong", "gold_w_candidate"]


def test_nobody_leaves_when_the_new_host_does_not_compile(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    g["forward"]["max_modules"] = 1
    w = _passed(root, "gold_w_one", summary=WEAK)
    FW.update_host(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    n = _passed(root, "gold_n_one", summary=STRONG)
    bad = FakeLauncher(root, tmp_path / "common",
                       compile_out="x.mq5(1,1) : error 100: boom\nResult: 1 errors, 0 warnings")
    assert "FAILED the forward host does not compile" in FW.update_host(cfg, g, root, launcher=bad)
    assert _status(root, w, n) == ["forward", "waiting"]
    assert "1 left for a stronger one" in FW.update_host(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    assert _status(root, w, n) == ["removed", "forward"]


def test_a_newer_build_does_not_restart_the_wait_for_a_flat_host(tmp_path, root):
    """Passes arrive more often than once in FLAT_WAIT_MAX_S: a host that is never flat must be restarted anyway."""
    cfg, g = _fwd_cfg(tmp_path, root)
    fl, term = FakeLauncher(root, tmp_path / "common"), tmp_path / "FWD"
    sp = FW.host_state_path(root)

    def since() -> float:
        return json.loads(sp.read_text(encoding="utf-8"))["waiting_since"]

    _passed(root, "gold_one_aa")
    FW.update_host(cfg, g, root, launcher=fl)
    st = json.loads(sp.read_text(encoding="utf-8"))
    old = time.time() - FW.FLAT_WAIT_MAX_S - 60
    sp.write_text(json.dumps({**st, "waiting_since": old}), encoding="utf-8")
    _passed(root, "gold_two_bb")
    FW.update_host(cfg, g, root, launcher=fl)                    # the first build was never loaded: its wait goes on
    assert since() == old
    g = {**g, "forward": {**g["forward"], "restart": True}}
    d = FW.common_files(g) / FW.LOG_DIR
    d.mkdir(parents=True, exist_ok=True)
    (d / "status_1.txt").write_text(f"kind=forward\nbuild=x\nts_utc={int(time.time())}\npositions=1\nend=1\n",
                                    encoding="utf-8")
    calls = []
    assert "restarted" in FW.check_host_loaded(cfg, g, root, restarter=lambda t: calls.append(t) or "restarted")
    assert calls == [term]
    build = json.loads(sp.read_text(encoding="utf-8"))["build_id"]
    _host_log(term, "20261224", [f"botterter gold: 2 module(s), run {build}, limits x, live chart"])
    _passed(root, "gold_three_cc")
    FW.update_host(cfg, g, root, launcher=fl)                    # that build runs: the new one waits from now on
    assert time.time() - since() < 60


def test_a_state_file_from_before_the_change_counts_from_its_build(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    g = {**g, "forward": {**g["forward"], "restart": True}}
    _host_built(root, "fwd-aaaaaaaaaaaa", 2, time.time() - FW.FLAT_WAIT_MAX_S - 60)      # no waiting_since
    assert "restarted" in FW.check_host_loaded(cfg, g, root, restarter=lambda t: "restarted")


# ---------------------------------------------------------------- the demo's own limits
def test_the_forward_build_has_its_own_limits_and_the_live_build_never(root):
    lim = load_gold_limits(root)
    assert (lim["forward_risk_per_trade_pct"], lim["forward_module_daily_loss_pct"]) == (0.3, 1.2)
    assert (lim["risk_per_trade_pct"], lim["module_daily_loss_pct"]) == (1.0, 2.0)          # live and gate: unchanged
    mqh = render_limits_mqh(lim, "h")
    assert "#define BG_FORWARD_RISK_PER_TRADE_PCT 0.3" in mqh and "#define BG_FORWARD_MODULE_DAILY_LOSS_PCT 1.2" in mqh
    m = _passed(root)
    entries = [{"name": m.name, "version": m.version, "module": m, "params": m.grid()[0], "magic": 78001}]
    head = {k: FW.render_host(entries, f"{k}-x", k, root).split("#include <Botterter/Gold/Framework.mqh>")[0]
            for k in ("forward", "live")}
    assert "#define BOTTERTER_GOLD_FORWARD" in head["forward"] and "#define BOTTERTER_GOLD_LIVE" not in head["forward"]
    assert "#define BOTTERTER_GOLD_LIVE" in head["live"] and "#define BOTTERTER_GOLD_FORWARD" not in head["live"]
    with pytest.raises(KeyError):
        FW.render_host(entries, "x", "demo", root)
    for kind in ("forward", "live"):                                  # both hosts hand the server's answers over
        assert "g_fw.Transaction(trans, request, result);" in FW.render_host(entries, "x", kind, root)


def _mql(name: str) -> str:
    return (ROOT / "mql5" / "Include" / "Botterter" / "Gold" / name).read_text(encoding="utf-8")


def test_the_framework_leaves_out_the_shared_limits_only_in_a_forward_build():
    fw, risk = _mql("Framework.mqh"), _mql("Risk.mqh")
    top = fw.split("#include <Botterter/Gold/GoldRiskLimits.mqh>")[0]
    assert "#ifdef BOTTERTER_GOLD_LIVE\n#undef BOTTERTER_GOLD_FORWARD" in top
    off = [x.split("#endif")[0] for x in fw.split("#ifndef BOTTERTER_GOLD_FORWARD")[1:]]
    assert len(off) == 2 and '"open_risk"' in off[0] and "BG_ACCOUNT_DAILY_LOSS_PCT" in off[1]
    assert fw.count("BG_MAX_OPEN_RISK_PCT") == off[0].count("BG_MAX_OPEN_RISK_PCT")
    assert "BG_USE_MODULE_DAY_PCT / 100.0)\n            s.day_halted = true;" in fw
    assert "BG_MODULE_DAILY_LOSS_PCT" not in fw
    fwd, rest = risk.split("#ifdef BOTTERTER_GOLD_FORWARD\n")[1].split("#endif")[0].split("#else")
    assert "BG_FORWARD_RISK_PER_TRADE_PCT" in fwd and "BG_FORWARD_MODULE_DAILY_LOSS_PCT" in fwd
    assert "BG_RISK_PER_TRADE_PCT" in rest and "BG_MODULE_DAILY_LOSS_PCT" in rest
    assert "BG_STOP_PCT" in fw                                         # the account stop holds on the demo too


def test_the_framework_sends_chart_entries_without_waiting_and_works_flat_modules_first():
    fw = _mql("Framework.mqh")
    assert "m_async = !m_tester;" in fw                                # the tester keeps the waiting call (the gate)
    assert "bool sent = waited ? Send(req, res) : SendAsync(req, res);" in fw
    # refused at once by the terminal, or later by the server: sent again where that can help (found in the tester)
    assert "if(!sent && !waited && MayResend(res.retcode))" in fw and "if(MayResend(code))" in fw
    assert "s.request_id = waited ? -1 : (long)res.request_id;" in fw   # the terminal's ids start at 0
    tr = fw.split("void              Transaction(const MqlTradeTransaction &trans")[1]
    tr = tr.split("double            Tester(void)")[0]
    assert "trans.type != TRADE_TRANSACTION_REQUEST" in tr and "s.request_id != (long)result.request_id" in tr
    assert 'SkipLog(s, "order_failed", TimeCurrent());\n         s.ClearTrade();' in tr
    tick = fw.split("for(int round = 0; round < 2; round++)")[1].split("// OnTradeTransaction")[0]
    assert "s.busy = (s.pos_ticket != 0 || s.awaiting);" in tick and "if(s.busy == (round == 1))" in tick
    # an entry on its way counts in the live account's open risk: two orders of one tick see each other
    risk = fw.split("double            OpenRisk(double balance)")[1].split("return total;")[0]
    assert "if(s.pos_ticket == 0 && s.awaiting)\n            total += CapRisk(s.risk_money," in risk
    hosts = re.findall(r"#ifdef BG_HOST\n(.*?)#endif", fw, flags=re.S)
    assert sum("CloseOrphans(" in h for h in hosts) == 2               # orphans: closed on the demo as on live


# ---------------------------------------------------------------- the same trades
def _log(magic: int, times: list[str], side: str = "buy") -> pd.DataFrame:
    t = pd.to_datetime(times)
    return pd.DataFrame({"run_id": "fwd-x", "magic": magic, "side": side, "open_time": t,
                         "close_time": t + pd.Timedelta(minutes=30)})


def test_same_trades_is_the_larger_share_of_entries_made_together():
    day = [f"2026-09-{d:02d} 10:00:00" for d in range(1, 11)]
    near = [x.replace("10:00:00", "10:14:00") for x in day[:6]] + ["2026-09-20 10:00:00"] * 2
    a, b = _log(1, day), _log(2, near)
    assert FW.same_trades(pd.concat([a, b]), 1, 2) == pytest.approx(6 / 8)          # 6 of 10 and 6 of 8
    assert FW.same_trades(pd.concat([a, _log(2, near, "sell")]), 1, 2) == 0.0       # the other side
    far = _log(2, [x.replace("10:00:00", "10:16:00") for x in day])
    assert FW.same_trades(pd.concat([a, far]), 1, 2) == 0.0
    few = _log(2, day[:4])                                        # 4 trades: only the other's share counts
    assert FW.same_trades(pd.concat([a, few]), 1, 2) == pytest.approx(0.4)
    assert FW.same_trades(pd.concat([_log(1, day[:4]), few]), 1, 2) is None
    assert FW.same_trades(pd.DataFrame(), 1, 2) is None
    late = pd.Timestamp("2026-09-07")                                               # only what both could have made
    assert FW.same_trades(pd.concat([a, _log(2, day[6:] + ["2026-09-25 10:00:00"])]), 1, 2, late) == pytest.approx(0.8)


def _two_versions(tmp_path, root, monkeypatch, second_times=None):
    """An old version (live) and its improved one (candidate), with the host's log."""
    cfg, g = _fwd_cfg(tmp_path, root)
    old, new = _passed(root, "gold_old_aa"), _passed(root, "gold_old_be")
    ma, mb = (_enter(root, m, _srv_s(date(2026, 9, 1), 0)) for m in (old, new))
    day = [f"2026-09-{d:02d} 10:00:00" for d in range(2, 12)]
    trades = pd.concat([_log(ma, day), _log(mb, second_times or day)])
    monkeypatch.setattr(FW, "host_trades", lambda g, prefix="fwd-": trades)
    for m in (old, new):
        _event(root, m, "alarm")
    with GoldRegistry(root=root) as reg:
        reg.approve(old.name, old.version, "approve", 42, old.sha256)
    return cfg, g, old, new


def _press(root, monkeypatch, g, action: str, m) -> str:
    """The channel's answer to a press on a candidate's question. Discord's own "thinking" answer comes first: it waits
    3 s, and the overlap check reads the whole forward log (2026-12-25)."""
    with monkeypatch.context() as mp:
        mp.setattr("botterter.fx.gold.settings.PROJECT_ROOT", root)
        mp.setattr(P, "settings", lambda: ({}, g))
        log = press(g, action, f"{m.name}@{m.version}")
    assert [x[0] for x in log] == ["defer", "answer"]
    return log[1][1]


def test_only_one_of_the_versions_with_the_same_trades_goes_live(tmp_path, root, monkeypatch):
    cfg, g, old, new = _two_versions(tmp_path, root, monkeypatch)
    text = _press(root, monkeypatch, g, "goldcand", new)
    assert "昇格していません" in text and f"`{old.name}`" in text and "100%" in text
    assert _status(root, old, new) == ["approved", "candidate"]
    # the human takes the old one out of live: the same button now works
    _event(root, old, "live_entered")
    cfg, g2 = cfg, g
    from botterter.fx.gold.live import retire_by_human
    assert retire_by_human(old.name, old.version, 42, "x", root) == "retired"
    text = _press(root, monkeypatch, g2, "goldcand", new)
    assert text.startswith("<@42> ✅") and "本番に昇格しました" in text and _status(root, new) == ["approved"]
    assert "本番候補ではありません（いまの状態: 昇格済み）" in _press(root, monkeypatch, g2, "goldskip", new)


def test_different_trades_do_not_stop_a_promotion_but_an_unreadable_log_does(tmp_path, root, monkeypatch):
    other = [f"2026-09-{d:02d} 15:00:00" for d in range(2, 12)]
    cfg, g, old, new = _two_versions(tmp_path, root, monkeypatch, other)
    with monkeypatch.context() as mp:
        mp.setattr(FW, "host_trades", lambda g, prefix="fwd-": 1 / 0)
        text = _press(root, mp, g, "goldcand", new)
    assert "昇格も見送りもしていません" in text and _status(root, new) == ["candidate"]
    assert "✅" in _press(root, monkeypatch, g, "goldcand", new) and _status(root, old, new) == ["approved", "approved"]


def test_a_candidate_can_be_passed_over(tmp_path, root, monkeypatch):
    cfg, g, old, new = _two_versions(tmp_path, root, monkeypatch)
    assert "⏭" in _press(root, monkeypatch, g, "goldskip", new) and _status(root, new) == ["declined"]


def test_the_promotion_question_names_the_versions_with_the_same_trades(tmp_path, root, monkeypatch):
    from botterter.ops.gold_watch import GoldWatch

    cfg, g, old, new = _two_versions(tmp_path, root, monkeypatch)
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w.state["forward_id"] = 0
    w._gold_settings = lambda: g
    asyncio.run(w.check_forward())
    evs = []
    while not events.empty():
        evs.append(events.get_nowait())
    assert any("（magic 78001" in e["text"] for e in evs)             # an old record without the tier is posted too
    ask = {e["strategy"].split("@")[0]: e["text"] for e in evs if e["kind"] == "gold_candidate"}
    assert "本番の `gold_old_aa`" in ask["gold_old_be"] and "100%" in ask["gold_old_be"]
    assert "先に本番のほうを外して" in ask["gold_old_be"]
    assert "本番候補の `gold_old_be`" in ask["gold_old_aa"]


# ---------------------------------------------------------------- the status post and the report
def test_the_status_post_has_one_line_per_module(tmp_path, root, monkeypatch):
    cfg, g = _fwd_cfg(tmp_path, root)
    ms = [_passed(root, f"gold_level_break_volume_{i:02d}", summary=[STRONG, STANDARD, WEAK][i % 3]) for i in range(30)]
    ts = _srv_s(date(2026, 9, 1), 6)
    for m in ms:
        _enter(root, m, ts)
    _event(root, ms[0], "alarm")
    monkeypatch.setattr(FW, "host_trades", lambda g: pd.DataFrame())
    text = FW.forward_status_text(cfg, g, root, bridge=_AcctBridge([]), now_s=_srv_s(date(2026, 9, 10)))
    lines = [x for x in text.splitlines() if x.startswith("- `")]
    assert len(lines) == 30 and all(f"`{m.name}`" in text for m in ms) and "動いている戦略 30 本（枠 30/30）" in text
    assert "**本番候補・本番（1 本）**" in text and "**強い合格（9 本）**" in text and "**弱い合格（10 本）**" in text
    assert len(text) < 3 * 1900                                         # at most three Discord posts for a full host


def test_the_report_says_the_forward_rules_without_the_result(tmp_path, root):
    cfg, g = _fwd_cfg(tmp_path, root)
    m = _passed(root)
    rows = [{"name": m.name, "version": m.version, "magic": 78001, "status": "forward", "tier": "strong",
             "entered": "2026-12-24", "days": 1, "closes": 2, "r": -3.21, "net": -4567.0}]
    text = FW.write_forward_report(rows, g, root).read_text(encoding="utf-8")
    assert "1 / 30 本" in text and "0.3%" in text and "1.2%" in text and "-3.2" not in text and "4567" not in text


# ---------------------------------------------------------------- which module goes to the gate first
def test_the_evidence_preview_uses_the_gates_windows_and_trials(tmp_path, root, monkeypatch):
    cfg, g = gold_cfg(tmp_path, root)
    monkeypatch.setattr(G, "today", lambda: date(2026, 12, 24))
    from botterter.fx.gold.history import plan

    pl = plan(g, date(2026, 12, 24))
    a, h = pl["segments"][0][1], pl["holdout_start"]
    good = synthetic_trades(a, date(2026, 12, 24), 0.4, late_edge=-5.0, late_from=h)       # the hidden days lose
    p = G.tier_preview(good, grid=2, g=g, root=root)
    assert p["tier"] == "strong" and p["positive_folds"] == p["folds"] == 6 and p["n_trials"] == 2 and p["oos_r"] > 0
    assert G.tier_preview(synthetic_trades(a, h, -0.2), g=g, root=root)["tier"] == "weak"
    # every other gate trial of the lane, whatever its family, raises the bar, like in the gate
    with GoldRegistry(root=root) as reg:
        reg.request_gate("gold_other_aa", "aaaaaaaaaaaa", "gold_session", 40, None)
    q = G.tier_preview(good, grid=2, g=g, root=root)
    assert q["n_trials"] == 42 and q["dsr"] < p["dsr"] and q["oos_r"] == p["oos_r"]
    write_ideas(root, 500)                                                       # and every idea research has tried
    w = G.tier_preview(good, grid=2, g=g, root=root)
    assert w["n_trials"] == 542 and w["dsr"] < q["dsr"] and w["oos_r"] == p["oos_r"]


def test_the_test_command_previews_the_tier_only_for_the_whole_visible_history(tmp_path, root):
    from botterter.fx.gold import tester as T

    cfg, g = gold_cfg(tmp_path, root)
    p = write_module(root)
    tst = T.Tester(cfg, g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    _res, text = G.run_test(p, None, "2025-01-01", G.today().isoformat(), cfg, g, root, tester=tst)
    assert "gate preview" in text and "a pass would be strong" in text
    _res, text = G.run_test(p, None, "2025-06-01", G.today().isoformat(), cfg, g, root, tester=tst)
    assert "gate preview" not in text


# ---------------------------------------------------------------- config
def test_the_config_and_its_checks(tmp_path, root):
    fx = yaml.safe_load((ROOT / "config" / "fx.yaml").read_text(encoding="utf-8"))
    g = load_gold_settings(fx, ROOT)
    assert g["forward"]["max_modules"] == 30 and g["live"]["same_trades_max"] == 0.5
    for bad in (0, 1.2):
        with pytest.raises(ValueError, match="same_trades_max"):
            gold_cfg(tmp_path, root, gold={"live": {"same_trades_max": bad}})
