"""FX stage 2 (fx/history.py, fx/backtest.py, fx/gate.py): Dukascopy candles as server-clock bars, swaps and the
release rule in the backtest, and the FX gate end to end on synthetic history (an edge passes; no edge, look-ahead
and a too-short LOOKBACK fail); a PASS sizes the engine's strategy by its gate Sharpe."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from botterter.fx.backtest import FxCostModel, build_cost_model, rollover_mult, run
from botterter.fx.gate import evaluate_fx, load_fx, validated_sharpes, write_report
from botterter.fx.history import FxHistory
from botterter.fx.servertime import server_to_utc_ms, utc_to_server_ms, utc_to_server_s
from botterter.fx.settings import load_fx_settings
from botterter.fx.strategy import FxBars, StrategyError
from botterter.pipeline.registry import Registry

H = 3_600_000
LIMITS = dict(kelly_fraction=1.0, sharpe_haircut=0.5, probe_sharpe=0.5, max_gross_leverage=50,
              max_symbol_leverage=30, max_currency_leverage=40, min_margin_level_pct=300,
              catastrophe_loss_frac=0.3, strategy_loss_limit=0.25, account_stop_frac=0.2,
              event_min_importance=3, event_before_min=10, event_after_min=15, event_scale=0.0)


def utc(*a) -> int:
    return int(datetime(*a, tzinfo=timezone.utc).timestamp() * 1000)


def _cfg(root: Path) -> dict:
    (root / "config").mkdir(parents=True, exist_ok=True)
    (root / "config" / "fx.yaml").write_text(
        "bridges:\n  b1: {terminal: 'C:/MT5/b1/terminal64.exe', port: 18901}\nserver_time: ny_close\n"
        "engine: {bridge: b1, cov_bars: 300}\n"
        "dukascopy: {instruments: {EURUSD: 100000, USDJPY: 1000}}\n", encoding="utf-8")
    return load_fx_settings(root)


def _duka(data_dir: Path, inst: str, start: str, end: str, seed: int, p_follow: float = 0.5, vol: float = 0.002,
          base: float = 1.1, spread: float = 0.00005) -> pd.DataFrame:
    """H1 candles on server weekdays (Mon .. Fri server time, as FX trades), with sign persistence p_follow."""
    hours = pd.date_range(start, end, freq="h", inclusive="left")
    ms = hours.as_unit("ms").asi8.astype("int64")
    srv_day = utc_to_server_ms(ms, "ny_close") // 86_400_000
    ms = ms[(srv_day + 3) % 7 < 5]
    rng = np.random.default_rng(seed)
    n = len(ms)
    mag = np.abs(rng.normal(0, vol, n))
    follow = rng.random(n) < p_follow
    sign = np.ones(n)
    for i in range(1, n):
        sign[i] = sign[i - 1] if follow[i] else -sign[i - 1]
    close = base * np.exp(np.cumsum(sign * mag))
    opn = np.r_[base, close[:-1]]
    hi, lo = np.maximum(opn, close) * (1 + vol / 4), np.minimum(opn, close) * (1 - vol / 4)
    df = pd.DataFrame({"ts": ms, "bid_open": opn, "bid_high": hi, "bid_low": lo, "bid_close": close,
                       "ask_open": opn + spread, "ask_high": hi + spread, "ask_low": lo + spread,
                       "ask_close": close + spread, "volume": 1.0})
    month = pd.to_datetime(df["ts"], unit="ms").dt.strftime("%Y-%m")
    for m, part in df.groupby(month):
        p = data_dir / "fx_duka" / "tf=H1" / f"symbol={inst}" / f"{m}.parquet"
        p.parent.mkdir(parents=True, exist_ok=True)
        part.to_parquet(p, index=False)
    return df


# ------------------------------------------------------------------ clock, bars, rollovers
def test_vector_server_clock_matches_the_scalar_one():
    ms = np.arange(utc(2026, 3, 1), utc(2026, 3, 15), 1_800_000, dtype="int64")      # across the US DST switch
    v = utc_to_server_ms(ms, "ny_close")
    assert all(v[i] == utc_to_server_s(int(ms[i]), "ny_close") * 1000 for i in range(0, len(ms), 7))
    assert (server_to_utc_ms(v, "ny_close") == ms).all()
    assert utc_to_server_ms(utc(2026, 1, 5), "fixed:+2") == utc(2026, 1, 5, 2)


def test_history_cuts_bars_on_the_server_clock(tmp_path):
    cfg = _cfg(tmp_path)
    raw = _duka(tmp_path / "data", "EURUSD", "2026-03-02", "2026-03-21", seed=1)
    hist = FxHistory.load(cfg, tmp_path / "data", respect_cutoff=False)
    d1 = hist.symbol_bars("EURUSD", "D1")
    hours = pd.to_datetime(d1["ts"], unit="ms")
    assert (hours[hours < "2026-03-08"].dt.hour == 22).all() and (hours[hours > "2026-03-08"].dt.hour == 21).all()
    assert len(d1) == 15                                   # three server weeks of Mon .. Fri
    first = raw[(raw["ts"] >= d1["ts"].iloc[1]) & (raw["ts"] < d1["ts"].iloc[2])]
    assert d1["high"].iloc[1] == pytest.approx(first["bid_high"].max()) and len(first) == 24
    assert d1["close"].iloc[1] == pytest.approx(first["bid_close"].iloc[-1])
    assert d1["spread_price"].iloc[1] == pytest.approx(0.00005)
    h4 = hist.symbol_bars("EURUSD", "H4")
    srv_hours = (utc_to_server_ms(h4["ts"].to_numpy(), "ny_close") // H) % 24
    assert set(srv_hours) <= {0, 4, 8, 12, 16, 20}
    # the bucket the data ends inside is dropped (cut the data mid-day)
    cut = FxHistory(cfg, hist.con)
    cut._raw[("EURUSD", "H1")] = raw[raw["ts"] < d1["ts"].iloc[-1] + 5 * H].reset_index(drop=True)
    assert cut.symbol_bars("EURUSD", "D1")["ts"].iloc[-1] == d1["ts"].iloc[-2]
    b = hist.bars("H1", ["EURUSD", "USDJPY"], {"D1": 5})
    assert list(b.close.columns) == ["EURUSD"] and "D1" in b.extra and hist.missing(["USDJPY"], "H1") == ["USDJPY"]


def test_rollovers_pay_at_server_midnight_and_three_times_on_wednesday():
    idx = np.array([server_to_utc_ms(utc(2026, 1, 5) + h * H, "ny_close") for h in range(5 * 24)], dtype="int64")
    m = rollover_mult(idx, "H1", "ny_close", triple_mon0=2)
    srv_hour = (utc_to_server_ms(idx, "ny_close") // H) % 24
    assert set(m[srv_hour != 23]) == {0.0}                 # the bar that ends at midnight pays
    assert m[srv_hour == 23].tolist() == [1.0, 1.0, 3.0, 1.0, 1.0]
    d1 = np.array([server_to_utc_ms(utc(2026, 1, 5) + d * 86_400_000, "ny_close") for d in (0, 1, 2, 3, 4, 7)],
                  dtype="int64")
    assert rollover_mult(d1, "D1", "ny_close", 2).tolist() == [1.0, 1.0, 3.0, 1.0, 1.0, 1.0]


def test_backtest_costs_and_the_release_rule():
    idx = pd.Index([0, H, 2 * H, 3 * H], dtype="int64")
    close = pd.DataFrame({"A": [1.0, 1.01, 1.02, 1.0]}, index=idx)
    bars = FxBars("H1", close, close, close, close, close * 0)
    z = pd.DataFrame(0.0, index=idx, columns=["A"])
    cm = FxCostModel(half=z + 1e-4, swap_long=z + 2e-5, swap_short=z, roll=z.assign(A=[0, 1, 0, 0]),
                     event_ret=z.copy(), event_runs=z.copy())
    w = pd.DataFrame({"A": [1.0, 1.0, 1.0, 0.0]}, index=idx)
    r = run(w, bars, cm)
    assert r.pnl.tolist() == pytest.approx([-1e-4, 0.01 - 2e-5, 0.01 / 1.01, 1.0 / 1.02 - 1 - 1e-4])
    assert len(r.trades) == 1 and r.trades["bars"].iloc[0] == 3
    ev = cm.event_ret.copy()
    ev.iloc[2] = 0.01 / 1.01                               # a release inside bar 2: its whole hour
    runs = cm.event_runs.copy()
    runs.iloc[2] = 1
    import dataclasses
    r2 = run(w, bars, dataclasses.replace(cm, event_ret=ev, event_runs=runs))
    assert r2.pnl.iloc[2] == pytest.approx(-2 * 1e-4 * 2.0)   # return removed, round trip x event_cost_mult
    stressed = run(w, bars, cm.scaled(2.0))
    assert stressed.pnl.iloc[0] == pytest.approx(-2e-4) and stressed.pnl.iloc[1] == pytest.approx(0.01 - 4e-5)


def test_cost_model_from_history_floors_spreads_and_masks_releases(tmp_path):
    cfg = _cfg(tmp_path)
    _duka(tmp_path / "data", "EURUSD", "2026-01-05", "2026-01-17", seed=2)
    rel = utc(2026, 1, 9, 13, 30)                            # NFP
    cal = pd.DataFrame({"ts": [rel, rel + H], "value_id": [1, 2], "event_id": [1, 2], "time_mode": [0, 0],
                        "currency": ["USD", "JPY"], "country": ["US", "JP"], "importance": [3, 3]})
    (tmp_path / "data" / "fx_calendar").mkdir(parents=True)
    cal.to_parquet(tmp_path / "data" / "fx_calendar" / "calendar.parquet", index=False)
    hist = FxHistory.load(cfg, tmp_path / "data", respect_cutoff=False)
    bars = hist.bars("H1", ["EURUSD"])
    cm = build_cost_model(hist, bars, cfg, LIMITS)
    assert cm.half["EURUSD"].iloc[10] == pytest.approx(1.5e-4 / 2 + 0.2e-4)      # the forex floor, not Dukascopy's
    hit = cm.event_runs["EURUSD"][cm.event_runs["EURUSD"] > 0]
    assert hit.index.tolist() == [utc(2026, 1, 9, 13)] and cm.event_ret["EURUSD"].abs().sum() > 0
    assert any("swaps NOT charged" in n for n in cm.info["notes"])
    h4 = hist.bars("H4", ["EURUSD"])
    cm4 = build_cost_model(hist, h4, cfg, LIMITS)
    assert (cm4.event_runs["EURUSD"] > 0).sum() == 1                               # the H4 bar holding 13:00
    assert cm4.event_scale == 0.0
    # human decision 2026-12-19: H4 / D1 keep their position through releases -> nothing lost, nothing charged
    slow = dict(LIMITS, event_scale_slow=1.0, event_slow_min_tf_hours=4)
    assert build_cost_model(hist, h4, cfg, slow).event_scale == 1.0
    assert build_cost_model(hist, bars, cfg, slow).event_scale == 0.0              # H1 still flattens


# ------------------------------------------------------------------ the gate end to end
MOM = '''
import numpy as np
from botterter.fx.strategy import FxStrategy


class Mom(FxStrategy):
    SYMBOLS = ["EURUSD"]
    TIMEFRAME = "H1"
    LOOKBACK = 5
    PARAMS = {"n": 1}
    PARAM_GRID = {"n": [1, 2]}
    FAMILY = "fx_trend"

    def weights(self, bars):
        c = bars.close
        return np.sign(c / c.shift(self.params["n"]) - 1).fillna(0.0)
'''


def _gate(tmp_path, src: str, name: str = "mom"):
    cfg = _cfg(tmp_path)
    if not (tmp_path / "data" / "fx_duka").exists():
        _duka(tmp_path / "data", "EURUSD", "2019-01-01", "2024-01-01", seed=3, p_follow=0.6)
    p = tmp_path / "strategies" / "fx" / f"{name}.py"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(src, encoding="utf-8")
    ls, h = load_fx(p, root=tmp_path)
    reg = Registry(tmp_path / "state" / "fx_registry.sqlite")
    hist = FxHistory.load(cfg, tmp_path / "data", respect_cutoff=False)
    rep = evaluate_fx(ls, hist, cfg, LIMITS, reg, code_hash=h, mode="recorded")
    return rep, reg, p, cfg


def test_gate_passes_an_edge_and_the_engine_sizes_it_by_the_gate_sharpe(tmp_path):
    rep, reg, p, cfg = _gate(tmp_path, MOM)
    assert rep.passed, rep.checks
    assert rep.final_params == {"n": 1} and rep.oos["sharpe"] > 1 and rep.oos["holdout_return"] > 0
    rp = write_report(rep, str(p), tmp_path / "reports")
    assert "PASS" in rp.read_text(encoding="utf-8")
    assert reg.record_gate(rep, str(p), str(rp)) == "paper"
    v = validated_sharpes(tmp_path)
    assert v["mom"]["sharpe"] == pytest.approx(rep.oos["sharpe"]) and v["mom"]["params"] == {"n": 1}

    from test_fx_engine import Clock, FakeBroker, InProc, NOW
    from botterter.fx.engine import Engine
    clock = Clock(NOW)
    eng = Engine(cfg, LIMITS, InProc(FakeBroker(clock)), tmp_path, now_ms=lambda: clock.t, sleep=lambda s: None)
    eng.cycle()
    b = eng.books["mom"]
    assert b.gate_sharpe == pytest.approx(rep.oos["sharpe"]) and eng._sharpe(b) == pytest.approx(
        rep.oos["sharpe"] * 0.5) and b.ls.strategy.params == {"n": 1}
    p.write_text(MOM + "\n# edited\n", encoding="utf-8")                  # another version: unvalidated again
    eng.last_refresh = None
    eng.cycle()
    assert eng.books["mom"].gate_sharpe is None and eng._sharpe(eng.books["mom"]) == 0.5


def _verdict(root: Path, name: str, code_hash: str, passed: bool, status: str, sharpe: float = 1.5) -> None:
    """A gate verdict written straight into the FX registry (no gate run: the engine only reads these rows)."""
    import json
    import time

    reg = Registry(root / "state" / "fx_registry.sqlite")
    now = time.time()
    reg.db.execute("insert or replace into strategies (name, family, path, status, params_json, created, updated, "
                   "last_report) values (?,?,?,?,?,?,?,?)", (name, "fx_trend", f"strategies/fx/{name}.py", status,
                                                             '{"n": 2}', now, now, None))
    reg.db.execute("insert into runs (name, ts, passed, n_trials, params_json, oos_json, dsr_json, checks_json, "
                   "report) values (?,?,?,?,?,?,?,?,?)", (name, now, int(passed), 2, '{"n": 2}',
                                                          json.dumps({"code_hash": code_hash, "sharpe": sharpe}),
                                                          "{}", "{}", None))
    reg.db.commit()
    reg.db.close()


def test_the_engine_does_not_trade_a_version_the_gate_rejected(tmp_path):
    from test_fx_engine import Clock, FakeBroker, InProc, NOW
    from botterter.fx.engine import Engine

    cfg = _cfg(tmp_path)
    p = tmp_path / "strategies" / "fx" / "mom.py"
    p.parent.mkdir(parents=True)
    p.write_text(MOM, encoding="utf-8")
    _, h = load_fx(p, root=tmp_path)
    _verdict(tmp_path, "mom", h, passed=False, status="rejected")
    clock = Clock(NOW)

    def engine(c):
        return Engine(c, LIMITS, InProc(FakeBroker(clock)), tmp_path, now_ms=lambda: clock.t, sleep=lambda s: None)

    eng = engine(cfg)
    eng.cycle()
    b = eng.books["mom"]
    assert b.status == "rejected" and b.w is None and not any(eng.targets.values())
    assert eng.ledger.strategy_row("mom", b.ls.version)["status"] == "active"    # in memory only
    st = __import__("json").loads((tmp_path / "state" / "fx" / "engine_status.json").read_text(encoding="utf-8"))
    assert st["books"]["mom"]["status"] == "rejected"

    p.write_text(MOM + "\n# a new version\n", encoding="utf-8")         # an edit is unvalidated again: it trades
    eng.last_refresh = None
    eng.cycle()
    assert eng.books["mom"].status == "active" and eng._sharpe(eng.books["mom"]) == 0.5

    _, h2 = load_fx(p, root=tmp_path)                                    # passed, then the reviewer rejected it
    _verdict(tmp_path, "mom", h2, passed=True, status="rejected")
    eng.last_refresh = None
    eng.cycle()
    assert eng.books["mom"].status == "rejected" and eng.books["mom"].gate_sharpe is None

    cfg["engine"]["trade_rejected"] = True                               # the switch trades it at the probe Sharpe
    eng2 = engine(cfg)
    eng2.cycle()
    assert eng2.books["mom"].status == "active" and eng2._sharpe(eng2.books["mom"]) == 0.5

    _verdict(tmp_path, "mom", h2, passed=True, status="paper", sharpe=1.5)
    eng.last_refresh = None
    eng.cycle()
    assert eng.books["mom"].status == "active" and eng.books["mom"].gate_sharpe == 1.5
    assert eng.books["mom"].ls.strategy.params == {"n": 2}


def test_gate_fails_no_edge_look_ahead_and_a_short_lookback(tmp_path):
    parity = MOM.replace("class Mom", "class Parity").replace(
        'return np.sign(c / c.shift(self.params["n"]) - 1).fillna(0.0)',
        'h = (c.index // 3_600_000) % 2\n        return c * 0 + np.where(h == 0, 1.0, -1.0)[:, None]')
    rep, *_ = _gate(tmp_path, parity, "parity")
    assert not rep.passed and "oos_return" in rep.failed_checks()
    peek = MOM.replace("class Mom", "class Peek").replace('c.shift(self.params["n"])', 'c.shift(-self.params["n"])')
    rep, *_ = _gate(tmp_path, peek, "peek")
    assert not rep.passed and "causality" in rep.failed_checks()
    short = MOM.replace("class Mom", "class Short").replace(
        'return np.sign(c / c.shift(self.params["n"]) - 1).fillna(0.0)',
        'return np.sign(c - c.expanding().mean()).fillna(0.0)')
    rep, *_ = _gate(tmp_path, short, "short")
    assert "lookback" in rep.failed_checks() and "causality" not in rep.failed_checks()
    reg = Registry(tmp_path / "state" / "fx_registry.sqlite")
    assert reg.prior_family_trials("new_one", "fx_trend") >= 6            # every gate call counts in its family
    bad = MOM.replace('FAMILY = "fx_trend"', 'FAMILY = "trend"')
    with pytest.raises(StrategyError, match="FAMILY"):
        _gate(tmp_path, bad, "bad")
    grid = MOM.replace('PARAM_GRID = {"n": [1, 2]}', 'PARAM_GRID = {"m": [1, 2]}')
    with pytest.raises(StrategyError, match="PARAMS"):
        _gate(tmp_path, grid, "grid")
    with pytest.raises(ValueError, match="strategies/fx"):
        load_fx(tmp_path / "elsewhere.py", root=tmp_path)


# ------------------------------------------------------------------ the rule sweep
def test_sweep_finds_a_planted_hour_effect_and_never_reads_the_holdout(tmp_path):
    from botterter.fx.sweep import run_sweep, sweep

    cfg = _cfg(tmp_path)
    df = _duka(tmp_path / "data", "EURUSD", "2019-01-01", "2024-01-01", seed=5)
    hour = pd.to_datetime(df["ts"], unit="ms").dt.hour
    drift = np.where(hour == 13, 0.0006, 0.0)                  # +6 bps in the 13:00 UTC hour
    close = df["bid_close"].to_numpy() * np.exp(np.cumsum(drift))
    df[["bid_close", "ask_close"]] = np.c_[close, close + 0.00005]
    df["bid_open"] = np.r_[close[0], close[:-1]]
    df["bid_high"] = np.maximum(df["bid_open"], close) * 1.0005
    df["bid_low"] = np.minimum(df["bid_open"], close) * 0.9995
    month = pd.to_datetime(df["ts"], unit="ms").dt.strftime("%Y-%m")
    for m, part in df.groupby(month):
        part.to_parquet(tmp_path / "data" / "fx_duka" / "tf=H1" / "symbol=EURUSD" / f"{m}.parquet", index=False)
    hist = FxHistory.load(cfg, tmp_path / "data", respect_cutoff=False)
    res = sweep(cfg, hist, utc(2023, 1, 1))
    leads = res[res["lead"]]
    assert ((leads["rule"] == "hour_13_long") & (leads["tf"] == "H1") & (leads["h"] == 1)).any()
    assert set(leads.loc[leads["h"] == 1, "rule"]) == {"hour_13_long"}
    # the planted hour also lifts the instrument's drift: a 24-hour or weekly hold of ANY hour / weekday earns it,
    # and the sweep scores rules against holding the instrument, so none of those is a lead
    assert not (leads["rule"].str.startswith(("hour_", "weekday_")) & (leads["h"] > 4)).any()
    assert {"rsi_14_contra", "donchian_55", "ma_cross_20_100", "weekday_wed_long", "ichimoku", "engulfing",
            "supertrend_10_3", "tokyo_range_break_london"} <= set(res["rule"])
    assert set(res["filter"]) == {"-", "htf", "high_vol", "low_vol"}
    assert set(res.loc[res["rule"].str.startswith(("hour_", "weekday_")), "filter"]) == {"-"}
    p, n, k = run_sweep(cfg, tmp_path / "data", now_ms=utc(2024, 1, 1), out=tmp_path / "fx_factors.md")
    text = p.read_text(encoding="utf-8")
    assert n == len(res) and k >= 1 and "hour_13_long" in text and "up to 2023-01-01" in text
    assert "## Per rule (tests / leads by filter)" in text and "| hour_13_long | 3 / " in text


def test_sweep_tests_currency_strength_and_pairs_across_instruments(tmp_path):
    from botterter.fx.sweep import sweep

    cfg = _cfg(tmp_path)
    cfg["dukascopy"]["instruments"] = {"EURUSD": 100000, "USDJPY": 1000, "EURJPY": 1000}
    a = _duka(tmp_path / "data", "EURUSD", "2016-01-01", "2020-01-01", seed=7)
    b = _duka(tmp_path / "data", "USDJPY", "2016-01-01", "2020-01-01", seed=8, base=110.0, vol=0.002, spread=0.005)
    cross = a.copy()
    cross[["bid_open", "bid_high", "bid_low", "bid_close"]] = (a[["bid_open", "bid_high", "bid_low", "bid_close"]]
                                                               .to_numpy() * b["bid_close"].to_numpy()[:, None])
    cross["ask_close"] = cross["bid_close"] + 0.01
    month = pd.to_datetime(cross["ts"], unit="ms").dt.strftime("%Y-%m")
    for m, part in cross.groupby(month):
        q = tmp_path / "data" / "fx_duka" / "tf=H1" / "symbol=EURJPY" / f"{m}.parquet"
        q.parent.mkdir(parents=True, exist_ok=True)
        part.to_parquet(q, index=False)
    hist = FxHistory.load(cfg, tmp_path / "data", respect_cutoff=False)
    res = sweep(cfg, hist, utc(2020, 1, 1))
    st = res[res["rule"] == "currency_strength_20"]
    assert set(st["symbol"]) == {"EURUSD", "USDJPY", "EURJPY"} and set(st["tf"]) == {"H4", "D1"}
    assert (res["rule"] == "pair_spread_contra").any()        # EURJPY tracks EURUSD x USDJPY
