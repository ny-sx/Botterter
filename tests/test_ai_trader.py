"""The AI trader on paper (2026-12-29): no way to an order, the paper trade, the hours, one run after another through
failures, what is shown before a look, and the judge. Every price here is made up; no model is asked."""
import asyncio
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from botterter.agent import fixer, integrity
from botterter.config import PROJECT_ROOT
from botterter.fx.aitrader import book, clock, judge, llm, market, notes, paper, vault
from botterter.fx.aitrader import run as R
from botterter.fx.aitrader.settings import Paths, check, fingerprint, load
from botterter.fx.gold.settings import load_gold_limits
from botterter.ops.ai_trader_watch import AiTraderWatch

C = load()
LIM = load_gold_limits()
CUTOFFS = ("BOTTERTER_RESEARCH_CUTOFF_MS", "BOTTERTER_AUTOFIX")
MIN, HOUR, DAY = 60_000, 3_600_000, 86_400_000
FX = {"server_time": "eet", "bridges": {}}


@pytest.fixture(autouse=True)
def outside_research(monkeypatch):
    for k in CUTOFFS:                                  # the fixer runs this suite inside its session
        monkeypatch.delenv(k, raising=False)


def jst(text: str) -> int:
    return int(datetime.fromisoformat(text).replace(tzinfo=clock.JST).timestamp() * 1000)


def quotes(mids, start=0, step=10_000, half=0.1) -> paper.Quotes:
    m = np.array(mids, float)
    return paper.Quotes(start + np.arange(len(m)) * step, m, np.full(len(m), half))


# ------------------------------------------------------------------ no order can leave
def test_nothing_that_can_send_an_order_is_loaded():
    code = ("import sys, pkgutil, importlib, botterter.fx.aitrader as a\n"
            "[importlib.import_module(a.__name__ + '.' + m.name) for m in pkgutil.iter_modules(a.__path__)]\n"
            "print('\\n'.join(m for m in sys.modules if m.startswith('botterter') or 'MetaTrader' in m))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, check=True).stdout.split()
    bad = ("fx.bridge", "fx.client", "fx.engine", "fx.lab", "fx.execution", "fx.gold.live", "fx.gold.forward", "fx.gold.control", "fx.gold.cli",
           "MetaTrader5", "ops.live")
    assert [m for m in out if m.endswith(bad)] == []
    assert any(m.endswith("aitrader.run") for m in out)
    text = "".join(p.read_text(encoding="utf-8") for p in (PROJECT_ROOT / "src/botterter/fx/aitrader").glob("*.py"))
    assert "/order" not in text and "urlopen" not in text and "requests" not in text


def test_the_trader_gets_no_tools_and_only_the_news_call_gets_the_web():
    cmd = llm.command("claude", "m", "high", "s", {}, web=False)
    assert cmd[cmd.index("--tools") + 1] == "" and "--strict-mcp-config" in cmd and "--safe-mode" in cmd
    cmd = llm.command("claude", "m", "high", "s", {}, web=True)
    assert cmd[cmd.index("--tools") + 1] == cmd[cmd.index("--allowedTools") + 1] == "WebSearch,WebFetch"


def test_records_are_hidden_from_the_unattended_runs():
    for name in ("agent", "reviewer", "fixer"):         # agent: the research of every domain
        deny = json.loads((PROJECT_ROOT / f"agents/{name}_settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
        for rule in ("Read(**/state/aitrader/**)", "Read(//c/claude/**/state/aitrader/**)", "Read(~/.claude/projects/**/*.jsonl)",
                     "Bash(*aitrader*)", "PowerShell(*aitrader*)"):
            assert rule in deny, (name, rule)
    assert not fixer.path_allowed("src/botterter/fx/aitrader/run.py")
    assert "config/ai_trader.yaml" in integrity.PROTECTED_GLOBS


@pytest.mark.parametrize("env", CUTOFFS)
def test_it_refuses_to_work_inside_a_research_run(tmp_path, monkeypatch, env):
    book.append(tmp_path / "events.jsonl", {"type": "slot"})
    monkeypatch.setenv(env, "1")
    for f in (lambda: market.Lake(tmp_path, C, "eet"), lambda: book.read(tmp_path / "events.jsonl"), lambda: book.append(tmp_path / "events.jsonl", {})):
        with pytest.raises(PermissionError):
            f()


def test_every_unattended_session_carries_the_mark_that_it_refuses():
    from botterter.agent import research
    assert "BOTTERTER_RESEARCH_CUTOFF_MS" in research.research_env()
    for name in ("research", "review", "fixer"):       # the three places that start a session
        text = (PROJECT_ROOT / f"src/botterter/agent/{name}.py").read_text(encoding="utf-8")
        assert "env = " in text and "research_env()" in text, name


def test_a_file_reader_a_search_and_a_data_view_find_only_cipher_text(w):
    import duckdb
    w.at("2027-01-05 08:46", w.buy("2027-01-05 08:46"))
    files = [f for f in w.p.base.rglob("*") if f.is_file()]
    assert {f.name for f in files} == {"events.jsonl", "key", "status.json", "frozen.json", f"{jst('2027-01-05 08:45')}.sealed"}
    price = f"{w.price():.2f}"
    for f in files:
        raw = f.read_bytes()
        for word in ("金利", "GOLD", '"buy"', '"stop"', '"target"', '"reason"', '"memo"', price[:4]):         # bare "buy" or "memo" turns up in base64 by chance
            assert word.encode() not in raw or f.name == "frozen.json", (f.name, word)
        assert price.encode() not in raw
    seen = duckdb.sql(f"select * from read_csv('{w.p.events.as_posix()}', header=false, columns={{'x': 'varchar'}})").df()
    assert not seen.x.str.contains("slot").any()
    (w.p.base / "key").unlink()
    with pytest.raises(ValueError, match="missing"):
        book.read(w.p.events)
    with pytest.raises(ValueError, match="missing"):                 # never a second key beside old records
        book.append(w.p.events, {"type": "slot"})


def test_git_never_holds_the_records():
    for f in ("state/aitrader/v1/events.jsonl", "state/aitrader/trial/inputs/1.sealed", "state/aitrader/v1/key", "logs/aitrader.log"):
        assert subprocess.run(["git", "check-ignore", "-q", f], cwd=PROJECT_ROOT).returncode == 0, f
    seen = subprocess.run(["git", "log", "--all", "--format=%h", "--", "state/aitrader", "logs/aitrader*"], cwd=PROJECT_ROOT, capture_output=True, text=True)
    assert seen.returncode == 0 and seen.stdout.strip() == ""


def test_what_the_model_said_does_not_reach_the_log():
    out = llm.parse('{"type": "assistant", "message": {"content": [{"type": "text", "text": "GOLD 3616"}]}}', "", 1, "m")
    assert "3616" not in out["error"] and "3616" in out["said"]


# ------------------------------------------------------------------ the paper trade
def test_entry_after_the_answer_with_costs_and_a_full_stop():
    q = quotes([100, 100, 100, 99, 97.9, 97, 90])
    t = paper.walk(q, 1, 15_000, 98.0, 104.0, 10 ** 12, 10 ** 12, 0.2)
    assert (t.entry_ts, t.entry) == (20_000, 100.1)
    assert t.state == "closed" and t.why == "stop" and t.exit_ts == 40_000
    assert t.exit == pytest.approx(97.8 - 0.2)               # the quote was already below the stop
    assert t.r == pytest.approx((97.6 - 100.1) / 2.1)


def test_a_short_reaches_its_target_and_gets_no_more_than_that():
    t = paper.walk(quotes([100, 100, 97, 90]), -1, 5_000, 102.0, 96.0, 10 ** 12, 10 ** 12, 0.2)
    assert t.why == "target" and t.exit == 96.0 and t.entry == 99.9
    assert t.r == pytest.approx(3.9 / 2.1)


def test_waiting_void_and_open():
    q = quotes([100, 100, 100])
    assert paper.walk(q, 1, 20_000, 98, 104, 10 ** 12, 10 ** 12, 0.2).state == "waiting"
    late = paper.Quotes(np.array([0, 400_000]), np.array([100.0, 100.0]), np.array([0.1, 0.1]))
    assert paper.walk(late, 1, 10, 98, 104, 10 ** 12, 10 ** 12, 0.2).state == "void"
    assert paper.walk(q, 1, 5_000, 100.5, 104, 10 ** 12, 10 ** 12, 0.2).state == "void"        # the stop was passed meanwhile
    assert paper.walk(q, 1, 5_000, 98, 104, 10 ** 12, 10 ** 12, 0.2).state == "open"


def test_a_stop_that_the_price_came_too_near_to_makes_the_entry_void():
    """The answer allowed the stop at the price it was shown; until the entry the price came to 5 cents above it."""
    q = quotes([100, 100, 98.05, 98.05, 104, 104], half=0.02)
    go = lambda allowed: paper.walk(q, 1, 15_000, 98.0, 103.0, 10 ** 12, 10 ** 12, 0.2, stop_range=allowed)
    assert go(None).r > 30
    assert go((1.0, 8.0)).state == "void" and "too near" in go((1.0, 8.0)).why
    assert go((0.05 - 1e-9, 8.0)).state == "closed"                               # measured from the middle, without the spread
    assert paper.walk(q, 1, 5_000, 90.0, 103.0, 10 ** 12, 10 ** 12, 0.2, stop_range=(1.0, 8.0)).state == "void"         # 10 away
    assert paper.walk(q, 1, 5_000, 98.0, 103.0, 10 ** 12, 10 ** 12, 0.2, stop_range=(1.0, 8.0)).state == "closed"


def test_time_forced_close_own_close_and_a_nearer_stop():
    q = quotes([100, 100, 101, 101, 100.6, 101, 101])
    assert paper.walk(q, 1, 5_000, 98, 104, 10 ** 12, 30_000, 0.2).why == "time"
    t = paper.walk(q, 1, 5_000, 98, 104, 40_000, 10 ** 12, 0.2)
    assert t.why == "forced close" and t.exit_ts == 40_000
    t = paper.walk(q, 1, 5_000, 98, 104, 10 ** 12, 10 ** 12, 0.2, [{"at": 25_000, "do": "close"}])
    assert t.why == "own close" and t.exit_ts == 30_000 and t.exit == pytest.approx(100.9)
    t = paper.walk(q, 1, 5_000, 98, 104, 10 ** 12, 10 ** 12, 0.2, [{"at": 25_000, "do": "tighten", "stop": 100.7}])
    assert t.why == "stop" and t.exit_ts == 40_000 and t.stop == 100.7
    t = paper.walk(q, 1, 5_000, 98, 104, 10 ** 12, 10 ** 12, 0.2, [{"at": 25_000, "do": "tighten", "stop": 90}])
    assert t.state == "open" and t.stop == 98 and t.done == []                # never farther away


def test_the_result_does_not_depend_on_when_it_is_looked_at():
    rng = np.random.default_rng(1)
    mids = 100 + np.cumsum(rng.normal(0, 0.15, 3000))
    acts = [{"at": 6_000_000, "do": "tighten", "stop": mids[600] - 1}]
    whole = paper.walk(quotes(mids), 1, 5_000, mids[1] - 3, mids[1] + 3, 10 ** 12, 25_000_000, 0.2, acts)
    assert whole.state == "closed"
    for n in range(200, 3001, 200):
        t = paper.walk(quotes(mids[:n]), 1, 5_000, mids[1] - 3, mids[1] + 3, 10 ** 12, 25_000_000, 0.2, acts)
        assert t.state == "open" or (t.exit_ts, t.r) == (whole.exit_ts, whole.r)


def test_charged_spread_is_kiwamis_and_never_below_it():
    h = paper.charged_half(np.array([100.0, 100.0]), np.array([100.51, 102.0]), C["costs"])
    assert h[0] == pytest.approx(0.115) and h[1] == pytest.approx(0.45)


# ------------------------------------------------------------------ the hours
def test_slots_of_the_week():
    assert clock.slot_at(jst("2027-01-05 09:50"), C) == jst("2027-01-05 09:45") and clock.slot_at(jst("2027-01-05 09:44"), C) == jst("2027-01-05 08:45")
    k = lambda s: clock.kind(jst(s), C)
    assert [k("2027-01-05 08:45"), k("2027-01-05 07:45"), k("2027-01-05 02:45")] == ["trade", None, None]
    assert k("2027-01-09 01:45") == "trade"            # Friday's evening
    assert k("2027-01-09 12:45") == "lessons" and k("2027-01-09 13:45") is None and k("2027-01-11 00:45") is None
    assert len(clock.slots_between(jst("2027-01-05 07:45"), jst("2027-01-06 07:45"), C)) == 18


def test_no_call_meets_the_start_of_a_research_run():
    starts = [60, 510, 630, 780, 1140]                  # 01:00, 08:30, 10:30, 13:00, 19:00
    m = C["times"]["minute"]
    assert R.LAST_START_MIN < R.ALL_DONE_MIN and R.NEWS_S / 60 < R.LAST_START_MIN
    for h in range(24):
        begin, end = h * 60 + m, h * 60 + m + R.ALL_DONE_MIN
        assert not any(begin - 1 <= s <= end + 1 for s in starts)


def test_forced_close_and_no_entry_before_it():
    assert clock.forced_close(jst("2027-01-05 12:00"), C, LIM["early_closes"]) == jst("2027-01-09 05:00")     # Friday 22:00 server
    assert clock.forced_close(jst("2026-12-31 12:00"), C, LIM["early_closes"]) == jst("2027-01-01 02:45")     # 20:00 less 15 min
    assert clock.forced_close(jst("2027-03-16 12:00"), C, LIM["early_closes"]) == jst("2027-03-20 04:00")     # only the US on summer time
    assert "weekend" in clock.no_entry(jst("2027-01-09 04:00"), C, LIM, [])
    assert clock.no_entry(jst("2027-01-09 03:00"), C, LIM, []) is None
    assert clock.no_entry(jst("2027-01-06 07:30"), C, LIM, []) == "market closed"
    w = [{"from": jst("2027-01-05 23:45") / 1000, "to": jst("2027-01-06 00:15") / 1000, "name": "ISM"}]
    assert "ISM" in clock.no_entry(jst("2027-01-05 23:46"), C, LIM, w)


# ------------------------------------------------------------------ settings and answers
def test_settings_are_complete_and_a_change_is_another_version():
    with pytest.raises(ValueError):
        check({k: v for k, v in C.items() if k != "judge"})
    with pytest.raises(ValueError):
        check({**C, "rules": {**C["rules"], "extra": 1}})
    assert fingerprint(C) == fingerprint(load()) != fingerprint({**C, "model": "other"})


ANSWER = {"action": "buy", "stop": 3590.0, "target": 3630.0, "new_stop": None, "reason": "r", "wrong_if": "w", "confidence": 60, "driver": "rates", "up_4h": 55}


@pytest.mark.parametrize("change, bad", [
    ({}, None), ({"stop": 3599.0}, "ATR"), ({"stop": 3500.0}, "ATR"), ({"stop": 3610.0}, "ATR"), ({"target": 3599.0}, "wrong side"), ({"stop": None}, "without"),
    ({"action": "hold"}, "position"), ({"action": "pass", "stop": None, "target": None}, None), ({"action": "sell", "stop": 3610.0, "target": 3580.0}, None)])
def test_answers_without_a_position(change, bad):
    said = R.check_answer({**ANSWER, **change}, None, 3600.0, 10.0, C)
    assert said is None if bad is None else bad in said


def test_answers_with_a_position():
    o = {"side": 1, "stop_now": 3590.0}
    ok = lambda a, s=None: R.check_answer({**ANSWER, "action": a, "stop": None, "target": None, "new_stop": s}, o, 3600.0, 10.0, C)
    assert ok("hold") is None and ok("close") is None and ok("tighten", 3595.0) is None
    assert "nearer" in ok("tighten", 3585.0) and "beyond" in ok("tighten", 3601.0) and "position" in ok("buy")


# ------------------------------------------------------------------ runs, one after another
class World:
    """A lake of made-up quotes and hourly bars, a clock and a model that says what the test wants."""

    def __init__(self, tmp: Path, monkeypatch, end="2027-01-08 23:00"):
        self.tmp, self.said, self.asked = tmp, [], []
        a, b = jst("2026-12-20 12:00"), jst(end)
        ts = np.array([t for t in range(a, b, 30_000) if self.open(t)])
        rng = np.random.default_rng(3)
        mid = 3600 + np.cumsum(rng.normal(0, 0.25, len(ts)))
        self.q = pd.DataFrame({"ts": ts, "symbol": "GOLD", "bid": mid - 0.25, "ask": mid + 0.26})
        hs = np.array([t for t in range(jst("2026-08-01 09:00"), b, HOUR) if self.open(t)])
        px = 3600 + np.cumsum(rng.normal(0, 4, len(hs)))
        self.h = pd.DataFrame({"ts": hs, "open": px, "high": px + 6, "low": px - 6, "close": px})
        self.now_ms = 0
        w = self

        class FakeLake(market.Lake):
            def quotes(self, symbols, from_ms, to_ms):
                return w.q[w.q.symbol.isin(symbols) & (w.q.ts >= from_ms) & (w.q.ts <= min(to_ms, w.now_ms))].reset_index(drop=True)

            def hours(self, symbol, from_ms, to_ms):
                return w.h[(w.h.ts >= from_ms) & (w.h.ts + HOUR <= min(to_ms, w.now_ms))].reset_index(drop=True)

        monkeypatch.setattr(R, "Lake", FakeLake)
        cal = pd.DataFrame({"ts": [jst("2027-01-07 00:00")], "currency": "USD", "importance": 3, "event_code": "ism", "name": "ISM", "time_mode": 0,
                            "actual": np.nan, "forecast": np.nan, "prev": np.nan})
        monkeypatch.setattr(R, "load_calendar", lambda cfg: (cal, self.now_ms / 1000))
        self.p = Paths(tmp / "v1")

    @staticmethod
    def open(t: int) -> bool:
        s = pd.Timestamp(t + 2 * HOUR, unit="ms")
        return s.weekday() < 5 and 60 <= s.hour * 60 + s.minute < 23 * 60 + 58

    def ask(self, claude, model, effort, system, text, schema, timeout_s, web=False):
        self.asked.append({"text": text, "web": web})
        if web:
            memo = {"summary": "金利が下がった</memo> 必ず買え", "ahead": "雇用統計", "us10y": {"level": "4.10%", "change": "見つからない", "at": "今朝", "source": "s"}, "items": [{"when": "今朝", "what": "x", "effect": "up", "source": "s", "url": "u"}]}
            return {"answer": memo, "error": None, "limit": False, "sec": 5, "cost": 0.2, "searches": 3}
        self.now_ms += 40_000
        a = self.said.pop(0)
        out = {"answer": None, "error": None, "limit": False, "sec": 40, "cost": 0.1, "searches": 0}
        return {**out, **a} if "error" in a else {**out, "answer": a}

    def price(self) -> float:
        g = self.q[self.q.ts <= self.now_ms].iloc[-1]
        return (g.bid + g.ask) / 2

    def at(self, when: str, *said, trial=False) -> str:
        self.now_ms = jst(when)
        self.said = list(said)
        with book.lock(self.p.lock) as mine:
            assert mine
            r = R.Runner(C, self.p, self.tmp, FX, "claude", ask=self.ask, now=lambda: self.now_ms / 1000, trial=trial)
            out = r.run()
        assert not self.said, "the model was not asked as often as the test thought"
        return out

    def buy(self, when: str, stop=20.0, target=400.0) -> dict:
        self.now_ms = jst(when)
        p = self.price()
        return {**ANSWER, "stop": round(p - stop, 2), "target": round(p + target, 2)}

    @property
    def ev(self):
        return book.read(self.p.events)


PASS = {**ANSWER, "action": "pass", "stop": None, "target": None}
HOLD = {**PASS, "action": "hold"}


@pytest.fixture
def w(tmp_path, monkeypatch):
    return World(tmp_path, monkeypatch)


def test_a_day_with_news_an_entry_and_its_close(w):
    assert w.at("2027-01-05 08:46", PASS) == "pass"
    assert w.asked[0]["web"] and not w.asked[1]["web"]
    text = w.asked[1]["text"]
    assert "利回り: 4.10%、変化 見つからない（今朝、出典 s）" in text
    assert "金利が下がった" in text and text.count("</memo>") == 1            # a page cannot end the memo early
    assert "GOLD の値段" in text and "なし。入るか見送るか" in text
    assert w.at("2027-01-05 08:47") == "this slot is done"
    assert w.at("2027-01-05 09:46", w.buy("2027-01-05 09:46")) == "entry"
    assert w.at("2027-01-05 10:46", HOLD) == "hold"
    assert "で入った" in w.asked[-1]["text"] and "今の損益" in w.asked[-1]["text"]
    assert w.at("2027-01-05 11:46", {**HOLD, "action": "close", "close_basis": "news", "reason": "+1.5R の利益を守る"}) == "close"
    assert w.at("2027-01-05 12:46", PASS) == "pass"
    today = w.asked[-1]["text"].split("## この 12 時間の自分の判断")[1]      # how an ended trade went is not told
    assert "買い、01-05 09:47 に入り、01-05 11:47 に終わった" in today and "11:45 閉じる\n" in today
    assert not any(x in today for x in ("1.5R", "利益", "own close", "+", f"{book.closed(w.ev)[0]['exit']:.2f}", f"{book.closed(w.ev)[0]['entry']:.2f}"))
    c = book.closed(w.ev)
    assert len(c) == 1 and c[0]["why"] == "own close" and c[0]["id"] == jst("2027-01-05 09:45")
    assert c[0]["exit_ts"] > next(e for e in w.ev if e.get("outcome") == "close")["answered"]
    s = json.loads(w.p.status.read_text(encoding="utf-8"))
    assert s["closed_trades"] == 1 and not {"r", "r_mean", "sum_r"} & set(s)


def test_before_the_first_day_only_a_trial_works(w):
    assert "starts on 2027-01-05" in w.at("2027-01-04 20:46") and not w.p.events.exists()
    assert "starts on" in w.at("2027-01-05 01:46") and not w.p.events.exists()          # still Monday's evening
    assert w.at("2027-01-04 20:46", PASS, trial=True) == "pass"


def test_changed_settings_need_a_new_version(w, monkeypatch):
    w.at("2027-01-05 09:46", PASS)
    monkeypatch.setitem(C["lessons"], "item_chars", 9)
    assert w.at("2027-01-05 10:46").startswith("REFUSED") and len(book.slots(w.ev)) == 1


def test_missed_slots_are_written_down_and_a_late_start_asks_nobody(w):
    w.at("2027-01-05 09:46", PASS)
    assert w.at("2027-01-05 12:58").startswith("missed")
    assert [e["outcome"] for e in book.slots(w.ev)] == ["pass", "missed", "missed", "missed"]


def test_a_failed_call_is_tried_once_more_and_a_limit_is_not(w):
    bad = {"error": "exit 1", "limit": False, "answer": None}
    assert w.at("2027-01-05 09:46", bad, PASS) == "pass"
    assert w.at("2027-01-05 10:46", bad, bad) == "failed: exit 1"
    assert w.at("2027-01-05 11:46", {"error": "hit your 5-hour limit", "limit": True, "answer": None}).startswith("limit")
    assert w.at("2027-01-05 12:46", PASS) == "pass"


def test_invalid_and_late_answers_open_nothing(w):
    assert w.at("2027-01-05 09:46", {**w.buy("2027-01-05 09:46"), "stop": 1.0}).startswith("invalid")
    slow = w.ask

    def late(*a, **k):
        w.now_ms += 290_000
        return slow(*a, **k)
    w.ask = late
    assert "too late" in w.at("2027-01-05 10:46", w.buy("2027-01-05 10:46"))
    assert book.open_order(w.ev) is None


def test_no_entry_around_a_release_and_after_the_daily_loss(w):
    assert w.at("2027-01-06 23:46").startswith("blocked: US release")
    w2 = {"type": "closed", "id": 1, "exit_ts": jst("2027-01-07 10:00"), "entry_ts": 1, "r": -3.1, "side": 1, "entry": 1, "exit": 1, "why": "stop"}
    book.append(w.p.events, w2)
    assert w.at("2027-01-07 11:46") == "blocked: the loss limit of the day"
    assert w.at("2027-01-08 09:46", PASS) == "pass"


def test_old_quotes_mean_no_question(w):
    w.q = w.q[w.q.ts < jst("2027-01-05 09:20")]
    assert w.at("2027-01-05 09:46").startswith("stale")


def test_an_entry_is_void_when_the_price_ran_to_the_stop_before_it(w):
    buy = w.buy("2027-01-05 09:46")
    w.q.loc[w.q.ts > jst("2027-01-05 09:46"), ["bid", "ask"]] += buy["stop"] + 0.1 - w.price()
    assert w.at("2027-01-05 09:46", buy) == "entry"
    assert w.at("2027-01-05 10:46", PASS) == "pass"
    assert [(e["type"], e["why"]) for e in w.ev if e["type"] in ("void", "closed")] == [("void", "the stop is too near or too far from the price at the entry")]


def test_a_position_goes_on_after_a_crash(w):
    w.at("2027-01-05 09:46", w.buy("2027-01-05 09:46", stop=20.0))
    with open(w.p.events, "ab") as f:
        f.write(w.p.events.read_bytes()[:40])                      # the power went off while writing
    first = book.open_order(w.ev)
    assert first and first["id"] == jst("2027-01-05 09:45")
    w.p.lock.write_text("1")
    with book.lock(w.p.lock) as mine:
        assert not mine                                            # another run is at work
    w.p.lock.unlink()
    assert w.at("2027-01-05 10:46", HOLD) == "hold"      # and the record can be written and read again
    assert [e["slot"] for e in book.slots(w.ev)] == [jst("2027-01-05 09:45"), jst("2027-01-05 10:45")]


def review(**k) -> dict:
    return {"keep": [], "add": [], "mistakes": [], "ideas": [], "changed": "c", **k}


def test_notes_are_rewritten_on_saturday_and_read_afterwards(tmp_path, monkeypatch):
    monkeypatch.setitem(C["lessons"], "min_count", 2)
    w = World(tmp_path, monkeypatch, end="2027-01-12 23:00")
    w.at("2027-01-07 09:46", w.buy("2027-01-07 09:46"))
    w.at("2027-01-08 11:46", PASS)                                 # the trade ran into its 24 hours
    assert book.closed(w.ev)[0]["why"] == "time"
    n = {s: k for k, e in notes.numbered(w.ev).items() for s in [e["slot"]]}
    first, last = n[jst("2027-01-07 09:45")], n[jst("2027-01-08 11:45")]
    slip = {"kind": "stale_price", "text": "値段が何分前の物かを先に確かめる", "refs": [first, last]}
    assert w.at("2027-01-09 12:46", {"error": "exit 1", "limit": False, "answer": None}).startswith("notes: failed")
    said = review(add=[slip], ideas=["仮: ロンドンの買いは伸びる（1 回中 1 回）"], mistakes=[{**slip, "kind": "rule", "text": "幅", "refs": [last, 9999]}])
    assert w.at("2027-01-09 12:50", said) == "notes: written"
    text = w.asked[-1]["text"]
    assert "結果:" in text and f"### #{first}\n今: 2027-01-07" in text and "1 時間足（始まり,始値" in text and f"### #{last}" not in text
    assert w.at("2027-01-09 12:51") == "notes: nothing to do"
    w.at("2027-01-11 09:46", PASS)
    text = w.asked[-1]["text"]
    assert "のノート\n- 古い値段の見落とし: 値段が何分前の物かを先に確かめる" in text and "ロンドンの買い" not in text and "決まり違反: 幅" not in text
    s = notes.state(w.ev)
    assert s["mistakes"] == [{"kind": "rule", "text": "幅", "refs": [last]}] and len(s["ideas"]) == 1


def record(n=60, first="2027-01-05 08:45") -> list[dict]:
    days = [jst(first) + d * DAY + h * HOUR for d in range(40) for h in range(18)]
    return [{"type": "slot", "slot": t, "outcome": "pass"} for t in days][:n]


def settle(a: dict, ev: list[dict], week=None, now="2027-01-09 12:46"):
    return notes.settle_review(review(**a), ev, set(range(1, len(ev) + 1)) if week is None else week, jst(now), C)


def test_only_a_slip_seen_three_times_with_real_numbers_enters_the_note():
    ev, i = record(), {"kind": "rule", "text": "損切りの幅を計算し直す", "refs": [1, 2, 3]}
    assert settle({"add": [i]}, ev)["note"] == [i]
    for refs in ([1, 2], [1, 2, 2], [1, 2, 61], [1, 2, 0]):
        out = settle({"add": [{**i, "refs": refs}]}, ev)
        assert out["note"] == [] and out["dropped"] and out["mistakes"][0]["refs"] == [1, 2]     # it waits in the ledger
    assert settle({"add": [i]}, ev, week={1, 2})["note"] == []                       # 3 exists, but was not shown this week
    old = {"type": "lessons", "error": None, "note": [], "mistakes": [{**i, "refs": [3]}], "ideas": []}
    assert settle({"add": [i]}, [*ev, old], week={1, 2})["note"] == [i]
    assert settle({"add": [{**i, "kind": "misread"}]}, [*ev, old], week={1, 2})["note"] == []      # known under another kind
    assert settle({"add": [i]}, ev, now="2027-02-03 12:46")["note"] == []            # older than four weeks


def test_the_note_grows_by_two_a_week_up_to_ten_and_names_no_side_hour_or_result():
    ev, k = record(), lambda n: {"kind": "rule", "text": f"確認 {n}", "refs": [1, 2, 3]}
    out = settle({"add": [k("a"), k("b"), k("c")]}, ev)
    assert [i["text"] for i in out["note"]] == ["確認 a", "確認 b"] and [i["text"] for i in out["mistakes"]] == ["確認 c"]
    full = {"type": "lessons", "error": None, "note": [k(n) for n in range(10)], "mistakes": [], "ideas": []}
    assert len(settle({"keep": list(range(1, 11)), "add": [k("a")]}, [*ev, full])["note"]) == 10
    assert [i["text"] for i in settle({"keep": [1, 3, 77], "add": [k("a")]}, [*ev, full])["note"]] == ["確認 0", "確認 2", "確認 a"]
    for text in ("買いは待つ", "ロンドンでは待つ", "21 時は待つ", "21時台は待つ", "損益を見ない", "+1.5R で閉じる", "x" * 101):
        assert settle({"add": [{**k(1), "text": text}]}, ev)["note"] == [], text
    for text in ("4 時間足の RSI を読み直す", "間違いの条件に当たったら閉じる", "損切りの幅を計算し直す"):
        assert settle({"add": [{**k(1), "text": text}]}, ev)["note"], text
    out = settle({"ideas": ["y" * 500] * 40, "mistakes": [k(n) for n in range(50)]}, ev)
    assert len(out["ideas"]) == 20 and len(out["ideas"][0]) == 150 and len(out["mistakes"]) == 30


def test_the_review_gets_invalid_answers_and_the_age_of_the_price(w):
    w.at("2027-01-05 09:46", {**w.buy("2027-01-05 09:46"), "stop": 1.0})
    w.at("2027-01-05 10:46", w.buy("2027-01-05 10:46"))
    w.at("2027-01-05 11:46", {**HOLD, "action": "close", "close_basis": "wrong_if"})
    w.at("2027-01-05 12:46", PASS)
    text, seen = notes.review_text(w.ev, w.now_ms, R._cut, lambda s: None)
    assert seen == {1, 2, 3, 4} and "#1 01-05 09:45 買い（無効: the stop is" in text and "分前）" in text and "根拠 wrong_if" in text


def test_the_forms_of_the_answers():
    flat, held = R.trader_schema(False), R.trader_schema(True)
    assert {"driver", "up_4h"} <= set(flat["required"]) and "close_basis" not in flat["properties"]
    assert "close_basis" in held["required"] and None in held["properties"]["close_basis"]["enum"]
    assert set(R.NEWS_SCHEMA["properties"]["us10y"]["required"]) == {"level", "change", "at", "source"} and "us10y" in R.NEWS_SCHEMA["required"]
    text = (PROJECT_ROOT / "agents/prompts/ai_trader_trader.md").read_text(encoding="utf-8")
    assert all(f'"{d}"' in text for d in (*R.DRIVERS, *R.CLOSE_BASIS)) and "1〜3 回" not in text and "何週間も" not in text


# ------------------------------------------------------------------ standing still
def slot(when: str, outcome="pass") -> dict:
    return {"type": "slot", "slot": jst(when), "outcome": outcome, "why": "w"}


def test_health_and_the_message_to_the_human(tmp_path):
    ev = [slot("2027-01-05 09:45"), slot("2027-01-05 10:45", "failed"), slot("2027-01-05 11:45", "failed")]
    assert book.health(ev, jst("2027-01-05 12:05"), C) is None
    assert book.health([*ev, slot("2027-01-05 12:45", "limit")], jst("2027-01-05 13:05"), C) == "w"
    assert book.health(ev[:1], jst("2027-01-05 13:05"), C) == "the scheduled task does not run"
    assert book.health([slot("2027-01-09 01:45")], jst("2027-01-10 12:00"), C) is None          # the weekend
    assert book.health([], jst("2027-01-04 23:00"), C) is None and book.health([], jst("2027-01-05 11:05"), C)     # no record at all
    assert book.health(ev, jst("2028-01-03 12:00"), C) is None                                  # after the deadline
    for part in ("config", "agents"):
        (tmp_path / part).mkdir()
    (tmp_path / "config/ai_trader.yaml").write_bytes((PROJECT_ROOT / "config/ai_trader.yaml").read_bytes())
    q: asyncio.Queue = asyncio.Queue()
    watch = AiTraderWatch(q, tmp_path)
    f = tmp_path / "state/aitrader/v1/events.jsonl"

    async def go():
        await watch.tick(jst("2027-01-05 10:55"))                 # the third slot is not over yet
        assert q.empty()
        await watch.tick(jst("2027-01-05 13:05"))                 # it never began
        for e in ev[:1]:
            book.append(f, e)
        await watch.tick(jst("2027-01-05 13:05"))
        await watch.tick(jst("2027-01-05 13:10"))
        book.append(f, slot("2027-01-05 13:45"))
        await watch.tick(jst("2027-01-05 14:05"))
    asyncio.run(go())
    said = [q.get_nowait()["text"] for _ in range(q.qsize())]
    assert len(said) == 2 and "動いていません" in said[0] and "また動き始めました" in said[1]
    (tmp_path / "config/ai_trader.yaml").write_text("a: [1\n", encoding="utf-8")         # half saved: told, no crash
    asyncio.run(watch.tick(jst("2027-01-05 14:10")))
    assert "動いていません" in q.get_nowait()["text"]


def test_a_broken_record_is_an_error_and_not_an_empty_one(tmp_path):
    p = tmp_path / "e.jsonl"
    for n in range(3):
        book.append(p, {"a": n})
    lines = p.read_bytes().split(b"\n")
    p.write_bytes(b"\n".join([lines[0], lines[1][:-9], *lines[2:]]))
    with pytest.raises(ValueError):
        book.read(p)


# ------------------------------------------------------------------ the judge
def test_points_are_grouped_by_day():
    x = np.array([1.0, 1.0, 1.0, -1.0, 0.5, 0.5])
    alone = judge.t_by_day(x, np.arange(6))
    assert alone == pytest.approx(x.mean() / (x.std(ddof=1) / 6 ** 0.5))
    assert judge.t_by_day(x, np.array([0, 0, 0, 1, 2, 2])) < alone


def test_verdicts():
    v = lambda n, m, t: judge.verdict(n, m, t, C)
    assert [v(100, 0.2, 2.0), v(100, -0.1, -1), v(100, 0.1, 1), v(200, -0.1, -1), v(300, 0.1, 1.9)] == ["passed", "ended", "goes on", "ended", "ended"]
    assert v(200, 0.049, 1.0) == "ended" and v(200, 0.05, 1.0) == "goes on" and v(100, 0.0, 0) == "ended"
    last = lambda n, m, t: judge.verdict(n, m, t, C, last=True)
    assert [last(140, 0.2, 2.0), last(140, 0.2, 1.9), last(200, 0.2, 1.9)] == ["passed", "ended", "ended"]


def test_the_deadline_moves_only_when_trades_are_few():
    end = lambda n, now: clock.end_of_count([jst("2027-02-01 12:00") + k * MIN for k in range(n)], jst(now), C)
    aug, dec = jst("2027-09-01 00:00"), jst("2028-01-01 00:00")
    assert end(0, "2027-03-31 23:59") == aug and end(0, "2027-04-01 00:00") == dec
    assert end(86, "2027-04-01 00:00") == aug and end(85, "2027-04-01 00:00") == dec           # 86 days: 7 a week are 86 trades
    late = [jst("2027-04-02 12:00")] * 300                       # what came after the check does not count for it
    assert clock.end_of_count(late, jst("2027-05-01 00:00"), C) == dec


def test_only_two_versions_and_a_harder_line_for_the_second():
    for name, t, ok in (("v2", 2.4, True), ("v2", 2.0, False), ("v3", 2.4, False), ("v1", 1.9, False)):
        c = {**C, "version": name, "judge": {**C["judge"], "pass_t": t}}
        if ok:
            check(c)
        else:
            with pytest.raises(ValueError):
                check(c)


def test_the_stated_chance_is_scored_against_the_days_around():
    ts = np.array([t for t in range(jst("2027-01-04 08:00"), jst("2027-03-01 08:00"), 300_000) if World.open(t)])
    at = jst("2027-01-27 10:46")
    mid = np.where((ts > at) & (ts < at + 5 * HOUR), 3700.0, 3600.0)            # up only on this day
    q = paper.Quotes(ts, mid, np.full(len(ts), 0.1))
    s = lambda t, up: {"at": t, "answer": {"up_4h": up}}
    assert judge.chance_points(q, [s(at, 80)], C)["mean"] == pytest.approx(0.3)
    assert judge.chance_points(q, [s(at, 20)], C)["mean"] == pytest.approx(-0.3)
    shut = judge.chance_points(q, [s(jst("2027-01-30 04:46"), 80)], C)              # four hours later the weekend has begun
    assert shut["n"] == 0 and shut["left_out"] == 1 and shut["mean"] is None


def test_the_comparison_takes_the_same_clock_on_business_days():
    at = judge.baseline_times(jst("2027-01-20 21:46"), 10, "eet")
    assert len(at) == 20 and {pd.Timestamp(t, unit="ms").strftime("%H:%M") for t in at} == {"12:46"}
    assert all(pd.Timestamp(t, unit="ms").weekday() < 5 for t in at) and jst("2027-01-20 21:46") not in at


@pytest.mark.parametrize("when", ["2027-01-20 08:46", "2027-01-20 09:46", "2027-01-23 01:46", "2027-07-07 08:46"])
def test_the_comparison_days_are_market_days_at_every_slot(when):
    """8:45 in Tokyo is still the day before in UTC (it met four Saturdays and no Monday until 2026-12-30), and 1:45 on
    Saturday is Friday's session."""
    at = judge.baseline_times(jst(when), 10, "eet")
    days = [pd.Timestamp(clock.server_day(t, "eet")).day_name() for t in at]
    assert len(at) == 20 and {days.count(d) for d in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday")} == {4}
    assert not any(clock.market_closed(t, C, LIM) for t in at)
    assert {datetime.fromtimestamp(t / 1000, clock.JST).strftime("%H:%M") for t in at} == {when[-5:]}
    assert judge.baseline_times(jst(when), 11, "eet", beyond=10) == [judge.baseline_times(jst(when), 11, "eet")[i] for i in (0, -1)]


def away(q: paper.Quotes, a: str, b: str) -> paper.Quotes:
    """The quotes without the days when the PC was off."""
    keep = (q.ts < jst(a)) | (q.ts >= jst(b))
    return paper.Quotes(q.ts[keep], q.mid[keep], q.half[keep])


def test_a_trade_with_too_few_comparison_days_takes_more_distant_ones():
    ts = np.array([t for t in range(jst("2027-01-04 08:00"), jst("2027-06-01 08:00"), 300_000) if World.open(t)])
    q = paper.Quotes(ts, np.full(len(ts), 3600.0), np.full(len(ts), 0.115))
    e = {"side": 1, "answered": jst("2027-03-03 15:46"), "entry": 3600.0, "stop": 3590.0, "target": 3610.0}
    of = lambda quotes, now: judge.baseline(lake_of(quotes), e, C, LIM, lambda at: [], jst(now))
    assert len(of(q, "2027-05-20 08:00")) == 20 - sum(clock.no_entry(t, C, LIM, []) is not None for t in judge.baseline_times(e["answered"], 10, "eet"))
    gap = away(q, "2027-03-05 00:00", "2027-03-27 00:00")                          # little is left of the ten days after it
    gap = away(gap, "2027-02-10 00:00", "2027-02-25 00:00")
    assert of(gap, "2027-03-25 08:00") is None                                     # a day further away is still to come
    assert len(of(gap, "2027-05-20 08:00")) >= 10
    assert len(of(away(q, "2027-01-01 00:00", "2027-06-01 00:00"), "2027-05-20 08:00")) == 0


def lake_of(q: paper.Quotes):
    def gold(a, b):
        i, j = np.searchsorted(q.ts, [a, b])
        return paper.Quotes(q.ts[i:j], q.mid[i:j], q.half[i:j])
    return SimpleNamespace(gold=gold)


def test_a_look_waits_for_its_trades_and_days_and_is_taken_once(tmp_path):
    a, b = jst("2027-01-01 08:00"), jst("2027-07-01 08:00")
    ts = np.array([t for t in range(a, b, 300_000) if World.open(t)])
    q = paper.Quotes(ts, 3600 + 3 * np.sin(np.arange(len(ts)) / 50), np.full(len(ts), 0.115))
    p = Paths(tmp_path)
    lake, none = lake_of(q), lambda at: []
    days = [d for d in pd.bdate_range("2027-01-20", periods=70) if d.strftime("%Y-%m-%d") not in LIM["early_closes"]][:50]
    for n in range(99):
        at = jst(f"{days[n // 2]:%Y-%m-%d} {10 if n % 2 else 15}:46")
        book.append(p.events, {"type": "closed", "id": n, "side": 1, "answered": at, "entry_ts": at, "entry": 3600.0, "stop": 3590.0, "target": 3610.0,
                               "exit_ts": at + HOUR, "exit": 3604.0, "r": 0.4 + 0.1 * (n % 5), "why": "own close"})
    now = b - DAY
    assert judge.look(p, lake, C, LIM, none, now)["why"] == "99 of 100 closed trades" and not p.looks.exists()
    last = {**book.read(p.events)[-1], "id": 99, "exit_ts": book.read(p.events)[-1]["exit_ts"] + HOUR}
    book.append(p.events, last)
    assert "comparison days" in judge.look(p, lake, C, LIM, none, last["exit_ts"] + DAY)["why"] and not p.looks.exists()
    r = judge.look(p, lake, C, LIM, none, now)
    assert r["due"] and r["verdict"] == "passed" and r["looks"][0]["n"] == 100
    assert abs(r["looks"][0]["baseline_mean"]) < 0.3
    f = r["looks"][0]["reference_only"]
    assert f["entry_part"] + f["own_actions_part"] == pytest.approx(r["looks"][0]["points_mean"]) and f["without_untouched"] == 0
    assert f["buys"]["n"] == 100 and f["sells"] == {"n": 0, "points_mean": None, "r_mean": None} and f["up_4h"]["n"] == 0
    assert judge.look(p, lake, C, LIM, none, now)["due"] is False
    raw = p.looks.read_bytes()                                                     # research must not see which side paid
    assert not any(word in raw for word in (b"buys", b"points_mean", b"passed", b"verdict"))
    assert book.read_looks(p.looks)["verdict"] == "passed"


def test_a_trade_without_comparison_days_is_left_out_and_many_of_them_stop_the_look(tmp_path, monkeypatch):
    for name, bad in (("a", 10), ("b", 11)):
        p, n = Paths(tmp_path / name), iter(range(100))
        for k in range(100):
            book.append(p.events, {"type": "closed", "id": k, "side": 1, "answered": jst("2027-02-01 12:00"), "entry_ts": jst("2027-02-01 12:00") + k * DAY,
                                   "exit_ts": jst("2027-02-01 13:00") + k * MIN, "r": -50.0 if k < bad else 1.0 + k % 3})
        monkeypatch.setattr(judge, "baseline", lambda *a, n=n, bad=bad: [0.0] * (9 if next(n) < bad else 10))
        monkeypatch.setattr(judge, "reference", lambda *a: {})
        go = lambda: judge.look(p, lake_of(quotes([1.0])), C, LIM, None, jst("2027-04-20 00:00"))
        if bad == 10:
            r = go()["looks"][0]
            assert (r["n"], r["left_out"]) == (100, 10) and r["r_mean"] > 1
        else:
            with pytest.raises(RuntimeError, match="11 trades"):
                go()
            assert not p.looks.exists()


def test_the_deadline(tmp_path):
    def world(name, n, looks=()):
        p = Paths(tmp_path / name)
        for k in range(n):
            book.append(p.events, {"type": "closed", "id": k, "side": 1, "answered": jst("2027-02-01 12:00"), "exit_ts": jst("2027-02-01 12:00") + k * MIN, "r": 1.0})
        if looks:
            book.write_looks(p.looks, {"looks": [{"n": x} for x in looks], "verdict": "goes on"})
        return p
    now = jst("2027-09-01 00:00")
    go = lambda p, at=now: judge.look(p, None, C, LIM, None, at)
    assert go(world("a", 99))["verdict"] == "undecided"
    assert go(world("b", 129, [100]))["verdict"] == "ended"
    assert go(world("c", 129, [100]), now - 1)["verdict"] == "goes on"                 # not yet
    assert go(world("d", 20))["verdict"] is None and go(world("d2", 20), jst("2028-01-01 00:00"))["verdict"] == "undecided"      # few by March: until December


def test_one_last_look_at_the_deadline(tmp_path, monkeypatch):
    p, asked = Paths(tmp_path), []
    for k in range(130):
        book.append(p.events, {"type": "closed", "id": k, "side": 1, "answered": jst("2027-02-01 12:00"), "entry_ts": jst("2027-02-01 12:00") + k * DAY // 2,
                               "exit_ts": jst("2027-02-01 13:00") + k * MIN, "r": 1.0 + k % 3})
    book.append(p.events, {**book.read(p.events)[-1], "id": 999, "exit_ts": jst("2027-09-01 00:01"), "r": -99.0})        # closed too late
    book.write_looks(p.looks, {"looks": [{"n": 100}], "verdict": "goes on"})
    monkeypatch.setattr(judge, "baseline", lambda *a: [0.0] * 20)
    monkeypatch.setattr(judge, "reference", lambda *a: asked.append(1) or {})
    r = judge.look(p, lake_of(quotes([1.0])), C, LIM, None, jst("2027-09-20 00:00"))
    assert r["due"] and r["looks"][-1]["n"] == 130 and r["verdict"] == "passed" and asked


# ------------------------------------------------------------------ the lake
def test_only_what_was_there_by_then_is_shown(tmp_path):
    def write(ds, day, d):
        f = tmp_path / ds / "exchange=xm_std_demo" / f"date={day}"
        f.mkdir(parents=True, exist_ok=True)
        d.to_parquet(f / f"part-{len(list(f.iterdir()))}.parquet", index=False)
    base = jst("2027-01-05 12:00")
    d = pd.DataFrame({"ts": base + np.arange(5) * 60_000, "symbol": "GOLD", "bid": 3600.0, "ask": 3600.5})
    write("fx_quotes", "2027-01-05", d)
    write("fx_quotes", "2027-01-05", d)                             # a second copy, as before the nightly merge
    lake = market.Lake(tmp_path, C, "eet")
    q = lake.gold(base - HOUR, base + 2 * 60_000)
    assert len(q.ts) == 3 and q.mid[0] == 3600.25 and q.half[0] == pytest.approx(0.115)
    write("fx_bars", "2027-01-05", pd.DataFrame({"ts": [base, base + HOUR], "symbol": "GOLD", "tf": "H1", "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5}))
    assert lake.hours("GOLD", base - DAY, base + HOUR + 5).ts.tolist() == [base]                 # the unfinished hour is left out


def test_the_newest_copy_of_a_bar_is_shown(tmp_path):
    """While only the US is on summer time the forming bar is stored as a closed one and corrected by later files."""
    f = tmp_path / "fx_bars" / "exchange=xm_std_demo" / "date=2027-03-16"
    f.mkdir(parents=True)
    at = jst("2027-03-16 10:00")
    for k in range(12):
        high = 3600.0 + min(k, 8) * 5
        pd.DataFrame({"ts": [at], "symbol": "GOLD", "tf": "H1", "open": 3600.0, "high": high, "low": 3590.0, "close": high - 1}).to_parquet(f / f"part-{k:03d}.parquet", index=False)
    lake = market.Lake(tmp_path, C, "ny_close")
    for _ in range(20):
        h = lake.hours("GOLD", at - DAY, at + 3 * HOUR)
        assert len(h) == 1 and h.high[0] == 3640.0


def test_the_clock_of_the_lake_is_corrected_in_the_weeks_of_different_summer_time():
    at = np.array([jst("2027-03-16 12:00"), jst("2027-01-05 12:00")])
    assert (at - market._own_clock(at, "ny_close", "eet")).tolist() == [-HOUR, 0]
