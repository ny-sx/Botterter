"""Technical indicators for FX strategies and the FX rule sweep (human decision 2026-12-18: FX research builds on
long-used technical methods, and the AI's part is combining them: higher-timeframe direction, market regime, several
confirmations, the same rule across instruments; few leads is fine).

    from botterter.fx import indicators as ta
    rsi = ta.rsi(bars.close, 14)                       # wide in -> wide out (one column per symbol)
    m = ta.macd(bars.close)                            # m.macd, m.signal, m.hist
    d1 = bars.tf_bars("D1")
    up = bars.align(ta.supertrend(d1.high, d1.low, d1.close).direction, "D1") > 0

Rules every function keeps (tests/test_fx_indicators.py checks each one):
- Causal: the value at row t uses rows <= t only. A signal fires at the close of its bar; the engine trades it then.
- Inputs are pandas Series or FxBars' wide DataFrames (index = bar open time, a column per symbol); the output has the
  input's shape (several outputs come as a named tuple of them). Each symbol is computed on its own bars: rows where
  it has no bar (NaN, e.g. an index CFD's closed hours on a union index) are skipped and come back NaN. Weights that
  are NaN mean 0 to the engine: forward-fill them yourself when symbols with different trading hours share a book.
- Signals are +1 (long) / -1 (short) / 0 (none) and fire on the bar of the event; `hold(sig, n)` keeps one n bars.
- Recursive indicators (ema, macd, rsi, atr, adx, keltner, parabolic_sar, supertrend, heikin_ashi, obv) depend a
  little on where the data starts. The FX gate's LOOKBACK check recomputes the last row from LOOKBACK bars only:
  give them >= 10x their longest period (SAR / supertrend / Heikin-ashi: a few hundred bars), and use obv only through
  differences or against its own average.
- Time functions take the bar index and its timeframe; `ahead=1` gives the next bar's value (its time is known in
  advance: hold a position DURING a session, a fix or a weekday). Sessions and fixes follow each city's DST.
- Volume is tick volume (FxBars.volume): XM's ticks per bar live, Dukascopy's volume in history. Use it only relative
  to its own average (volume_ratio, obv, mfi, vwap); it is empty / NaN when no source has it.
"""
from __future__ import annotations

import functools
import inspect
from typing import NamedTuple

import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from .settings import TIMEFRAMES_S
from .symbols import fx_pair

NAN = float("nan")


class MACD(NamedTuple):
    macd: pd.Series | pd.DataFrame
    signal: pd.Series | pd.DataFrame
    hist: pd.Series | pd.DataFrame


class Stoch(NamedTuple):
    k: pd.Series | pd.DataFrame
    d: pd.Series | pd.DataFrame


class ADX(NamedTuple):
    adx: pd.Series | pd.DataFrame
    plus_di: pd.Series | pd.DataFrame
    minus_di: pd.Series | pd.DataFrame


class Aroon(NamedTuple):
    up: pd.Series | pd.DataFrame
    down: pd.Series | pd.DataFrame


class Bands(NamedTuple):
    mid: pd.Series | pd.DataFrame
    upper: pd.Series | pd.DataFrame
    lower: pd.Series | pd.DataFrame


class Bollinger(NamedTuple):
    mid: pd.Series | pd.DataFrame
    upper: pd.Series | pd.DataFrame
    lower: pd.Series | pd.DataFrame
    z: pd.Series | pd.DataFrame        # (close - mid) / standard deviation
    width: pd.Series | pd.DataFrame    # (upper - lower) / mid


class Ichimoku(NamedTuple):
    tenkan: pd.Series | pd.DataFrame
    kijun: pd.Series | pd.DataFrame
    span_a: pd.Series | pd.DataFrame        # the cloud AT bar t (computed `kijun` bars earlier, as charted)
    span_b: pd.Series | pd.DataFrame
    chikou: pd.Series | pd.DataFrame        # close - close `kijun` bars ago (the lagging line vs the price then)
    span_a_ahead: pd.Series | pd.DataFrame  # the cloud charted `kijun` bars ahead (known now)
    span_b_ahead: pd.Series | pd.DataFrame


class Trend(NamedTuple):
    line: pd.Series | pd.DataFrame          # the stop / trailing line
    direction: pd.Series | pd.DataFrame     # +1 up, -1 down


class HeikinAshi(NamedTuple):
    open: pd.Series | pd.DataFrame
    high: pd.Series | pd.DataFrame
    low: pd.Series | pd.DataFrame
    close: pd.Series | pd.DataFrame


class Swings(NamedTuple):
    last_high: pd.Series | pd.DataFrame     # price of the newest confirmed swing high (k bars after it)
    prev_high: pd.Series | pd.DataFrame     # the one before
    last_low: pd.Series | pd.DataFrame
    prev_low: pd.Series | pd.DataFrame
    high_age: pd.Series | pd.DataFrame      # bars since the newest swing high's bar
    low_age: pd.Series | pd.DataFrame


class Trendlines(NamedTuple):
    upper: pd.Series | pd.DataFrame         # line through the last two confirmed swing highs, at bar t
    lower: pd.Series | pd.DataFrame         # through the last two swing lows
    upper_slope: pd.Series | pd.DataFrame   # price per bar
    lower_slope: pd.Series | pd.DataFrame
    upper_age: pd.Series | pd.DataFrame     # bars since the newer pivot of the line
    lower_age: pd.Series | pd.DataFrame


class Patterns(NamedTuple):
    head_shoulders: pd.Series | pd.DataFrame
    double: pd.Series | pd.DataFrame


class Range(NamedTuple):
    high: pd.Series | pd.DataFrame
    low: pd.Series | pd.DataFrame


class Pivots(NamedTuple):
    p: pd.Series | pd.DataFrame
    r1: pd.Series | pd.DataFrame
    s1: pd.Series | pd.DataFrame
    r2: pd.Series | pd.DataFrame
    s2: pd.Series | pd.DataFrame


class Fibonacci(NamedTuple):
    r382: pd.Series | pd.DataFrame
    r500: pd.Series | pd.DataFrame
    r618: pd.Series | pd.DataFrame
    leg: pd.Series | pd.DataFrame           # +1: the last leg went up (levels below the high), -1: down


class SpreadZ(NamedTuple):
    z: pd.Series | pd.DataFrame
    beta: pd.Series | pd.DataFrame


# ------------------------------------------------------------------ plumbing: one symbol at a time, on its own bars
def _col(x, c, idx):
    if isinstance(x, pd.DataFrame):
        return x[c] if c in x.columns else pd.Series(NAN, index=idx)
    return x


def _apply(kernel, inputs: list, kw: dict):
    first = inputs[0]
    if isinstance(first, pd.DataFrame):
        idx, cols = first.index, list(first.columns)
        if not cols:
            probe = _apply(kernel, [pd.Series(dtype=float) for _ in inputs], kw)
            if isinstance(probe, tuple):
                return type(probe)(*(pd.DataFrame(index=idx, dtype=float) for _ in probe))
            return pd.DataFrame(index=idx, dtype=float)
        res = {c: _apply(kernel, [_col(x, c, idx) for x in inputs], kw) for c in cols}
        sample = res[cols[0]]
        if isinstance(sample, tuple):
            return type(sample)(*(pd.DataFrame({c: res[c][i] for c in cols}, index=idx)
                                  for i in range(len(sample))))
        return pd.DataFrame(res, index=idx)
    if not isinstance(first, pd.Series):
        raise TypeError("indicators take pandas Series or DataFrames (e.g. bars.close)")
    idx = first.index
    xs = [(x if x.index.equals(idx) else x.reindex(idx)).astype(float) for x in inputs]
    ok = np.ones(len(idx), dtype=bool)
    for x in xs:
        ok &= x.notna().to_numpy()
    if ok.all():
        return kernel(*xs, **kw)
    out = kernel(*(x[ok] for x in xs), **kw)
    if isinstance(out, tuple):
        return type(out)(*(o.reindex(idx) for o in out))
    return out.reindex(idx)


def _per_symbol(n_inputs: int):
    """The first n_inputs parameters are price / volume series: the kernel sees each symbol's bars without gaps."""
    def deco(kernel):
        sig = inspect.signature(kernel)
        names = list(sig.parameters)[:n_inputs]

        @functools.wraps(kernel)
        def run(*args, **kwargs):
            b = sig.bind(*args, **kwargs)
            b.apply_defaults()
            inputs = [b.arguments[n] for n in names]
            rest = {k: v for k, v in b.arguments.items() if k not in names}
            return _apply(kernel, inputs, rest)
        return run
    return deco


def _arr(s: pd.Series) -> np.ndarray:
    return s.to_numpy(dtype=float)


def _lag(a: np.ndarray, k: int = 1) -> np.ndarray:
    out = np.full(len(a), NAN)
    if k < len(a):
        out[k:] = a[:len(a) - k]
    return out


def _signal(index: pd.Index, up: np.ndarray, down: np.ndarray) -> pd.Series:
    return pd.Series(np.where(up, 1.0, np.where(down, -1.0, 0.0)), index=index)


def _wilder(x: pd.Series, n: int) -> pd.Series:
    return x.ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean()


# ------------------------------------------------------------------ moving averages and trend
@_per_symbol(1)
def sma(x, n: int = 20):
    """Simple moving average of the last n bars."""
    return x.rolling(n, min_periods=n).mean()


@_per_symbol(1)
def ema(x, n: int = 20):
    """Exponential moving average (span n, alpha 2 / (n + 1)); recursive."""
    return x.ewm(span=n, adjust=False, min_periods=n).mean()


@_per_symbol(1)
def wma(x, n: int = 20):
    """Linearly weighted moving average (weight n on the newest bar, 1 on the oldest)."""
    v = _arr(x)
    out = np.full(len(v), NAN)
    if len(v) >= n:
        w = np.arange(n, 0, -1, dtype=float)
        out[n - 1:] = np.convolve(v, w)[n - 1:len(v)] / w.sum()
    return pd.Series(out, index=x.index)


@_per_symbol(1)
def hma(x, n: int = 20):
    """Hull moving average: wma(2 wma(n/2) - wma(n), sqrt(n)); less lag than an SMA of the same length."""
    raw = 2 * wma(x, max(n // 2, 1)) - wma(x, n)
    return wma(raw, max(int(round(np.sqrt(n))), 1))


@_per_symbol(1)
def linreg_slope(x, n: int = 20):
    """Slope of the least-squares line through the last n values, in units of x per bar."""
    v = _arr(x)
    out = np.full(len(v), NAN)
    if len(v) >= n and n >= 2:
        w = (n - 1) / 2 - np.arange(n, dtype=float)            # newest first
        out[n - 1:] = np.convolve(v, w)[n - 1:len(v)] / float((w ** 2).sum())
    return pd.Series(out, index=x.index)


@_per_symbol(1)
def macd(close, fast: int = 12, slow: int = 26, signal: int = 9) -> MACD:
    """MACD = ema(fast) - ema(slow); signal = ema(MACD, signal); hist = MACD - signal."""
    m = ema(close, fast) - ema(close, slow)
    s = ema(m, signal)
    return MACD(m, s, m - s)


@_per_symbol(3)
def adx(high, low, close, n: int = 14) -> ADX:
    """Wilder's ADX with +DI / -DI (trend strength: ADX > 25 is the usual 'trending' line)."""
    up, dn = high.diff(), -low.diff()
    pdm = up.where((up > dn) & (up > 0), 0.0)
    mdm = dn.where((dn > up) & (dn > 0), 0.0)
    a = _wilder(true_range(high, low, close), n)
    a = a.where(a > 0)
    pdi, mdi = 100 * _wilder(pdm, n) / a, 100 * _wilder(mdm, n) / a
    tot = pdi + mdi
    dx = 100 * (pdi - mdi).abs() / tot.where(tot > 0)
    return ADX(_wilder(dx, n), pdi, mdi)


@_per_symbol(2)
def aroon(high, low, n: int = 25) -> Aroon:
    """Aroon up / down: 100 x (n - bars since the n-bar high / low) / n."""
    h, lo = _arr(high), _arr(low)
    up, dn = np.full(len(h), NAN), np.full(len(h), NAN)
    if len(h) > n:
        up[n:] = 100 * (n - np.argmax(sliding_window_view(h, n + 1)[:, ::-1], axis=1)) / n
        dn[n:] = 100 * (n - np.argmin(sliding_window_view(lo, n + 1)[:, ::-1], axis=1)) / n
    return Aroon(pd.Series(up, index=high.index), pd.Series(dn, index=high.index))


@_per_symbol(3)
def ichimoku(high, low, close, tenkan: int = 9, kijun: int = 26, senkou: int = 52) -> Ichimoku:
    """Ichimoku kinko hyo, causal: the cloud at bar t is the one charted at t (computed `kijun` bars earlier); the
    lagging span becomes close - close `kijun` bars ago (the chart compares today's close with the price back then)."""
    def mid(n):
        return (high.rolling(n, min_periods=n).max() + low.rolling(n, min_periods=n).min()) / 2
    t, k = mid(tenkan), mid(kijun)
    a, b = (t + k) / 2, mid(senkou)
    return Ichimoku(t, k, a.shift(kijun), b.shift(kijun), close - close.shift(kijun), a, b)


@_per_symbol(2)
def parabolic_sar(high, low, step: float = 0.02, max_step: float = 0.2) -> Trend:
    """Wilder's parabolic SAR: the stop line and the direction after bar t (a bar whose low / high reaches the SAR
    flips it); recursive."""
    h, lo = high.to_numpy(dtype=float).tolist(), low.to_numpy(dtype=float).tolist()
    n = len(h)
    sar, d = [NAN] * n, [NAN] * n
    if n >= 2:
        up, s, ep, af = True, lo[0], h[0], step
        for i in range(1, n):
            s = s + af * (ep - s)
            if up:
                s = min(s, lo[i - 1], lo[i - 2] if i >= 2 else lo[i - 1])
                if lo[i] < s:
                    up, s, ep, af = False, ep, lo[i], step
                elif h[i] > ep:
                    ep, af = h[i], min(af + step, max_step)
            else:
                s = max(s, h[i - 1], h[i - 2] if i >= 2 else h[i - 1])
                if h[i] > s:
                    up, s, ep, af = True, ep, h[i], step
                elif lo[i] < ep:
                    ep, af = lo[i], min(af + step, max_step)
            sar[i], d[i] = s, (1.0 if up else -1.0)
    return Trend(pd.Series(sar, index=high.index), pd.Series(d, index=high.index))


@_per_symbol(3)
def supertrend(high, low, close, n: int = 10, mult: float = 3.0) -> Trend:
    """Supertrend: ATR bands around (high + low) / 2 that only tighten; the direction flips on a close through the
    active band."""
    a = _arr(atr(high, low, close, n))
    hl2 = (_arr(high) + _arr(low)) / 2
    c = _arr(close)
    ub, lb = (hl2 + mult * a).tolist(), (hl2 - mult * a).tolist()
    cl = c.tolist()
    m = len(cl)
    line, d = [NAN] * m, [NAN] * m
    dirn, fub, flb = 0, NAN, NAN
    for i in range(m):
        if ub[i] != ub[i]:                       # ATR warm-up
            continue
        if dirn == 0:
            fub, flb, dirn = ub[i], lb[i], (1 if cl[i] >= hl2[i] else -1)
        else:
            fub = ub[i] if (ub[i] < fub or cl[i - 1] > fub) else fub
            flb = lb[i] if (lb[i] > flb or cl[i - 1] < flb) else flb
            if dirn == 1 and cl[i] < flb:
                dirn = -1
            elif dirn == -1 and cl[i] > fub:
                dirn = 1
        line[i], d[i] = (flb if dirn == 1 else fub), float(dirn)
    return Trend(pd.Series(line, index=close.index), pd.Series(d, index=close.index))


@_per_symbol(4)
def heikin_ashi(open, high, low, close) -> HeikinAshi:  # noqa: A002 - the candle's field name
    """Heikin-ashi candles (close = OHLC mean, open = midpoint of the previous HA candle); recursive."""
    hc = ((_arr(open) + _arr(high) + _arr(low) + _arr(close)) / 4)
    o, c = _arr(open), _arr(close)
    ho = [NAN] * len(hc)
    if len(hc):
        ho[0] = (o[0] + c[0]) / 2
        hcl = hc.tolist()
        for i in range(1, len(hc)):
            ho[i] = (ho[i - 1] + hcl[i - 1]) / 2
    ho = np.asarray(ho)
    idx = close.index
    return HeikinAshi(pd.Series(ho, index=idx), pd.Series(np.maximum.reduce([_arr(high), ho, hc]), index=idx),
                      pd.Series(np.minimum.reduce([_arr(low), ho, hc]), index=idx), pd.Series(hc, index=idx))


# ------------------------------------------------------------------ oscillators
@_per_symbol(1)
def rsi(close, n: int = 14):
    """Wilder's RSI (0 .. 100)."""
    d = close.diff()
    up, dn = _wilder(d.clip(lower=0), n), _wilder((-d).clip(lower=0), n)
    tot = up + dn
    return 100 * up / tot.where(tot > 0)


@_per_symbol(3)
def stochastic(high, low, close, k: int = 14, d: int = 3, smooth: int = 3) -> Stoch:
    """Slow stochastic: %K = sma(100 (close - low_k) / (high_k - low_k), smooth), %D = sma(%K, d)."""
    ll, hh = low.rolling(k, min_periods=k).min(), high.rolling(k, min_periods=k).max()
    rng = hh - ll
    raw = 100 * (close - ll) / rng.where(rng > 0)
    kk = raw.rolling(smooth, min_periods=smooth).mean() if smooth > 1 else raw
    return Stoch(kk, kk.rolling(d, min_periods=d).mean())


@_per_symbol(3)
def williams_r(high, low, close, n: int = 14):
    """Williams %R (-100 .. 0)."""
    ll, hh = low.rolling(n, min_periods=n).min(), high.rolling(n, min_periods=n).max()
    rng = hh - ll
    return -100 * (hh - close) / rng.where(rng > 0)


@_per_symbol(3)
def cci(high, low, close, n: int = 20):
    """Commodity channel index: (typical price - its sma) / (0.015 x mean absolute deviation)."""
    tp = (_arr(high) + _arr(low) + _arr(close)) / 3
    out = np.full(len(tp), NAN)
    if len(tp) >= n:
        win = sliding_window_view(tp, n)
        m = win.mean(axis=1)
        md = np.abs(win - m[:, None]).mean(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            out[n - 1:] = np.where(md > 0, (tp[n - 1:] - m) / (0.015 * md), NAN)
    return pd.Series(out, index=close.index)


@_per_symbol(1)
def roc(x, n: int = 1):
    """Rate of change over n bars: x / x[n bars ago] - 1 (momentum)."""
    return x / x.shift(n) - 1


@_per_symbol(1)
def zscore(x, n: int = 20):
    """(x - its n-bar mean) / its n-bar standard deviation (population)."""
    m, s = x.rolling(n, min_periods=n).mean(), x.rolling(n, min_periods=n).std(ddof=0)
    return (x - m) / s.where(s > 0)


# ------------------------------------------------------------------ volatility, bands, channels
@_per_symbol(3)
def true_range(high, low, close):
    """max(high - low, |high - previous close|, |low - previous close|)."""
    pc = close.shift(1)
    return np.fmax(high - low, np.fmax((high - pc).abs(), (low - pc).abs()))


@_per_symbol(3)
def atr(high, low, close, n: int = 14, wilder: bool = True):
    """Average true range: Wilder's smoothing (recursive) or, with wilder=False, the plain n-bar mean."""
    tr = true_range(high, low, close)
    return _wilder(tr, n) if wilder else tr.rolling(n, min_periods=n).mean()


@_per_symbol(1)
def bollinger(close, n: int = 20, k: float = 2.0) -> Bollinger:
    """Bollinger bands: sma(n) +/- k standard deviations; z and the band width too."""
    mid = close.rolling(n, min_periods=n).mean()
    sd = close.rolling(n, min_periods=n).std(ddof=0)
    up, lo = mid + k * sd, mid - k * sd
    return Bollinger(mid, up, lo, (close - mid) / sd.where(sd > 0), (up - lo) / mid)


@_per_symbol(3)
def keltner(high, low, close, n: int = 20, mult: float = 2.0, atr_n: int = 10) -> Bands:
    """Keltner channel: ema(n) +/- mult x ATR(atr_n)."""
    mid = ema(close, n)
    a = atr(high, low, close, atr_n)
    return Bands(mid, mid + mult * a, mid - mult * a)


@_per_symbol(2)
def donchian(high, low, n: int = 20) -> Bands:
    """Donchian channel of the last n bars INCLUDING bar t (for a breakout use channel_breakout)."""
    hh, ll = high.rolling(n, min_periods=n).max(), low.rolling(n, min_periods=n).min()
    return Bands((hh + ll) / 2, hh, ll)


@_per_symbol(3)
def channel_breakout(high, low, close, n: int = 20):
    """+1 when the close is above the high of the previous n bars, -1 below their low (turtle-style breakout)."""
    hh = high.shift(1).rolling(n, min_periods=n).max()
    ll = low.shift(1).rolling(n, min_periods=n).min()
    return _signal(close.index, (close > hh).to_numpy(), (close < ll).to_numpy())


@_per_symbol(1)
def realized_vol(close, n: int = 20):
    """Standard deviation of the last n log returns (per bar)."""
    return np.log(close).diff().rolling(n, min_periods=n).std()


@_per_symbol(3)
def vol_ratio(high, low, close, short: int = 14, long: int = 100):
    """ATR(short) / ATR(long): > 1 volatility expanding, < 1 contracting (a range forming)."""
    a = atr(high, low, close, long)
    return atr(high, low, close, short) / a.where(a > 0)


@_per_symbol(3)
def squeeze(high, low, close, n: int = 20, k_bb: float = 2.0, k_kc: float = 1.5):
    """1 while the Bollinger bands are inside the Keltner channel (a volatility squeeze), else 0."""
    bb, kc = bollinger(close, n, k_bb), keltner(high, low, close, n, k_kc, n)
    inside = (bb.upper < kc.upper) & (bb.lower > kc.lower)
    return inside.astype(float).where(bb.upper.notna() & kc.upper.notna())


# ------------------------------------------------------------------ volume (relative only)
@_per_symbol(1)
def volume_ratio(volume, n: int = 20):
    """This bar's volume / the mean of the previous n bars."""
    m = volume.shift(1).rolling(n, min_periods=n).mean()
    return volume / m.where(m > 0)


@_per_symbol(2)
def obv(close, volume):
    """On-balance volume (cumulative from the first bar: use differences or obv - sma(obv), not the level)."""
    return (np.sign(close.diff()).fillna(0.0) * volume).cumsum()


@_per_symbol(4)
def mfi(high, low, close, volume, n: int = 14):
    """Money flow index (a volume-weighted RSI, 0 .. 100)."""
    tp = (high + low + close) / 3
    mf, d = tp * volume, tp.diff()
    pos = mf.where(d > 0, 0.0).rolling(n, min_periods=n).sum()
    neg = mf.where(d < 0, 0.0).rolling(n, min_periods=n).sum()
    tot = pos + neg
    return 100 * pos / tot.where(tot > 0)


@_per_symbol(4)
def vwap(high, low, close, volume, n: int = 20):
    """Volume-weighted typical price of the last n bars."""
    tp = (high + low + close) / 3
    v = volume.rolling(n, min_periods=n).sum()
    return (tp * volume).rolling(n, min_periods=n).sum() / v.where(v > 0)


# ------------------------------------------------------------------ structure: swings, levels, lines, patterns
def _confirmations(s: pd.Series, k: int, top: bool) -> np.ndarray:
    """Bars j at which bar j - k is confirmed a swing (the extreme of bars j - 2k .. j): known only at j."""
    w = s.rolling(2 * k + 1, min_periods=2 * k + 1)
    ext = w.max() if top else w.min()
    return np.flatnonzero((s.shift(k) == ext).to_numpy())


def _swing_arrays(s: pd.Series, k: int, top: bool):
    """(last price, previous price, last pivot bar, previous pivot bar) known at each bar, forward-filled."""
    n = len(s)
    conf = _confirmations(s, k, top)
    piv = conf - k
    px = _arr(s)[piv] if len(conf) else np.zeros(0)
    last, prev, pos, ppos = (np.full(n, NAN) for _ in range(4))
    last[conf], pos[conf] = px, piv
    if len(conf) > 1:
        prev[conf[1:]], ppos[conf[1:]] = px[:-1], piv[:-1]
    return tuple(pd.Series(a).ffill().to_numpy() for a in (last, prev, pos, ppos))


@_per_symbol(2)
def swings(high, low, k: int = 5) -> Swings:
    """The last two confirmed swing highs / lows (fractal pivots: the extreme of 2k + 1 bars, known k bars after)."""
    t = np.arange(len(high), dtype=float)
    lh, ph, hp, _ = _swing_arrays(high, k, True)
    ll, pl, lp, _ = _swing_arrays(low, k, False)
    i = high.index
    return Swings(*(pd.Series(a, index=i) for a in (lh, ph, ll, pl, t - hp, t - lp)))


@_per_symbol(3)
def swing_break(high, low, close, k: int = 5):
    """+1 when the close crosses above the last confirmed swing high (a higher high: Dow theory), -1 below the last
    swing low."""
    sw = swings(high, low, k)
    c, pc = _arr(close), _lag(_arr(close))
    hi, lo = _arr(sw.last_high), _arr(sw.last_low)
    with np.errstate(invalid="ignore"):
        return _signal(close.index, (c > hi) & (pc <= hi), (c < lo) & (pc >= lo))


@_per_symbol(2)
def trendlines(high, low, k: int = 5) -> Trendlines:
    """Lines through the last two confirmed swing highs (resistance) and lows (support), extended to bar t."""
    t = np.arange(len(high), dtype=float)
    out = []
    for s, top in ((high, True), (low, False)):
        last, prev, pos, ppos = _swing_arrays(s, k, top)
        with np.errstate(divide="ignore", invalid="ignore"):
            slope = (last - prev) / (pos - ppos)
        out.append((last + slope * (t - pos), slope, t - pos))
    i = high.index
    (u, us, ua), (lo, ls, la) = out
    return Trendlines(*(pd.Series(a, index=i) for a in (u, lo, us, ls, ua, la)))


@_per_symbol(3)
def trendline_break(high, low, close, k: int = 5, max_age: int = 50):
    """+1 when the close crosses above a falling resistance line, -1 below a rising support line (lines from the last
    two confirmed swings, the newer one at most max_age bars old)."""
    tl = trendlines(high, low, k)
    c, pc = _arr(close), _lag(_arr(close))
    u, lo, us, ls = (_arr(x) for x in (tl.upper, tl.lower, tl.upper_slope, tl.lower_slope))
    ua, la = _arr(tl.upper_age), _arr(tl.lower_age)
    with np.errstate(invalid="ignore"):
        up = (us < 0) & (ua <= max_age) & (c > u) & (pc <= u - us)
        dn = (ls > 0) & (la <= max_age) & (c < lo) & (pc >= lo - ls)
    return _signal(close.index, up, dn)


@_per_symbol(3)
def triangle_break(high, low, close, k: int = 5, max_age: int = 50):
    """Converging trendlines (triangles and wedges: upper slope < lower slope) broken by a close: +1 up, -1 down."""
    tl = trendlines(high, low, k)
    c, pc = _arr(close), _lag(_arr(close))
    u, lo, us, ls = (_arr(x) for x in (tl.upper, tl.lower, tl.upper_slope, tl.lower_slope))
    ua, la = _arr(tl.upper_age), _arr(tl.lower_age)
    with np.errstate(invalid="ignore"):
        conv = (us < ls) & (u > lo) & (ua <= max_age) & (la <= max_age)
        return _signal(close.index, conv & (c > u) & (pc <= u - us), conv & (c < lo) & (pc >= lo - ls))


def _break(out: np.ndarray, c: np.ndarray, j: int, neck: float, top: bool, wait: int, sgn: float) -> None:
    seg = c[j:min(len(c), j + wait + 1)]
    hit = np.flatnonzero(seg < neck) if top else np.flatnonzero(seg > neck)
    if len(hit):
        out[j + hit[0]] = sgn


@_per_symbol(3)
def chart_patterns(high, low, close, k: int = 5, tol_atr: float = 0.5) -> Patterns:
    """Head-and-shoulders (三尊) / inverse and double top / bottom on confirmed swings, signalled at the neckline
    break within 2k bars of the last swing's confirmation: -1 after a top, +1 after a bottom. Shoulders (and the two
    tops) must match within tol_atr x ATR(14); the head must stand out by more."""
    h, lo, c = _arr(high), _arr(low), _arr(close)
    a14 = _arr(atr(high, low, close, 14))
    hs, dbl = np.zeros(len(c)), np.zeros(len(c))
    for top in (True, False):
        conf = _confirmations(high if top else low, k, top)
        px = h if top else lo
        piv = conf - k
        sgn = -1.0 if top else 1.0
        for m in range(1, len(conf)):
            j = conf[m]
            a = a14[j]
            if not (np.isfinite(a) and a > 0):
                continue
            p1, p2 = piv[m - 1], piv[m]
            neck = lo[p1:p2 + 1].min() if top else h[p1:p2 + 1].max()
            if p2 - p1 >= k and abs(px[p2] - px[p1]) <= tol_atr * a:
                _break(dbl, c, j, neck, top, 2 * k, sgn)
            if m >= 2:
                p0 = piv[m - 2]
                head = (px[p1] > max(px[p0], px[p2]) + tol_atr * a) if top else \
                    (px[p1] < min(px[p0], px[p2]) - tol_atr * a)
                if head and abs(px[p0] - px[p2]) <= tol_atr * a:
                    n1 = lo[p0:p1 + 1].min() if top else h[p0:p1 + 1].max()
                    _break(hs, c, j, min(n1, neck) if top else max(n1, neck), top, 2 * k, sgn)
    i = close.index
    return Patterns(pd.Series(hs, index=i), pd.Series(dbl, index=i))


@_per_symbol(3)
def pivot_points(high, low, close) -> Pivots:
    """Floor-trader pivots from bar t (compute on D1 and align them to an intraday timeframe for the next day)."""
    p = (high + low + close) / 3
    r = high - low
    return Pivots(p, 2 * p - low, 2 * p - high, p + r, p - r)


@_per_symbol(2)
def fibonacci(high, low, k: int = 5) -> Fibonacci:
    """Retracement levels (38.2 / 50 / 61.8 %) of the leg between the last confirmed swing high and swing low."""
    sw = swings(high, low, k)
    hi, lo = _arr(sw.last_high), _arr(sw.last_low)
    up = _arr(sw.high_age) < _arr(sw.low_age)               # the high is newer: an up leg, levels below it
    leg = np.where(np.isfinite(hi) & np.isfinite(lo), np.where(up, 1.0, -1.0), NAN)
    rng = hi - lo

    def level(f):
        return pd.Series(np.where(up, hi - f * rng, lo + f * rng), index=high.index).where(np.isfinite(leg))
    return Fibonacci(level(0.382), level(0.5), level(0.618), pd.Series(leg, index=high.index))


def round_level(close, step):
    """(close - the nearest round number) / step, in [-0.5, 0.5]: step = 0.01 for 100 pips on EURUSD, 1.0 on
    USDJPY; a dict / Series gives each symbol its own step."""
    st = step if np.isscalar(step) else pd.Series(step, dtype=float)
    q = close / st
    return q - np.round(q)


# ------------------------------------------------------------------ candlesticks (+1 bullish, -1 bearish, 0)
def _ohlc(open, high, low, close):  # noqa: A002
    return _arr(open), _arr(high), _arr(low), _arr(close)


@_per_symbol(4)
def engulfing(open, high, low, close):  # noqa: A002
    """Bullish / bearish engulfing: the body of bar t covers the opposite-coloured body of bar t-1."""
    o, _, _, c = _ohlc(open, high, low, close)
    o1, c1 = _lag(o), _lag(c)
    with np.errstate(invalid="ignore"):
        bull = (c1 < o1) & (c > o) & (o <= c1) & (c >= o1) & (c - o > o1 - c1)
        bear = (c1 > o1) & (c < o) & (o >= c1) & (c <= o1) & (o - c > c1 - o1)
    return _signal(close.index, bull, bear)


@_per_symbol(4)
def pin_bar(open, high, low, close, ratio: float = 2.0):  # noqa: A002
    """Hammer / pin bar (+1: long lower wick) and shooting star (-1: long upper wick): wick >= ratio x body and
    >= 60 % of the range, the other wick <= 20 % of it."""
    o, h, lo, c = _ohlc(open, high, low, close)
    body, rng = np.abs(c - o), h - lo
    upper, lower = h - np.maximum(o, c), np.minimum(o, c) - lo
    with np.errstate(invalid="ignore"):
        ok = rng > 0
        bull = ok & (lower >= ratio * body) & (lower >= 0.6 * rng) & (upper <= 0.2 * rng)
        bear = ok & (upper >= ratio * body) & (upper >= 0.6 * rng) & (lower <= 0.2 * rng)
    return _signal(close.index, bull, bear)


@_per_symbol(4)
def doji(open, high, low, close, frac: float = 0.1):  # noqa: A002
    """1 when the body is at most frac of the bar's range (indecision), else 0."""
    o, h, lo, c = _ohlc(open, high, low, close)
    with np.errstate(invalid="ignore"):
        return pd.Series(((h - lo > 0) & (np.abs(c - o) <= frac * (h - lo))).astype(float), index=close.index)


@_per_symbol(2)
def inside_bar(high, low):
    """1 when bar t's range lies inside bar t-1's (はらみ足), else 0."""
    h, lo = _arr(high), _arr(low)
    with np.errstate(invalid="ignore"):
        return pd.Series(((h < _lag(h)) & (lo > _lag(lo))).astype(float), index=high.index)


@_per_symbol(2)
def outside_bar(high, low):
    """1 when bar t's range covers bar t-1's (包み足 by range), else 0."""
    h, lo = _arr(high), _arr(low)
    with np.errstate(invalid="ignore"):
        return pd.Series(((h > _lag(h)) & (lo < _lag(lo))).astype(float), index=high.index)


@_per_symbol(3)
def inside_bar_break(high, low, close):
    """After an inside bar at t-1: +1 when bar t closes above the mother bar's (t-2) high, -1 below its low."""
    h, lo, c = _arr(high), _arr(low), _arr(close)
    h1, l1, h2, l2 = _lag(h), _lag(lo), _lag(h, 2), _lag(lo, 2)
    with np.errstate(invalid="ignore"):
        inside = (h1 < h2) & (l1 > l2)
        return _signal(close.index, inside & (c > h2), inside & (c < l2))


@_per_symbol(4)
def star(open, high, low, close):  # noqa: A002
    """Morning star (+1) / evening star (-1): a long body, a small body, then a close beyond the first body's middle."""
    o, h, lo, c = _ohlc(open, high, low, close)
    o2, c2, h2, l2, o1, c1 = _lag(o, 2), _lag(c, 2), _lag(h, 2), _lag(lo, 2), _lag(o), _lag(c)
    body2 = np.abs(c2 - o2)
    with np.errstate(invalid="ignore"):
        base = (h2 - l2 > 0) & (body2 >= 0.5 * (h2 - l2)) & (np.abs(c1 - o1) <= 0.3 * body2)
        mid2 = (o2 + c2) / 2
        return _signal(close.index, base & (c2 < o2) & (c > o) & (c > mid2), base & (c2 > o2) & (c < o) & (c < mid2))


@_per_symbol(4)
def three_soldiers(open, high, low, close):  # noqa: A002
    """Three white soldiers (+1) / three black crows (-1): three strong same-colour bodies, each closing further."""
    o, h, lo, c = _ohlc(open, high, low, close)
    with np.errstate(invalid="ignore"):
        strong = np.abs(c - o) >= 0.5 * (h - lo)
        bull, bear = strong & (c > o), strong & (c < o)
        rise, fall = c > _lag(c), c < _lag(c)
        b1, b2 = _lag(bull.astype(float)) == 1, _lag(bull.astype(float), 2) == 1
        s1, s2 = _lag(bear.astype(float)) == 1, _lag(bear.astype(float), 2) == 1
        r1, f1 = _lag(rise.astype(float)) == 1, _lag(fall.astype(float)) == 1
        return _signal(close.index, bull & b1 & b2 & rise & r1, bear & s1 & s2 & fall & f1)


# ------------------------------------------------------------------ divergence
@_per_symbol(3)
def divergence(high, low, osc, k: int = 5, max_gap: int = 60):
    """Regular divergence between price and an oscillator (e.g. rsi) at confirmed swings: -1 when price makes a higher
    swing high but the oscillator a lower one, +1 for a lower low with a higher oscillator low. Fires at the second
    swing's confirmation (k bars after it); the two swings at most max_gap bars apart."""
    o = _arr(osc)
    sig = np.zeros(len(o))
    for top in (True, False):
        s = high if top else low
        conf = _confirmations(s, k, top)
        piv = conf - k
        px, ov = _arr(s)[piv], o[piv]
        for m in range(1, len(conf)):
            gap = piv[m] - piv[m - 1]
            if gap < k or gap > max_gap or not (np.isfinite(ov[m]) and np.isfinite(ov[m - 1])):
                continue
            if top and px[m] > px[m - 1] and ov[m] < ov[m - 1]:
                sig[conf[m]] = -1.0
            elif not top and px[m] < px[m - 1] and ov[m] > ov[m - 1]:
                sig[conf[m]] = 1.0
    return pd.Series(sig, index=osc.index)


# ------------------------------------------------------------------ time: sessions, fixes, calendar
SESSIONS = {"sydney": ("Australia/Sydney", 7, 16), "tokyo": ("Asia/Tokyo", 9, 18),
            "london": ("Europe/London", 8, 17), "new_york": ("America/New_York", 8, 17)}
FIXES = {"tokyo": ("Asia/Tokyo", 9, 55),          # 仲値
         "ecb": ("Europe/Berlin", 14, 15),        # ECB reference rates
         "london": ("Europe/London", 16, 0)}      # WM/Reuters 4 pm fix (month-end flows)


def _bar_times(index, tf: str, ahead: int) -> pd.DatetimeIndex:
    ms = np.asarray(index, dtype="int64") + int(ahead) * TIMEFRAMES_S[tf] * 1000
    return pd.DatetimeIndex(pd.to_datetime(ms, unit="ms", utc=True))


def _trading_day(index, tf: str, ahead: int) -> np.ndarray:
    """The FX trading day of each bar (days roll at 17:00 New York, as XM's server midnight); a weekend day -> Monday."""
    t = _bar_times(index, tf, ahead).tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=7)
    d = t.to_numpy().astype("datetime64[D]")
    wd = (d.astype("int64") + 3) % 7                       # Monday = 0
    return d + np.where(wd == 5, 2, np.where(wd == 6, 1, 0)).astype("timedelta64[D]")


def session(index, tf: str, name: str = "london", ahead: int = 0) -> pd.Series:
    """1 when the bar opens inside the session (local hours, DST-aware: sydney 7-16, tokyo 9-18, london 8-17,
    new_york 8-17), else 0. For H1 or shorter bars."""
    tz, a, b = SESSIONS[name]
    hr = _bar_times(index, tf, ahead).tz_convert(tz).hour.to_numpy()
    return pd.Series(((hr >= a) & (hr < b)).astype(float), index=pd.Index(index))


@_per_symbol(2)
def session_range(high, low, name: str = "tokyo") -> Range:
    """High and low of the last COMPLETED session (e.g. the Tokyo range for a London breakout), known from the first
    bar after the session and kept until the next one ends."""
    n = len(high)
    if n == 0:
        return Range(high.copy(), low.copy())
    tz, a, b = SESSIONS[name]
    t = pd.to_datetime(high.index.to_numpy(dtype="int64"), unit="ms", utc=True).tz_convert(tz)
    hr = t.hour.to_numpy()
    ins = (hr >= a) & (hr < b)
    day = t.tz_localize(None).normalize().asi8
    run_hi = high.where(ins).groupby(day).cummax().to_numpy()
    run_lo = low.where(ins).groupby(day).cummin().to_numpy()
    done = np.r_[False, ins[:-1]] & ~ins
    hi = pd.Series(np.where(done, _lag(run_hi), NAN), index=high.index).ffill()
    lo = pd.Series(np.where(done, _lag(run_lo), NAN), index=high.index).ffill()
    return Range(hi, lo)


def fix_bar(index, tf: str, fix: str = "london", ahead: int = 0) -> pd.Series:
    """1 when the bar contains the fix minute (tokyo 9:55 JST 仲値, ecb 14:15 CET, london 16:00 WM/R), else 0."""
    tz, hh, mm = FIXES[fix]
    t = _bar_times(index, tf, ahead).tz_convert(tz).tz_localize(None)
    length = pd.Timedelta(seconds=TIMEFRAMES_S[tf])
    f0 = t.normalize() + pd.Timedelta(hours=hh, minutes=mm)
    f1 = f0 + pd.Timedelta(days=1)
    hit = ((f0 >= t) & (f0 < t + length)) | ((f1 >= t) & (f1 < t + length))
    return pd.Series(np.asarray(hit, dtype=float), index=pd.Index(index))


def weekday(index, tf: str, ahead: int = 0) -> pd.Series:
    """Trading day of the week (Monday 0 .. Friday 4; days roll at 17:00 New York)."""
    d = _trading_day(index, tf, ahead)
    return pd.Series(((d.astype("int64") + 3) % 7).astype(float), index=pd.Index(index))


def days_to_month_end(index, tf: str, ahead: int = 0) -> pd.Series:
    """Weekdays left in the month after the bar's trading day (0 = the month's last trading day; holidays ignored)."""
    d = _trading_day(index, tf, ahead)
    month_end = (d.astype("datetime64[M]") + np.timedelta64(1, "M")).astype("datetime64[D]") - np.timedelta64(1, "D")
    return pd.Series(np.busday_count(d + np.timedelta64(1, "D"), month_end + np.timedelta64(1, "D")).astype(float),
                     index=pd.Index(index))


# ------------------------------------------------------------------ across symbols
def currency_strength(close: pd.DataFrame, n: int = 20) -> pd.DataFrame:
    """Currency strength meter: each currency's mean n-bar log return against the others, from the currency pairs
    among the columns (EURUSD up = EUR stronger, USD weaker). Index = close's, columns = currencies."""
    pairs = {c: fx_pair(c) for c in close.columns}
    pairs = {c: p for c, p in pairs.items() if p}
    ccys = sorted({x for p in pairs.values() for x in p})
    if not pairs:
        return pd.DataFrame(index=close.index, dtype=float)
    r = np.log1p(roc(close[list(pairs)], n))
    m = pd.DataFrame(0.0, index=list(pairs), columns=ccys)
    for c, (base, quote) in pairs.items():
        m.loc[c, base], m.loc[c, quote] = 1.0, -1.0
    num = r.fillna(0.0) @ m
    cnt = r.notna().astype(float) @ m.abs()
    return num / cnt.where(cnt > 0)


def strength_spread(close: pd.DataFrame, n: int = 20) -> pd.DataFrame:
    """For each currency pair column: strength(base) - strength(quote) from currency_strength (NaN for others)."""
    st = currency_strength(close, n)
    out = pd.DataFrame(NAN, index=close.index, columns=close.columns)
    for c in close.columns:
        p = fx_pair(c)
        if p:
            out[c] = st[p[0]] - st[p[1]]
    return out


def rolling_corr(x, y: pd.Series, n: int = 60):
    """Correlation of bar returns over the last n bars (x a Series or a wide frame, y a Series on the same index)."""
    return x.pct_change(fill_method=None).rolling(n, min_periods=n).corr(y.pct_change(fill_method=None))


@_per_symbol(2)
def spread_zscore(a, b, n: int = 60) -> SpreadZ:
    """Pairs trading: the regression residual of log a on log b over the last n bars, in its own standard deviations
    (z > 0: a rich vs b), and the hedge ratio beta."""
    la, lb = np.log(a), np.log(b)
    ma, mb = la.rolling(n, min_periods=n).mean(), lb.rolling(n, min_periods=n).mean()
    va, vb = la.rolling(n, min_periods=n).var(ddof=0), lb.rolling(n, min_periods=n).var(ddof=0)
    cov = (la * lb).rolling(n, min_periods=n).mean() - ma * mb
    beta = cov / vb.where(vb > 0)
    resid = la - ma - beta * (lb - mb)
    sd = np.sqrt((va - beta * cov).clip(lower=0))
    return SpreadZ(resid / sd.where(sd > 0), beta)


# ------------------------------------------------------------------ helpers for signals
def crossover(a, b):
    """+1 on the bar where a crosses above b, -1 where it crosses below, else 0 (b may be a number)."""
    if np.isscalar(b):
        b = a * 0 + b
    return _crossover(a, b)


@_per_symbol(2)
def _crossover(a, b):
    d, pd_ = _arr(a) - _arr(b), _lag(_arr(a) - _arr(b))
    with np.errstate(invalid="ignore"):
        return _signal(a.index, (d > 0) & (pd_ <= 0), (d < 0) & (pd_ >= 0))


@_per_symbol(1)
def bars_since(cond):
    """Bars since cond was last true (0 on that bar; NaN before the first)."""
    c = _arr(cond) > 0.5
    pos = np.arange(len(c))
    last = np.maximum.accumulate(np.where(c, pos, -1)) if len(c) else np.zeros(0, dtype=int)
    return pd.Series(np.where(last >= 0, pos - last, NAN), index=cond.index)


@_per_symbol(1)
def hold(sig, n: int = 5):
    """Keep each non-zero signal for n bars (a newer signal replaces it): events -> positions."""
    return sig.replace(0.0, NAN).ffill(limit=max(n - 1, 0)).fillna(0.0) if n > 1 else sig.fillna(0.0)
