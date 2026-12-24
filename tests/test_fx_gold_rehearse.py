"""The rehearsal of the GOLD real account on a demo account (2026-12-24, fx/gold/rehearse.py): the same code with books
of its own. The real registry, the real account's files and the real live build must come out of it as they were."""
from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from gold_helpers import ROOT, FakeLauncher, write_module
from test_fx_gold_live import _approved, _drain, _live_cfg, _status, portable_terminal, root  # noqa: F401 - fixtures

from botterter.fx.gold import control as C
from botterter.fx.gold import live as L
from botterter.fx.gold import rehearse as RH
from botterter.fx.gold.forward import HOST_DEFINES, host_trades
from botterter.fx.gold.gate import GoldRefused
from botterter.fx.gold.mql import load_module, pin_module
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import limits_hash, paths
from botterter.fx.gold.tester import TRADE_COLS
from botterter.ops import gold_panel as P



def _forward(root, name):  # noqa: F811
    """A version on the forward demo (no approval)."""
    m = load_module(write_module(root, name), root)
    pin_module(m, root)
    with GoldRegistry(root=root) as reg:
        jid = reg.request_gate(m.name, m.version, m.family, len(m.grid()), None)
        reg.record_gate_result(jid, m.name, m.version, m.family, True, {"x": (True, "")},
                               {"params": m.grid()[0], "tester_slippage": 0.15, "avg_r_per_trade": 0.3,
                                "sd_r_per_trade": 1.0, "oos_max_dd_r": -4.0}, "r.md")
        reg.forward_event(m.name, m.version, "entered", {"magic": reg.slot(m.name, m.version)})
    return m


@pytest.fixture
def pc(tmp_path, root):  # noqa: F811
    """Two versions on the forward demo, an empty live build on the real account."""
    cfg, g = _live_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    a, b = _forward(root, "gold_one_aa"), _forward(root, "gold_two_bb")
    L.update_live_host(cfg, g, root, launcher=fl, force=True)
    _status(g, login="123", build=L.live_state(root)["build_id"], balance="0", equity="0")
    folder = tmp_path / "LIVE" / "MQL5"
    return SimpleNamespace(cfg=cfg, g=g, root=root, fl=fl, a=a, b=b,
                           mq5=folder / "Experts" / "Botterter" / "Gold" / "GoldHostLive.mq5",
                           limits=folder / "Include" / "Botterter" / "Gold" / "GoldRiskLimits.mqh")


def _rows(root, table="forward_events"):  # noqa: F811
    with GoldRegistry(root=root) as reg:
        return [tuple(r) for r in reg.db.execute(f"select * from {table}")]


def _trades(pc, m, magic, rs, run_id):
    """Closed trades in the demo account's log, one a minute until now."""
    t = pd.Timestamp(C.server_now(pc.g), unit="s")
    rows = [{"run_id": run_id, "module": m.name, "version": m.version, "magic": magic, "position_id": i, "side": "buy",
             "lots": 0.01, "conviction": 1.0, "signal_time": x, "signal_bid": 2650.0, "signal_ask": 2650.3,
             "open_time": x, "open_price": 2650.3, "sl": 2643.0, "tp": 2664.0, "sl_dist": 7.0, "risk_money": 1000.0,
             "spread_cost": 40.0, "close_time": x, "close_price": 2643.3, "close_reason": "sl", "profit": 1000 * r,
             "commission": 0.0, "swap": 0.0, "net": 1000 * r, "r": r, "hold_min": 1.0}
            for i, r in enumerate(rs) for x in [(t - pd.Timedelta(minutes=len(rs) - i)).strftime("%Y.%m.%d %H:%M:%S")]]
    p = L.host_dir(pc.g) / "host_777.csv"
    pd.DataFrame(rows, columns=TRADE_COLS).to_csv(p, index=False)


def _on(pc, login, ago=0, **kw):
    """The live MT5 is logged in to this account now: the other one's status file is older."""
    now = int(time.time()) - ago
    for s in L.read_statuses(pc.g, "live"):
        if s["login"] != login:
            _status(pc.g, **{**s, "ts_utc": str(now - 60)})
    st = L.live_state(pc.root)
    _status(pc.g, login=login, **{"build": st["build_id"], "trade_mode": "demo" if login == "777" else "real",
                                  "ts_utc": str(now), "server_time": str(C.server_now(pc.g, now)), **kw})


def _start(pc, limits=None):
    return RH.start(pc.cfg, pc.g, pc.root, limits, launcher=pc.fl)


def test_the_forward_modules_run_with_the_live_code_and_the_real_records_stay(pc):
    before = [_rows(pc.root, t) for t in ("forward_events", "approvals")]
    text = _start(pc)
    assert "モジュール 2 本" in text and "まだデモ口座ではありません" in text
    mq5 = pc.mq5.read_text(encoding="utf-8")
    assert "#define BOTTERTER_GOLD_LIVE\n#define BOTTERTER_GOLD_REHEARSE\n" in mq5 and pc.b.version in mq5
    build = re.search(r'g_fw.Init\("([^"]+)"', mq5)[1]
    assert build.startswith("rehearse-") and L.live_state(pc.root)["build_id"] == build
    with L.registry(pc.root) as reg:
        assert {reg.status(m.name, m.version) for m in (pc.a, pc.b)} == {"live"}
        assert reg.slots() == {78001: (pc.a.name, pc.a.version), 78002: (pc.b.name, pc.b.version)}
    assert [_rows(pc.root, t) for t in ("forward_events", "approvals")] == before
    assert not (pc.root / "secrets" / "gold_approvals.jsonl").exists()
    _on(pc, "777")
    assert L.load_state(pc.g, pc.root)[0] == "ok"
    assert "up to date" in L.update_live_host(pc.cfg, pc.g, pc.root, launcher=pc.fl)        # the worker's next cycle
    assert "REHEARSAL" in L.status_text(pc.g, pc.root)


def test_a_module_leaves_the_rehearsal_only(pc):
    _start(pc)
    _on(pc, "777", control="99999999999", ago=-2)                                     # it answers at once
    text = P.remove(pc.g, f"{pc.a.name}@{pc.a.version}", 7, pc.root)
    assert text.startswith("⏹")
    out = L.update_live_host(pc.cfg, pc.g, pc.root, launcher=pc.fl)
    assert "1 modules" in out and f"gold_two_bb_{pc.b.version}" in pc.mq5.read_text(encoding="utf-8")
    assert "モジュール" in _start(pc, {"live_week_loss_pct": 0.1})                    # built again with another limit
    assert "gold_one_aa" not in pc.mq5.read_text(encoding="utf-8")                    # and what left stays out
    with GoldRegistry(root=pc.root) as reg:
        assert reg.status(pc.a.name, pc.a.version) == "forward"


def test_the_rule_judges_the_rehearsals_trades(pc):
    _trades(pc, pc.b, 78002, [-1.0] * 7, "live-old")
    _start(pc)
    assert [r["trades"] for r in L.judge_live(pc.g, pc.root)] == [0, 0]
    _trades(pc, pc.b, 78002, [-1.0] * 7, "rehearse-x")                                # 1.5 x the gate's 4 R
    rows = {r["name"]: r for r in L.judge_live(pc.g, pc.root)}
    assert rows["gold_two_bb"]["trades"] == 7 and "外す基準の 6.0R" in rows["gold_two_bb"]["why"]
    assert "live_retired" in L.evaluate_live(pc.g, pc.root)[0]
    assert [s["magic"] for s in C.read_control(pc.g)["stops"]] == [78002]
    with GoldRegistry(root=pc.root) as reg:
        assert reg.status(pc.b.name, pc.b.version) == "forward"


def test_the_hosts_ask_for_the_price_of_a_stop_before_a_signal_needs_it():
    """2026-12-25: on the rehearsal's account MT5 answered the first loss calculation after every start with 0 (USDJPY was
    not loaded), and the first signal was skipped as `lots`. The terminal itself cannot be tested here: the text is."""
    d = ROOT / "mql5" / "Include" / "Botterter" / "Gold"
    fw, risk = ((d / f).read_text(encoding="utf-8") for f in ("Framework.mqh", "Risk.mqh"))
    init = fw.split("int               Init(string run_id")[1].split("bool              CheckKill(void)")[0]
    assert init.index("m_risk.Init(m_symbol);") < init.index("CheckPrice();") < init.index("RestorePos(s);")
    timer = fw.split("void              Timer(void)")[1].split("void              Tick(void)")[0]
    assert timer.index("CheckPrice();") < timer.index("if(Idle())")
    for text in (init, timer):                                    # the tester's path stays as it was
        assert re.search(r"#ifdef BG_HOST\s+(if\(!m_tester\)\s+)?CheckPrice\(\);", text)
    entry = fw.split("void              Open(CGoldSlot *s, int dir")[1].split("ZeroMemory(req);")[0]
    assert 'SkipLog(s, m_risk.Priced() ? "lots" : "no_price", now);' in entry and 'SkipLog(s, "no_price", now);' in entry
    assert '"price_ok=" + (m_price_ok ? "1" : "0")' in fw
    price = risk.split("double            LossPerLot(double sl_dist)")[1].split("double            RiskMoney")[0]
    assert price.index("m_priced = false;") < price.index("OrderCalcProfit(") < price.index("m_priced = (profit < 0.0);")


def test_an_account_without_a_trade_yet_has_an_empty_log(pc):
    """(2026-12-24, seen when the first rehearsal began) On an account of its own for the first time, the EA's log has no
    header on the disk before the first trade or the EA's end: the panel and every evaluation failed until then."""
    _start(pc)
    _on(pc, "777")
    _trades(pc, pc.a, 78001, [1.0], "rehearse-x")
    log = L.host_dir(pc.g) / "host_777.csv"
    log.rename(log.with_name("host_776.csv"))
    log.write_bytes(b"")
    assert len(host_trades(pc.g, "rehearse-")) == 1                                    # the other accounts' still count
    assert "リハーサル中" in P.panel_text(P.snapshot(pc.cfg, pc.g, pc.root))
    log.with_name("host_776.csv").unlink()
    assert len(host_trades(pc.g, "rehearse-")) == 0 and len(P.snapshot(pc.cfg, pc.g, pc.root)["trades"]) == 0


def test_a_limit_can_be_tried_out(pc):
    _start(pc)
    first = L.live_state(pc.root)["build_id"]
    assert f'"{limits_hash(pc.root)}"' in pc.limits.read_text(encoding="utf-8")
    text = _start(pc, {"live_week_loss_pct": 0.1})
    assert "live_week_loss_pct = 0.1" in text and L.live_state(pc.root)["build_id"] != first
    mqh = pc.limits.read_text(encoding="utf-8")
    assert "#define BG_LIVE_WEEK_LOSS_PCT 0.1\n" in mqh and f'"{RH.limits(pc.root)[1]}"' in mqh
    assert "#define BG_LIVE_MONTH_LOSS_PCT 15.0\n" in mqh
    _on(pc, "777", balance="300000", equity="300000")
    snap = P.snapshot(pc.cfg, pc.g, pc.root)
    assert P.room(snap["status"], snap["limits"])["今週"] == pytest.approx(300)
    assert "リハーサル中" in P.panel_text(snap)
    for bad in ({"risk_per_trade_pct": 1.0}, {"live_nothing": 1.0}, {"live_week_loss_pct": 0.0}):
        with pytest.raises(GoldRefused):
            _start(pc, bad)


def test_what_stops_a_rehearsal_from_starting(pc, monkeypatch):
    _on(pc, "123", positions="1")
    with pytest.raises(GoldRefused, match="建玉が 1 件"):
        _start(pc)
    _on(pc, "123")
    paths(pc.root).research_lock.write_text("x", encoding="utf-8")
    with pytest.raises(GoldRefused, match="研究"):
        _start(pc)
    paths(pc.root).research_lock.unlink()
    with monkeypatch.context() as m:
        m.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", "1")
        with pytest.raises(GoldRefused):
            _start(pc)
    pc.fl.compile_outs = ["Result: 1 errors, 0 warnings"]
    with pytest.raises(GoldRefused, match="始められませんでした"):
        _start(pc)
    assert RH.running(pc.root) is None and L.live_state(pc.root)["build_id"].startswith("live-")
    with RH.alone(pc.root) as ok:
        assert ok
        assert "another process" in L.update_live_host(pc.cfg, pc.g, pc.root, launcher=pc.fl)
        assert "another process" in L.evaluate_live(pc.g, pc.root)[0]
    with GoldRegistry(root=pc.root) as reg:
        for m in (pc.a, pc.b):
            reg.forward_event(m.name, m.version, "removed", {})
    with pytest.raises(GoldRefused, match="モジュールがありません"):
        _start(pc)


def test_the_real_accounts_halt_and_baselines_wait(pc):
    d = L.host_dir(pc.g)
    for f, text in (("halt_123.txt", "week_loss: x\t2026.12.20 10:00:00\n"), ("host_123_start.txt", "300000\n"),
                    ("peak_123.txt", "310000\n")):
        (d / f).write_text(text, encoding="utf-8")
    _start(pc)
    assert [h["login"] for h in L.halts(pc.g)] == ["123"]                    # the rehearsal's build is not loaded yet
    _on(pc, "777")
    (d / "halt_777.txt").write_text("week_loss: y\t2026.12.24 10:00:00\n", encoding="utf-8")
    assert [h["login"] for h in L.halts(pc.g)] == ["777"]
    L.resume_live(pc.g)
    assert not (d / "halt_777.txt").exists() and (d / "resume_777.txt").exists()
    assert (d / "halt_123.txt").exists() and not (d / "resume_123.txt").exists()
    assert (d / "peak_123.txt").read_text(encoding="utf-8") == "310000\n"


def test_the_end_clears_the_demo_account_and_builds_the_real_host_again(pc):
    real = L.live_state(pc.root)["build_id"]
    _start(pc)
    d = L.host_dir(pc.g)
    for f in ("halt_777.txt", "peak_777.txt", "resume_777.txt", "host_777_start.txt", "pos_777_78001.txt",
              "host_777.csv", "peak_123.txt"):
        (d / f).write_text("1\n", encoding="utf-8")
    C.set_pause(pc.g, True)
    _on(pc, "777")
    with pytest.raises(GoldRefused, match="本番口座にログインし直して"):
        RH.end(pc.cfg, pc.g, pc.root, launcher=pc.fl)
    _on(pc, "123")                                                           # logged in to the real account again
    assert "本番口座では何もしません" in P.panel_text(P.snapshot(pc.cfg, pc.g, pc.root))
    text = RH.end(pc.cfg, pc.g, pc.root, launcher=pc.fl)
    assert "リハーサルを終えました" in text and real in text
    assert RH.running(pc.root) is None and L.live_state(pc.root)["build_id"] == real
    mq5 = pc.mq5.read_text(encoding="utf-8")
    assert "BOTTERTER_GOLD_REHEARSE" not in mq5 and "gold_one_aa" not in mq5
    left = sorted(f.name for f in d.iterdir() if "777" in f.name)
    assert left == ["host_777.csv"] and (d / "peak_123.txt").exists()
    assert C.read_control(pc.g)["pause"] is False
    with pytest.raises(GoldRefused, match="動いていません"):
        RH.end(pc.cfg, pc.g, pc.root, launcher=pc.fl)


def test_an_approved_version_comes_back_after_the_rehearsal(pc):
    m = _approved(pc.root, "gold_live_cc")
    L.update_live_host(pc.cfg, pc.g, pc.root, launcher=pc.fl)
    before = _rows(pc.root)
    assert "モジュール 3 本" in _start(pc)
    _on(pc, "123")
    assert "1 modules" in RH.end(pc.cfg, pc.g, pc.root, launcher=pc.fl)
    assert m.version in pc.mq5.read_text(encoding="utf-8") and _rows(pc.root) == before


def test_the_watch_tells_a_rehearsal_apart(pc):
    from botterter.ops.gold_watch import GoldWatch

    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=pc.root)
    w._gold_settings = lambda: pc.g
    asyncio.run(w.check_rehearsal())
    assert events.empty()
    # the human logs in to the demo account first: told once, and no "real account again" when the rehearsal begins
    w.state["live_stopped"], w.state["alerted"] = ["x@1"], {"live_stale": 1.0, "live_demo": 1.0, "worker": 2.0}
    _start(pc)
    asyncio.run(w.check_rehearsal())
    asyncio.run(w.check_live())
    asyncio.run(w.check_rehearsal())
    sent = _drain(events)
    assert len(sent) == 1 and sent[0]["text"].startswith("🧪 リハーサル: ") and "2 本" in sent[0]["text"]
    assert w.state["live_stopped"] == [] and w.state["alerted"] == {"worker": 2.0}
    with L.registry(pc.root) as reg:
        reg.forward_event(pc.a.name, pc.a.version, "live_retired", {"why": "試験"})
    asyncio.run(w.check_rehearsal())
    asyncio.run(w.check_forward())
    assert [e["text"][:30] for e in _drain(events)] == ["🧪 リハーサル: ⏹ GOLD `gold_one_aa` "[:30]]
    _on(pc, "123")
    RH.end(pc.cfg, pc.g, pc.root, launcher=pc.fl)
    asyncio.run(w.check_rehearsal())
    sent = _drain(events)
    assert len(sent) == 1 and sent[0]["text"].startswith("🧪 GOLD 本番のリハーサルを終えました")


def test_a_rehearsal_build_does_nothing_on_a_real_account():
    fw = (ROOT / "mql5" / "Include" / "Botterter" / "Gold" / "Framework.mqh").read_text(encoding="utf-8")
    assert "#ifndef BOTTERTER_GOLD_REHEARSE\n#define BG_REAL_MONEY\n#endif" in fw
    assert fw.count("BG_REAL_MONEY") == 2                                              # defined there, used in CanSend
    can = fw[fw.index("bool              CanSend(void)"):]
    assert can.index("#ifdef BG_REAL_MONEY\n      return true;\n#else") < can.index("ACCOUNT_TRADE_MODE_DEMO")
    for fn, idle in (("void              Timer(void)", "if(Idle())"), ("void              Tick(void)", "|| Idle())"),
                     ("int               Init(", "if(Idle())"), ("void              Deinit(", "&& !Idle()")):
        body = fw[fw.index(fn):]
        first = min(body.find(x) for x in ("CheckKill()", "OpenLog()", "WriteTesterFiles()") if x in body)
        assert 0 < body.index(idle) < first, fn
    # nor on the account of the forward demo, whose status file it leaves alone
    assert "return !CanSend() || m_taken;" in fw and 'line == "kind=forward"' in fw
    assert "if(m_tester || m_probe || m_taken)\n         return;\n      datetime gmt" in fw
    assert "REHEARSE" not in HOST_DEFINES["live"] + HOST_DEFINES["forward"]
    src = "".join(p.read_text(encoding="utf-8") for p in Path(ROOT / "src" / "botterter").rglob("*.py"))
    assert src.count('"rehearse": "#define') == 1
