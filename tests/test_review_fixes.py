"""Regression tests for the fixes from the 2026-12-07 review (P0 live bugs, gate loopholes, data, execution)."""
import asyncio
import json
import math

import duckdb
import numpy as np
import pandas as pd
import pytest

from botterter.backtest.data import MarketData
from botterter.ops.live import (Account, LiveRuntime, OrderResult, PostResult, RiskLimits, RiskManager, deployability,
                                fit_to_scale, min_deployable_scale, plan_orders)
from botterter.ops.paper import PaperLedger, traded_through
from botterter.ops.protected import KillSwitch, approval_matches, approvals, record_approval
from botterter.strategy import Strategy

HOUR = 3_600_000
LIM = RiskLimits(capital_usd=500, max_drawdown_pct=20, daily_loss_pct=5, per_bot_alloc_pct_max=5, max_leverage=3,
                 max_concurrent_bots=15, round_up_ratio=0.8, per_bot_loss_budget_pct=10)


def basket(n=38):
    return pd.Series({f"X{i}": (1 if i % 2 else -1) / n for i in range(n)})


# ---- P0-1: a deployable target must produce an order that clears the $10 minimum ------------------------------
def test_deployable_targets_become_orders():
    w = basket(38)
    kept, frac = deployability(w, 369.0, 10.0, 0.8)              # $9.71 per name -> rounded up to $10
    assert frac >= 0.5 and len(kept) == 38
    mids = {c: 1.2345 + i for i, c in enumerate(w.index)}
    szd = {c: 1 for c in w.index}
    orders, _ = plan_orders(kept.to_dict(), Account(500, {}), mids, szd, set(), 10.0, buffer=1.015)
    assert len(orders) == 38                                      # before the fix: 0 of 38
    assert all(abs(o.size) * mids[o.coin] >= 10.0 * 1.015 - 1e-9 for o in orders)


# ---- P0-2: shrinking must lower exposure, and the scale must be monotonic ---------------------------------------
def test_min_deployable_scale_is_monotonic():
    w = basket(38)
    prev = 0.0
    for t in np.arange(0.05, 1.0, 0.0125):
        s = min_deployable_scale(w, 369.0, float(t), LIM)
        assert s >= prev - 1e-12 and s >= t - 1e-9
        prev = s


def test_fit_to_scale_halving_really_halves_gross():
    w = basket(38)
    full = 369.0
    w1, cap1, _ = fit_to_scale(w, full, 0.65, LIM)
    w2, cap2, note = fit_to_scale(w, full, 0.325, LIM)
    g1 = deployability(w1, cap1, 10, 0.8)[0].abs().sum()
    g2 = deployability(w2, cap2, 10, 0.8)[0].abs().sum()
    assert g2 < g1 * 0.7, (g1, g2, note)                         # before the fix: 0.325 traded MORE than 0.65
    assert "names" in note
    assert abs(w2[w2 > 0].sum() + w2[w2 < 0].sum()) <= w2.abs().max() + 1e-12   # long/short balance kept


# ---- P0-4: books follow actual fills; kill-switch flatten books cash -------------------------------------------
class PartialClient:
    """Fills `ratio` of each IOC; has maker methods that fill `maker_ratio` of a posted order."""
    network = "testnet"

    def __init__(self, ratio=1.0, maker_ratio=0.0):
        self.pos, self.ratio, self.maker_ratio = {}, ratio, maker_ratio
        self.sent, self.posts = [], []

    def account(self):
        return Account(500.0, {k: v for k, v in self.pos.items() if v})

    def mids(self):
        return {"BTC": 100_000.0, "ETH": 3000.0}

    def sz_decimals(self):
        return {"BTC": 5, "ETH": 4}

    def ioc(self, coin, size, px, reduce_only):
        f = round(size * self.ratio, 5)
        self.sent.append((coin, size, reduce_only))
        self.pos[coin] = round(self.pos.get(coin, 0.0) + f, 8)
        return OrderResult(f, self.mids()[coin])

    def cancel_all(self):
        return 0


class MakerClient(PartialClient):
    def best(self, coin):
        m = self.mids()[coin]
        return m * 0.9999, m * 1.0001

    def alo(self, coin, size, px, reduce_only):
        self.posts.append((coin, size, px))
        f = round(size * self.maker_ratio, 5)
        self.pos[coin] = round(self.pos.get(coin, 0.0) + f, 8)
        return PostResult(oid=len(self.posts))

    def cancel(self, coin, oid):
        pass


def _rt(tmp_path, monkeypatch, client, weights):
    from botterter.config import load_settings
    from botterter.ops import live as L

    rt = LiveRuntime(load_settings(), None, KillSwitch(tmp_path / "k.json"), client,
                     RiskManager(LIM, tmp_path / "s.json"), PaperLedger(tmp_path / "l.sqlite"),
                     secrets={"LIVE_ENABLED": "1"})
    rt.write_summary = lambda *a, **k: None
    rt.maker_wait_s = 0
    events = []

    async def emit(kind, text, **kw):
        events.append((kind, text))
    rt.emit = emit
    row = {"name": "s", "status": "live_small", "params_json": "{}", "path": "strategies/s.py"}
    monkeypatch.setattr(rt, "eligible", lambda: [row])

    async def sig(r, h):
        return weights
    monkeypatch.setattr(rt, "_signal", sig)
    monkeypatch.setattr(L, "strategy_oos_max_dd", lambda n: -0.2)        # bot capital $500*10%/(0.2*1.5)=$166
    monkeypatch.setattr(L, "strategy_data_confidence", lambda n: 1.0)
    return rt, events


def test_partial_fills_are_booked_as_filled(tmp_path, monkeypatch):
    client = PartialClient(ratio=0.5)
    rt, events = _rt(tmp_path, monkeypatch, client, pd.Series({"BTC": 0.5, "ETH": -0.5}))
    asyncio.run(rt.cycle(0))
    book = rt.ledger.positions("s")
    assert book["BTC"] == pytest.approx(client.pos["BTC"]) and book["ETH"] == pytest.approx(client.pos["ETH"])
    assert not any("mismatch" in t for _, t in events)            # reconciled
    rt.kill.engage("t", "pytest")
    client.ratio = 1.0
    asyncio.run(rt.flatten_all("t"))
    assert rt.ledger.positions("s") == {}
    st = rt.ledger.stats("s")
    cash = rt.ledger.db.execute("select cash from books where strategy='s'").fetchone()[0]
    assert cash == pytest.approx(st["capital"] - st["fees"], abs=0.05)   # round trip at mid: only fees lost


def test_reconcile_alerts_on_gap(tmp_path, monkeypatch):
    client = PartialClient()
    rt, events = _rt(tmp_path, monkeypatch, client, pd.Series({"BTC": 0.5}))
    asyncio.run(rt.cycle(0))
    client.pos["BTC"] += 0.001                                    # someone traded on the account
    gaps = asyncio.run(rt.reconcile(client.account(), client.mids()))
    assert "BTC" in gaps and any("mismatch" in t for _, t in events)


def test_maker_then_taker_remainder(tmp_path, monkeypatch):
    client = MakerClient(maker_ratio=0.6)
    rt, _ = _rt(tmp_path, monkeypatch, client, pd.Series({"BTC": 0.5, "ETH": -0.5}))
    rt.execution = "maker"
    asyncio.run(rt.cycle(0))
    assert len(client.posts) == 2 and len(client.sent) == 2          # ALO first, IOC for the remaining 40%
    fills = rt.ledger.db.execute("select liquidity, fee, notional from fills").fetchall()
    assert all(f[0] == "maker" for f in fills)
    fee_rate = sum(f[1] for f in fills) / sum(f[2] for f in fills)
    assert 1.5e-4 < fee_rate < 4.5e-4                                 # blended maker/taker
    assert rt.ledger.positions("s")["BTC"] == pytest.approx(client.pos["BTC"])


# ---- P0-3: approvals pin code + params; signal files are validated numbers -----------------------------------------
def test_approval_pins_code_and_params(tmp_path, monkeypatch):
    from botterter.ops import protected as P

    monkeypatch.setattr(P, "APPROVALS_FILE", tmp_path / "a.jsonl")
    record_approval("s", "approve", 1, "abc", {"k": 1})
    a = approvals()["s"]
    assert approval_matches(a, "abc", {"k": 1}) is None
    assert "code changed" in approval_matches(a, "zzz", {"k": 1})
    assert "params changed" in approval_matches(a, "abc", {"k": 2})
    record_approval("legacy", "approve", 1)
    assert "no code hash" in approval_matches(approvals()["legacy"], "abc", {})
    record_approval("s", "retire", 0)
    assert "s" not in approvals()


def test_signal_roundtrip_and_validation(tmp_path):
    from botterter.ops.signals import SignalError, read_signal, write_signal

    w = pd.Series({"BTC": 0.4, "ETH": -0.3, "SOL": 0.0})
    write_signal("s", 7 * HOUR, "strategies/s.py", {}, (w, None, "h1"), out_dir=tmp_path)
    d = read_signal("s", 7 * HOUR, 3.0, tmp_path)
    assert d["code_hash"] == "h1" and dict(d["weights"]) == {"BTC": 0.4, "ETH": -0.3}
    with pytest.raises(SignalError):
        read_signal("s", 8 * HOUR, 3.0, tmp_path)                    # stale bar
    bad = json.loads((tmp_path / "s.json").read_text())
    bad["weights"] = {"BTC": 2.5, "ETH": -2.5}
    (tmp_path / "s.json").write_text(json.dumps(bad))
    with pytest.raises(SignalError):
        read_signal("s", 7 * HOUR, 3.0, tmp_path)                    # gross 5 > 3
    bad["weights"] = {"BTC": float("nan")}
    (tmp_path / "s.json").write_text(json.dumps(bad))
    with pytest.raises(SignalError):
        read_signal("s", 7 * HOUR, 3.0, tmp_path)


def test_strategy_path_must_stay_in_strategies(tmp_path):
    from botterter.strategy import load_strategy_verified, strategy_file

    (tmp_path / "strategies").mkdir()
    (tmp_path / "strategies" / "ok.py").write_text(
        "from botterter.strategy import Strategy\nclass S(Strategy):\n    NAME='ok'\n", encoding="utf-8")
    (tmp_path / "evil.py").write_text("x = 1\n", encoding="utf-8")
    cls, h = load_strategy_verified("strategies/ok.py", tmp_path)
    assert cls.NAME == "ok" and len(h) == 16
    for bad in ("evil.py", "strategies/../evil.py", str(tmp_path / "evil.py"), "strategies/ok.txt"):
        with pytest.raises(PermissionError):
            strategy_file(bad, tmp_path)


# ---- P1: gate -------------------------------------------------------------------------------------------------
class _ClockPeek(Strategy):
    """Rebalances every 24 h at 05:00 and peeks ONE bar ahead at decision time (look-ahead only on decision rows)."""
    NAME, FAMILY, TIMEFRAME = "peek", "other", "1h"

    def weights(self, md):
        c = md.close
        fut = c.shift(-1)                                             # deliberate look-ahead
        sig = np.sign(fut - c).fillna(0.0)
        dec = c.index.hour == 5
        return sig.where(pd.Series(dec, index=c.index), np.nan).ffill().fillna(0.0) * 0.5


def _md(n=24 * 40, start="2025-01-01 00:00"):
    idx = pd.date_range(start, periods=n, freq="1h", tz="UTC")
    rng = np.random.default_rng(0)
    px = pd.DataFrame({"A": 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n))),
                       "B": 50 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))}, index=idx)
    s = int(idx[0].value // 1_000_000)
    md = MarketData("1h", s, s + (n - 1) * HOUR, frames={("bars", "hyperliquid"): {"close": px}}, min_day_usd=0)
    md._con = object()
    return md


def test_causality_catches_clock_rebalance_lookahead():
    from botterter.backtest.gate import check_causality

    md = _md()
    s = _ClockPeek()
    ok, msg = check_causality(s, md, s.weights(md))
    assert not ok and "look-ahead" in msg


def test_family_must_be_known():
    from botterter.backtest.gate import evaluate

    class Bad(Strategy):
        NAME, FAMILY = "bad", "my_new_family"

        def weights(self, md):
            return md.close * 0
    with pytest.raises(ValueError, match="FAMILY"):
        evaluate(Bad, _md(), cfg={"x": 1})


def test_dsr_floor_deflates_single_point_grid():
    from botterter.backtest.metrics import expected_max_sharpe

    T = 2000
    assert expected_max_sharpe(30, 0.0) == 0.0                       # the old loophole: no variance -> no bar
    assert expected_max_sharpe(30, 1 / (T - 1)) > 0.04               # floored null variance -> a real bar


# ---- data: stale prices, point-in-time universe, deterministic dedup ------------------------------------------
def _candles_con(rows):
    con = duckdb.connect()
    df = pd.DataFrame(rows, columns=["ts", "symbol", "open", "high", "low", "close", "volume", "exchange"])
    con.register("df", df)
    con.execute("create table candles_1h as select * from df")
    return con


def test_bars_stop_forward_filling_and_universe_is_point_in_time():
    t0 = 1_700_000_000_000 // HOUR * HOUR
    rows = []
    for i in range(24 * 12):
        ts = t0 + i * HOUR
        rows.append((ts, "LIQ", 10, 10, 10, 10, 10_000.0, "hyperliquid"))           # $100k/h -> liquid
        if i < 24 * 5:                                                              # stops trading on day 5
            rows.append((ts, "DEAD", 1, 1, 1, 1, 1_000_000.0, "hyperliquid"))
        rows.append((ts, "THIN", 1, 1, 1, 1, 10.0, "hyperliquid"))                  # $240/day
    con = _candles_con(rows)
    md = MarketData("1h", t0 + 8 * 24 * HOUR, t0 + (24 * 12 - 1) * HOUR, con=con, min_day_usd=500_000)
    c = md.close
    assert c["LIQ"].notna().all()
    assert "THIN" not in c or c["THIN"].isna().all()                # never liquid enough
    assert c["DEAD"].isna().all()                                    # >48h stale -> NaN, not a flat fake price
    md0 = MarketData("1h", t0, t0 + (24 * 12 - 1) * HOUR, con=con, min_day_usd=0)
    dead = md0.close["DEAD"]
    assert dead.iloc[24 * 5 + 47] == 1 and math.isnan(dead.iloc[24 * 5 + 49])


def test_query_dedup_newest_file_wins(tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    from botterter.data.query import connect

    d = tmp_path / "candles_1h" / "exchange=hyperliquid" / "date=2025-01-01"
    d.mkdir(parents=True)
    sch = pa.schema([("ts", pa.int64()), ("symbol", pa.string()), ("open", pa.float64()), ("high", pa.float64()),
                     ("low", pa.float64()), ("close", pa.float64()), ("volume", pa.float64()), ("trades", pa.int64())])
    for name, close in (("part-1000.parquet", 1.0), ("part-2000.parquet", 2.0)):
        pq.write_table(pa.Table.from_pylist([{"ts": 0, "symbol": "A", "open": 1, "high": 1, "low": 1, "close": close,
                                              "volume": 1, "trades": 1}], schema=sch), d / name)
    con = connect(tmp_path)
    assert con.execute("select count(*), max(close) from candles_1h").fetchone() == (1, 2.0)


def test_research_cutoff_hides_recent_rows(tmp_path, monkeypatch):
    import pyarrow as pa
    import pyarrow.parquet as pq

    from botterter.data.query import CUTOFF_ENV, connect

    d = tmp_path / "funding" / "exchange=hyperliquid" / "date=2025-01-01"
    d.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist([{"ts": t, "symbol": "A", "rate": 0.0, "interval_h": 1, "premium": 0.0}
                                         for t in (100, 200, 300)]), d / "part-1.parquet")
    monkeypatch.setenv(CUTOFF_ENV, "200")
    assert connect(tmp_path).execute("select max(ts) from funding").fetchone()[0] == 200
    assert connect(tmp_path, respect_cutoff=False).execute("select max(ts) from funding").fetchone()[0] == 300


# ---- paper maker simulation --------------------------------------------------------------------------------
def test_traded_through_only_counts_prints_beyond_our_price():
    tape = pd.DataFrame({"px": [99.9, 100.0, 100.1, 99.8], "sz": [1.0, 5.0, 2.0, 0.5]})
    assert traded_through(3.0, 100.0, tape) == pytest.approx(1.5)        # buy at 100: prints < 100 only
    assert traded_through(-1.0, 100.0, tape) == pytest.approx(-1.0)      # sell at 100: prints > 100, capped
    assert traded_through(1.0, 100.0, None) == 0.0


class _SynthMom(Strategy):
    NAME, FAMILY, TIMEFRAME, PARAM_GRID = "synth_mom", "other", "1h", {"n": [24, 48]}

    def weights(self, md):
        c = md.close
        return np.sign(c / c.shift(int(self.params["n"])) - 1).fillna(0.0) * 0.25


def test_evaluate_end_to_end_records_new_checks(tmp_path, monkeypatch):
    from botterter.backtest import gate as G
    from botterter.pipeline.registry import Registry

    md = _md(n=24 * 120)
    md._frames[("funding_paid", "hyperliquid")] = md.close * 0.0
    monkeypatch.setattr(G, "estimate_slippage_bps", lambda *a, **k: {})
    cfg = G.load_gate_config()
    cfg["long_history"] = {"enabled": False}
    cfg["holdout_days"] = 20
    cfg["slippage_tiers_bps"] = None
    rep = G.evaluate(_SynthMom, md, cfg=cfg, registry=Registry(tmp_path / "r.sqlite"))
    assert "holdout" in rep.checks and "20 days" in rep.checks["holdout"][1]
    assert "null" in rep.checks["deflated_sharpe"][1]                  # variance floor reported
    assert rep.checks["causality"][0] and "param set" in rep.checks["causality"][1]
    assert rep.oos["rules"] == G.rules_hash() and rep.oos["code_hash"]


def test_paper_maker_execution_uses_tape_then_book(tmp_path, monkeypatch):
    from botterter.config import load_settings
    from botterter.ops import paper as P

    rt = P.PaperRuntime(load_settings(), None, PaperLedger(tmp_path / "p.sqlite"), KillSwitch(tmp_path / "k.json"))
    rt.execution, rt.maker_wait_s, rt.tape_lag_s = "maker", 0, 0

    async def book(sym):
        return [(99.0, 100.0)], [(101.0, 100.0)]
    monkeypatch.setattr(rt, "_book", book)
    monkeypatch.setattr(P, "tape", lambda d, coins, a, b: {"A": pd.DataFrame({"px": [98.5], "sz": [0.4]})})
    fills = asyncio.run(rt.execute({"A": 1.0}))
    kinds = {f.liquidity: f for _, f in fills}
    assert kinds["maker"].qty == pytest.approx(0.4) and kinds["maker"].px == 99.0       # posted at the bid
    assert kinds["taker"].qty == pytest.approx(0.6) and kinds["taker"].px == 101.0      # rest at the ask


def test_loaded_strategy_has_code_hash():
    from botterter.backtest.gate import strategy_code_hash
    from botterter.config import PROJECT_ROOT
    from botterter.strategy import file_hash, load_strategy

    p = PROJECT_ROOT / "strategies" / "funding_carry.py"
    cls = load_strategy(p)
    assert strategy_code_hash(cls) == file_hash(p.read_bytes())     # was None: no gate call was ever logged


def test_stressed_costs_never_beat_base(tmp_path, monkeypatch):
    from botterter.backtest import gate as G
    from botterter.pipeline.registry import Registry

    md = _md(n=24 * 120)
    md._frames[("funding_paid", "hyperliquid")] = md.close * 0.0
    monkeypatch.setattr(G, "estimate_slippage_bps", lambda *a, **k: {})
    cfg = G.load_gate_config()
    cfg.update({"long_history": {"enabled": False}, "holdout_days": 0, "slippage_tiers_bps": None})
    rep = G.evaluate(_SynthMom, md, cfg=cfg, registry=Registry(tmp_path / "r.sqlite"))
    s = rep.robustness["stressed"]
    assert s["oos"]["total_return"] <= rep.oos["total_return"] + 1e-12           # same choices, higher costs
    assert [f["params"] for f in s["folds"]] == [f["params"] for f in rep.folds]


def test_paper_sequential_early_ready_and_shortfall(monkeypatch):
    """Sequential paper evidence: a strong paper run may skip the 21-day floor; a run far below its backtest is
    blocked and its e-value grows; daily returns come only from complete UTC days."""
    import numpy as np

    from botterter.ops import app
    from botterter.ops.paper import daily_log_returns

    day = 86400
    rows = [(0 * day + 10, 101.0), (0 * day + 80000, 102.0), (1 * day + 5, 100.0), (2 * day + 7, 999.0)]
    assert np.allclose(daily_log_returns(rows, 100.0, now=2 * day + 100), [np.log(1.02), np.log(100 / 102)])

    exp = (0.0004, 0.004)                                    # backtest: +0.96 %/day mean, 1.96 %/day sd
    gate = {"paper_min_days": 21, "paper_min_rebalances": 7, "paper_min_z": -1.0, "paper_seq_alpha": 0.05,
            "paper_seq_min_days": 7, "paper_seq_min_rebalances": 3}
    monkeypatch.setattr("botterter.ops.live.strategy_gate_oos", lambda name: {"rules": None})
    monkeypatch.setattr("botterter.ops.live_monitor.expected_hourly", lambda oos: exp)
    monkeypatch.setattr("botterter.agent.review.latest_review", lambda name: None)
    rng = np.random.default_rng(1)

    def st(r):
        eq = 1000 * float(np.exp(np.sum(r)))
        return {"days": float(len(r)), "rebalances": 10, "equity": eq, "capital": 1000.0,
                "daily_log_returns": list(r)}

    strong = rng.normal(0.05, 0.0196, 12)                    # a very strong paper run (5 %/day)
    ok, why = app.paper_ready("s", st(strong), gate)
    assert ok, why                                           # 12 days < 21 but the sequential evidence suffices
    weak = rng.normal(0.0096, 0.0196, 12)                    # as good as the backtest, but only 12 days
    ok, why = app.paper_ready("s", st(weak), gate)
    assert not ok and any("21d" in w for w in why)
    bad = rng.normal(-0.03, 0.0196, 30)                      # far below the backtest
    seq = app.paper_sequential(st(bad), exp)
    assert seq["e_short"] >= 20 and seq["e_edge"] < 1
    ok, why = app.paper_ready("s", st(bad), gate)
    assert not ok and any("significantly below" in w for w in why)


def test_rules_hash_ignores_paper_keys_and_comments(tmp_path):
    from botterter.backtest.gate import rules_hash

    (tmp_path / "config").mkdir()
    g = tmp_path / "config" / "gate.yaml"
    g.write_text("min_dsr: 0.5\npaper_min_days: 21\n", encoding="utf-8")
    h0 = rules_hash(tmp_path)
    g.write_text("# comment\nmin_dsr: 0.5\npaper_min_days: 7\npaper_seq_alpha: 0.05\n", encoding="utf-8")
    assert rules_hash(tmp_path) == h0
    g.write_text("min_dsr: 0.6\npaper_min_days: 21\n", encoding="utf-8")
    assert rules_hash(tmp_path) != h0


@pytest.mark.parametrize("dry_run, expect_respect", [(False, False), (True, True)])
def test_recorded_gate_run_reads_past_the_research_cutoff(monkeypatch, dry_run, expect_respect):
    """The recorded `botterter backtest` run must see the holdout days the research agent's view hides
    (inverted 2026-12-07 .. 2026-12-19: the agent's recorded runs ended holdout_days before now)."""
    import argparse

    import botterter.backtest.data as bdata
    import botterter.cli as cli
    import botterter.strategy as bstrategy

    seen = {}

    class Stop(Exception):
        pass

    class FakeMD:
        def __init__(self, *a, **kw):
            seen.update(kw)
            raise Stop

    class Dummy:
        NAME, TIMEFRAME = "dummy", "1h"

        @staticmethod
        def grid():
            return [{}]

    monkeypatch.setenv("BOTTERTER_RESEARCH_CUTOFF_MS", "1")
    monkeypatch.setattr(bdata, "MarketData", FakeMD)
    monkeypatch.setattr(bstrategy, "load_strategy", lambda p: Dummy)
    monkeypatch.setattr(cli, "setup_logging", lambda *a, **k: None)
    with pytest.raises(Stop):
        cli.cmd_backtest(argparse.Namespace(path="x.py", days=200, dry_run=dry_run, verbose=False))
    assert seen["respect_cutoff"] is expect_respect


def test_gate_window_is_all_hl_history_unless_days_given():
    """design review B1 (2026-12-19): gate.yaml history_days 0 -> the window starts at the first HL 1h bar."""
    from botterter.backtest.data import gate_start_ms

    con = duckdb.connect()
    con.execute("create view candles_1h as select * from (values (5000, 'hyperliquid'), (9000, 'hyperliquid'), "
                "(1000, 'binanceusdm')) t(ts, exchange)")
    assert gate_start_ms(100 * 86_400_000, 0, con) == 5000
    assert gate_start_ms(100 * 86_400_000, None, con) == 5000
    assert gate_start_ms(100 * 86_400_000, 30, None) == 70 * 86_400_000
    empty = duckdb.connect()
    with pytest.raises(RuntimeError):
        gate_start_ms(1, 0, empty)


def test_gate_yaml_uses_all_hl_history():
    from botterter.backtest.gate import load_gate_config

    assert float(load_gate_config().get("history_days")) == 0
