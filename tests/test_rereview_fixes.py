"""Fixes from the design re-review (2026-12-20, human decisions): the FX holdout year hidden in XM's collected data,
swaps in the FX sweep, the HL gate's evidence years of a strategy active only late in the long history, and the
equity gate-direct route."""
from __future__ import annotations

import time

import numpy as np
import pandas as pd
import pytest

from test_equity_research import MCFG, NOW, REV, hyp, md  # noqa: F401  (md: the module-scoped equity fixture)

DAY = 86_400_000


# ------------------------------------------------------------------ 1. XM data cut like the bulk data in research
def _collected(data_dir, ds: str, frame: pd.DataFrame) -> None:
    for day, g in frame.groupby(pd.to_datetime(frame["ts"], unit="ms").dt.strftime("%Y-%m-%d")):
        d = data_dir / ds / "exchange=xm_std_demo" / f"date={day}"
        d.mkdir(parents=True, exist_ok=True)
        g.to_parquet(d / "part-1.parquet", index=False)


def test_research_sessions_see_xm_bars_and_quotes_only_up_to_the_bulk_cutoff(tmp_path, monkeypatch):
    from botterter.data import query

    now = int(time.time() * 1000)
    ts = [now - 400 * DAY, now - 200 * DAY, now - 10 * DAY]
    _collected(tmp_path, "fx_bars", pd.DataFrame({"ts": ts, "symbol": "EURUSD", "tf": "D1", "open": 1.0, "high": 1.0,
                                                  "low": 1.0, "close": [1.0, 1.1, 1.2], "tick_volume": 1,
                                                  "spread": 10, "real_volume": 0}))
    _collected(tmp_path, "fx_quotes", pd.DataFrame({"ts": ts, "symbol": "EURUSD", "bid": 1.0, "ask": 1.0001}))
    _collected(tmp_path, "fx_symbols", pd.DataFrame({"ts": ts, "symbol": "EURUSD", "swap_mode": 1,
                                                     "swap_long": -5.0, "swap_short": 1.0, "point": 1e-5,
                                                     "leverage": 1000.0, "price": [1.0, 1.1, 1.2],
                                                     "notional_1lot": 1.5e7, "margin_1lot": 1.5e4}))
    monkeypatch.setenv(query.CUTOFF_ENV, str(now - 45 * DAY))
    monkeypatch.setenv(query.BULK_CUTOFF_ENV, str(now - 365 * DAY))
    con = query.connect(tmp_path)
    assert con.execute("select count(*) from fx_bars").fetchone()[0] == 1               # the holdout year hidden
    assert con.execute("select count(*) from fx_quotes").fetchone()[0] == 1
    sym = con.execute("select price, notional_1lot, margin_1lot, swap_long, leverage from fx_symbols "
                      "order by ts").fetchall()
    assert len(sym) == 2                                     # specs keep the HL holdout cut (45 days), as before
    assert all(r[0] is None and r[1] is None and r[2] is None for r in sym)            # ... but no prices
    assert sym[0][3] == -5.0 and sym[0][4] == 1000.0                                    # swaps and leverage stay
    src = query.range_sql(tmp_path, "fx_bars", now - 500 * DAY, now, "xm_std_demo")
    assert con.execute(f"select count(*) from {src}").fetchone()[0] == 1

    full = query.connect(tmp_path, respect_cutoff=False)                               # gate, engine, sweep
    assert full.execute("select count(*) from fx_bars").fetchone()[0] == 3
    assert full.execute("select count(*) from fx_quotes").fetchone()[0] == 3
    assert full.execute("select max(price) from fx_symbols").fetchone()[0] == 1.2
    monkeypatch.delenv(query.CUTOFF_ENV)
    monkeypatch.delenv(query.BULK_CUTOFF_ENV)
    assert query.connect(tmp_path).execute("select max(price) from fx_symbols").fetchone()[0] == 1.2   # no session


# ------------------------------------------------------------------ 2. swaps in the FX sweep, as the gate charges them
SPEC = {"swap_mode": 5, "swap_long": -36.0, "swap_short": 3.6, "swap_3day": 3, "point": 1e-5}   # % a year, Wed x3


def _weekday_d1_index(n: int) -> np.ndarray:
    """D1 bar opens (UTC ms) of n server weekdays from Monday 2024-01-01 (server clock ny_close)."""
    from botterter.fx.servertime import server_to_utc_ms

    days = [d for d in pd.date_range("2024-01-01", periods=2 * n, freq="D") if d.weekday() < 5][:n]
    return server_to_utc_ms(np.array([int(d.value // 1_000_000) for d in days], dtype="int64"), "ny_close")


def test_swap_paid_counts_the_rollovers_of_the_held_bars_and_clips_credits():
    from botterter.fx.sweep import _swap_paid

    idx = _weekday_d1_index(10)
    close = pd.Series(1.1, index=idx)
    lo, sh = _swap_paid(pd.Series(SPEC), close, "D1", "ny_close", 5, credit=False)
    # decided at Monday's close, held Tue, Wed (triple), Thu, Fri, Mon: 7 rollovers x 36 % / 360
    assert lo[0] == pytest.approx(7 * 0.001) and sh[0] == 0.0
    assert np.isnan(lo[-5:]).all() and np.isfinite(lo[:-5]).all()
    lo2, sh2 = _swap_paid(pd.Series(SPEC), close, "D1", "ny_close", 5, credit=True)
    assert sh2[0] == pytest.approx(-7 * 0.0001) and lo2[0] == lo[0]
    assert _swap_paid(None, close, "D1", "ny_close", 5, False) is None
    assert _swap_paid(pd.Series({**SPEC, "swap_mode": 0}), close, "D1", "ny_close", 5, False) is None


def test_cell_charges_the_swap_of_the_side_traded():
    from botterter.fx.sweep import _cell

    n = 400
    rng = np.random.default_rng(0)
    years = np.repeat([2020, 2021, 2022, 2023], n // 4)
    sig = np.ones(n)
    up = 0.002 + rng.normal(0, 0.001, n)
    swap = (np.full(n, 0.001), np.full(n, 0.0003))                       # long pays 10 bps, short 3 bps
    a, b = _cell(sig, up, 1, years, 0.0), _cell(sig, up, 1, years, 0.0, swap)
    assert b["side"] == "as signed" and b["swap_bps"] == pytest.approx(10.0)
    assert b["net_bps"] == pytest.approx(a["net_bps"] - 10.0) and b["t"] == a["t"]
    c = _cell(sig, -up, 1, years, 0.0, swap)                                 # works reversed: traded short
    assert c["side"] == "reversed" and c["swap_bps"] == pytest.approx(3.0)


def test_sweep_charges_swaps_where_fx_symbols_has_them(tmp_path):
    from botterter.fx.history import FxHistory
    from botterter.fx.sweep import sweep, write_report
    from test_fx_gate import _cfg, _duka, utc

    cfg = _cfg(tmp_path)
    _duka(tmp_path / "data", "EURUSD", "2016-01-01", "2019-06-01", seed=7)
    _duka(tmp_path / "data", "USDJPY", "2016-01-01", "2019-06-01", seed=8, base=110.0, spread=0.005)
    hist = FxHistory.load(cfg, tmp_path / "data", respect_cutoff=False)
    hist.latest_specs = lambda bridge=None: pd.DataFrame([{"symbol": "EURUSD", **SPEC}]).set_index("symbol")
    res = sweep(cfg, hist, utc(2019, 6, 1))
    eu, jp = res[res["symbol"] == "EURUSD"], res[res["symbol"] == "USDJPY"]
    assert (eu["swap_bps"] > 0).any() and (jp["swap_bps"] == 0).all()
    mon = eu[(eu["rule"] == "weekday_mon_long") & (eu["tf"] == "D1") & (eu["h"] == 1)].iloc[0]
    # long during Monday's bar: one rollover, 10 bps, when traded as signed; nothing when traded short
    assert mon["swap_bps"] == pytest.approx(10.0 if mon["side"] == "as signed" else 0.0)
    assert res.attrs["swaps"].startswith("swaps from the newest fx_symbols snapshot for 1 of 2 instruments")
    text = write_report(res, utc(2019, 6, 1), tmp_path / "fx_factors.md").read_text(encoding="utf-8")
    assert "none charged for USDJPY" in text and "| swap_bps |" in text


def test_swap_rates_charge_money_per_lot_in_the_margin_currency():
    """auto-fix 2026-12-20: XM's index CFDs quote swaps as money per lot in the margin currency (swap_mode 3) and
    the gate and the sweep charged them nothing. US500Cash: -1.31 USD a lot a night, 1 lot = 1 x price."""
    from botterter.fx.backtest import swap_rates

    row = pd.Series({"swap_mode": 3, "swap_long": -1.31, "swap_short": 0.23, "point": 0.01, "contract_size": 1.0,
                     "currency_margin": "USD", "currency_profit": "USD"})
    close = pd.Series([6550.0, 6800.0])
    lo, sh = swap_rates(row, close)                                  # no snapshot price: the newest close
    assert lo == pytest.approx(1.31 / 6800) and sh == pytest.approx(-0.23 / 6800)      # ~2 bps paid / received
    assert swap_rates(pd.Series({**row, "currency_margin": "EUR"}), close) is None     # would need an FX rate


@pytest.mark.parametrize("spec", [
    {"swap_mode": 3, "swap_long": -1.31, "swap_short": -0.5, "contract_size": 1.0, "currency_margin": "USD",
     "currency_profit": "USD"},
    {"swap_mode": 1, "swap_long": -131.0, "swap_short": -50.0, "point": 0.01}])
def test_swaps_are_one_fraction_of_the_snapshot_price_for_the_whole_history(tmp_path, spec):
    """auto-fix 2026-12-22 (human decision 2026-12-21, fx-swap-historical-scaling (a)): today's swap was divided by each
    bar's close, so US500Cash paid 10.4 bps a night in 2011 (price 1258) instead of today's 1.9 (6800)."""
    from botterter.fx.backtest import build_cost_model, swap_rates
    from botterter.fx.history import FxHistory
    from botterter.fx.settings import load_fx_limits
    from botterter.fx.strategy import FxBars
    from botterter.fx.sweep import _swap_paid
    from test_fx_gate import _cfg

    idx = _weekday_d1_index(10)
    close = pd.Series(np.linspace(1258.0, 6000.0, 10), index=idx)
    row = pd.Series({**spec, "swap_3day": 3, "price": 6800.0})
    assert swap_rates(row, close) == pytest.approx((1.31 / 6800, 0.5 / 6800))
    hidden = pd.Series({**row, "price": np.nan})                    # a research session: the newest visible close
    assert swap_rates(hidden, close) == pytest.approx((1.31 / 6000, 0.5 / 6000))
    assert swap_rates(hidden, close * np.nan) is None

    lo, sh = _swap_paid(row, close, "D1", "ny_close", 1, credit=False)              # the sweep: Tue, then Wed (x3)
    assert lo[:2] == pytest.approx([1.31 / 6800, 3 * 1.31 / 6800]) and sh[0] == pytest.approx(0.5 / 6800)

    cfg = _cfg(tmp_path)                                                              # the gate's cost model
    hist = FxHistory.load(cfg, tmp_path / "data", respect_cutoff=False)
    hist.latest_specs = lambda bridge=None: row.to_frame("US500Cash").T
    rows = pd.DataFrame({"ts": idx, "open": close.to_numpy(), "high": close.to_numpy(), "low": close.to_numpy(),
                         "close": close.to_numpy(), "spread_price": 0.5, "volume": 1.0})
    cm = build_cost_model(hist, FxBars.from_rows("D1", {"US500Cash": rows}, {}), cfg, load_fx_limits())
    assert cm.swap_long["US500Cash"].to_numpy() == pytest.approx(np.full(10, 1.31 / 6800))
    assert cm.swap_short["US500Cash"].to_numpy() == pytest.approx(np.full(10, 0.5 / 6800))


# ------------------------------------------------------------------ 3. HL gate: evidence years from the first position
def test_long_history_evidence_counts_only_the_oos_after_the_first_position(monkeypatch):
    from botterter.backtest.data import MarketData
    from botterter.backtest.engine import CostModel
    from botterter.backtest.gate import long_history_check
    from test_robustness import _Mom, _two_venue_md

    class _Late(_Mom):                         # its input starts late in the long history (like builder fills)
        def weights(self, md):
            w = super().weights(md)
            w.iloc[:300] = 0.0
            return w

    main, px, start, end = _two_venue_md()
    orig_init = MarketData.__init__

    def init(self, tf, s, e, symbols=None, con=None, frames=None, venue="hyperliquid", **kw):
        orig_init(self, tf, s, e, symbols, con, {("bars", venue): {"close": px}, ("funding_paid", venue): px * 0},
                  venue, **kw)
    monkeypatch.setattr(MarketData, "__init__", init)
    cfg = {"long_history": {"enabled": True, "venue": "binanceusdm", "days": 30, "folds": 6,
                            "min_positive_fold_frac": 0.6, "min_active_frac": 0.05}}
    cost = CostModel(include_funding=True)
    full = long_history_check(_Mom, _Mom.grid(), main, cost, cfg)
    assert full["evidence_years"] == full["years"] and full["evidence_sharpe"] == pytest.approx(full["oos"]["sharpe"])
    late = long_history_check(_Late, _Late.grid(), main, cost, cfg)
    assert late["status"] == "ok"                                     # active on 25 % of the pre-HL bars
    assert late["active_start"].startswith(str(px.index[300])[:13])
    assert late["evidence_years"] * 8760 == pytest.approx(300)       # 1h bars: the OOS bars from bar 300 on
    assert late["evidence_years"] < 0.65 * late["years"]


# ------------------------------------------------------------------ 4. equity gate-direct route (human-listed)

def test_equity_gate_direct_hypotheses_are_never_confirmed(md, tmp_path):
    from botterter.equity import screen

    cfg = {**MCFG, "research": {**MCFG["research"], "gate_direct": {"rev": "too few events in the confirm year"}}}
    p = hyp(tmp_path, "rev", REV)
    txt, res = screen.explore(p, cfg, md=md, now_ms=NOW, root=tmp_path)            # explore stays free
    assert res["horizons"]["1"]["follow"]["t"] > 2 and "route: routed to the equity gate by a human" in txt
    with pytest.raises(ValueError, match="routed to the equity gate by a human"):
        screen.confirm(p, cfg, md=md, root=tmp_path)
    assert screen.db(tmp_path).execute("select count(*) from confirmations").fetchone()[0] == 0
    st = screen.status_text(tmp_path, cfg["research"])
    assert "gate-direct" in st and "rev (no strategy yet)" in st

    # a strategy file written gate-direct for a hypothesis: no confirmation afterwards, listed or not
    p2 = hyp(tmp_path, "rev2", REV)
    screen.explore(p2, MCFG, md=md, now_ms=NOW, root=tmp_path)
    sdir = tmp_path / "strategies" / "eq"
    sdir.mkdir(parents=True)
    (sdir / "rev2_book.py").write_text('"""Reversal book.\n\nhypothesis: rev2 gate-direct (unconfirmed)\n"""\n',
                                       encoding="utf-8")
    (sdir / "_template.py").write_text('"""hypothesis: rev gate-direct"""\n', encoding="utf-8")     # templates ignored
    assert screen.gated(tmp_path) == {"rev2": "strategies/eq/rev2_book.py"}
    with pytest.raises(ValueError, match="written for it gate-direct"):
        screen.confirm(p2, MCFG, md=md, root=tmp_path)
    assert "rev2 (gated: strategies/eq/rev2_book.py)" in screen.status_text(tmp_path, MCFG["research"])
    assert screen.gate_direct({"gate_direct": ["a", "b"]}) == {"a": "", "b": ""} and screen.gate_direct({}) == {}


def test_strategy_status_lists_gate_direct_equity_hypotheses(md, tmp_path, monkeypatch):
    from botterter.agent import strategy_status as SS
    from botterter.equity import gate as eqgate
    from botterter.equity import screen

    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "moomoo.yaml").write_text(
        "research:\n  min_explore_t: 2.0\n  gate_direct:\n    rev: x\n    never_explored: y\n", encoding="utf-8")
    monkeypatch.setattr(eqgate, "registry", lambda: type("R", (), {"list": lambda self: []})())
    screen.explore(hyp(tmp_path, "rev", REV), MCFG, md=md, now_ms=NOW, root=tmp_path)
    text = "\n".join(SS.eq_lines(tmp_path))
    assert "`rev`：ゲート直行（人間の判断）、戦略化待ち" in text
    assert "`never_explored`：ゲート直行（人間の判断）、まだ探索していない" in text
    assert "`rev`：確認できる" not in text
