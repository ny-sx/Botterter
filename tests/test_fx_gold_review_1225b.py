"""Fixes of the review of the whole GOLD EA lane of 2026-12-25 (wiki/markets/gold_ea.md): each test failed before its
fix."""
from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import duckdb
import pandas as pd
import pytest

from botterter.agent.fixer import path_allowed
from botterter.fx.gold import cli as C
from botterter.fx.gold import control as CT
from botterter.fx.gold import forward as FW
from botterter.fx.gold import gate as G
from botterter.fx.gold import live as L
from botterter.fx.gold import m1 as M1
from botterter.fx.gold import old_years as O
from botterter.fx.gold import profile as PF
from botterter.fx.gold import tester as T
from botterter.fx.gold.mql import LintError, load_module
from botterter.fx.gold.registry import GoldRegistry
from botterter.fx.gold.settings import load_gold_settings, paths
from botterter.ops import gold_report as GR
from botterter.ops.gold_watch import GoldWatch

from gold_helpers import ROOT, FakeLauncher, gold_cfg, make_root, module_text, write_agent_journal, write_module
from test_fx_gold_lane import FakeBridge
from test_fx_gold_live import _approved, _drain, _live_cfg, _live_trades
from test_fx_gold_live_control import _live_version
from test_fx_gold_old_years import _old_tester, _pass_with_log


@pytest.fixture
def root(tmp_path):
    return make_root(tmp_path)


def _ms(*a) -> int:
    return int(datetime(*a, tzinfo=timezone.utc).timestamp() * 1000)


# ---------------------------------------------------------------- 1. the tester terminal must not stay open
class _PC:
    """A PC with the tester terminal. `starts` = what each start by botterter does: "ok" runs, "crash" ends at once
    (0x80000004), "update" ends at once too and MT5's updater opens the terminal again (seen 2026-12-20). `open` = the
    processes that run. The MetaTrader5 package opens a terminal of its own when none runs."""

    def __init__(self, *starts: str, answers: bool = True):
        self.starts, self.answers, self.open, self.n, self.asked = list(starts), answers, [], 0, []

    def popen(self, argv, **kw):
        self.n += 1
        pc, pid, how = self, 100 + self.n, self.starts.pop(0)
        if how == "update":
            pc.open.append(900 + self.n)
        elif how == "ok":
            pc.open.append(pid)

        class Proc:
            returncode = None if how == "ok" else 1

            def poll(self):
                return None if pid in pc.open else 1

            def terminate(self):
                pc.open.remove(pid)

            kill = terminate

            def wait(self, timeout=None):
                return 1
        return Proc()

    # the MetaTrader5 package
    TIMEFRAME_M1 = 1

    def initialize(self, path, portable, timeout):
        self.open = self.open or [990]
        self.asked.append(list(self.open))
        return self.answers

    def last_error(self):
        return (-10005, "IPC timeout")

    def symbol_select(self, *a):
        return True

    def copy_rates_range(self, *a):
        return None

    def shutdown(self):
        pass                       # it only disconnects

    # the Launcher
    def running(self, terminal):
        return bool(self.open)

    def close(self, terminal, wait_s=60.0):
        n, self.open = len(self.open), []
        return n

    def free_mb(self):
        return 10_000.0


@pytest.mark.parametrize("starts, answers", [(("ok",), True), (("update", "ok"), True), (("crash", "ok"), True),
                                             (("ok",), False), (("update", "crash", "update"), True)])
def test_no_tester_terminal_is_left_open_after_the_bars(tmp_path, root, monkeypatch, starts, answers):
    cfg, g = gold_cfg(tmp_path, root)
    pc = _PC(*starts, answers=answers)
    monkeypatch.setitem(sys.modules, "MetaTrader5", pc)
    monkeypatch.setattr(M1.subprocess, "Popen", pc.popen)
    monkeypatch.setattr(M1.time, "sleep", lambda s: None)
    monkeypatch.setattr(M1.tempfile, "mkdtemp", lambda prefix="": str(_new(tmp_path / "ini")))
    out = M1.update(cfg, g, data_dir=tmp_path / "data", root=root, now_ms=_ms(2026, 11, 20, 12), launcher=pc)
    assert pc.open == [], out                                    # else every later job waits for it for ever
    assert all(a == [100 + len(starts)] for a in pc.asked)       # read from our own start: only that one has MaxBars
    assert not (tmp_path / "ini").exists()
    assert ("not read" in out) == (not answers or starts[-1] != "ok"), out


def _new(p: Path) -> Path:
    p.mkdir()
    return p


class _Updates(FakeLauncher):
    """The first `updates` starts: MT5 puts in an update. Our process ends at once, and a terminal opens again."""
    updates = 1

    def run_terminal(self, terminal, ini, timeout_s):
        assert not self.open, "started next to an open terminal"
        if len(self.runs) < self.updates:
            self.runs.append(Path(ini))
            self.last_run_s, self.open = 1.0, [4711]
            return "ok"
        self.last_run_s = None
        return super().run_terminal(terminal, ini, timeout_s)


@pytest.mark.parametrize("updates, status", [(1, "done"), (2, T.NOT_RUN)])
def test_a_test_runs_after_mt5_updated_itself(tmp_path, root, monkeypatch, updates, status):
    monkeypatch.setattr(T, "RUN_RETRY_S", 0)
    monkeypatch.setattr(T.time, "sleep", lambda s: s and pytest.fail("waits for the terminal it opened itself"))
    cfg, g = gold_cfg(tmp_path, root)
    fl = _Updates(root, tmp_path / "common")
    fl.updates = updates
    res, _ = G.run_test(write_module(root), None, "2024-01-01", "2024-02-01", cfg, g, root,
                        tester=T.Tester(cfg, g, root, launcher=fl))
    assert res.status == status and len(fl.runs) == 2 and fl.open == []


def test_the_launcher_finds_and_ends_the_processes_of_one_terminal(monkeypatch):
    out = "22772\tC:\\MT5\\xm_gold_tester\\terminal64.exe\r\n31\tC:\\MT5\\xm_gold_live\\terminal64.exe\r\n" \
          "408\tc:\\mt5\\XM_gold_tester\\terminal64.exe\r\n7\t\r\n"
    lc, term = T.Launcher(), Path("C:/MT5/xm_gold_tester/terminal64.exe")
    with monkeypatch.context() as mp:
        mp.setattr(T.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=out))
        assert lc.pids(term) == [22772, 408] and lc.running(term)
        assert not lc.running(Path("C:/MT5/other/terminal64.exe"))
    procs = [subprocess.Popen([sys.executable, "-c", "import time; time.sleep(120)"]) for _ in range(2)]
    monkeypatch.setattr(lc, "pids", lambda t: [p.pid for p in procs if p.poll() is None])
    assert lc.close(term, wait_s=30) == 2 and all(p.poll() is not None for p in procs)
    assert lc.close(term) == 0


def test_a_tester_terminal_left_open_is_told_after_two_hours(tmp_path, root):
    _, g = gold_cfg(tmp_path, root)
    fl = FakeLauncher(root, tmp_path / "common")
    t0 = 1_800_000_000.0

    def step(hours):
        return C.tester_open_step(g, root, fl, now_s=t0 + hours * 3600)
    assert step(0) == []
    fl.open = [4711]
    assert not step(0.5)[0].startswith("FAILED")
    assert not step(2.4)[0].startswith("FAILED")                 # 1.9 h after it was first seen
    assert step(2.6)[0].startswith("FAILED") and "MT5" in step(2.6)[0]
    fl.open = []
    assert step(3) == []
    fl.open = [4712]
    assert not step(3.2)[0].startswith("FAILED")                 # another window: counted from its own start
    lock = T.TesterLock(paths(root).tester_lock, 3600)
    assert lock.acquire()
    try:
        assert step(9) == []                                     # a test is running in it
    finally:
        lock.release()


# ---------------------------------------------------------------- 2. a position closed by hand (a deal with magic 0)
def _deal(day: date, magic: int, position: int, entry: int, profit: float = 0.0, kind: int = 1) -> dict:
    return {"ticket": 10 * position + entry, "position_id": position, "type": kind, "entry": entry, "magic": magic,
            "time": int(datetime(day.year, day.month, day.day, 12, tzinfo=timezone.utc).timestamp()), "profit": profit,
            "commission": 0.0, "swap": 0.0, "fee": 0.0, "volume": 0.1, "price": 2000.0}


def test_a_close_by_phone_belongs_to_the_module_that_opened_the_position():
    d0, d1 = date(2026, 11, 2), date(2026, 12, 15)                 # asked for in two parts of 30 days
    deals = [_deal(d0, 0, 0, 0, 300_000.0, kind=2),                # the deposit
             _deal(d0, 78002, 5, 0), _deal(d1, 0, 5, 1, -4000.0),  # closed on the phone, weeks later
             _deal(d1, 78002, 6, 0), _deal(d1, 78002, 6, 1, 900.0),
             _deal(d1, 0, 7, 0), _deal(d1, 0, 7, 1, 50_000.0),     # a human's own trade
             _deal(d1, 90001, 8, 0), _deal(d1, 0, 8, 1, 70_000.0)]                               # another EA's
    got = FW.deals_frame(FW.fetch_deals(FakeBridge(deals), d0, d1))
    assert set(got["magic"]) == {78002} and len(got) == 4
    assert got["net"].sum() == -3100.0 and got["entry"].isin(FW.OUT_ENTRIES).sum() == 2


def test_the_live_demo_gap_leaves_out_what_was_closed_by_hand():
    t0 = pd.Timestamp("2026-12-28 10:00")
    live = pd.DataFrame([{"signal_time": t0 + timedelta(hours=i), "side": "buy", "r": 0.5, "close_reason": "tp"}
                         for i in range(4)])
    demo = live.assign(r=0.6)
    live.loc[1, ["r", "close_reason"]] = [-3.0, "other"]
    demo.loc[2, ["r", "close_reason"]] = [-1.0, "stop_out"]
    assert L.demo_gap(live, demo) == (2, pytest.approx(-0.1))


def _mql(name: str = "Framework.mqh") -> str:
    return (ROOT / "mql5" / "Include" / "Botterter" / "Gold" / name).read_text(encoding="utf-8")


def _method(text: str, head: str) -> str:
    """One method of the class, from its first line to the closing brace."""
    a = text.index(head)
    return text[a:text.index("\n     }\n", a)]


def test_the_ea_counts_a_close_by_hand_in_the_day_and_the_trial_of_its_module():
    """Measured in the tester with a copy of the framework (wiki/markets/gold_ea.md): here only that it stays so."""
    fw = _mql()
    net, trial = _method(fw, "double            TradeNet("), _method(fw, "void              TrialLoad(")
    assert "Opener(position[k]) == magic" in net and net.index("HistoryDealGetTicket") < net.index("Opener(")
    assert "owner[i] = Opener(position[i]);" in trial and trial.index("DealNet(d)") < trial.index("Opener(")


# ---------------------------------------------------------------- 3. the last close of the trial
def test_the_ea_judges_the_last_close_of_the_trial():
    fw = _mql()
    trial, text = _method(fw, "void              TrialLoad("), _method(fw, "string            TrialText(")
    assert "s.trial_end = balance;\n         JudgeTrial(s, 0.0);" in trial
    assert "MathAbs(total - AccountInfoDouble(ACCOUNT_BALANCE)) < 1.0" in trial       # never on an incomplete history
    assert 's.trial_failed ? "failed" : (s.trial_end > 0.0 ? "passed" : "trial")' in text


# ---------------------------------------------------------------- 4. the order of a resume
def test_a_resumed_host_never_sees_the_old_baselines(tmp_path, root, monkeypatch):
    """The EA looks every 5 s: here after every single file operation of the resume."""
    _, g = gold_cfg(tmp_path, root)
    d = L.host_dir(g)
    d.mkdir(parents=True)
    files = {f: d / f"{f}_555.txt" for f in ("halt", "peak", "resume")} | {"start": d / "host_555_start.txt"}
    L.kill_live(g, True)
    files["halt"].write_text("week_loss: -8100 this week\t2026.12.22 10:00:00\n", encoding="utf-8")
    files["start"].write_text("300000", encoding="utf-8")
    files["peak"].write_text("310000", encoding="utf-8")
    seen = []

    def look(op):
        def then(self, *a, **kw):
            res = op(self, *a, **kw)
            if not seen and not L.live_kill_path(g).exists() and not files["halt"].exists():
                seen.append({f: files[f].read_text(encoding="utf-8").strip() for f in files if files[f].exists()})
            return res
        return then
    with monkeypatch.context() as mp:
        mp.setattr(Path, "unlink", look(Path.unlink))
        mp.setattr(Path, "write_text", look(Path.write_text))
        assert len(L.resume_live(g)) == 2
    assert seen == [{"resume": "0"}]


# ---------------------------------------------------------------- 5. a run that was cut off
class _CutOff(FakeLauncher):
    """The PC is restarted while the tester runs: it has written its journal, botterter records nothing."""
    def run_terminal(self, terminal, ini, timeout_s):
        super().run_terminal(terminal, ini, timeout_s)
        raise KeyboardInterrupt


def test_a_run_that_was_cut_off_counts_and_does_not_take_the_version_away(tmp_path, root):
    cfg, g = gold_cfg(tmp_path, root)
    p = write_module(root)
    m = load_module(p, root)
    t = T.Tester(cfg, g, root, launcher=_CutOff(root, tmp_path / "common"))
    for start in ("2024-01-01", "2024-03-01"):
        with pytest.raises(KeyboardInterrupt):
            G.run_test(p, None, start, "2024-05-01", cfg, g, root, tester=t)
    # the tester's own log has the second run without its inputs, so without the run id
    (tmp_path / "MT5" / "Tester" / "logs").mkdir(parents=True)
    (tmp_path / "MT5" / "Tester" / "logs" / "20261220.log").write_text(
        "CS\t0\t10:00:00.000\tTester\ttesting of Experts\\Botterter\\Gold\\"
        f"{T.test_expert_name(m)}.ex5 from 2024.03.01 00:00 to 2024.04.30 00:00\n", encoding="utf-8")
    assert G.scan_taints(g, root) == []
    with GoldRegistry(root=root) as reg:
        rows = reg.runs(name=m.name, version=m.version)
        assert not reg.tainted(m.name, m.version) and reg.count_tests(version=m.version) == 2
        assert [(r["kind"], r["status"], r["from_date"], r["to_date"]) for r in rows] == [
            ("test", "aborted", "2024-01-01", "2024-05-01"), ("test", "aborted", "2024-03-01", "2024-05-01")]
        assert "**結果なし: 中断（aborted）** テストの途中で" in GR.test_text(rows[0], root)
    assert G.scan_taints(g, root) == []                                       # once
    # a run that botterter did not start still costs the version its gate
    write_agent_journal(tmp_path / "MT5", f"Botterter\\Gold\\{T.test_expert_name(m)}.ex5", "handmade", date(2024, 1, 1),
                        date(2026, 12, 1), "GOLD", None)
    assert len(G.scan_taints(g, root)) == 1
    with GoldRegistry(root=root) as reg:
        assert "handmade" in reg.tainted(m.name, m.version)


# ---------------------------------------------------------------- 6. the lint inside the class
@pytest.mark.parametrize("line, why", [
    ("#define GO Order##Send", "preprocessor"), ("   #include <Trade/Trade.mqh>", "preprocessor"),
    ("/* x */ #import \"kernel32.dll\"", "preprocessor"), ("#include <Botterter/Gold/Framework.mqh>", "preprocessor"),
    ("int m_x; #define GO OrderSend", "preprocessor"), ("void a(void) {} #define GO OrderSend", "preprocessor"),
    ("// a comment\rOrderSend(m_r, m_s);", "U+000D"), ("\ufeff// a comment", "U+FEFF"), ("\u2028// x", "U+2028"),
    ("void a(void) { Order\\\nSend(m_r, m_s); }", "backslash"),
    ("// a comment \\ \n/*\nOrderSend(m_r, m_s);\n/* */", "backslash"),
    ("int h(void) { return IndicatorCreate(_Symbol, PERIOD_M5, IND_CUSTOM, 0); }", "iCustom"),
    ("void a(void) { MessageBox(\"x\"); }", "pausing"), ("void a(void) { SignalSubscribe(1); }", "signal"),
    ("void a(void) { TesterStop(); }", "tester"), ("bool a(void) { return CalendarCountries(m_c) > 0; }", "calendar")])
def test_the_lint_also_looks_inside_the_class(tmp_path, root, line, why):
    p = write_module(root)
    load_module(p, root)
    text = module_text().replace("private:\n", f"private:\n{line}\n", 1)
    assert line in text
    p.write_text(text, encoding="utf-8", newline="")
    with pytest.raises(LintError) as e:
        load_module(p, root)
    assert len(e.value.problems) == 1 and why in e.value.problems[0]


def test_the_lint_takes_windows_line_ends_japanese_and_escapes_in_strings(root):
    p = write_module(root)
    extra = """// 日本語　の説明 → 0.5 × ATR # 1
string m_t; // C:\\MT5 and "a\\tb"
string h(void) { return "#1\\t\\\\"; }
"""
    text = module_text().replace("private:\n", "private:\n" + extra, 1)
    p.write_text(text, encoding="utf-8", newline="\r\n")
    assert b"\r\n" in p.read_bytes() and load_module(p, root).name == p.stem


def test_every_gold_module_still_passes_the_lint():
    names = [p for p in sorted((ROOT / "strategies" / "gold").glob("gold_*.mqh"))]
    assert len(names) > 20
    for p in names:
        load_module(p, ROOT)


# ---------------------------------------------------------------- 7. the profile that research reads
def test_the_profile_ends_where_the_research_data_end(tmp_path, monkeypatch):
    monkeypatch.delenv("BOTTERTER_GOLD_CUTOFF_MS", raising=False)
    now = datetime.now(timezone.utc)
    end = datetime(now.year, now.month, now.day, tzinfo=timezone.utc) - timedelta(days=90, hours=3)
    first = int((end - timedelta(days=2)).timestamp() * 1000)
    con = duckdb.connect()
    bars = pd.DataFrame({"ts": [first + i * 60_000 for i in range(4 * 1440)]})          # two days on each side of it
    seen = bars["ts"] < end.timestamp() * 1000
    bars = bars.assign(open=2000.0, high=2001.0, low=1999.0, close=2000.5, spread=seen.map({True: 20, False: 990}))
    quotes = pd.DataFrame({"ts": [first, int(end.timestamp() * 1000)], "symbol": "GOLD", "exchange": ["seen", "unseen"],
                           "bid": 2000.0, "ask": 2000.3})
    con.execute("create table fx_gold_m1 as select * from bars")
    con.execute("create table fx_quotes as select * from quotes")
    hist = SimpleNamespace(con=con, calendar=lambda: pd.DataFrame())
    text = PF.build({"server_time": "ny_close"}, {"symbol": "GOLD#", "holdout_days": 90, "history": {}}, root=tmp_path,
                    hist=hist).read_text(encoding="utf-8")
    assert f"（{2 * 1440:,} 本）" in text and f"{end:%Y-%m-%d} 以降" in text
    assert "9.9" not in text and "unseen" not in text and "| seen |" in text


# ---------------------------------------------------------------- 8. what the unattended fixer may not touch
@pytest.mark.parametrize("path", ["src/botterter/fx/gold/excluded.py", "src/botterter/fx/gold/cli.py",
                                  "src/botterter/ops/gold_watch.py"])
def test_the_fixer_only_proposes_changes_of_evidence_worker_and_live_removal(path):
    assert (ROOT / path).exists() and not path_allowed(path)


# ---------------------------------------------------------------- 9. a research run that begins during the live build
def test_the_live_records_wait_for_a_research_run_that_begins_during_the_build(tmp_path, root, monkeypatch):
    monkeypatch.setattr(L, "nonportable_pids", lambda term: [])
    lock = paths(root).research_lock

    class Slow(FakeLauncher):
        def compile(self, *a):
            lock.write_text("run", encoding="utf-8")
            return super().compile(*a)

    cfg, g = _live_cfg(tmp_path, root)
    m = _approved(root)
    out = L.update_live_host(g, root, launcher=Slow(root, tmp_path / "common"))
    with GoldRegistry(root=root) as reg:                   # what the run's end would remove is not there yet
        assert reg.status(m.name, m.version) == "approved", out
    assert L.live_state(root) is None and "after the run" in out
    lock.unlink()
    assert "1 modules" in L.update_live_host(g, root, launcher=FakeLauncher(root, tmp_path / "common"))
    with GoldRegistry(root=root) as reg:
        assert reg.status(m.name, m.version) == "live"


# ---------------------------------------------------------------- 10. the looks of a version whose tier changes
@pytest.mark.parametrize("tiers, looks", [
    ({0: "strong", 35: "weak"}, [10, 20, 30, 40, 50]),                       # was 10, 20, 30 and then only 70
    ({0: "strong", 33: "standard"}, [10, 20, 30, 40, 50]),                   # was 10, 20, 30, 50
    ({0: "standard", 33: "strong"}, [20, 30, 40, 50]),                       # was an extra one on day 33
    ({0: "weak", 33: "strong"}, [33, 40, 50])])                              # a strong one is due since day 10
def test_a_change_of_the_tier_moves_no_look(tiers, looks):
    fw, row, seen = load_gold_settings()["forward"], {"unseen_t": 0.0}, []
    for day in range(1, 56):
        row |= {"days": day, "tier": tiers.get(day, tiers[0] if day < max(tiers) else tiers[max(tiers)])}
        due = FW.look_due(row, fw)
        if due is not None:
            row["look"] = row["look_day"] = due
            seen.append(day)
    assert seen == looks


# ---------------------------------------------------------------- 11. a removal from the real account is always told
@pytest.mark.parametrize("fails", [(1, 2, 3), (3,)])                 # the stop is not written; only the read after it
def test_a_removal_is_told_also_when_the_control_file_cannot_be_read(tmp_path, root, monkeypatch, fails):
    monkeypatch.setattr(L, "nonportable_pids", lambda term: [])
    _, g, m, magic, start, _ = _live_version(tmp_path, root)
    trades, real, n = _live_trades(magic, start, 8, -1.0), CT.read_control, []
    monkeypatch.setattr(L, "host_trades", lambda g, prefix="fwd-": trades if prefix == "live-" else pd.DataFrame())
    monkeypatch.setattr(CT, "wait_effect", lambda *a: CT.Effect(True, "done"))

    def read(g):
        n.append(1)
        if len(n) in fails:
            raise PermissionError("in use")
        return real(g)
    monkeypatch.setattr(CT, "read_control", read)
    events: asyncio.Queue = asyncio.Queue()
    w = GoldWatch(SimpleNamespace(), events, root=root)
    w._gold_settings = lambda: g

    def told() -> list[str]:
        try:
            asyncio.run(w._removals(g))
        except PermissionError:
            pass                                                     # a check that fails is tried again 2 minutes later
        return [e["text"] for e in _drain(events)]
    first = told()
    assert len(first) == 1 and f"`{m.name}` を本番から外します" in first[0] and "まだ効いていません: 制御ファイル" in first[0]
    monkeypatch.setattr(CT, "read_control", real)
    assert told() == [] and [s["magic"] for s in real(g)["stops"]] == [magic]           # once, and the stop is written


# ---------------------------------------------------------------- 12. a change of the host's template
def test_a_change_of_the_host_template_alone_builds_the_host_again(tmp_path, root, monkeypatch):
    monkeypatch.setattr(L, "nonportable_pids", lambda term: [])
    cfg, g = _live_cfg(tmp_path, root)
    fake = FakeLauncher(root, tmp_path / "common")
    assert "0 modules" in L.update_live_host(g, root, launcher=fake, force=True)
    assert "up to date" in L.update_live_host(g, root, launcher=fake)
    tmpl = root / "mql5" / "Experts" / "Botterter" / "Gold" / "GoldHost.mq5.tmpl"
    text = tmpl.read_text(encoding="utf-8").replace("void OnTimer", "// changed\nvoid OnTimer", 1)
    tmpl.write_text(text, encoding="utf-8")
    assert "compiled with 0 modules" in L.update_live_host(g, root, launcher=fake)
    built = tmp_path / "LIVE" / "MQL5" / "Experts" / "Botterter" / "Gold" / "GoldHostLive.mq5"
    assert "// changed" in built.read_text(encoding="utf-8")


# ---------------------------------------------------------------- 13. the tester's journals grow without end
def test_only_the_journals_that_changed_are_read_again(tmp_path, root, monkeypatch):
    cfg, g = gold_cfg(tmp_path, root)
    logs, read, real = tmp_path / "MT5" / "Tester" / "logs", [], T.read_text_any
    logs.mkdir(parents=True)

    def line(name: str, run: str) -> str:
        return (f"CS\t0\t10:00:00.000\tTester\ttesting of Experts\\Botterter\\Gold\\GoldTest_{name}_0123456789ab.ex5 "
                f"from 2024.03.01 00:00 to 2024.04.30 00:00\nCS\t0\t10:00:00.000\tTester\t  RunId={run}\n")

    def scan() -> list[str]:
        read.clear()
        return sorted(x.split(" v")[0] for x in G.scan_taints(g, root))
    monkeypatch.setattr(T, "read_text_any", lambda p: read.append(Path(p).name) or real(p))
    for day, name in (("20261220", "gold_one_aa"), ("20261221", "gold_two_bb")):
        (logs / f"{day}.log").write_text(line(name, day), encoding="utf-8")
    assert scan() == ["gold_one_aa", "gold_two_bb"] and read == ["20261220.log", "20261221.log"]
    assert scan() == [] and read == []
    with open(logs / "20261221.log", "a", encoding="utf-8") as f:
        f.write(line("gold_three_cc", "x"))
    assert scan() == ["gold_three_cc"] and read == ["20261221.log"]
    T.journal_cache(root).write_text("damaged", encoding="utf-8")
    assert scan() == [] and len(read) == 2
    assert T.journal_runs(tmp_path / "MT5") == T.journal_runs(tmp_path / "MT5", T.journal_cache(root))


# ---------------------------------------------------------------- 14. the old years: a pass that has to wait
@pytest.mark.parametrize("why", ["busy", "research run"])
def test_the_old_years_report_has_what_was_run_before_a_wait(tmp_path, root, why):
    names = [_pass_with_log(root, n).name for n in ("gold_first", "gold_second")]
    cfg, g, _, tst = _old_tester(tmp_path, root)
    real, n = tst.run, []

    def run(spec, **kw):
        n.append(1)
        if len(n) == 2 and why == "busy":
            raise T.TesterBusy("the tester terminal is open")
        res = real(spec, **kw)
        if len(n) == 2:
            paths(root).research_lock.write_text("run", encoding="utf-8")
        return res
    tst.run = run
    out = O.check_passes(cfg, g, root, tester=tst)
    assert out[0].startswith(names[0]) and "wait" in out[-1] and len(out) == 2
    rep = (paths(root).reports / "old_years.md").read_text(encoding="utf-8")
    assert names[0] in rep and names[1] not in rep


# ---------------------------------------------------------------- 15. a lock that is being deleted
def test_a_lock_that_is_being_deleted_is_not_an_error(tmp_path, monkeypatch):
    real, n = os.open, []

    def refuse(p, *a, **kw):
        n.append(1)
        if len(n) <= 3:                                  # Windows: the name is taken until the delete is finished
            raise PermissionError(13, "Permission denied")
        return real(p, *a, **kw)
    monkeypatch.setattr(T.os, "open", refuse)
    lock = T.TesterLock(tmp_path / "x.lock", 3600)
    assert lock.acquire() and len(n) == 4
    lock.release()
    monkeypatch.setattr(T, "LOCK_REFUSED_S", 0.1)
    monkeypatch.setattr(T.os, "open", lambda *a, **kw: (_ for _ in ()).throw(PermissionError(13, "Permission denied")))
    with pytest.raises(PermissionError):                 # a folder that cannot be written is one
        lock.acquire(wait_s=60)


# ---------------------------------------------------------------- 16. when a run started
def test_a_recorded_run_has_the_time_it_started(tmp_path, root):
    at = []

    class Slow(FakeLauncher):
        def run_terminal(self, *a):
            at.append(time.time())
            time.sleep(0.3)
            return super().run_terminal(*a)
    cfg, g = gold_cfg(tmp_path, root)
    p, t = write_module(root), T.Tester(cfg, g, root, launcher=Slow(root, tmp_path / "common"))
    for start in ("2024-01-01", "2024-03-01"):
        G.run_test(p, None, start, "2024-05-01", cfg, g, root, tester=t)
    with GoldRegistry(root=root) as reg:
        rows = reg.runs()
    assert [r["status"] for r in rows] == ["done", "done"]
    for r, t0 in zip(rows, at):
        assert abs(r["started"] - t0) < 0.15 and r["finished"] - r["started"] >= 0.3
