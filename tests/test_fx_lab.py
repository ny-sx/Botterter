"""The FX demo lab (src/botterter/fx/lab.py, human decision 2026-12-18 option A): settings, lane routing, the main and
lab engines side by side on two fake demo accounts (fixed lab sizing, the sleeve loss limit, a gate PASS moving a
version to main, the lab's strategy cap), the lab's evaluation (e-values, alarms, e-BH, what research sessions see),
strategies generated from the rule sweep, the gate refusing lab files, the Discord watch and the strategy status."""
from __future__ import annotations

import asyncio
import hashlib
import json
import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from botterter.fx import lab as L
from botterter.fx import indicators as ta
from botterter.fx.allocator import fixed_multipliers
from botterter.fx.engine import Engine, Ledger, entries
from botterter.fx.settings import load_fx_settings
from botterter.fx.strategy import FxBars, load
from botterter.fx.sweep import rules
from test_fx_engine import LIMITS, NOW, Clock, FakeBroker, InProc, H  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DAY = 86_400_000

STRAT = '''
import pandas as pd
from botterter.fx.strategy import FxStrategy


class {cls}(FxStrategy):
    SYMBOLS = {syms!r}
    TIMEFRAME = "H1"
    LOOKBACK = 10

    def weights(self, bars):
        return pd.DataFrame({w!r}, index=bars.index)
'''


def _src(cls: str, w: dict) -> str:
    return STRAT.format(cls=cls, syms=list(w), w=w)


def _cfg_text(lab: str = "{bridge: b2}") -> str:
    return ("bridges:\n  b1: {terminal: 'C:/MT5/b1/terminal64.exe', port: 18901}\n"
            "  b2: {terminal: 'C:/MT5/b2/terminal64.exe', port: 18902, collect: false}\n"
            f"server_time: ny_close\nengine: {{bridge: b1, cov_bars: 300}}\nlab: {lab}\n")


def _root(tmp_path: Path, lab: str = "{bridge: b2}") -> Path:
    (tmp_path / "config").mkdir(parents=True, exist_ok=True)
    (tmp_path / "config" / "fx.yaml").write_text(_cfg_text(lab), encoding="utf-8")
    top = tmp_path / "strategies" / "fx"
    (top / "lab").mkdir(parents=True, exist_ok=True)
    (top / "hold.py").write_text(_src("Hold", {"EURUSD": 0.5, "USDJPY": -0.5}), encoding="utf-8")
    (top / "seed_hold.py").write_text(_src("SeedHold", {"AUDUSD": 0.4}), encoding="utf-8")
    (top / "lab" / "exp.py").write_text(_src("Exp", {"GBPUSD": 0.3}), encoding="utf-8")
    return tmp_path


def _pair(tmp_path: Path, lab: str = "{bridge: b2}", limits: dict | None = None):
    root = _root(tmp_path, lab)
    clock = Clock(NOW)
    fm, fl = FakeBroker(clock), FakeBroker(clock)
    cfg = load_fx_settings(root)
    lim = {**LIMITS, **(limits or {})}
    main = Engine(cfg, lim, InProc(fm), root, now_ms=lambda: clock.t, sleep=lambda s: None)
    br = InProc(fl)
    br.name = "b2"
    lab_eng = Engine(cfg, lim, br, root, now_ms=lambda: clock.t, sleep=lambda s: None, lane="lab")
    return main, lab_eng, fm, fl, clock


# ------------------------------------------------------------------ settings
def test_lab_settings_are_validated(tmp_path):
    (tmp_path / "config").mkdir()
    p = tmp_path / "config" / "fx.yaml"
    p.write_text(_cfg_text(), encoding="utf-8")
    cfg = load_fx_settings(tmp_path)
    assert cfg["lab"]["bridge"] == "b2" and cfg["lab"]["magic"] == 77002 and cfg["lab"]["strategy_leverage"] == 0.5
    assert cfg["bridges"]["b1"]["collect"] is True and cfg["bridges"]["b2"]["collect"] is False
    for lab, msg in (("{bridge: b9}", "not one of the bridges"), ("{bridge: b1}", "its own account"),
                     ("{bridge: b2, magic: 77001}", "lab.magic"), ("{bridge: b2, strategy_leverage: 0}", "leverage"),
                     ("{bridge: b2, promoted: {x: 123456789012}}", "in quotes"),
                     ("{bridge: b2, sweep_min_days: 200}", "sweep_max_days")):
        p.write_text(_cfg_text(lab), encoding="utf-8")
        with pytest.raises(ValueError, match=msg):
            load_fx_settings(tmp_path)
    p.write_text(_cfg_text("{bridge: null}"), encoding="utf-8")
    assert load_fx_settings(tmp_path)["lab"]["bridge"] is None
    real = load_fx_settings(ROOT)                    # the repo's config: a lab account the collector skips
    assert real["lab"]["bridge"] == "xm_lab_demo" and real["bridges"]["xm_lab_demo"]["collect"] is False
    assert real["lab"]["bridge"] != real["engine"]["bridge"]


def test_the_collector_skips_a_trading_only_bridge(tmp_path):
    from botterter.fx.collect import Collector

    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "fx.yaml").write_text(_cfg_text(), encoding="utf-8")
    col = Collector(load_fx_settings(tmp_path), tmp_path / "data", tmp_path / "state")
    assert list(col.bridges) == ["b1"]


# ------------------------------------------------------------------ lanes
def _version(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_lanes_route_every_version(tmp_path):
    root = _root(tmp_path)
    top = root / "strategies" / "fx"
    (top / "passed.py").write_text(_src("Passed", {"EURUSD": 1.0}), encoding="utf-8")
    (top / "failed.py").write_text(_src("Failed", {"EURUSD": -1.0}), encoding="utf-8")
    (top / "changed.py").write_text(_src("Changed", {"EURUSD": 0.2}), encoding="utf-8")
    (top / "lab" / "hold.py").write_text(_src("Hold2", {"EURUSD": 0.1}), encoding="utf-8")   # same name as top
    verdicts = {"passed": {"code_hash": _version(top / "passed.py")[:16], "validated": True},
                "failed": {"code_hash": _version(top / "failed.py")[:16], "validated": False},
                "changed": {"code_hash": "0" * 16, "validated": True}}           # a PASS of an older version
    cfg = load_fx_settings(root)
    cands, notes = L.candidates(root, cfg)
    lanes = {c.name: L.lane_of(c, cfg, verdicts) for c in cands}
    assert lanes == {"hold": "lab", "seed_hold": "main", "passed": "main", "failed": "lab", "changed": "lab",
                     "exp": "lab"}
    assert [c for c in cands if c.name == "hold"][0].top and len(notes) == 1 and "same name" in notes[0]
    exp = [c for c in cands if c.name == "exp"][0]
    cfg["lab"]["promoted"] = {"exp": exp.version}                      # a human promoted this lab version
    assert L.lane_of(exp, cfg, verdicts) == "main"
    cfg["lab"]["promoted"] = {"exp": "f" * 12}                         # a promotion of another version
    assert L.lane_of(exp, cfg, verdicts) == "lab"
    cfg["lab"]["bridge"] = None                                        # no lab: one engine trades every top file
    cands, _ = L.candidates(root, cfg)
    assert {c.name for c in cands} == {"hold", "seed_hold", "passed", "failed", "changed"}
    assert {L.lane_of(c, cfg, verdicts) for c in cands} == {"main"}


def test_fixed_multipliers_and_trade_counting():
    W = pd.DataFrame({"EURUSD": [0.5, 0.3, 0.0], "USDJPY": [-0.5, 0.0, 0.0]}, index=["a", "b", "c"])
    m, f, conv = fixed_multipliers(W, 0.5)
    assert list(f) == [0.5, 0.5, 0.5] and list(conv) == pytest.approx([1.0, 0.3, 0.0])
    assert (W.mul(m, axis=0).abs().sum(axis=1)).tolist() == pytest.approx([0.5, 0.15, 0.0])
    s = lambda **kw: pd.Series(kw, dtype=float)                      # noqa: E731
    assert entries(None, s(EURUSD=0.5, USDJPY=0.0)) == 1
    assert entries(s(EURUSD=0.5), s(EURUSD=0.2)) == 0                  # a smaller position is not a trade
    assert entries(s(EURUSD=0.5, USDJPY=-0.2), s(EURUSD=-0.5, USDJPY=0.0)) == 1     # a reversal; a close is not


# ------------------------------------------------------------------ the two engines
def test_main_and_lab_engines_split_the_strategies(tmp_path, monkeypatch):
    main, lab, fm, fl, clock = _pair(tmp_path)
    main.cycle()
    lab.cycle()
    assert set(main.books) == {"seed_hold"} and set(lab.books) == {"hold", "exp"}
    assert {p.symbol for p in fm.positions} == {"AUDUSD"} and all(p.magic == 77001 for p in fm.positions)
    assert {p.symbol for p in fl.positions} == {"EURUSD", "USDJPY", "GBPUSD"}
    assert all(p.magic == 77002 and p.comment == "botterter:lab" for p in fl.positions)
    eq = fl.equity                                                     # fixed size: 0.5 x equity per full book
    assert lab.target_notional["EURUSD"] == pytest.approx(0.25 * eq)
    assert lab.target_notional["USDJPY"] == pytest.approx(-0.25 * eq)
    assert lab.target_notional["GBPUSD"] == pytest.approx(0.15 * eq)
    assert lab.books["exp"].f == 0.5 and lab.books["exp"].conviction == pytest.approx(0.3)
    assert main.books["seed_hold"].f > 1                               # main: Kelly at the probe Sharpe
    assert lab.cal_bridge == "b1"                                      # the main terminal's calendar
    st = json.loads((tmp_path / "state" / "fx" / "lab" / "engine_status.json").read_text(encoding="utf-8"))
    assert st["lane"] == "lab" and st["strategy_leverage"] == 0.5 and st["books"]["hold"]["sharpe_used"] is None
    assert st["books"]["exp"]["file"] == "strategies/fx/lab/exp.py"
    assert json.loads((tmp_path / "state" / "fx" / "engine_status.json").read_text(encoding="utf-8"))["lane"] == "main"
    assert (tmp_path / "state" / "fx" / "lab" / "lab_eval.json").exists()
    assert "FX demo lab" in (tmp_path / "reports" / "fx_lab.md").read_text(encoding="utf-8")
    clock.t += H
    lab.cycle()
    con = sqlite3.connect(tmp_path / "state" / "fx" / "lab" / "engine.sqlite")
    trades = dict(con.execute("select name, trades from strategies").fetchall())
    assert trades == {"hold": 2, "exp": 1}
    assert con.execute("select count(*) from shadow").fetchone()[0] == 2
    from botterter.fx import cli as fxcli
    monkeypatch.setattr(fxcli, "STATE_DIR", tmp_path / "state" / "fx")
    monkeypatch.delenv("BOTTERTER_RESEARCH_CUTOFF_MS", raising=False)
    text = fxcli.engine_status_text("lab")
    assert "FX demo lab on b2" in text and "fixed x0.50" in text and "exp [H1" in text and "attributed P&L" in text
    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", "1")            # a research session: no per-strategy results
    text = fxcli.engine_status_text("lab")
    assert "exp [H1" in text and "attributed P&L" not in text and "hidden" in text
    assert "attributed P&L" in fxcli.engine_status_text("main")


def test_a_gate_pass_moves_the_version_to_main(tmp_path, monkeypatch):
    main, lab, fm, fl, clock = _pair(tmp_path)
    main.cycle()
    lab.cycle()
    h = _version(tmp_path / "strategies" / "fx" / "hold.py")[:16]
    from botterter.fx import gate
    monkeypatch.setattr(gate, "gate_verdicts", lambda root=None: {
        "hold": {"code_hash": h, "validated": True, "sharpe": 1.2, "params": {}, "status": "paper"}})
    main.last_refresh = lab.last_refresh = None
    clock.t += H
    main.cycle()
    lab.cycle()
    assert set(main.books) == {"seed_hold", "hold"} and main.books["hold"].gate_sharpe == 1.2
    assert set(lab.books) == {"exp"}
    assert fl.net("EURUSD", 77002) == 0 and fl.net("USDJPY", 77002) == 0       # the lab closed what it held
    assert fm.net("EURUSD") > 0 and fm.net("USDJPY") < 0


def test_the_lab_loss_limit_is_on_the_strategy_sleeve(tmp_path):
    _, lab, _, fl, clock = _pair(tmp_path)
    lab.cycle()
    con = sqlite3.connect(tmp_path / "state" / "fx" / "lab" / "engine.sqlite")
    start = con.execute("select start_equity from strategies where name = 'hold'").fetchone()[0]
    # 13 % of the account: beyond 25 % of the sleeve (0.5 x equity), well inside 25 % of the account
    con.execute("update strategies set cum_pnl = ? where name = 'hold'", (-0.13 * start,))
    con.commit()
    clock.t += H
    lab.cycle()
    assert lab.books["hold"].status == "disabled" and lab.books["exp"].status == "active"
    reason = con.execute("select reason from strategies where name = 'hold'").fetchone()[0]
    assert f"{0.5 * start:,.0f}" in reason
    assert fl.net("EURUSD", 77002) == 0 and fl.net("GBPUSD", 77002) > 0


def test_the_lab_caps_its_strategies(tmp_path):
    _, lab, _, _, _ = _pair(tmp_path, lab="{bridge: b2, max_strategies: 1}")
    lab.cycle()
    assert len(lab.books) == 1 and any("lab full" in e["msg"] for e in lab.errors)


def test_without_a_lab_the_main_engine_trades_every_top_file(tmp_path):
    root = _root(tmp_path, lab="{bridge: null}")
    clock = Clock(NOW)
    eng = Engine(load_fx_settings(root), LIMITS, InProc(FakeBroker(clock)), root, now_ms=lambda: clock.t,
                 sleep=lambda s: None)
    eng.cycle()
    assert set(eng.books) == {"hold", "seed_hold"}                    # strategies/fx/lab/ is not read
    with pytest.raises(ValueError, match="lab.bridge"):
        Engine(load_fx_settings(root), LIMITS, InProc(FakeBroker(clock)), root, lane="lab")


# ------------------------------------------------------------------ evaluation
def _ledger_with(tmp_path: Path, series: dict[str, tuple[str, list[float], int]]) -> Path:
    """name -> (tf, daily returns, trades): one shadow row per hour, the day's return spread over 24 rows."""
    db = tmp_path / "state" / "fx" / "lab" / "engine.sqlite"
    led = Ledger(db)
    t0 = 1_767_225_600_000 - 2 * H                                       # 2026-01-01 00:00 server time (UTC+2)
    for name, (tf, daily, trades) in series.items():
        led.con.execute("insert into strategies (name, version, status, started_ms, start_equity, trades) values "
                        "(?, 'v1', 'active', ?, 1e6, ?)", (name, t0, trades))
        led.con.execute("insert into decisions values (?, ?, 'v1', ?, '{}')", (t0, name, tf))
        led.con.executemany("insert into shadow values (?, ?, 'v1', ?, 0, 0)",
                            [(t0 + d * DAY + h * H, name, r / 24) for d, r in enumerate(daily) for h in range(24)])
    led.con.commit()
    led.close()
    return db


def test_lab_evaluation_alarms_and_what_research_sees(tmp_path, monkeypatch):
    root = _root(tmp_path)
    cfg = load_fx_settings(root)
    rng = np.random.default_rng(3)
    good = list(0.002 + rng.normal(0, 0.002, 60))
    noise = list(rng.normal(0, 0.002, 60))
    short = list(0.002 + rng.normal(0, 0.002, 10))                       # strong but too few days
    _ledger_with(tmp_path, {"good": ("H1", good, 45), "noise": ("H1", noise, 45), "short": ("H1", short, 45),
                            "scalp": ("M15", good, 300), "few": ("H4", good, 5)})
    ev = L.evaluate_file(cfg, root)
    rows = {r["name"]: r for r in ev["rows"]}
    assert rows["good"]["days"] == 60 and rows["good"]["trades"] == 45 and rows["good"]["e"] > 20
    assert rows["good"]["alarm"] and rows["scalp"]["alarm"] and rows["scalp"]["lab_only"]
    assert not rows["noise"]["alarm"] and rows["noise"]["e"] < 20
    assert not rows["short"]["alarm"] and not rows["short"]["eligible"]               # min_days
    assert not rows["few"]["alarm"] and not rows["few"]["eligible"]                   # min_trades
    assert rows["good"]["survives_bh"] and rows["good"]["sharpe"] > 3 and rows["good"]["cum_ret"] > 0.1
    assert ev["alarms"] == 2 and ev["tested"] == 5
    assert "promote" in L.next_step(rows["scalp"]) and "FX gate" in L.next_step(rows["good"])
    public = L.report_text(ev, full=False)
    assert "good" in public and "scalp" in public and "noise" not in public and "short" not in public
    assert "noise" in L.report_text(ev, full=True)
    L.write_eval(ev, root)
    first = (root / "reports" / "fx_lab.md").read_text(encoding="utf-8")
    assert "noise" not in first
    L.write_eval({**ev, "ts": ev["ts"] + H}, root)                     # only the time stamp differs: not rewritten
    assert (root / "reports" / "fx_lab.md").read_text(encoding="utf-8") == first
    L.write_eval({**ev, "current": 7}, root)
    assert "7 strategies running" in (root / "reports" / "fx_lab.md").read_text(encoding="utf-8")
    saved = json.loads((root / "state" / "fx" / "lab" / "lab_eval.json").read_text(encoding="utf-8"))
    assert saved["alarms"] == 2
    from botterter.agent.strategy_status import fx_lab_lines
    (root / "state" / "fx" / "lab" / "engine_status.json").write_text(json.dumps(
        {"account": {"equity": 1_010_000, "currency": "JPY"}, "start_equity": 1e6, "strategy_leverage": 0.5,
         "books": {"good": {"status": "active"}, "noise": {"status": "active"}}}), encoding="utf-8")
    text = "\n".join(fx_lab_lines(root))
    assert "実験室" in text and "`good`" in text and "`scalp`" in text and "noise" not in text


# ------------------------------------------------------------------ sweep cells
def _sweep_df(rows: list[tuple]) -> pd.DataFrame:
    cols = ["rule", "filter", "symbol", "tf", "h", "t", "net_bps", "side", "lead"]
    df = pd.DataFrame(rows, columns=cols)
    return df.assign(n=200, mean_bps=df["net_bps"] + 1, p=0.01, q=0.2, years_same_sign=0.8, n_years=8)


ROWS = [("rsi_2_contra", "-", "EURUSD", "H1", 4, 6.0, 1.0, "as signed", False),
        ("rsi_2_contra", "high_vol", "EURUSD", "H1", 1, 5.5, 1.0, "as signed", False),   # same rule x symbol x tf
        ("momentum_20", "htf", "USDJPY", "H1", 24, -5.0, 2.0, "reversed", False),
        ("pair_spread_contra", "-", "EURUSD/GBPUSD", "D1", 1, 9.0, 3.0, "as signed", True),
        ("currency_strength_20", "-", "EURUSD", "D1", 1, 8.0, 3.0, "as signed", True),
        ("donchian_20", "-", "USA500IDXUSD", "D1", 1, 7.0, 3.0, "as signed", False),    # not mapped to XM
        ("hour_13_long", "-", "GBPUSD", "H1", 1, 4.0, 0.5, "as signed", True),
        ("engulfing", "-", "AUDUSD", "H4", 6, 4.5, -0.5, "as signed", False)]          # net <= 0


def test_sweep_cells_become_lab_strategies_and_retire(tmp_path, monkeypatch):
    root = _root(tmp_path, lab="{bridge: b2, sweep_top_n: 3, sweep_per_rule: 3}")
    cfg = load_fx_settings(root)
    folder = root / "strategies" / "fx" / "lab"
    res = L.sync_sweep(_sweep_df(ROWS), cfg, root, now_ms=NOW)
    names = ["sweep_hour_13_long_all_gbpusd_h1_h1", "sweep_rsi_2_contra_all_eurusd_h1_h4",
             "sweep_momentum_20_htf_usdjpy_h1_h24_rev"]
    assert res["created"] == names and res["live"] == 3                 # the lead first, then by |t|
    for n in names:
        ls = load(folder / f"{n}.py")
        assert ls.name == n and ls.strategy.RULES_CODE == L.rules_code()
    mom = load(folder / f"{names[2]}.py").strategy
    assert mom.SIDE == -1 and mom.EXTRA_TIMEFRAMES == {"H4": 300} and mom.FAMILY == "fx_trend"
    assert mom.params["hold"] == 24 and load(folder / f"{names[0]}.py").strategy.FAMILY == "fx_session"
    man = json.loads((root / "state" / "fx" / "lab" / "sweep_manifest.json").read_text(encoding="utf-8"))
    assert len(man["cells"]) == 3
    # the next day, unchanged: nothing new; the rules' code changed: every file is rewritten (a new version)
    assert L.sync_sweep(_sweep_df(ROWS), cfg, root, now_ms=NOW + DAY) == {"live": 3, "created": [], "retired": [],
                                                                          "rewritten": 0}
    monkeypatch.setattr(L, "rules_code", lambda: "f" * 12)
    assert L.sync_sweep(_sweep_df(ROWS), cfg, root, now_ms=NOW + 2 * DAY)["rewritten"] == 3
    # 100 days later the hour rule is gone from the sweep's top: it leaves; a new cell takes the slot
    later = [r for r in ROWS if r[0] != "hour_13_long"] + [("macd_12_26_9", "-", "EURGBP", "H4", 6, 3.0, 1.0,
                                                            "as signed", False)]
    res = L.sync_sweep(_sweep_df(later), cfg, root, now_ms=NOW + 100 * DAY)
    assert res["retired"] == [names[0]] and res["created"] == ["sweep_macd_12_26_9_all_eurgbp_h4_h6"]
    assert not (folder / f"{names[0]}.py").exists()
    # back in the top: a cell that left is never generated again
    res = L.sync_sweep(_sweep_df(ROWS), cfg, root, now_ms=NOW + 101 * DAY)
    assert names[0] not in res["created"] and not (folder / f"{names[0]}.py").exists()
    # at max_days every cell leaves, except one with a lab alarm (a human decides)
    (root / "state" / "fx" / "lab" / "lab_eval.json").write_text(json.dumps(
        {"rows": [{"name": names[1], "version": "x", "alarm": True}]}), encoding="utf-8")
    res = L.sync_sweep(_sweep_df(ROWS), cfg, root, now_ms=NOW + 181 * DAY)
    assert names[1] not in res["retired"] and names[2] in res["retired"] and (folder / f"{names[1]}.py").exists()
    cfg["lab"]["bridge"] = None
    assert L.sync_sweep(_sweep_df(ROWS), cfg, root) == {"lab": "off"}


def _bars(tf: str, n: int, seed: int = 0) -> pd.DataFrame:
    step = {"H1": H, "H4": 4 * H}[tf]
    rng = np.random.default_rng(seed)
    c = 1.1 * np.exp(np.cumsum(rng.normal(0, 1e-3, n)))
    o = np.r_[c[0], c[:-1]]
    ts = 1_700_006_400_000 + np.arange(n) * step                        # on 4 h boundaries
    return pd.DataFrame({"ts": ts, "open": o, "high": np.maximum(o, c) * 1.0005, "low": np.minimum(o, c) * 0.9995,
                         "close": c, "spread_price": 1e-4, "volume": rng.integers(50, 500, n).astype(float)})


def test_a_sweep_strategy_trades_the_rule_as_tested_and_is_causal(tmp_path):
    root = _root(tmp_path, lab="{bridge: b2, sweep_top_n: 3}")
    cfg = load_fx_settings(root)
    L.sync_sweep(_sweep_df(ROWS), cfg, root, now_ms=NOW)
    folder = root / "strategies" / "fx" / "lab"
    h1 = _bars("H1", 1200)
    bars = FxBars.from_rows("H1", {"EURUSD": h1})
    rsi = load(folder / "sweep_rsi_2_contra_all_eurusd_h1_h4.py").strategy
    w = rsi.weights(bars)["EURUSD"]
    d = h1.set_index("ts")[["open", "high", "low", "close", "volume"]]
    want = ta.hold(rules(d, "H1")["rsi_2_contra"].fillna(0.0), 4)
    assert np.allclose(w.to_numpy(), want.to_numpy()) and (w != 0).mean() > 0.9
    # the htf-filtered, reversed rule: causal at cuts (the engine passes closed bars only)
    h4 = _bars("H4", 400, seed=1)
    usd = h1.assign(close=h1["close"] * 140, open=h1["open"] * 140, high=h1["high"] * 140, low=h1["low"] * 140)
    full = FxBars.from_rows("H1", {"USDJPY": usd}, extra={"H4": FxBars.from_rows("H4", {"USDJPY": h4})})
    mom = load(folder / "sweep_momentum_20_htf_usdjpy_h1_h24_rev.py").strategy
    wf = mom.weights(full)["USDJPY"]
    assert (wf != 0).any() and set(np.sign(wf.unique())) <= {-1.0, 0.0, 1.0}
    for i in (300, 700, 1100):
        ts = int(full.index[i])
        cut = mom.weights(full.asof(ts))["USDJPY"]
        assert cut.iloc[-1] == wf.loc[ts], i
    hour = load(folder / "sweep_hour_13_long_all_gbpusd_h1_h1.py").strategy
    hw = hour.weights(FxBars.from_rows("H1", {"GBPUSD": h1}))["GBPUSD"]
    nxt = pd.to_datetime(hw.index.to_numpy() + H, unit="ms").hour
    assert (hw[nxt == 13] == 1).all() and (hw[nxt != 13] == 0).all()


# ------------------------------------------------------------------ gate, watch, tasks, CLI
def test_the_gate_refuses_lab_files(tmp_path):
    from botterter.fx.gate import strategy_path

    _root(tmp_path)
    with pytest.raises(ValueError, match="demo lab"):
        strategy_path("strategies/fx/lab/exp.py", tmp_path)
    assert strategy_path("strategies/fx/hold.py", tmp_path).name == "hold.py"


def _drain(q: asyncio.Queue) -> list[dict]:
    out = []
    while not q.empty():
        out.append(q.get_nowait())
    return out


def test_fx_watch_posts_lab_alerts_and_each_alarm_once(tmp_path):
    from botterter.ops.fx_watch import FxWatch

    d = tmp_path / "state" / "fx" / "lab"
    d.mkdir(parents=True)

    def status(**kw):
        st = {"ts": int(time.time() * 1000), "calendar": {"state": "on"}, "books": {}, **kw}
        (d / "engine_status.json").write_text(json.dumps(st), encoding="utf-8")

    def evals(rows):
        (d / "lab_eval.json").write_text(json.dumps({"rows": rows}), encoding="utf-8")

    status()
    evals([])
    q: asyncio.Queue = asyncio.Queue()
    w = FxWatch(SimpleNamespace(data_dir=tmp_path / "data"), q, root=tmp_path)
    asyncio.run(w.tick())
    assert _drain(q) == []
    row = {"name": "sweep_x", "version": "v1", "tf": "H1", "alarm": True, "lab_only": False, "survives_bh": False,
           "e": 25.0, "days": 30, "trades": 40, "cum_ret": 0.05, "max_dd": -0.02}
    evals([row, {**row, "name": "scalp", "tf": "M15", "lab_only": True, "survives_bh": True}])
    status(stopped=True, books={"a": {"version": "1", "status": "disabled", "reason": "3 errors"},
                                "b": {"version": "2", "status": "disabled", "reason": "loss"}})
    asyncio.run(w.tick())
    asyncio.run(w.tick())
    evs = _drain(q)
    text = "\n".join(e["text"] for e in evs)
    assert all(e["domain"] == "mt5" for e in evs) and len(evs) == 4
    assert "実験室" in text and "--lane lab --resume" in text and "`a`" in text and "`b`" in text
    assert "sweep_x" in text and "FX ゲート" in text and "lab.promoted" in text


def test_lab_tasks_cli_and_ignore_rules():
    ps = (ROOT / "scripts" / "install_fx_tasks.ps1").read_text(encoding="utf-8")
    assert "[switch]$Lab" in ps and '"botterter-fx-engine-lab" "fx engine --lane lab"' in ps
    assert "is not installed yet" in ps and "Test-Path $term" in ps
    cli = (ROOT / "src" / "botterter" / "cli.py").read_text(encoding="utf-8")
    assert '"sweep", "lab"]' in cli and '"--lane", choices=["main", "lab"]' in cli
    assert "strategies/fx/lab/sweep_*.py" in (ROOT / ".gitignore").read_text(encoding="utf-8")
