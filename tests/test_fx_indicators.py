"""fx/indicators.py (human decision 2026-12-18: FX strategies build on long-used technical methods): every indicator
is causal (its rows equal on a series cut at any point), works per symbol on wide frames with gaps, gives the textbook
values on hand-made bars, and the windowed ones are exact on the engine's LOOKBACK view; plus tick volume in FxBars
and the history, and the widened rule sweep's filters."""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from botterter.fx import indicators as ta
from botterter.fx.strategy import FxBars

H = 3_600_000


def utc(*a) -> int:
    return int(datetime(*a, tzinfo=timezone.utc).timestamp() * 1000)


def _ohlcv(n: int = 1500, seed: int = 0, start: int | None = None):
    rng = np.random.default_rng(seed)
    idx = pd.Index((start or utc(2024, 1, 1)) + np.arange(n, dtype="int64") * H)
    c = 1.1 * np.exp(np.cumsum(rng.normal(0, 0.002, n)))
    o = np.r_[1.1, c[:-1]]
    h = np.maximum(o, c) * (1 + np.abs(rng.normal(0, 0.001, n)))
    lo = np.minimum(o, c) * (1 - np.abs(rng.normal(0, 0.001, n)))
    v = rng.integers(50, 500, n).astype(float)
    return tuple(pd.Series(a, index=idx) for a in (o, h, lo, c, v))


# name -> f(open, high, low, close, volume); WINDOWED ones are exact on any window longer than their reach
CALLS = {
    "sma": lambda o, h, lo, c, v: ta.sma(c, 20), "ema": lambda o, h, lo, c, v: ta.ema(c, 20),
    "wma": lambda o, h, lo, c, v: ta.wma(c, 20), "hma": lambda o, h, lo, c, v: ta.hma(c, 20),
    "linreg_slope": lambda o, h, lo, c, v: ta.linreg_slope(c, 20), "macd": lambda o, h, lo, c, v: ta.macd(c),
    "adx": lambda o, h, lo, c, v: ta.adx(h, lo, c), "aroon": lambda o, h, lo, c, v: ta.aroon(h, lo),
    "ichimoku": lambda o, h, lo, c, v: ta.ichimoku(h, lo, c),
    "parabolic_sar": lambda o, h, lo, c, v: ta.parabolic_sar(h, lo),
    "supertrend": lambda o, h, lo, c, v: ta.supertrend(h, lo, c),
    "heikin_ashi": lambda o, h, lo, c, v: ta.heikin_ashi(o, h, lo, c),
    "rsi": lambda o, h, lo, c, v: ta.rsi(c), "stochastic": lambda o, h, lo, c, v: ta.stochastic(h, lo, c),
    "williams_r": lambda o, h, lo, c, v: ta.williams_r(h, lo, c), "cci": lambda o, h, lo, c, v: ta.cci(h, lo, c),
    "roc": lambda o, h, lo, c, v: ta.roc(c, 5), "zscore": lambda o, h, lo, c, v: ta.zscore(c),
    "true_range": lambda o, h, lo, c, v: ta.true_range(h, lo, c), "atr": lambda o, h, lo, c, v: ta.atr(h, lo, c),
    "atr_sma": lambda o, h, lo, c, v: ta.atr(h, lo, c, 14, wilder=False),
    "bollinger": lambda o, h, lo, c, v: ta.bollinger(c), "keltner": lambda o, h, lo, c, v: ta.keltner(h, lo, c),
    "donchian": lambda o, h, lo, c, v: ta.donchian(h, lo),
    "channel_breakout": lambda o, h, lo, c, v: ta.channel_breakout(h, lo, c),
    "realized_vol": lambda o, h, lo, c, v: ta.realized_vol(c),
    "vol_ratio": lambda o, h, lo, c, v: ta.vol_ratio(h, lo, c), "squeeze": lambda o, h, lo, c, v: ta.squeeze(h, lo, c),
    "volume_ratio": lambda o, h, lo, c, v: ta.volume_ratio(v), "obv": lambda o, h, lo, c, v: ta.obv(c, v),
    "mfi": lambda o, h, lo, c, v: ta.mfi(h, lo, c, v), "vwap": lambda o, h, lo, c, v: ta.vwap(h, lo, c, v),
    "swings": lambda o, h, lo, c, v: ta.swings(h, lo), "swing_break": lambda o, h, lo, c, v: ta.swing_break(h, lo, c),
    "trendlines": lambda o, h, lo, c, v: ta.trendlines(h, lo),
    "trendline_break": lambda o, h, lo, c, v: ta.trendline_break(h, lo, c),
    "triangle_break": lambda o, h, lo, c, v: ta.triangle_break(h, lo, c),
    "chart_patterns": lambda o, h, lo, c, v: ta.chart_patterns(h, lo, c),
    "pivot_points": lambda o, h, lo, c, v: ta.pivot_points(h, lo, c),
    "fibonacci": lambda o, h, lo, c, v: ta.fibonacci(h, lo),
    "round_level": lambda o, h, lo, c, v: ta.round_level(c, 0.01),
    "engulfing": lambda o, h, lo, c, v: ta.engulfing(o, h, lo, c), "pin_bar": lambda o, h, lo, c, v: ta.pin_bar(o, h, lo, c),
    "doji": lambda o, h, lo, c, v: ta.doji(o, h, lo, c), "inside_bar": lambda o, h, lo, c, v: ta.inside_bar(h, lo),
    "outside_bar": lambda o, h, lo, c, v: ta.outside_bar(h, lo),
    "inside_bar_break": lambda o, h, lo, c, v: ta.inside_bar_break(h, lo, c),
    "star": lambda o, h, lo, c, v: ta.star(o, h, lo, c),
    "three_soldiers": lambda o, h, lo, c, v: ta.three_soldiers(o, h, lo, c),
    "divergence": lambda o, h, lo, c, v: ta.divergence(h, lo, ta.rsi(c)),
    "session_range": lambda o, h, lo, c, v: ta.session_range(h, lo, "tokyo"),
    "spread_zscore": lambda o, h, lo, c, v: ta.spread_zscore(c, h, 60),
    "rolling_corr": lambda o, h, lo, c, v: ta.rolling_corr(c, h, 60),
    "crossover": lambda o, h, lo, c, v: ta.crossover(ta.sma(c, 10), ta.sma(c, 50)),
    "crossover_level": lambda o, h, lo, c, v: ta.crossover(ta.rsi(c), 70),
    "bars_since": lambda o, h, lo, c, v: ta.bars_since(ta.engulfing(o, h, lo, c) != 0),
    "hold": lambda o, h, lo, c, v: ta.hold(ta.engulfing(o, h, lo, c), 5),
}
RECURSIVE = {"ema", "macd", "adx", "parabolic_sar", "supertrend", "heikin_ashi", "rsi", "atr", "keltner", "vol_ratio",
             "squeeze", "obv", "divergence", "crossover_level", "hma"}


def _flat(x) -> np.ndarray:
    if isinstance(x, tuple):
        return np.column_stack([np.asarray(a, dtype=float).reshape(len(a), -1) for a in x])
    return np.asarray(x, dtype=float).reshape(len(x), -1)


@pytest.mark.parametrize("name", sorted(CALLS))
def test_every_indicator_is_causal(name):
    data = _ohlcv()
    full = _flat(CALLS[name](*data))
    assert np.isfinite(full).any(), "the indicator never produced a value"
    for cut in (60, 333, 1000, len(data[0]) - 1):
        part = _flat(CALLS[name](*(s.iloc[:cut] for s in data)))
        assert np.allclose(part, full[:cut], rtol=0, atol=1e-12, equal_nan=True), f"{name}: rows change at {cut}"


@pytest.mark.parametrize("name", sorted(set(CALLS) - RECURSIVE))
def test_windowed_indicators_are_exact_on_the_engines_lookback_view(name):
    data = _ohlcv()
    full = _flat(CALLS[name](*data))[-1]
    if name in ("bars_since", "obv"):
        return                                                  # counts from the window start by definition
    part = _flat(CALLS[name](*(s.iloc[-400:] for s in data)))[-1]
    assert np.allclose(part, full, rtol=1e-9, atol=1e-9, equal_nan=True), name


@pytest.mark.parametrize("name", ["ema", "macd", "adx", "parabolic_sar", "supertrend", "heikin_ashi", "rsi", "atr",
                                  "keltner"])
def test_recursive_indicators_forget_the_start_within_a_few_hundred_bars(name):
    data = _ohlcv()
    full = _flat(CALLS[name](*data))[-1]
    part = _flat(CALLS[name](*(s.iloc[-500:] for s in data)))[-1]
    assert np.allclose(part, full, rtol=0, atol=1e-6, equal_nan=True), name


def test_wide_frames_are_computed_per_symbol_on_their_own_bars():
    _, h, lo, c, _ = _ohlcv(400)
    wide = pd.DataFrame({"EURUSD": c, "US500": c * 4000})
    wide.iloc[100:130, 1] = np.nan                       # the index CFD has no bars in those hours
    r = ta.rsi(wide, 14)
    own = ta.rsi(wide["US500"].dropna(), 14)
    assert r["US500"].iloc[100:130].isna().all()
    assert np.allclose(r["US500"].dropna(), own.dropna()) and r["EURUSD"].equals(ta.rsi(c, 14).rename("EURUSD"))
    m = ta.macd(wide)
    assert isinstance(m, ta.MACD) and list(m.hist.columns) == ["EURUSD", "US500"]
    e = ta.atr(pd.DataFrame(index=c.index), pd.DataFrame(index=c.index), pd.DataFrame(index=c.index))
    assert e.shape == (len(c), 0)
    assert ta.atr(high=h, low=lo, close=c, n=5).equals(ta.atr(h, lo, c, 5))   # keywords work too
    with pytest.raises(TypeError):
        ta.sma(np.arange(5.0), 2)


# ------------------------------------------------------------------ textbook values on hand-made bars
def _bars(rows):
    """rows of (open, high, low, close) -> four Series on an hourly index."""
    a = np.asarray(rows, dtype=float)
    idx = pd.Index(utc(2024, 1, 1) + np.arange(len(a), dtype="int64") * H)
    return tuple(pd.Series(a[:, i], index=idx) for i in range(4))


def test_averages_oscillators_and_ranges_give_textbook_values():
    idx = pd.Index(np.arange(60, dtype="int64") * H)
    ramp = pd.Series(np.arange(60, dtype=float) + 100, index=idx)
    assert ta.sma(ramp, 5).iloc[-1] == pytest.approx(157.0)
    assert ta.wma(ramp, 3).iloc[-1] == pytest.approx((159 * 3 + 158 * 2 + 157) / 6)
    assert ta.linreg_slope(ramp, 10).iloc[-1] == pytest.approx(1.0)
    assert ta.rsi(ramp, 14).iloc[-1] == pytest.approx(100.0)
    alt = pd.Series(100 + np.tile([0.0, 1.0], 30), index=idx)
    assert ta.rsi(alt, 14).iloc[-1] == pytest.approx(50.0, abs=3)
    long_ramp = pd.Series(np.arange(400, dtype=float), index=pd.Index(np.arange(400, dtype="int64") * H))
    m = ta.macd(long_ramp)                     # slope 1: the EMAs lag by (n - 1) / 2 bars -> 12.5 - 5.5 = 7
    assert m.macd.iloc[-1] == pytest.approx(7.0, abs=1e-6) and m.hist.iloc[-1] == pytest.approx(0.0, abs=1e-6)
    assert ta.roc(ramp, 1).iloc[-1] == pytest.approx(159 / 158 - 1)
    h, lo, c = ramp + 1, ramp - 1, ramp                                      # every bar: range 2, gap 0
    assert ta.true_range(h, lo, c).iloc[-1] == pytest.approx(2.0)
    assert ta.atr(h, lo, c, 14).iloc[-1] == pytest.approx(2.0)
    assert ta.stochastic(h, lo, c, 14, 3, 1).k.iloc[-1] == pytest.approx(100 * 14 / 15)    # (159 - 145) / (160 - 145)
    assert ta.williams_r(h, lo, c, 14).iloc[-1] == pytest.approx(-100 / 15)
    a = ta.adx(h, lo, c, 14)
    assert a.plus_di.iloc[-1] > 40 and a.minus_di.iloc[-1] == pytest.approx(0.0) and a.adx.iloc[-1] > 90
    assert ta.aroon(h, lo, 25).up.iloc[-1] == 100.0 and ta.aroon(h, lo, 25).down.iloc[-1] == 0.0
    bb = ta.bollinger(pd.Series([1.0] * 19 + [2.0], index=idx[:20]), 20)
    assert bb.mid.iloc[-1] == pytest.approx(1.05) and bb.z.iloc[-1] == pytest.approx(0.95 / np.sqrt(0.0475))
    dc = ta.donchian(h, lo, 10)
    assert dc.upper.iloc[-1] == 160 and dc.lower.iloc[-1] == 149
    assert ta.channel_breakout(h, lo, h, 10).iloc[-1] == 1.0                 # a close above the previous 10 highs
    assert ta.channel_breakout(h, lo, c, 10).iloc[-1] == 0.0                 # 159 is not above 159
    ich = ta.ichimoku(h, lo, c)
    assert ich.span_a.iloc[-1] == pytest.approx(ich.span_a_ahead.iloc[-27])
    assert ich.chikou.iloc[-1] == pytest.approx(26.0)
    sar = ta.parabolic_sar(h, lo)
    st = ta.supertrend(h, lo, c, 10, 3.0)
    assert sar.direction.iloc[-1] == 1 and sar.line.iloc[-1] < lo.iloc[-1] and st.direction.iloc[-1] == 1
    down = (ramp[::-1].set_axis(idx), ramp[::-1].set_axis(idx) + 1, ramp[::-1].set_axis(idx) - 1)
    assert ta.parabolic_sar(down[1], down[2]).direction.iloc[-1] == -1
    assert ta.supertrend(down[1], down[2], down[0]).direction.iloc[-1] == -1
    ha = ta.heikin_ashi(*_bars([(1, 3, 0, 2), (2, 4, 1, 3)]))
    assert ha.open.tolist() == [1.5, 1.5] and ha.close.tolist() == [1.5, 2.5] and ha.high.iloc[1] == 4.0
    assert ta.round_level(pd.Series([1.0951, 1.1049]), 0.01).round(4).tolist() == [-0.49, 0.49]
    pp = ta.pivot_points(*_bars([(0, 12, 8, 10)])[1:])
    assert (pp.p.iloc[0], pp.r1.iloc[0], pp.s1.iloc[0]) == (10, 12, 8)


def test_candlestick_patterns():
    o, h, lo, c = _bars([(10, 10.2, 9.4, 9.5), (9.4, 10.4, 9.3, 10.3)])      # bearish, then a bullish engulf
    assert ta.engulfing(o, h, lo, c).tolist() == [0.0, 1.0]
    o, h, lo, c = _bars([(10.0, 10.05, 9.0, 10.02), (10.0, 11.0, 9.98, 9.99), (10, 10.5, 9.5, 10.3)])
    assert ta.pin_bar(o, h, lo, c).tolist() == [1.0, -1.0, 0.0]                # hammer, shooting star, neither
    assert ta.doji(*_bars([(10, 10.5, 9.5, 10.02), (10, 10.5, 9.5, 10.3)])).tolist() == [1.0, 0.0]
    o, h, lo, c = _bars([(10, 11, 9, 10.5), (10.5, 10.8, 9.5, 10.2), (10.2, 11.2, 10.1, 11.1)])
    assert ta.inside_bar(h, lo).tolist() == [0.0, 1.0, 0.0] and ta.inside_bar_break(h, lo, c).tolist()[-1] == 1.0
    assert ta.outside_bar(*_bars([(1, 2, 1, 1.5), (1, 3, 0.5, 2)])[1:3]).tolist() == [0.0, 1.0]
    morning = [(11, 11.1, 9.9, 10.0), (9.9, 10.0, 9.7, 9.85), (9.9, 10.8, 9.85, 10.7)]
    assert ta.star(*_bars(morning)).tolist() == [0.0, 0.0, 1.0]
    soldiers = [(10, 10.6, 9.95, 10.5), (10.45, 11.1, 10.4, 11.0), (10.95, 11.6, 10.9, 11.5)]
    assert ta.three_soldiers(*_bars(soldiers)).tolist() == [0.0, 0.0, 1.0]
    crows = [(11.5, 11.55, 10.9, 10.95), (11.0, 11.05, 10.4, 10.45), (10.5, 10.55, 9.9, 9.95)]
    assert ta.three_soldiers(*_bars(crows)).tolist() == [0.0, 0.0, -1.0]


def _path(points: list[float]):
    c = pd.Series(np.asarray(points, dtype=float), index=pd.Index(np.arange(len(points)) * H, dtype="int64"))
    return c + 0.002, c - 0.002, c


def test_head_and_shoulders_fires_only_at_the_neckline_break():
    # left shoulder 1.10, head 1.13, right shoulder 1.10 (k = 5 bars around each), neckline 1.05, then a break
    path = ([1.00, 1.03, 1.06, 1.08, 1.09, 1.10, 1.09, 1.08, 1.06, 1.05, 1.06, 1.08, 1.10, 1.12, 1.13, 1.12, 1.10,
             1.08, 1.06, 1.05, 1.06, 1.07, 1.08, 1.09, 1.10, 1.09, 1.08, 1.07, 1.06, 1.06, 1.06, 1.04, 1.02, 1.00]
            + [1.00] * 20)
    h, lo, c = _path(path)
    hs = ta.chart_patterns(h, lo, c, k=5, tol_atr=1.0).head_shoulders
    fired = np.flatnonzero(hs.to_numpy())
    assert len(fired) == 1 and hs.iloc[fired[0]] == -1.0 and c.iloc[fired[0]] < 1.05 - 0.002
    assert fired[0] >= 24 + 5                                # not before the right shoulder is confirmed
    early = ta.chart_patterns(h.iloc[:31], lo.iloc[:31], c.iloc[:31], k=5, tol_atr=1.0).head_shoulders
    assert not early.any()                                   # cut before the break: nothing yet


def test_swings_lines_and_breaks_wait_for_confirmation():
    # lower highs (1.10, 1.08) and higher lows (1.00, 1.02): a triangle, then a close through the upper line
    zig = [1.00, 1.05, 1.10, 1.05, 1.00, 1.01, 1.02, 1.05, 1.08, 1.06, 1.04, 1.03, 1.02, 1.04, 1.06, 1.08, 1.10, 1.12]
    h, lo, c = _path(zig)
    sw = ta.swings(h, lo, k=2)
    assert np.isnan(sw.last_high.iloc[3]) and sw.last_high.iloc[4] == pytest.approx(1.102)   # high at 2, known at 4
    assert sw.prev_high.iloc[10] == pytest.approx(1.102) and sw.last_high.iloc[10] == pytest.approx(1.082)
    assert sw.high_age.iloc[10] == 2
    tl = ta.trendlines(h, lo, k=2)
    assert tl.upper_slope.iloc[12] == pytest.approx(-0.02 / 6) and tl.lower_slope.iloc[14] == pytest.approx(0.02 / 8)
    tri = ta.triangle_break(h, lo, c, k=2)
    fired = np.flatnonzero(tri.to_numpy())
    assert len(fired) == 1 and tri.iloc[fired[0]] == 1.0 and fired[0] >= 13
    assert ta.trendline_break(h, lo, c, k=2).iloc[fired[0]] == 1.0           # a falling resistance broken
    sb = ta.swing_break(h, lo, c, k=2)
    assert np.flatnonzero(sb.to_numpy()).tolist() == [16]                  # 1.10 closes above the swing high 1.082
    fib = ta.fibonacci(h, lo, k=2)                                         # the leg from 1.102 down to 0.998
    assert fib.leg.iloc[6] == -1.0 and fib.r500.iloc[6] == pytest.approx(1.05) and fib.leg.iloc[10] == 1.0


def test_divergence_fires_at_the_second_swing_confirmation():
    idx = pd.Index(np.arange(20) * H, dtype="int64")
    price = pd.Series([1, 2, 3, 2, 1, 1, 2, 3, 4, 3, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1], index=idx, dtype=float)
    osc = pd.Series([0, 5, 9, 5, 0, 0, 3, 5, 7, 5, 3, 0, 0, 0, 0, 0, 0, 0, 0, 0], index=idx, dtype=float)
    d = ta.divergence(price, price, osc, k=2)                 # higher high 4 > 3, lower oscillator 7 < 9
    assert d.iloc[10] == -1.0 and (d.drop(d.index[10]) == 0).all()


def test_sessions_fixes_and_calendar_follow_each_citys_clock():
    winter = pd.Index([utc(2024, 1, 15, hh) for hh in range(24)], dtype="int64")
    summer = pd.Index([utc(2024, 7, 15, hh) for hh in range(24)], dtype="int64")
    assert np.flatnonzero(ta.session(winter, "H1", "london").to_numpy()).tolist() == list(range(8, 17))
    assert np.flatnonzero(ta.session(summer, "H1", "london").to_numpy()).tolist() == list(range(7, 16))
    assert np.flatnonzero(ta.session(winter, "H1", "tokyo").to_numpy()).tolist() == list(range(0, 9))
    assert np.flatnonzero(ta.session(winter, "H1", "london", ahead=1).to_numpy()).tolist() == list(range(7, 16))
    assert np.flatnonzero(ta.fix_bar(winter, "H1", "tokyo").to_numpy()).tolist() == [0]         # 9:55 JST
    assert np.flatnonzero(ta.fix_bar(winter, "H1", "london").to_numpy()).tolist() == [16]
    assert np.flatnonzero(ta.fix_bar(summer, "H1", "london").to_numpy()).tolist() == [15]
    assert ta.fix_bar(pd.Index([utc(2024, 1, 14, 22)]), "D1", "london").tolist() == [1.0]      # a D1 bar holds it
    # D1 bars open at 17:00 New York; Friday's next bar is Monday's; the month's last trading day
    d1 = pd.Index([utc(2024, 1, 25, 22), utc(2024, 1, 28, 22), utc(2024, 1, 30, 22), utc(2024, 7, 25, 21)])
    assert ta.weekday(d1, "D1").tolist() == [4.0, 0.0, 2.0, 4.0]
    assert ta.weekday(d1[:1], "D1", ahead=1).tolist() == [0.0]
    assert ta.days_to_month_end(d1, "D1").tolist() == [3.0, 2.0, 0.0, 3.0]          # Fri 26th: 29, 30, 31 left
    # the Tokyo range is known only after the session, then kept
    idx = pd.Index([utc(2024, 1, 14, 22) + i * H for i in range(16)], dtype="int64")      # 07:00 .. 22:00 JST
    hi = pd.Series(np.arange(16, dtype=float) + 1, index=idx)
    rg = ta.session_range(hi, hi - 0.5, "tokyo")
    pos = list(idx).index(utc(2024, 1, 15, 9))               # the first bar after 00:00 .. 08:00 UTC
    assert rg.high.iloc[:pos].isna().all() and rg.high.iloc[pos] == hi.iloc[pos - 1]
    assert rg.low.iloc[pos] == hi.iloc[2] - 0.5 and rg.high.iloc[-1] == hi.iloc[pos - 1]


def test_cross_symbol_tools():
    c = _ohlcv(300, seed=4)[3]
    close = pd.DataFrame({"EURUSD": c, "USDJPY": 150 / c, "EURJPY": pd.Series(150.0, index=c.index),
                          "XAUUSD": c * 1800})
    st = ta.currency_strength(close, 20)
    assert list(st.columns) == ["EUR", "JPY", "USD"]
    r = np.log(c / c.shift(20))
    assert np.allclose(st["USD"].dropna(), -r.dropna()) and np.allclose(st["EUR"].dropna(), r.dropna() / 2)
    sp = ta.strength_spread(close, 20)
    assert sp["XAUUSD"].isna().all() and np.allclose(sp["EURUSD"].dropna(), 1.5 * r.dropna())
    rng = np.random.default_rng(1)
    b = pd.Series(np.exp(np.cumsum(rng.normal(0, 0.01, 500))), index=pd.Index(np.arange(500) * H, dtype="int64"))
    a = b ** 1.5 * np.exp(rng.normal(0, 0.001, 500))
    z = ta.spread_zscore(a, b, 100)
    assert z.beta.iloc[-1] == pytest.approx(1.5, abs=0.05) and abs(z.z.iloc[-1]) < 4
    assert ta.rolling_corr(close[["EURUSD", "XAUUSD"]], c, 50).iloc[-1].round(6).tolist() == [1.0, 1.0]


def test_signal_helpers():
    s = pd.Series([0, 1, 2, 3, 2, 1, 0, 1.0])
    assert ta.crossover(s, 1.5).tolist() == [0, 0, 1, 0, 0, -1, 0, 0]
    since = ta.bars_since(s >= 3)
    assert since.iloc[:3].isna().all() and since.iloc[3:].tolist() == [0, 1, 2, 3, 4]
    ev = pd.Series([0, 1, 0, 0, 0, -1, 0, 0.0])
    assert ta.hold(ev, 3).tolist() == [0, 1, 1, 1, 0, -1, -1, -1]


# ------------------------------------------------------------------ tick volume in bars and history
def test_bars_carry_volume_and_cut_it_like_prices(tmp_path):
    rows = {"EURUSD": pd.DataFrame({"ts": np.arange(5) * H, "open": 1.0, "high": 1.1, "low": 0.9, "close": 1.0,
                                    "spread_price": 1e-4, "volume": [1.0, 2, 3, 4, 5]}),
            "USDJPY": pd.DataFrame({"ts": np.arange(5) * H, "open": 150.0, "high": 151, "low": 149, "close": 150,
                                    "spread_price": 0.01})}
    b = FxBars.from_rows("H1", rows)
    assert b.volume["EURUSD"].tolist() == [1, 2, 3, 4, 5] and b.volume["USDJPY"].isna().all()
    assert b.asof(2 * H, n=2).volume["EURUSD"].tolist() == [2, 3]
    old = FxBars.from_rows("H1", {"EURUSD": rows["EURUSD"].drop(columns="volume")})
    assert old.volume.empty and old.asof(2 * H).volume.empty
    assert ta.volume_ratio(old.volume).empty


def test_history_sums_dukascopy_volume_into_each_bar(tmp_path):
    from botterter.fx.history import FxHistory
    from botterter.fx.settings import load_fx_settings

    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "fx.yaml").write_text(
        "bridges:\n  b1: {terminal: 'C:/MT5/b1/terminal64.exe', port: 18901}\nserver_time: ny_close\n"
        "engine: {bridge: b1}\ndukascopy: {instruments: {EURUSD: 100000}}\n", encoding="utf-8")
    cfg = load_fx_settings(tmp_path)
    ms = np.arange(utc(2024, 1, 8), utc(2024, 1, 13), H, dtype="int64")      # Mon 00:00 .. Fri 23:00 UTC
    df = pd.DataFrame({"ts": ms, "bid_open": 1.1, "bid_high": 1.11, "bid_low": 1.09, "bid_close": 1.1,
                       "ask_open": 1.1001, "ask_high": 1.1101, "ask_low": 1.0901, "ask_close": 1.1001,
                       "volume": 2.0})
    p = tmp_path / "data" / "fx_duka" / "tf=H1" / "symbol=EURUSD" / "2024-01.parquet"
    p.parent.mkdir(parents=True)
    df.to_parquet(p, index=False)
    hist = FxHistory.load(cfg, tmp_path / "data", respect_cutoff=False)
    assert (hist.symbol_bars("EURUSD", "H1")["volume"] == 2.0).all()
    d1 = hist.symbol_bars("EURUSD", "D1")
    assert (d1["volume"].iloc[1:] == 48.0).all()                              # 24 hours x 2
    assert hist.bars("H4", ["EURUSD"]).volume["EURUSD"].iloc[1] == 8.0


# ------------------------------------------------------------------ the widened sweep
def test_sweep_rules_cover_the_classic_families_and_filters_keep_only_their_side():
    from botterter.fx.sweep import FILTERS, apply_filter, rules, time_rules

    o, h, lo, c, v = _ohlcv(2000, seed=2)
    d = pd.DataFrame({"open": o, "high": h, "low": lo, "close": c, "volume": v})
    r = rules(d, "H1")
    assert len(r) == 36
    for name in ("macd_12_26_9", "ichimoku", "parabolic_sar", "supertrend_10_3", "stoch_14_contra", "cci_20_contra",
                 "squeeze_breakout", "tokyo_range_break_london", "triangle_break", "trendline_break", "swing_break",
                 "rsi_divergence", "engulfing", "pin_bar", "star", "three_soldiers", "inside_bar_break",
                 "volume_breakout_20", "obv_20", "head_shoulders", "double_top_bottom", "range_breakout_20"):
        assert name in r, name
    assert all(s.index.equals(d.index) and np.nanmax(np.abs(s.to_numpy())) <= 1 for s in r.values())
    assert "volume_breakout_20" not in rules(d.assign(volume=0.0), "H1")     # no volume: no volume rules
    assert "tokyo_range_break_london" not in rules(d, "H4")
    t = time_rules(d, "H1")
    assert len(t) == 24 and all(s.sum() > 0 for s in t.values())
    sig = np.array([1.0, -1.0, 0.5, -0.5, 1.0, np.nan])
    trend = np.array([1.0, 1.0, -1.0, -1.0, np.nan, 1.0])
    vr = np.array([1.2, 0.8, 1.0, np.nan, 2.0, 1.0])
    assert apply_filter(sig, "htf", trend, vr).tolist()[:5] == [1.0, 0.0, 0.0, -0.5, 0.0]
    assert apply_filter(sig, "high_vol", trend, vr).tolist()[:5] == [1.0, 0.0, 0.0, 0.0, 1.0]
    assert apply_filter(sig, "low_vol", trend, vr).tolist()[:5] == [0.0, -1.0, 0.5, 0.0, 0.0]
    assert apply_filter(sig, "-", trend, vr) is sig and FILTERS[0] == "-"
    with pytest.raises(ValueError):
        apply_filter(sig, "moon", trend, vr)


def test_event_samples_do_not_overlap():
    from botterter.fx.sweep import _cell, _spaced

    assert _spaced(np.array([0, 1, 2, 5, 6, 12]), 5).tolist() == [0, 5, 12]
    n = 4000
    sig = np.zeros(n)
    sig[::7] = 1.0                                           # an event every 7 bars
    fwd = np.random.default_rng(0).normal(0, 1e-3, n)
    r = _cell(sig, fwd, 24, np.full(n, 2020), 0.0)
    assert r["n"] == len(range(0, n, 28))                    # every 4th event: windows of 24 bars do not overlap
