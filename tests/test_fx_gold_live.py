"""GOLD EA lane, the live account (human decision 2026-12-22): the worker builds the approved versions into the live
terminal, retires versions that fall far below their backtest, the live kill / resume files, the live host's status
file on Discord (approvals channel, buttons), and the framework's live halts and release rules."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from gold_helpers import ROOT, FakeLauncher, gold_cfg, make_root, write_module

from botterter.fx.gold import live as L
from botterter.fx.gold.forward import server_date
from botterter.fx.gold.gate import GoldRefused
from botterter.fx.gold.mql import load_module, pin_module
from botterter.fx.gold.registry import GoldRegistry

REAL_NONPORTABLE = L.nonportable_pids


@pytest.fixture
def root(tmp_path, monkeypatch):
    r = make_root(tmp_path)
    monkeypatch.setattr("botterter.fx.gold.settings.PROJECT_ROOT", r)
    for k in ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_BULK_CUTOFF_MS", "BOTTERTER_GOLD_RUN"):
        monkeypatch.delenv(k, raising=False)
    return r


@pytest.fixture(autouse=True)
def portable_terminal(monkeypatch):
    """No process query in tests: the live terminal counts as started with /portable."""
    monkeypatch.setattr(L, "nonportable_pids", lambda term: [])


def _live_cfg(tmp_path, root, install: bool = True, restart: bool = False):
    term = tmp_path / "LIVE"
    term.mkdir(exist_ok=True)
    if install:
        (term / "terminal64.exe").write_text("", encoding="utf-8")
        (term / "MetaEditor64.exe").write_text("", encoding="utf-8")
    return gold_cfg(tmp_path, root, gold={"live": {"terminal": str(term / "terminal64.exe"), "restart": restart}})


def _approved(root, name="gold_ema_cross", summary=None, **kw):
    """A version that passed the gate, entered the forward host, met the rule and was approved on Discord."""
    m = load_module(write_module(root, name, **kw), root)
    pin_module(m, root)
    with GoldRegistry(root=root) as reg:
        jid = reg.request_gate(m.name, m.version, m.family, len(m.grid()), None)
        s = {"params": m.grid()[0], "tester_slippage": 0.15, "avg_r_per_trade": 0.3, "sd_r_per_trade": 1.0,
             "oos_max_dd_r": -10.0, **(summary or {})}
        reg.record_gate_result(jid, m.name, m.version, m.family, True, {"x": (True, "")}, s, "r.md")
        magic = reg.slot(m.name, m.version)
        reg.forward_event(m.name, m.version, "entered", {"magic": magic})
        reg.forward_event(m.name, m.version, "alarm", {"why": "test"})
        reg.approve(m.name, m.version, "approve", 42, m.sha256)
    return m


def _status(g, login="123", whole=False, **kw):
    """The live host's status file (whole: moved into place at once, as the EA does it, for tests with a second
    thread)."""
    d = L.host_dir(g)
    d.mkdir(parents=True, exist_ok=True)
    s = {"kind": "live", "build": "live-x", "ts_utc": str(int(time.time())), "server_time": str(int(time.time())),
         "login": login, "trade_mode": "real", "currency": "JPY", "connected": "1", "terminal_trade_allowed": "1",
         "ea_trade_allowed": "1", "modules": "1", "positions": "0", "balance": "100000", "equity": "100000",
         "start_balance": "100000", "peak": "100000", "day_start_balance": "100000", "week_net": "0",
         "month_net": "0", "killed": "0", "halt": "", "news_ok": "1", **kw, "end": "1"}
    p = d / f"status_{login}.txt"
    f = p.with_suffix(".tmp") if whole else p
    f.write_text("".join(f"{k}={v}\n" for k, v in s.items()), encoding="utf-8")
    if whole:
        os.replace(f, p)


def test_a_status_file_that_is_being_replaced_is_read_again(tmp_path, root, monkeypatch):
    _, g = _live_cfg(tmp_path, root)
    _status(g)
    real, refused = Path.read_text, []

    def read_text(p, *a, **kw):
        if p.name.startswith("status_") and len(refused) < 2:
            refused.append(p)
            raise PermissionError(13, "in use")
        return real(p, *a, **kw)
    monkeypatch.setattr(Path, "read_text", read_text)
    assert L.live_status(g)["login"] == "123" and len(refused) == 2


# ---------------------------------------------------------------- the live build
def test_the_live_host_is_built_after_an_approval_and_entered_once(tmp_path, root):
    cfg, g = gold_cfg(tmp_path, root)
    assert "not set up" in L.update_live_host(g, root)
    cfg, g = _live_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    assert "no approved" in L.update_live_host(g, root, launcher=fl)
    assert "0 modules" in L.update_live_host(g, root, launcher=fl, force=True)    # the first setup: empty host
    mq5 = tmp_path / "LIVE" / "MQL5" / "Experts" / "Botterter" / "Gold" / "GoldHostLive.mq5"
    assert mq5.exists() and "#define BOTTERTER_GOLD_LIVE" in mq5.read_text(encoding="utf-8")
    m = _approved(root)
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "approved"
    out = L.update_live_host(g, root, launcher=fl)
    assert "1 modules" in out, out
    text = mq5.read_text(encoding="utf-8")
    assert m.version in text and mq5.with_suffix(".ex5").exists()
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "live"
        assert [e["event"] for e in reg.forward_events(m.name, m.version)].count("live_entered") == 1
    assert "up to date" in L.update_live_host(g, root, launcher=fl)
    st = json.loads(L.live_state_path(root).read_text(encoding="utf-8"))
    assert st["modules"][0]["magic"] == 78001 and st["build_id"].startswith("live-")
    # the forward demo keeps running a live version
    from botterter.fx.gold.forward import ACTIVE

    assert "live" in ACTIVE


def test_a_new_module_waits_until_the_live_host_is_flat_but_a_removal_does_not(tmp_path, root):
    cfg, g = _live_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    a = _approved(root, "gold_one_aa")
    L.update_live_host(g, root, launcher=fl)
    b = _approved(root, "gold_two_bb")
    _status(g, positions="1")
    out = L.update_live_host(g, root, launcher=fl)
    assert "wait until the live host is flat" in out and b.name in out
    with GoldRegistry(root=root) as reg:
        assert reg.status(b.name, b.version) == "approved"
    _status(g, positions="1", ts_utc=str(int(time.time()) - 3600))      # stale: the host is not running
    assert "2 modules" in L.update_live_host(g, root, launcher=fl)
    with GoldRegistry(root=root) as reg:
        assert reg.status(b.name, b.version) == "live"
    _status(g, positions="1")
    assert L.retire_by_human(a.name, a.version, 7, "x", root) == "retired"
    assert L.retire_by_human(a.name, a.version, 7, "x", root) == "already retired"
    out = L.update_live_host(g, root, launcher=fl)
    assert "1 modules" in out, out
    with GoldRegistry(root=root) as reg:
        assert reg.status(a.name, a.version) == "retired"
        assert [e["event"] for e in reg.forward_events(a.name, a.version)].count("live_retired") == 1


def test_the_live_host_needs_a_journaled_approval_and_no_research_session(tmp_path, root, monkeypatch):
    cfg, g = _live_cfg(tmp_path, root)
    m = _approved(root)
    with GoldRegistry(root=root) as reg:
        reg.db.execute("delete from approvals")
        reg.db.commit()
        reg.db.execute("insert into approvals (ts, name, version, decision, user_id, module_hash) values (?, ?, ?, ?, "
                       "?, ?)", (time.time(), m.name, m.version, "approve", "1", m.sha256))
        reg.db.commit()
    (root / "secrets" / "gold_approvals.jsonl").unlink()
    fl = FakeLauncher(root, tmp_path / "common")
    assert "no approved" in L.update_live_host(g, root, launcher=fl)
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", "1")
    with pytest.raises(GoldRefused, match="research"):
        L.update_live_host(g, root, launcher=fl)


def test_the_live_terminal_must_be_its_own(tmp_path, root):
    with pytest.raises(ValueError, match="tester"):
        gold_cfg(tmp_path, root, gold={"live": {"terminal": str(tmp_path / "MT5" / "terminal64.exe")}})
    fwd = tmp_path / "FWD"
    bridges = {"f": {"terminal": str(fwd / "terminal64.exe"), "role": "ea_host", "port": 1}}
    with pytest.raises(ValueError, match="forward"):
        gold_cfg(tmp_path, root, gold={"forward_bridge": "f", "live": {"terminal": str(fwd / "terminal64.exe")}},
                 bridges=bridges)


# ---------------------------------------------------------------- the live evaluation
def _live_trades(magic: int, start: date, days: int, r_mean: float, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows, d, n = [], start, 0
    while n < days:
        d += timedelta(days=1)
        if d.weekday() >= 5:
            continue
        n += 1
        for k in range(3):
            r = float(rng.normal(r_mean, 1.0))
            t = pd.Timestamp(datetime(d.year, d.month, d.day, 9 + 3 * k))
            rows.append({"run_id": "live-abc", "magic": magic, "side": "buy", "signal_time": t, "open_time": t,
                         "signal_bid": 2000.0, "signal_ask": 2000.2, "open_price": 2000.25, "close_time": t,
                         "close_reason": "tp", "lots": 0.01, "conviction": 1.0, "risk_money": 1000.0, "r": r,
                         "net": r * 1000.0})
    return pd.DataFrame(rows)


def test_a_live_version_far_below_its_backtest_is_retired(tmp_path, root):
    cfg, g = _live_cfg(tmp_path, root)
    m = _approved(root)
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    with GoldRegistry(root=root) as reg:
        reg.db.execute("update forward_events set ts = ? where event = 'live_entered'", (time.time() - 90 * 86400,))
        reg.db.commit()
    start = server_date(time.time() - 89 * 86400, "ny_close")
    good = _live_trades(78001, start, 40, 0.3)
    assert L.evaluate_live(g, root, trades=good) == []
    row = L.judge_live(g, root, trades=good)[0]
    assert (row["trades"], len(row["rs"]), row["why"]) == (120, 120, None)
    bad = _live_trades(78001, start, 40, -0.8, seed=1)
    out = L.evaluate_live(g, root, trades=bad)
    assert len(out) == 1 and "live_retired" in out[0] and "外す基準の 15.0R" in out[0]
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "retired"
    assert L.evaluate_live(g, root, trades=bad) == []                 # recorded once


def test_a_version_removed_from_the_forward_demo_leaves_live(tmp_path, root):
    cfg, g = _live_cfg(tmp_path, root)
    m = _approved(root)
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, "removed", {"why": "forward drawdown"})
    out = L.evaluate_live(g, root, trades=pd.DataFrame())
    assert len(out) == 1 and "フォワードデモから外れました" in out[0]
    assert "0 modules" in L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"))


# ---------------------------------------------------------------- kill / resume
def test_live_kill_and_resume_files(tmp_path, root):
    cfg, g = _live_cfg(tmp_path, root)
    assert L.resume_live(g) == ["nothing was stopped"]
    p = L.kill_live(g, True, "7")
    assert p.name == "botterter_gold_kill_live" and p.exists()
    _status(g, login="555")
    d = L.host_dir(g)
    (d / "halt_555.txt").write_text("week_loss: -8100 this week\t2026.12.22 10:00:00\n", encoding="utf-8")
    for f in ("host_555_start.txt", "peak_555.txt", "host_999_start.txt"):
        (d / f).write_text("100000", encoding="utf-8")
    assert L.halts(g)[0]["login"] == "555" and "week_loss" in L.halts(g)[0]["reason"]
    out = L.resume_live(g, "7")
    assert any("kill" in x for x in out) and any("555" in x for x in out)
    assert not p.exists() and not (d / "halt_555.txt").exists()
    assert not (d / "host_555_start.txt").exists() and not (d / "peak_555.txt").exists()
    assert (d / "host_999_start.txt").exists()                        # another account (the demo) is untouched
    assert (d / "resume_555.txt").read_text(encoding="utf-8").strip() == "0"
    txt = L.status_text(g, root)
    assert "LIVE KILL SWITCH ON" not in txt and "HALTED" not in txt and "login 555 real JPY" in txt


# ---------------------------------------------------------------- Discord
def test_only_promotion_questions_go_to_the_gold_approvals_channel():
    from botterter.ops.discord_bot import route

    full = {"alerts": 1, "approvals": 2, "gold": 4, "gold_approvals": 7}
    assert route({"kind": "gold_candidate", "domain": "gold"}, full) == "gold_approvals"
    for kind in ("gold_live", "gold_result", "alert", "gate", "autofix", "decision"):
        assert route({"kind": kind, "domain": "gold"}, full) == "gold"
    assert route({"kind": "daily", "domain": "gold"}, full) == "gold"
    no = {"alerts": 1, "approvals": 2, "gold": 4}
    assert route({"kind": "gold_live", "domain": "gold"}, no) == "gold"        # never the HL approvals channel
    assert route({"kind": "gold_live", "domain": "gold"}, {"approvals": 2}) is None
    src = (ROOT / "src" / "botterter" / "ops" / "discord_bot.py").read_text(encoding="utf-8")
    assert '"本番に昇格"' in src and "DISCORD_CHANNEL_GOLD_APPROVALS" in src
    assert "DISCORD_CHANNEL_GOLD_APPROVALS=" in (ROOT / "scripts" / "setup_secrets.ps1").read_text(encoding="utf-8")


def _drain(q: asyncio.Queue) -> list[dict]:
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


def test_the_watch_posts_live_entries_halts_kills_and_a_dead_live_host(tmp_path, root):
    from botterter.ops.gold_watch import GoldWatch

    cfg, g = _live_cfg(tmp_path, root)
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w._gold_settings = lambda: g
    m = _approved(root)
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    asyncio.run(w.tick())
    evs = _drain(events)
    live = [e for e in evs if e["kind"] == "gold_live"]
    entered = next(e for e in live if "組み込みました" in e["text"])
    assert entered["view"] == "module" and entered["strategy"] == f"{m.name}@{m.version}"
    assert any("状態ファイルがありません" in e["text"] for e in live)           # built but not running
    _status(g, login="555", terminal_trade_allowed="0")
    asyncio.run(w.tick())
    texts = [e["text"] for e in _drain(events)]
    assert any("自動売買" in t for t in texts)
    (L.host_dir(g) / "halt_555.txt").write_text("peak_dd: equity 79000\t2026.12.22\n", encoding="utf-8")
    L.kill_live(g, True)
    asyncio.run(w.tick())
    evs = _drain(events)
    halt = next(e for e in evs if "自動停止" in e["text"])
    assert halt["view"] == "halt" and "最高値からの下落" in halt["text"]
    assert any("全停止が入りました" in e["text"] for e in evs)
    asyncio.run(w.tick())
    assert not any("自動停止" in e["text"] for e in _drain(events))           # once
    L.resume_live(g)
    asyncio.run(w.tick())
    texts = [e["text"] for e in _drain(events)]
    assert any("自動停止が解除" in t for t in texts) and any("全停止が解除" in t for t in texts)


# ---------------------------------------------------------------- the framework (static checks; compiled on the PC)
def test_the_framework_has_the_live_halts_and_the_wider_release_windows():
    fw = (ROOT / "mql5" / "Include" / "Botterter" / "Gold" / "Framework.mqh").read_text(encoding="utf-8")
    news = (ROOT / "mql5" / "Include" / "Botterter" / "Gold" / "News.mqh").read_text(encoding="utf-8")
    live_part = fw.split("#ifdef BOTTERTER_GOLD_LIVE\n   void              LoadPeak(void)")[1].split("#endif")[0]
    for name in ("void              Halt(string reason)", "void              LiveGuard(datetime now, double equity)"):
        assert name in live_part
    for k in ("BG_LIVE_PEAK_DD_PCT", "BG_LIVE_WEEK_LOSS_PCT", "BG_LIVE_MONTH_LOSS_PCT"):
        assert k in live_part
    assert 'BG_KILL_FILE_LIVE "botterter_gold_kill_live"' in fw and 'AcctFile("halt")' in fw
    assert "#define BG_STOP_PCT BG_LIVE_ACCOUNT_STOP_PCT" in fw
    assert "m_news.InWindow(now) || m_news.Blocked(now)" in fw                # no entries without a calendar
    assert "LoadDay(TimeCurrent());" in fw and 'AcctFile("status")' in fw
    assert "BG_NEWS_MAJOR_CODES" in news and "ev.event_code" in news and "BG_NEWS_CALENDAR_STALE_MIN" in news


# ---------------------------------------------------------------- reloading: restart the live terminal
def test_a_new_live_build_restarts_the_live_terminal_and_the_load_is_checked(tmp_path, root):
    cfg, g = _live_cfg(tmp_path, root, restart=True)
    calls = []
    _approved(root)
    out = L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"),
                             restarter=lambda term: calls.append(term) or "live terminal restarted")
    assert calls == [tmp_path / "LIVE"] and out.endswith("live terminal restarted")
    assert L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"),
                              restarter=lambda term: calls.append(term) or "x").startswith("live host up to date")
    assert len(calls) == 1                                           # no build, no restart
    want = json.loads(L.live_state_path(root).read_text(encoding="utf-8"))["build_id"]
    assert L.load_state(g, root)[0] == "waiting"
    _status(g, build="live-old")
    assert L.load_state(g, root, now_s=time.time() + 20 * 60)[0] == "failed"
    _status(g, build=want)
    assert L.load_state(g, root)[0] == "ok"


def test_restart_closes_only_the_live_terminal_gracefully_then_starts_it(tmp_path, monkeypatch):
    cmds, started, kws = [], [], []
    pids = [[4242], [], [4243]]            # running, closed, started again

    def fake_ps(cmd, timeout_s=60):
        cmds.append(cmd)
        if cmd.startswith("Get-CimInstance"):
            return "\n".join(map(str, pids.pop(0) if pids else []))
        return ""

    monkeypatch.setattr(L, "_ps", fake_ps)
    monkeypatch.setattr(L.time, "sleep", lambda s: None)
    monkeypatch.setattr(L.subprocess, "Popen", lambda args, **kw: (started.append(args), kws.append(kw)))
    assert L.restart_terminal(tmp_path / "LIVE") == "live terminal restarted"
    assert str((tmp_path / "LIVE" / "terminal64.exe").resolve()) in cmds[0]
    assert any("CloseMainWindow" in c and "4242" in c for c in cmds) and not any("Stop-Process" in c for c in cmds)
    assert started == [[str(tmp_path / "LIVE" / "terminal64.exe"), "/portable"]]
    if sys.platform == "win32":
        assert kws[0]["startupinfo"].wShowWindow == 7        # minimised, not hidden: it must stay closable (2026-12-24)
    monkeypatch.setattr(L, "terminal_pids", lambda exe: [4242])         # never closes: no force, no start
    started.clear()
    assert L.restart_terminal(tmp_path / "LIVE", close_wait_s=0.01).startswith("FAILED") and started == []


# ---------------------------------------------------------------- the live terminal must run with /portable (2026-12-22)
def test_a_live_terminal_without_portable_is_found_and_nothing_is_built(tmp_path, root, monkeypatch):
    lines = {"out": ""}
    monkeypatch.setattr(L, "nonportable_pids", REAL_NONPORTABLE)      # the real check, a fake process query
    monkeypatch.setattr(L, "_ps", lambda cmd, timeout_s=60: lines["out"])
    lines["out"] = '22772\t"C:\\MT5\\xm_gold_live\\terminal64.exe"\n'
    assert L.nonportable_pids(tmp_path / "LIVE") == [22772]
    lines["out"] = '30508\t"C:\\MT5\\xm_gold_live\\terminal64.exe" /skipupdate:A5 /portable\r\n'
    assert L.nonportable_pids(tmp_path / "LIVE") == []
    lines["out"] = "22768\tC:\\MT5\\xm_gold_live\\terminal64.exe /Portable\n"
    assert L.nonportable_pids(tmp_path / "LIVE") == []
    cfg, g = _live_cfg(tmp_path, root, restart=True)
    _approved(root)
    calls = []
    out = L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"),
                             restarter=lambda term: calls.append(term) or "x", portable=lambda term: [22772])
    assert "without /portable" in out and "FAILED" not in out and calls == []
    assert not L.live_state_path(root).exists()                    # nothing built, nothing restarted
    out = L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"),
                             restarter=lambda term: calls.append(term) or "x", portable=lambda term: [])
    assert "1 modules" in out and calls == [tmp_path / "LIVE"]


def test_the_watch_alerts_a_live_terminal_without_portable(tmp_path, root, monkeypatch):
    from botterter.ops.gold_watch import GoldWatch

    cfg, g = _live_cfg(tmp_path, root)
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w._gold_settings = lambda: g
    monkeypatch.setattr(L, "nonportable_pids", lambda term: [22772])
    asyncio.run(w.tick())
    alert = [e for e in _drain(events) if "/portable" in e["text"]]
    assert len(alert) == 1 and alert[0]["kind"] == "gold_live" and "22772" in alert[0]["text"]
    asyncio.run(w.tick())
    assert not [e for e in _drain(events) if "/portable" in e["text"]]          # once
    monkeypatch.setattr(L, "nonportable_pids", lambda term: [])
    asyncio.run(w.tick())
    assert "live_portable" not in w.state["alerted"]


def test_an_account_funded_after_the_start_gets_its_stops():
    fw = (ROOT / "mql5" / "Include" / "Botterter" / "Gold" / "Framework.mqh").read_text(encoding="utf-8")
    body = fw.split("void              Funded(double equity)")[1].split("// net of the account")[0]
    assert "m_start_balance <= 0.0" in body and "m_start_balance = StartBalance();" in body
    assert "m_day_balance <= 0.0" in body and "m_day_equity = equity;" in body and "m_tester" in body
    tick = fw.split("double equity = AccountInfoDouble(ACCOUNT_EQUITY);\n      Funded(equity);")
    assert len(tick) == 2 and tick[1].lstrip().startswith("if(equity < m_start_balance * BG_STOP_PCT")


# ---------------------------------------------------------------- the live trial (human decision 2026-12-22, option A)
def test_the_live_trial_retires_a_module_that_lost_its_budget_and_records_a_pass(tmp_path, root):
    cfg, g = _live_cfg(tmp_path, root)
    a = _approved(root)
    b = _approved(root, name="gold_two_bb")
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    with GoldRegistry(root=root) as reg:
        ma, mb = reg.slot(a.name, a.version), reg.slot(b.name, b.version)
        assert reg.status(a.name, a.version) == reg.status(b.name, b.version) == "live"
    assert L.parse_trials({"trial": f"{ma}:12:-5100.00:5000.00:failed;{mb}:3:200.00:5000.00:trial;x:1"}) == {
        ma: {"closes": 12, "net": -5100.0, "limit": 5000.0, "state": "failed"},
        mb: {"closes": 3, "net": 200.0, "limit": 5000.0, "state": "trial"}}
    _status(g, trial=f"{ma}:12:-5100.00:5000.00:failed;{mb}:3:200.00:5000.00:trial")
    out = L.check_trials(g, root)
    assert len(out) == 1 and "試用期間の損失" in out[0] and "-5,100" in out[0] and a.name in out[0]
    with GoldRegistry(root=root) as reg:
        assert reg.status(a.name, a.version) == "retired" and reg.status(b.name, b.version) == "live"
    assert L.check_trials(g, root) == []                                     # once
    built = L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    assert "1 modules" in built                                              # the next build drops it
    _status(g, trial=f"{mb}:30:900.00:5000.00:passed")
    assert "live trial passed" in L.check_trials(g, root)[0]
    assert L.check_trials(g, root) == []
    with GoldRegistry(root=root) as reg:
        assert reg.status(b.name, b.version) == "live"                       # a pass changes nothing else
    _status(g, trial=f"{mb}:30:900.00:5000.00:passed", ts_utc=str(int(time.time()) - 3600))
    assert L.check_trials(g, root) == []                                     # a stale status file is not read
    assert "trial passed (30 closes, +900, budget -5,000)" in L.status_text(g, root)


def test_the_watch_posts_a_finished_trial_and_the_promotion_question_names_the_trial(tmp_path, root):
    from botterter.ops.gold_watch import GoldWatch

    cfg, g = _live_cfg(tmp_path, root)
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w._gold_settings = lambda: g
    m = _approved(root)
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    with GoldRegistry(root=root) as reg:
        reg.forward_event(m.name, m.version, "live_trial_passed", {"closes": 30, "net": 1234.0})
    asyncio.run(w.tick())
    evs = _drain(events)
    passed = [e for e in evs if "試用期間を終えました" in e["text"]]
    assert len(passed) == 1 and passed[0]["kind"] == "gold_live" and "+1,234" in passed[0]["text"]
    ask = next(e for e in evs if e["kind"] == "gold_candidate")
    assert "試用期間" in ask["text"] and "30 回" in ask["text"] and "残高の 10% に達したら" in ask["text"]
    assert "見送り" not in ask["text"]                                        # no trade is refused for its size


def test_the_framework_has_the_live_trial():
    fw = (ROOT / "mql5" / "Include" / "Botterter" / "Gold" / "Framework.mqh").read_text(encoding="utf-8")
    live_part = fw.split("#ifdef BOTTERTER_GOLD_LIVE\n   void              LoadPeak(void)")[1].split("#endif")[0]
    for name in ("void              TrialLoad(datetime now)", "void              TrialGuard(datetime now)",
                 "string            TrialText(void)", "BG_LIVE_TRIAL_LOSS_PCT", "BG_LIVE_TRIAL_TRADES"):
        assert name in live_part, name
    assert 'Close(s, "trial_loss")' in live_part and "s.trial_net + floating <= -limit" in live_part
    opening = fw.split("void              Open(CGoldSlot *s")[1].split("req.action = TRADE_ACTION_DEAL")[0]
    assert "InTrial" not in opening                                          # the trial refuses no trade for its size
    assert "if(m_day_halted || s.day_halted || s.trial_failed)" in fw
    assert '"trial=" + TrialText()' in fw and "TrialLoad(TimeCurrent());" in fw
    tick = fw.split("LiveGuard(now, equity);\n      if(m_killed)\n         return;\n")[1]
    assert tick.lstrip().startswith("TrialGuard(now);")


def test_the_live_trial_limits_are_in_the_limits_file_and_the_build():
    from botterter.fx.gold.settings import load_gold_limits, render_limits_mqh

    lim = load_gold_limits(root=ROOT)
    assert (lim["live_trial_trades"], lim["live_trial_loss_pct"]) == (30, 10.0)
    text = render_limits_mqh(lim, "h")
    assert "#define BG_LIVE_TRIAL_TRADES 30" in text and "#define BG_LIVE_TRIAL_LOSS_PCT 10.0" in text


def test_a_small_balance_refuses_no_entry_on_the_live_account():
    """(human decision 2026-12-24) an entry whose risk per trade is less than the minimum lot goes in with the minimum
    lot, and the open-risk cap counts it as the risk per trade."""
    inc = ROOT / "mql5" / "Include" / "Botterter" / "Gold"
    fw = (inc / "Framework.mqh").read_text(encoding="utf-8")
    lots = (inc / "Risk.mqh").read_text(encoding="utf-8").split("double            Lots(")[1].split("RiskMoney(")[0]
    assert ("if(raw < vmin * 0.5)\n#ifdef BG_HOST\n         return (conviction >= 0.5) ? vmin : 0.0;\n#else\n"
            "         return 0.0;") in lots
    head = fw.split("#include <Botterter/Gold/Risk.mqh>")[0]
    assert "#ifdef BOTTERTER_GOLD_LIVE\n#undef BOTTERTER_GOLD_FORWARD" in head and "\n#define BG_HOST\n" in head
    cap = fw.split("double            CapRisk(")[1].split("double            OpenRisk(double balance)")[0]
    assert ("#ifdef BOTTERTER_GOLD_LIVE\n"
            "      double meant = balance * BG_RISK_PER_TRADE_PCT / 100.0 * conviction;") in cap
    assert "if(risk_opened > meant)\n         return MathMin(risk_now, meant);\n#endif\n      return risk_now;" in cap
    assert fw.count("total += CapRisk(") == 2 and "total += m_risk" not in fw      # open, and sent but not seen yet
    opening = fw.split("void              Open(CGoldSlot *s")[1].split("req.action = TRADE_ACTION_DEAL")[0]
    assert "OpenRisk(balance) + CapRisk(risk, risk, conviction, balance) > cap" in opening


# ---------------------------------------------------------------- 2026-12-23: operations after going live
def test_the_worker_starts_the_live_terminal_when_it_is_not_running(tmp_path, root, monkeypatch):
    cfg, g = _live_cfg(tmp_path, root)
    started = []
    starter = started.append
    assert L.ensure_live_terminal(g, root, starter=starter, pids=lambda exe: []).startswith(
        "the live host was never built")                                 # before the human's first setup: nothing
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"), force=True)
    assert L.ensure_live_terminal(g, root, starter=starter, pids=lambda exe: [4242]) == \
        "the live terminal runs (pid 4242)" and started == []
    monkeypatch.setattr(L, "START_CHECK_S", 0)
    monkeypatch.setattr(L, "START_RETRY_S", 0)
    msg = L.ensure_live_terminal(g, root, starter=starter, pids=lambda exe: [4242] if started else [])
    assert msg.startswith("NOTICE the live terminal was not running") and started == [tmp_path / "LIVE"]
    off = {**g, "live": {**g["live"], "autostart": False}}
    assert "autostart off" in L.ensure_live_terminal(off, root, starter=starter, pids=lambda exe: [])
    monkeypatch.setattr(L, "research_session", lambda: True)
    assert "never started from research" in L.ensure_live_terminal(g, root, starter=starter, pids=lambda exe: [])
    assert len(started) == 1
    _, g0 = gold_cfg(tmp_path, root)
    assert L.ensure_live_terminal(g0, root) == "no gold.live.terminal configured"


def test_a_live_terminal_that_crashes_at_start_is_tried_three_times(tmp_path, root, monkeypatch):
    """2026-12-24: terminal64.exe crashes at start at times (0x80000004): the start is checked and tried again."""
    cfg, g = _live_cfg(tmp_path, root)
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"), force=True)
    monkeypatch.setattr(L, "START_CHECK_S", 0)
    monkeypatch.setattr(L, "START_RETRY_S", 0)
    started = []
    msg = L.ensure_live_terminal(g, root, starter=started.append, pids=lambda exe: [9] if len(started) >= 2 else [])
    assert msg.startswith("NOTICE") and len(started) == 2
    started.clear()
    msg = L.ensure_live_terminal(g, root, starter=started.append, pids=lambda exe: [])
    assert msg.startswith("FAILED the live terminal was not running and was started 3 times") and len(started) == 3
    assert "start it by hand" in msg


def test_the_worker_runs_the_live_terminal_check_first(tmp_path, root, monkeypatch):
    from botterter.fx.gold import cli

    cfg, g = _live_cfg(tmp_path, root)
    monkeypatch.setattr(L, "ensure_live_terminal", lambda g, root=None: "the live terminal runs (pid 1)")
    import inspect

    src = inspect.getsource(cli.worker)
    assert src.index('("live terminal"') < src.index('("taints"') < src.index('("gate"')


def _fwd_status(g, **kw):
    d = L.host_dir(g)
    d.mkdir(parents=True, exist_ok=True)
    s = {"kind": "forward", "build": "fwd-x", "ts_utc": str(int(time.time())), "login": "777", "connected": "1",
         "terminal_trade_allowed": "1", "ea_trade_allowed": "1", "news_ok": "1", "positions": "0", **kw, "end": "1"}
    (d / "status_777.txt").write_text("".join(f"{k}={v}\n" for k, v in s.items()), encoding="utf-8")


def test_the_watch_alerts_on_a_dead_or_blocked_forward_host_and_posts_worker_notices(tmp_path, root):
    from botterter.ops.gold_watch import GoldWatch

    fwd = tmp_path / "FWD"
    fwd.mkdir()
    cfg, g = gold_cfg(tmp_path, root, gold={"forward_bridge": "xm_gold_fwd"},
                      bridges={"xm_gold_fwd": {"terminal": str(fwd / "terminal64.exe"), "role": "ea_host", "port": 1}})
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w._gold_settings = lambda: g
    asyncio.run(w.tick())
    assert not any("フォワード用ホスト" in e["text"] for e in _drain(events))      # no forward host built yet
    hp = root / "state" / "fx" / "gold" / "host_fwd.json"
    hp.parent.mkdir(parents=True, exist_ok=True)
    hp.write_text(json.dumps({"build_id": "fwd-x", "ts": time.time(), "modules": []}), encoding="utf-8")
    asyncio.run(w.tick())
    assert any("フォワード用ホスト EA の状態ファイルがありません" in e["text"] for e in _drain(events))
    _fwd_status(g, ts_utc=str(int(time.time() - 3600)))
    w.state["alerted"].pop("fwd_stale", None)
    asyncio.run(w.tick())
    assert any("60 分更新されていません" in e["text"] for e in _drain(events))
    _fwd_status(g, ea_trade_allowed="0")
    asyncio.run(w.tick())
    texts = [e["text"] for e in _drain(events)]
    assert any("フォワード用の MT5 で自動売買" in t for t in texts) and not any("更新されていません" in t for t in texts)
    asyncio.run(w.tick())
    assert not any("自動売買" in e["text"] for e in _drain(events))                 # once
    # a worker NOTICE (the live terminal was started) is posted once
    ws = root / "state" / "fx" / "gold" / "worker_status.json"
    ws.write_text(json.dumps({"ts": time.time(), "lines": [
        "live terminal: NOTICE the live terminal was not running (reboot, logon or a crash): started it (x /portable)"]}),
        encoding="utf-8")
    asyncio.run(w.tick())
    ev = [e for e in _drain(events) if "ワーカーが起動しました" in e["text"]]
    assert len(ev) == 1 and ev[0]["kind"] == "gold_live"
    asyncio.run(w.tick())
    assert not any("ワーカーが起動しました" in e["text"] for e in _drain(events))


def test_two_worker_notices_are_posted_once_each(tmp_path, root):
    """Found 2026-12-24: after a reboot the worker starts several terminals; the two notices drove each other out of
    the memory and came again at every tick."""
    from botterter.ops.gold_watch import GoldWatch

    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    ws = root / "state" / "fx" / "gold" / "worker_status.json"
    ws.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"{what}: NOTICE the {name} terminal was not running (reboot, logon or a crash): started it"
             for what, name in (("live terminal", "live"), ("terminals", "forward"), ("terminals", "data"))]
    for ts in (time.time() - 900, time.time()):                 # a second worker run with the same lines tells again
        ws.write_text(json.dumps({"ts": ts, "lines": lines}), encoding="utf-8")
        texts = []
        for _ in range(5):
            asyncio.run(w.check_worker())
            texts += [e["text"] for e in _drain(events)]
        assert len(texts) == 3 and len(set(texts)) == 3
    assert len([k for k in w.state["alerted"] if k.startswith("worker_notice:")]) == 3


HOST_FAILED = "host: FAILED the forward host was not compiled (the old build keeps running, tried again every run): x"
LIVE_FAILED = "live terminal: FAILED the live terminal was not running and was started 3 times, but it does not run"
HOST_FINE = "host: host up to date (10 modules, build 1e321f5a7b6f)"


def _worker_runs(root):
    """(watch, say): say(minute, *lines) = the posts after a worker run that ended then, over several ticks."""
    from botterter.ops.gold_watch import GoldWatch

    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    ws = root / "state" / "fx" / "gold" / "worker_status.json"
    ws.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    def say(minute, *lines):
        ws.write_text(json.dumps({"ts": t0 + minute * 60, "lines": lines}), encoding="utf-8")
        out = []
        for _ in range(3):
            asyncio.run(w.check_worker())
            out += _drain(events)
        assert all(e["kind"] == "alert" and e["once"] for e in out)
        return [e["text"] for e in out]
    return w, say


def test_a_worker_failure_that_comes_back_is_told_again(tmp_path, root):
    """Found 2026-12-24: a failure stayed told for 12 hours after the worker had recovered from it."""
    w, say = _worker_runs(root)
    old = "worker_failed:gate: FAILED told before this rule"           # left in the saved state by the old code
    w.state["alerted"][old] = time.time()
    assert say(0, HOST_FINE) == [] and old not in w.state["alerted"]
    assert len(say(15, HOST_FAILED)) == 1 and say(30, HOST_FAILED) == []                 # once while it lasts
    assert say(45, HOST_FINE) == [] and say(60, HOST_FAILED) == []     # one good run in between: still the same one
    assert say(75, HOST_FINE) == [] and say(90, HOST_FINE) == [] and w.state["worker_failed_at"] == {}       # over
    assert len(say(105, HOST_FAILED)) == 1
    w.state["alerted"] = {k: v - 13 * 3600 for k, v in w.state["alerted"].items()}
    assert len(say(120, HOST_FAILED)) == 1                             # the reminder after 12 hours


def test_a_second_worker_failure_is_told_while_the_first_one_lasts(tmp_path, root):
    w, say = _worker_runs(root)
    assert len(say(0, LIVE_FAILED, HOST_FINE)) == 1
    both = say(15, LIVE_FAILED, HOST_FAILED)
    assert len(both) == 1 and both[0].index(HOST_FAILED) < both[0].index(LIVE_FAILED)    # one post, the new one first
    assert say(30, LIVE_FAILED, HOST_FAILED) == [] and say(45, LIVE_FAILED) == []
    late = "host load: FAILED the forward EA still runs fwd-1 (10 modules), {} min after the build"
    assert len(say(60, LIVE_FAILED, late.format(31))) == 1 and say(75, LIVE_FAILED, late.format(46)) == []   # a number


def test_a_long_gate_run_is_not_a_dead_worker(tmp_path, root):
    """2026-12-23 15:05: 90 minutes of gate points in one worker run were reported as a worker that does not run."""
    import os

    from botterter.fx.gold.settings import paths
    from botterter.ops.gold_watch import GoldWatch

    cfg, g = gold_cfg(tmp_path, root)
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w._gold_settings = lambda: g
    ws, lock = paths(root).worker_status, paths(root).tester_lock
    ws.parent.mkdir(parents=True, exist_ok=True)

    def look(age_min):
        ws.write_text(json.dumps({"ts": time.time() - age_min * 60, "lines": []}), encoding="utf-8")
        asyncio.run(w.check_worker())
        return [e["text"] for e in _drain(events)]
    lock.write_text("{}", encoding="utf-8")
    assert look(90) == []                                       # a point is in the tester
    lock.unlink()
    with GoldRegistry(root=root) as reg:
        m = load_module(write_module(root), root)
        jid = reg.request_gate(m.name, m.version, m.family, 2, None)
        assert look(90) == []                                   # between two points: the job was just updated
        reg.db.execute("update gate_jobs set updated = ? where id = ?", (time.time() - 90 * 60, jid))
        reg.db.commit()
    out = look(90)
    assert len(out) == 1 and "動いていません" in out[0] and look(92) == []
    lock.write_text("{}", encoding="utf-8")
    os.utime(lock, (time.time() - 86400,) * 2)                  # a dead process's lock does not hide it
    w.state["alerted"].clear()
    assert len(look(90)) == 1
    assert ["また動いています" in t for t in look(5)] == [True] and len(look(90)) == 1        # and it died again


def test_the_framework_adopts_a_position_with_its_stop_and_logs_skips_per_module():
    fw = (ROOT / "mql5" / "Include" / "Botterter" / "Gold" / "Framework.mqh").read_text(encoding="utf-8")
    adopt = fw.split("void              Adopt(CGoldSlot *s)")[1].split("void              SkipLog")[0]
    for k in ("POSITION_SL", "POSITION_VOLUME", "s.risk_money = m_risk.RiskMoney(sl_dist, s.lots)",
              "s.dir * (px_open - psl)"):
        assert k in adopt
    assert "Adopt(s);" in fw
    skip = fw.split("void              SkipLog(CGoldSlot *s, string reason, datetime now)")[1].split("// the module")[0]
    assert "if(m_tester || m_probe)" in skip and '"\\\\skips_" + Login() + ".csv"' in skip
    for reason in ("open_risk", "account_loss", "module_loss", "news", "spread", "clock", "lots", "invalid",
                   "trial_failed", "order_failed"):
        assert f'"{reason}"' in fw, reason


@pytest.fixture
def open_market(monkeypatch):
    """Also when the tests run at the weekend: a fault is not confirmed while gold does not trade."""
    monkeypatch.setattr("botterter.fx.gold.control.in_hours", lambda limits, now: True)


def test_the_watch_alerts_on_an_unread_calendar_only_when_it_lasts(tmp_path, root, open_market):
    """The EA writes news_ok=0 before its first calendar read (a restart, the first tick after a weekend)."""
    from botterter.ops.gold_watch import GoldWatch

    fwd = tmp_path / "FWD"
    fwd.mkdir()
    cfg, g = gold_cfg(tmp_path, root, gold={"forward_bridge": "xm_gold_fwd"},
                      bridges={"xm_gold_fwd": {"terminal": str(fwd / "terminal64.exe"), "role": "ea_host", "port": 1}})
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w._gold_settings = lambda: g
    hp = root / "state" / "fx" / "gold" / "host_fwd.json"
    hp.parent.mkdir(parents=True, exist_ok=True)
    hp.write_text(json.dumps({"build_id": "fwd-x", "ts": time.time(), "modules": []}), encoding="utf-8")
    t0 = 1798086000

    def alerts(server_time: int, ok: str) -> int:
        _fwd_status(g, server_time=str(server_time), news_ok=ok)
        asyncio.run(w.tick())
        return sum("経済指標カレンダーを読めない" in e["text"] for e in _drain(events))

    assert alerts(t0, "0") == 0 and alerts(t0 + 120, "1") == 0              # a restart: read a moment later
    assert alerts(t0 + 240, "0") == 0 and alerts(t0 + 360, "1") == 0        # the next restart is not its second read
    assert alerts(t0 + 1000, "0") == 0 and alerts(t0 + 1000, "0") == 0      # closed market: the clock stands still
    assert alerts(t0 + 180000, "0") == 0                                    # the reopening: the clock jumps
    assert alerts(t0 + 180120, "0") == 1                                    # it lasts: a real failure
    for s in (180240, 180240, 181300, 181420, 400000):                      # once, however long it lasts
        assert alerts(t0 + s, "0") == 0
    assert alerts(t0 + 400120, "1") == 0 and alerts(t0 + 400240, "0") == 0
    assert alerts(t0 + 400360, "0") == 1                                    # a new failure after a recovery


def test_the_watch_alerts_when_a_host_cannot_price_a_stop(tmp_path, root, open_market):
    """Rehearsal 2026-12-25: without the USDJPY rate no lot size can be computed, and every signal is skipped. One read
    is normal (the terminal loads the rate after its start); a build from before that day has no price_ok line."""
    from botterter.ops.gold_watch import GoldWatch

    fwd = tmp_path / "FWD"
    fwd.mkdir()
    cfg, g = _live_cfg(tmp_path, root)
    g["forward_bridge"] = "xm_gold_fwd"
    cfg.setdefault("bridges", {})["xm_gold_fwd"] = {"terminal": str(fwd / "terminal64.exe"), "role": "ea_host", "port": 1}
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w._gold_settings = lambda: g
    _approved(root)
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    hp = root / "state" / "fx" / "gold" / "host_fwd.json"
    hp.write_text(json.dumps({"build_id": "fwd-x", "ts": time.time(), "modules": []}), encoding="utf-8")
    t0 = 1798086000

    def told(s: int, **kw) -> list[str]:
        _status(g, server_time=str(t0 + s), **kw)
        _fwd_status(g, server_time=str(t0 + s), **kw)
        asyncio.run(w.tick())
        return [e["text"] for e in _drain(events) if "円に換算でき" in e["text"]]

    assert told(0) == [] and told(120) == []                                      # an older build
    assert told(240, price_ok="0") == [] and told(360, price_ok="1") == []        # the rate comes after the start
    assert told(480, price_ok="0") == [] and told(480, price_ok="0") == []        # closed market: nothing is confirmed
    first = told(600, price_ok="0")
    assert len(first) == 2 and all("USDJPY" in t for t in first)                   # it lasts: both hosts, once
    assert sum("本番の EA" in t for t in first) == 1 and sum("フォワード用の EA" in t for t in first) == 1
    assert told(720, price_ok="0") == []
    over = told(840, price_ok="1")
    assert [t[:14] for t in over] == ["✅ GOLD 本番の EA が"[:14], "✅ GOLD フォワード用の EA"[:14]]
    assert told(960, price_ok="0") == [] and len(told(1080, price_ok="0")) == 2   # a new failure after a recovery


def test_the_live_calendar_alert_also_needs_a_second_read(tmp_path, root, open_market):
    from botterter.ops.gold_watch import GoldWatch

    cfg, g = _live_cfg(tmp_path, root)
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w._gold_settings = lambda: g
    _approved(root)
    L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    seen = []
    for i in range(2):
        _status(g, news_ok="0", server_time=str(1798086000 + 120 * i))
        asyncio.run(w.tick())
        seen.append(sum("経済指標カレンダーを読めない" in e["text"] for e in _drain(events)))
    assert seen == [0, 1]


def test_the_worker_starts_the_forward_and_the_collector_terminal_too(tmp_path, monkeypatch):
    """2026-12-24 (human OK): the forward host's and the collector's (calendar) terminal are started again when they
    crashed; a bridge with collect: false (stopped on purpose) is never started."""
    for name in ("STD", "FWD", "KIWAMI"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "terminal64.exe").write_text("x")
    cfg = {"bridges": {"xm_std_demo": {"terminal": str(tmp_path / "STD" / "terminal64.exe"), "collect": True},
                       "xm_kiwami_demo": {"terminal": str(tmp_path / "KIWAMI" / "terminal64.exe"), "collect": False},
                       "xm_gold_fwd": {"terminal": str(tmp_path / "FWD" / "terminal64.exe"), "collect": False}}}
    g = {"forward_bridge": "xm_gold_fwd", "terminals_autostart": True}
    assert [lab for lab, _ in L.other_terminals(cfg, g)] == ["forward", "xm_std_demo (collector, calendar)"]
    monkeypatch.setattr(L, "START_CHECK_S", 0)
    monkeypatch.setattr(L, "START_RETRY_S", 0)
    monkeypatch.setattr(L, "research_session", lambda: False)
    started = []
    alive = {tmp_path / "STD"}                          # the collector's terminal runs, the forward one crashed
    pids = lambda exe: [5] if (exe.parent in alive or exe.parent in started) else []
    out = L.ensure_other_terminals(cfg, g, starter=started.append, pids=pids)
    assert started == [tmp_path / "FWD"]
    assert out[0].startswith("NOTICE the forward terminal was not running") and "runs (pid 5)" in out[1]
    started.clear()
    out = L.ensure_other_terminals(cfg, g, starter=started.append, pids=lambda exe: [])
    assert len(started) == 2 * L.START_TRIES and all(o.startswith("FAILED") for o in out)
    assert "start it by hand" in out[0]
    assert L.ensure_other_terminals(cfg, {**g, "terminals_autostart": False}, starter=started.append) == \
        ["terminal autostart off (gold.terminals_autostart)"]
    monkeypatch.setattr(L, "research_session", lambda: True)
    assert "never started from research" in L.ensure_other_terminals(cfg, g, starter=started.append)[0]


def test_the_worker_checks_the_other_terminals_right_after_the_live_one():
    import inspect

    from botterter.fx.gold import cli

    src = inspect.getsource(cli.worker)
    assert src.index('("live terminal"') < src.index('("terminals"') < src.index('("gate"')
