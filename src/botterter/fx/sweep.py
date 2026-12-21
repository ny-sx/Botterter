"""FX rule sweep (stage 2, 2026-12-18; human decisions the same day: technical patterns, ranges, indicators and
correlations at machine scale, built on long-used methods with fx/indicators.py; few leads is fine): `botterter fx
sweep` -> reports/fx_factors.md.

Every classic rule x filter x instrument x timeframe x horizon on Dukascopy history OLDER than the FX gate's holdout
(the newest `gate.holdout_days`, 365, are never used here, so a lead cannot have been chosen on the gate's holdout):
- trend: momentum, SMA cross, MACD, Donchian / turtle breakout, ADX direction (ADX > 25), Ichimoku (beyond the cloud
  with tenkan vs kijun agreeing), parabolic SAR, supertrend, Heikin-ashi colour, Aroon
- reversion: Bollinger z, RSI 2 / 14, stochastic, CCI (all contrarian)
- ranges (持ち合い): a breakout after the range contracted (ATR 14 < 0.7 x ATR 100), the Bollinger-in-Keltner squeeze
  breakout, the Tokyo-session range broken during London (H1)
- chart patterns on confirmed swings: head-and-shoulders, double top / bottom, triangle / wedge break, trendline
  break, swing (Dow) break, RSI divergence
- candlesticks: engulfing, pin bar, morning / evening star, three soldiers / crows, inside-bar break
- tick volume (relative only): a breakout on >= 1.5x the average volume, OBV vs its 20-bar average
- each of those rules also inside a filter, a separate test each (combining confirmations is where the AI helps):
  `htf` = only in the direction of the higher timeframe's trend (close vs its 50-bar SMA on H4 for H1, on D1 for
  H4; the 200-day SMA for D1), `high_vol` / `low_vol` = only while ATR(14) / ATR(100) is above / at most 1
- time: hour of day (H1), weekday and the month's last trading day (D1), held during the bar they name
- across instruments: correlated pairs' log-price spread (contrarian, D1), currency strength (base minus quote
  strength over 20 bars, H4 / D1)
Test: the signal at the close of bar t times the return to the close of t + h less the instrument's mean h-bar return
over the window (a rule must beat holding the instrument: long-only time rules and trend rules would otherwise score
the drift), on non-overlapping samples (every h-th bar for rules that hold most of the time; for events, a sample
starts only after the previous one's h bars ended), t-statistic, two-sided p; Benjamini-Hochberg q over every cell. A lead = q <= `q_max`, the mean after a spread round
trip and the swaps > 0 and the same sign in >= 2/3 of the calendar years. Swaps (2026-12-20, human decision after the
design re-review; before, none were charged and carry / crypto CFD cells held for days looked better than they are)
as the gate charges them: the newest fx_symbols snapshot of the gate's bridge, paid swaps only unless the gate's
`swap_credit`, per rollover the h bars cross (the triple-swap day x 3), on the side the rule is traded (`swap_bps`;
none when fx_symbols has no row for the instrument). With this many cells a lead needs |t| of about 5: few
leads is the expected result. Leads, not evidence: a lead becomes a strategy file in strategies/fx/ and only the FX
gate (walk-forward, costs x2, holdout) judges it.

Portfolio tests (design review C, human decision 2026-12-19; a separate Benjamini-Hochberg family): on H4 and D1
every rule x filter x horizon is also tested as ONE basket per asset class (forex, metal, index, energy, crypto) and
over all instruments: each instrument's signal sized to 1 % volatility over the horizon (100-bar realised volatility,
known at the close), the basket = the mean over the instruments with a signal at that close, its return beyond
holding the same instruments (each one's mean return subtracted), sampled every h-th close. Plus the classic CTA
trend: daily time-series momentum (sign of the 1 / 3 / 6 / 12-month return) volatility-scaled across the instruments,
held 1, 5 and 21 days. A rule weak on each instrument but consistent across many shows up only here. Basket cells
need >= 3 instruments (>= 5 for `all`) at a close. Leads are traded by the demo lab as multi-symbol BasketRule files.
"""
from __future__ import annotations

import math
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT
from . import indicators as ta
from . import xm_history
from .backtest import gate_config, guess_class, rollover_mult, swap_rates, triple_weekday
from .history import FxHistory
from .strategy import align_to
from .symbols import fx_pair

TFS = {"H1": (1, 4, 24), "H4": (1, 6), "D1": (1, 5)}
HTF = {"H1": ("H4", 50), "H4": ("D1", 50), "D1": ("D1", 200)}     # the trend filter: timeframe, SMA length
FILTERS = ("-", "htf", "high_vol", "low_vol")
Q_MAX = 0.10
MIN_SAMPLES = 60
PORT_TFS = {"H4": (1, 6), "D1": (1, 5)}
TSMOM = (21, 63, 126, 252)                 # daily time-series momentum lookbacks (1, 3, 6, 12 months)
TSMOM_H = (1, 5, 21)
VOL_N = 100
TARGET_VOL = 0.01
MIN_MEMBERS = {"all": 5}                   # other baskets: 3
H_MS = 3_600_000


# ------------------------------------------------------------------ rules: one symbol's bars -> signal at the close
def rules(d: pd.DataFrame, tf: str) -> dict[str, pd.Series]:
    """Directional rules (+ long / - short, |x| <= 1) on the bars of one symbol (columns open, high, low, close and
    optionally volume; index = bar open UTC ms)."""
    o, h, lo, c = d["open"], d["high"], d["low"], d["close"]
    out: dict[str, pd.Series] = {}
    # trend
    for n in (5, 20, 60):
        out[f"momentum_{n}"] = np.sign(ta.roc(c, n))
    out["ma_cross_10_50"] = np.sign(ta.sma(c, 10) - ta.sma(c, 50))
    out["ma_cross_20_100"] = np.sign(ta.sma(c, 20) - ta.sma(c, 100))
    out["macd_12_26_9"] = np.sign(ta.macd(c).hist)
    for n in (20, 55):
        out[f"donchian_{n}"] = ta.channel_breakout(h, lo, c, n)
    a = ta.adx(h, lo, c, 14)
    out["adx_14_trend"] = np.sign(a.plus_di - a.minus_di).where(a.adx > 25, 0.0)
    ich = ta.ichimoku(h, lo, c)
    top, bot = np.fmax(ich.span_a, ich.span_b), np.fmin(ich.span_a, ich.span_b)
    out["ichimoku"] = (((c > top) & (ich.tenkan > ich.kijun)).astype(float)
                       - ((c < bot) & (ich.tenkan < ich.kijun)).astype(float)).where(top.notna())
    out["parabolic_sar"] = ta.parabolic_sar(h, lo).direction
    out["supertrend_10_3"] = ta.supertrend(h, lo, c, 10, 3.0).direction
    ha = ta.heikin_ashi(o, h, lo, c)
    out["heikin_ashi"] = np.sign(ha.close - ha.open)
    ar = ta.aroon(h, lo, 25)
    out["aroon_25"] = np.sign(ar.up - ar.down)
    # reversion
    for n in (20, 50):
        out[f"bollinger_{n}_contra"] = -ta.bollinger(c, n).z.clip(-3, 3) / 3
    for n in (2, 14):
        out[f"rsi_{n}_contra"] = (50 - ta.rsi(c, n)) / 50
    out["stoch_14_contra"] = (50 - ta.stochastic(h, lo, c, 14).k) / 50
    out["cci_20_contra"] = -(ta.cci(h, lo, c, 20) / 200).clip(-1, 1)
    # ranges (持ち合い)
    tight = (ta.vol_ratio(h, lo, c, 14, 100) < 0.7).shift(1, fill_value=False)
    out["range_breakout_20"] = ta.channel_breakout(h, lo, c, 20).where(tight, 0.0)
    bb = ta.bollinger(c, 20)
    was_squeezed = (ta.squeeze(h, lo, c) == 1).shift(1, fill_value=False)
    out["squeeze_breakout"] = (((c > bb.upper) & was_squeezed).astype(float)
                               - ((c < bb.lower) & was_squeezed).astype(float))
    if tf == "H1":
        out["tokyo_range_break_london"] = _tokyo_break(d)
    # chart patterns on confirmed swings
    pat = ta.chart_patterns(h, lo, c)
    out["head_shoulders"], out["double_top_bottom"] = pat.head_shoulders, pat.double
    out["triangle_break"] = ta.triangle_break(h, lo, c)
    out["trendline_break"] = ta.trendline_break(h, lo, c)
    out["swing_break"] = ta.swing_break(h, lo, c)
    out["rsi_divergence"] = ta.divergence(h, lo, ta.rsi(c, 14))
    # candlesticks
    out["engulfing"] = ta.engulfing(o, h, lo, c)
    out["pin_bar"] = ta.pin_bar(o, h, lo, c)
    out["star"] = ta.star(o, h, lo, c)
    out["three_soldiers"] = ta.three_soldiers(o, h, lo, c)
    out["inside_bar_break"] = ta.inside_bar_break(h, lo, c)
    # tick volume, relative only
    v = d["volume"] if "volume" in d.columns else None
    if v is not None and (v > 0).sum() > len(v) // 2:
        loud = ta.volume_ratio(v, 20) > 1.5
        out["volume_breakout_20"] = ta.channel_breakout(h, lo, c, 20).where(loud, 0.0)
        ob = ta.obv(c, v)
        out["obv_20"] = np.sign(ob - ta.sma(ob, 20))
    return {k: s.astype(float) for k, s in out.items()}


def _tokyo_break(d: pd.DataFrame) -> pd.Series:
    """+1 / -1 when an H1 close during London crosses the completed Tokyo session's high / low (the same level)."""
    rg = ta.session_range(d["high"], d["low"], "tokyo")
    c = d["close"].to_numpy(dtype=float)
    pc = np.r_[np.nan, c[:-1]]
    hi, lo = rg.high.to_numpy(dtype=float), rg.low.to_numpy(dtype=float)
    ldn = ta.session(d.index, "H1", "london").to_numpy() > 0
    with np.errstate(invalid="ignore"):
        up, dn = ldn & (c > hi) & (pc <= hi), ldn & (c < lo) & (pc >= lo)
    return pd.Series(np.where(up, 1.0, np.where(dn, -1.0, 0.0)), index=d.index)


def time_rules(d: pd.DataFrame, tf: str) -> dict[str, pd.Series]:
    """Long during the NEXT bar when it is in hour hh (H1, UTC) / on weekday k / the month's last trading day (D1):
    the time of the next bar is known in advance."""
    out = {}
    idx = d.index
    if tf == "H1":
        nxt = pd.to_datetime(np.asarray(idx, dtype="int64") + H_MS, unit="ms").hour.to_numpy()
        for hh in range(24):
            out[f"hour_{hh:02d}_long"] = pd.Series((nxt == hh).astype(float), index=idx)
    if tf == "D1":
        wd = ta.weekday(idx, "D1", ahead=1)
        for k, name in enumerate(("mon", "tue", "wed", "thu", "fri")):
            out[f"weekday_{name}_long"] = (wd == k).astype(float)
        out["month_end_long"] = (ta.days_to_month_end(idx, "D1", ahead=1) == 0).astype(float)
    return out


def htf_trend(hist: FxHistory, sym: str, tf: str, index: pd.Index, end_ms: int) -> np.ndarray:
    """+1 / -1: the higher timeframe's close above / below its SMA, as known at the close of each bar of `index`."""
    htf, n = HTF[tf]
    hb = hist.symbol_bars(sym, htf)
    hb = hb[hb["ts"] < end_ms].set_index("ts")["close"].astype(float)
    if hb.empty:
        return np.full(len(index), np.nan)
    tr = np.sign(hb - ta.sma(hb, n))
    return align_to(tr, htf, index, tf).to_numpy(dtype=float)


def apply_filter(sig: np.ndarray, name: str, trend: np.ndarray, vol_ratio: np.ndarray) -> np.ndarray:
    """The signal kept only where the filter holds (0 elsewhere): htf = same direction as the trend; high_vol /
    low_vol = ATR(14) / ATR(100) above 1 / at most 1."""
    if name == "-":
        return sig
    with np.errstate(invalid="ignore"):
        if name == "htf":
            keep = np.sign(sig) == trend
        elif name == "high_vol":
            keep = vol_ratio > 1
        elif name == "low_vol":
            keep = vol_ratio <= 1
        else:
            raise ValueError(f"unknown filter {name}")
    return np.where(keep, sig, 0.0)


# ------------------------------------------------------------------ tests
def _spaced(idx: np.ndarray, h: int) -> np.ndarray:
    """Events whose h-bar windows do not overlap: each starts after the previous kept one's window ended."""
    keep, nxt = [], -1
    for i in idx.tolist():
        if i >= nxt:
            keep.append(i)
            nxt = i + h
    return np.asarray(keep, dtype=int)


def _cell(sig: np.ndarray, fwd: np.ndarray, h: int, years: np.ndarray, cost: float,
          swap: tuple[np.ndarray, np.ndarray] | None = None) -> dict | None:
    """swap: per bar, the swap one unit pays over the h bars after its close if the traded position is long /
    short (> 0 paid; _swap_paid); the side traded is the signal's sign, flipped when the rule works reversed."""
    with np.errstate(invalid="ignore"):
        m = np.isfinite(sig) & np.isfinite(fwd) & (sig != 0)
    idx = np.flatnonzero(m)
    if len(idx) < MIN_SAMPLES:
        return None
    if h > 1:
        idx = idx[idx % h == 0] if 2 * len(idx) > len(sig) else _spaced(idx, h)
        if len(idx) < MIN_SAMPLES:
            return None
    s = sig[idx]
    x = s * fwd[idx]
    sd = x.std(ddof=1)
    if not sd > 0:
        return None
    mean = float(x.mean())
    t = mean / sd * math.sqrt(len(x))
    p = math.erfc(abs(t) / math.sqrt(2))
    # traded on the side that worked: |mean| less a spread round trip per sample (conservative for slow rules)
    net = abs(mean) - cost * float(np.abs(s).mean())
    sw = 0.0
    if swap is not None:                        # and less the swaps of that side
        pos = np.sign(s) * (1.0 if mean > 0 else -1.0)
        paid = np.abs(s) * np.where(pos > 0, swap[0][idx], swap[1][idx])
        sw = float(np.nanmean(paid)) if np.isfinite(paid).any() else 0.0
        net -= sw
    _, inv = np.unique(years[idx], return_inverse=True)
    ym = np.bincount(inv, weights=x) / np.bincount(inv)
    same = float((np.sign(ym) == np.sign(mean)).mean()) if len(ym) else 0.0
    return {"n": int(len(x)), "mean_bps": mean * 1e4, "net_bps": net * 1e4, "swap_bps": sw * 1e4,
            "t": t, "p": p, "years_same_sign": same, "n_years": int(len(ym)),
            "side": "as signed" if mean > 0 else "reversed"}


def _swap_paid(row, close: pd.Series, tf: str, rule: str, h: int, credit: bool
               ) -> tuple[np.ndarray, np.ndarray] | None:
    """Per bar of `close` (index = bar open UTC ms): the swap one unit decided at that bar's close pays over the next
    h bars if long / if short (> 0 paid, received swaps only with `credit`), at one rate for the whole history
    (backtest.swap_rates); NaN where the h bars run past the data. None when the fx_symbols row has no swap the gate models."""
    if row is None:
        return None
    c = close.to_numpy(dtype=float)
    rates = swap_rates(row, c)
    if rates is None:
        return None
    n = len(c)
    roll = rollover_mult(np.asarray(close.index, dtype="int64"), tf, rule, triple_weekday(row))
    cs = np.concatenate([[0.0], np.cumsum(roll)])          # cs[k] = rollovers of bars 0 .. k-1
    i = np.arange(n)
    j = i + h
    # a position decided at the close of bar i is held during bars i+1 .. i+h
    nights = np.where(j < n, cs[np.minimum(j, n - 1) + 1] - cs[np.minimum(i + 1, n)], np.nan)
    lo, sh = (np.broadcast_to(np.asarray(v, dtype=float), (n,)) for v in rates)
    if not credit:
        lo, sh = np.clip(lo, 0.0, None), np.clip(sh, 0.0, None)
    return nights * lo, nights * sh


class _Swaps:
    """The newest fx_symbols row per sweep instrument (Dukascopy names -> XM symbols) and the gate's swap rules."""

    def __init__(self, hist: FxHistory, insts: list[str], cfg: dict):
        g = gate_config(cfg)
        self.credit, self.rule = bool(g.get("swap_credit", False)), hist.rule
        specs = hist.latest_specs(g.get("bridge"))
        xm_of = {v: k for k, v in hist.xm_map.items()}          # dukascopy.xm_map: XM symbol -> Dukascopy instrument
        self.rows = {}
        for s in insts:
            name = xm_of.get(s) or xm_history.xm_name(s)
            if len(specs) and name in specs.index:
                self.rows[s] = specs.loc[name]

    def paid(self, s: str, close: pd.Series, tf: str, h: int) -> tuple[np.ndarray, np.ndarray] | None:
        return _swap_paid(self.rows.get(s), close, tf, self.rule, h, self.credit)

    def note(self, insts: list[str]) -> str:
        missing = [s for s in insts if s not in self.rows]
        return (f"swaps from the newest fx_symbols snapshot for {len(self.rows)} of {len(insts)} instruments"
                + (f" (none charged for {', '.join(missing)})" if missing else "")
                + ("; credits counted" if self.credit else "; paid swaps only, credits not counted"))


def _excess(fwd: pd.Series) -> np.ndarray:
    """Forward returns minus their mean over the window: a rule must beat holding the instrument (a long-only rule
    in a trending market would otherwise test the drift, not the rule)."""
    a = fwd.to_numpy(dtype=float)
    return a - np.nanmean(a) if np.isfinite(a).any() else a


def _years(index) -> np.ndarray:
    return pd.to_datetime(np.asarray(index, dtype="int64"), unit="ms").year.to_numpy()


def _pair_swap(pa, pb, sign: float, n: int) -> tuple[np.ndarray, np.ndarray] | None:
    """Swaps of a pair trade: the positive position is long a and (-sign) b, the negative one the mirror."""
    if pa is None and pb is None:
        return None
    z = np.zeros(n)
    la, sa = pa if pa is not None else (z, z)
    lb, sb = pb if pb is not None else (z, z)
    return (la + (sb if sign > 0 else lb)), (sa + (lb if sign > 0 else sb))


def _pairs(hist: FxHistory, insts: list[str], end_ms: int, cost: dict, sw: "_Swaps | None" = None) -> list[dict]:
    d1 = {s: hist.symbol_bars(s, "D1") for s in insts}
    close = pd.DataFrame({s: b.set_index("ts")["close"] for s, b in d1.items() if len(b)})
    close = close[close.index < end_ms].sort_index()
    if close.shape[1] < 2 or len(close) < 500:
        return []
    split = close.index[int(len(close) * 0.4)]
    ret = np.log(close).diff()
    corr = ret[ret.index < split].corr()
    rows = []
    later = close[close.index >= split]
    years = _years(later.index)
    cols = list(close.columns)
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            rho = corr.loc[a, b]
            if not (np.isfinite(rho) and abs(rho) >= 0.6):
                continue
            sign = 1.0 if rho > 0 else -1.0
            spread = np.log(close[a]) - sign * np.log(close[b])
            z = (spread - spread.rolling(60, min_periods=60).mean()) / spread.rolling(60, min_periods=60).std()
            sig = (-z.clip(-3, 3) / 3).reindex(later.index).to_numpy(dtype=float)
            for h in (1, 5):
                fwd = _excess((later[a].shift(-h) / later[a] - 1) - sign * (later[b].shift(-h) / later[b] - 1))
                swap = None if sw is None else _pair_swap(sw.paid(a, later[a], "D1", h), sw.paid(b, later[b], "D1", h),
                                                          sign, len(later))
                r = _cell(sig, fwd, h, years, cost.get(a, 3e-4) + cost.get(b, 3e-4), swap)
                if r:
                    rows.append({"rule": "pair_spread_contra", "filter": "-", "symbol": f"{a}/{b}", "tf": "D1",
                                 "h": h, "rho_first40": round(float(rho), 2), **r})
    return rows


def _strength(hist: FxHistory, insts: list[str], end_ms: int, cost: dict, sw: "_Swaps | None" = None) -> list[dict]:
    """Currency strength: long a pair when its base currency was stronger than its quote over 20 bars."""
    pairs = [s for s in insts if fx_pair(s)]
    rows = []
    for tf in ("H4", "D1"):
        close = pd.DataFrame({s: hist.symbol_bars(s, tf).set_index("ts")["close"] for s in pairs
                              if len(hist.symbol_bars(s, tf))})
        close = close[close.index < end_ms].sort_index()
        if close.shape[1] < 3 or len(close) < 300:
            continue
        spread = ta.strength_spread(close, 20)
        years = _years(close.index)
        for s in close.columns:
            sig = np.sign(spread[s]).to_numpy(dtype=float)
            for h in TFS[tf]:
                fwd = _excess(close[s].shift(-h) / close[s] - 1)
                r = _cell(sig, fwd, h, years, cost.get(s, 3e-4), None if sw is None else sw.paid(s, close[s], tf, h))
                if r:
                    rows.append({"rule": "currency_strength_20", "filter": "-", "symbol": s, "tf": tf, "h": h, **r})
    return rows


class _Baskets:
    """Accumulates vol-scaled signal x excess return per (rule, filter, tf, h, basket) on one timeframe's grid."""

    def __init__(self, grid: np.ndarray, classes: dict[str, str]):
        self.grid, self.classes = grid, classes
        self.members: dict[str, set] = {}
        self.acc: dict[tuple, list[np.ndarray]] = {}

    def baskets(self, s: str) -> list[str]:
        c = self.classes[s]
        return [c, "all"] if c != "other" else ["all"]

    def add(self, key: tuple, s: str, pos: np.ndarray, sig: np.ndarray, fwd: np.ndarray, inv_vol: np.ndarray,
            cost: float, swap: tuple[np.ndarray, np.ndarray] | None = None) -> None:
        """swap: the instrument's swap per unit if long / short (_swap_paid); kept per basket for both sides the
        basket may be traded on (as built, or reversed)."""
        with np.errstate(invalid="ignore"):
            m = np.isfinite(sig) & np.isfinite(fwd) & np.isfinite(inv_vol) & (sig != 0)
        if not m.any():
            return
        w = sig[m] * inv_vol[m] * TARGET_VOL
        if swap is not None:
            aw, lo, sh = np.abs(w), swap[0][m], swap[1][m]
            sw_as = np.nan_to_num(aw * np.where(w > 0, lo, sh)).astype(np.float32)
            sw_rev = np.nan_to_num(aw * np.where(w > 0, sh, lo)).astype(np.float32)
        for bk in self.baskets(s):
            a = self.acc.get(key + (bk,))
            if a is None:
                n = len(self.grid)
                a = self.acc[key + (bk,)] = [np.zeros(n, np.float32), np.zeros(n, np.int16), np.zeros(n, np.float32),
                                             np.zeros(n, np.float32), np.zeros(n, np.float32)]
            np.add.at(a[0], pos[m], (w * fwd[m]).astype(np.float32))
            np.add.at(a[1], pos[m], 1)
            np.add.at(a[2], pos[m], (np.abs(w) * cost).astype(np.float32))
            if swap is not None:
                np.add.at(a[3], pos[m], sw_as)
                np.add.at(a[4], pos[m], sw_rev)
            self.members.setdefault(bk, set()).add(s)

    def cells(self) -> list[dict]:
        years = _years(self.grid)
        rows = []
        for (rule, filt, tf, h, bk), (num, cnt, cst, sw_as, sw_rev) in self.acc.items():
            m = cnt >= MIN_MEMBERS.get(bk, 3)
            if m.sum() < MIN_SAMPLES:
                continue
            with np.errstate(invalid="ignore", divide="ignore"):
                ret = np.where(m, num / np.maximum(cnt, 1), np.nan).astype(float)
                cost = float(np.nanmean(np.where(m, cst / np.maximum(cnt, 1), np.nan)))
                swap = (np.where(m, sw_as / np.maximum(cnt, 1), np.nan).astype(float),
                        np.where(m, sw_rev / np.maximum(cnt, 1), np.nan).astype(float))
            r = _cell(m.astype(float), ret, h, years, cost, swap)
            if r:
                rows.append({"kind": "portfolio", "rule": rule, "filter": filt, "symbol": f"basket:{bk}", "tf": tf,
                             "h": h, "members": ",".join(sorted(self.members.get(bk, ()))), **r})
        return rows


def _inv_vol(close: pd.Series, h: int) -> np.ndarray:
    v = close.pct_change(fill_method=None).rolling(VOL_N, min_periods=VOL_N // 2).std() * math.sqrt(h)
    return (1.0 / v.where(v > 0)).to_numpy(dtype=float)


def sweep(cfg: dict, hist: FxHistory, end_ms: int, instruments: list[str] | None = None) -> pd.DataFrame:
    g = gate_config(cfg)
    insts = instruments or [s for s in cfg["dukascopy"]["instruments"] if not hist.symbol_bars(s, "H1").empty]
    cost = {}
    rows, port = [], []
    for s in insts:
        floor = float(g["spread_floor_bps"].get(guess_class(s, s)[0], g["spread_floor_bps"]["other"])) * 1e-4
        # the instrument's own median spread when wider than its class floor (XM bars: USDTRY, quiet crosses, CFDs
        # are several floors wide; 2026-12-19, the gate charges the wider of the two the same way)
        h1 = hist.symbol_bars(s, "H1")
        h1 = h1[h1["ts"] < end_ms]
        frac = (h1["spread_price"] / h1["close"]).where(lambda x: x > 0).median() if len(h1) else float("nan")
        cost[s] = max(floor, float(frac) if frac == frac else 0.0) + 2 * float(g["slippage_bps"]) * 1e-4  # round trip
    classes = {s: guess_class(s, s)[0] for s in insts}
    sw = _Swaps(hist, insts, cfg)
    for tf, horizons in TFS.items():
        bars = {}
        for s in insts:
            b = hist.symbol_bars(s, tf)
            b = b[b["ts"] < end_ms].set_index("ts")
            if len(b) >= 300:
                bars[s] = b
        bk = None
        if tf in PORT_TFS and bars:
            bk = _Baskets(np.unique(np.concatenate([b.index.to_numpy(dtype="int64") for b in bars.values()])),
                          classes)
        for s, b in bars.items():
            years = _years(b.index)
            close = b["close"].astype(float)
            fwd = {h: _excess(close.shift(-h) / close - 1) for h in horizons}
            trend = htf_trend(hist, s, tf, b.index, end_ms)
            vr = ta.vol_ratio(b["high"], b["low"], close, 14, 100).to_numpy(dtype=float)
            swh = {h: sw.paid(s, close, tf, h) for h in horizons}            # swaps per sample, if long / short
            if bk is not None:
                pos = np.searchsorted(bk.grid, b.index.to_numpy(dtype="int64"))
                iv = {h: _inv_vol(close, h) for h in PORT_TFS[tf]}
            for name, sig in rules(b, tf).items():
                sv = sig.to_numpy(dtype=float)
                for f in FILTERS:
                    x = apply_filter(sv, f, trend, vr)
                    for h in horizons:
                        r = _cell(x, fwd[h], h, years, cost[s], swh[h])
                        if r:
                            rows.append({"rule": name, "filter": f, "symbol": s, "tf": tf, "h": h, **r})
                        if bk is not None and h in PORT_TFS[tf]:
                            bk.add((name, f, tf, h), s, pos, x, fwd[h], iv[h], cost[s], swh[h])
            for name, sig in time_rules(b, tf).items():
                sv = sig.to_numpy(dtype=float)
                for h in horizons:
                    r = _cell(sv, fwd[h], h, years, cost[s], swh[h])
                    if r:
                        rows.append({"rule": name, "filter": "-", "symbol": s, "tf": tf, "h": h, **r})
                    if bk is not None and h in PORT_TFS[tf]:
                        bk.add((name, "-", tf, h), s, pos, sv, fwd[h], iv[h], cost[s], swh[h])
            if tf == "D1" and bk is not None:                 # CTA trend: time-series momentum, vol-scaled
                lr = np.log(close)
                for n in TSMOM:
                    sig = np.sign(lr - lr.shift(n)).to_numpy(dtype=float)
                    for h in TSMOM_H:
                        f_h = fwd[h] if h in fwd else _excess(close.shift(-h) / close - 1)
                        s_h = swh[h] if h in swh else sw.paid(s, close, tf, h)
                        bk.add((f"tsmom_{n}", "-", tf, h), s, pos, sig, f_h, _inv_vol(close, h), cost[s], s_h)
        if bk is not None:
            port += bk.cells()
            del bk
    rows += _pairs(hist, insts, end_ms, cost, sw)
    rows += _strength(hist, insts, end_ms, cost, sw)
    df = pd.DataFrame(rows)
    if df.empty and not port:
        return df
    from ..discovery.factors import bh

    parts = []
    for d in (df.assign(kind="single") if len(df) else df, pd.DataFrame(port)):
        if d.empty:
            continue
        d = d.copy()
        d["q"] = bh(d["p"].tolist())                    # single and portfolio cells: separate BH families
        d["lead"] = (d["q"] <= Q_MAX) & (d["net_bps"] > 0) & (d["years_same_sign"] >= 2 / 3) & (d["n_years"] >= 3)
        parts.append(d)
    df = pd.concat(parts, ignore_index=True)
    df = df.sort_values(["lead", "q", "t"], ascending=[False, True, False]).reset_index(drop=True)
    df.attrs["swaps"] = sw.note(insts)                  # the report's header line
    return df


def write_report(df: pd.DataFrame, end_ms: int, path: Path | None = None) -> Path:
    path = path or PROJECT_ROOT / "reports" / "fx_factors.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M")
    lines = [f"# FX rule sweep ({stamp})", "",
             f"- data: Dukascopy history (XM's own bars where Dukascopy has none) up to "
             f"{pd.Timestamp(end_ms, unit='ms'):%Y-%m-%d} (the FX gate's holdout, the newest year, is never used here)",
             f"- {len(df)} tests (classic rule x filter x instrument x timeframe x horizon; time rules; pairs on the "
             f"later 60 %; currency strength), Benjamini-Hochberg over all; lead = q <= {Q_MAX} and mean after a "
             "spread round trip and the swaps > 0 and the same sign in >= 2/3 of the years. Few leads is the expected "
             "result.",
             f"- {df.attrs.get('swaps', 'swaps: not recorded')}; `swap_bps` = swaps paid per sample on the side traded "
             "(included in net)",
             "- filter: `-` the rule alone, `htf` only with the higher timeframe's trend, `high_vol` / `low_vol` only "
             "while ATR(14) / ATR(100) is above / at most 1",
             "- **Leads, not evidence**: write a strategy (strategies/fx/, fx/indicators.py, FAMILY, PARAM_GRID small) "
             "and run the FX gate. 'reversed' = the rule works against its stated direction (e.g. momentum that "
             "reverts).",
             "- mean / net in bps of price per sample (unlevered) beyond holding the instrument (its mean return over "
             "the window is subtracted); h in bars of the timeframe", ""]
    if df.empty:
        lines.append("No data (fx_duka is empty: run `botterter fx duka`).")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path
    if "filter" not in df.columns:
        df = df.assign(filter="-")
    if "kind" not in df.columns:
        df = df.assign(kind="single")
    port, df = df[df["kind"] == "portfolio"], df[df["kind"] != "portfolio"]
    cols = ["rule", "filter", "symbol", "tf", "h", "side", "n", "mean_bps", "net_bps", "swap_bps", "t", "q",
            "years_same_sign"]
    if "swap_bps" not in df.columns:
        df = df.assign(swap_bps=0.0)
    if len(port) and "swap_bps" not in port.columns:
        port = port.assign(swap_bps=0.0)

    def table(d: pd.DataFrame) -> list[str]:
        out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        for r in d.itertuples(index=False):
            out.append(f"| {r.rule} | {r.filter} | {r.symbol} | {r.tf} | {r.h} | {r.side} | {r.n} | "
                       f"{r.mean_bps:+.2f} | {r.net_bps:+.2f} | {r.swap_bps:.2f} | {r.t:+.2f} | {r.q:.3f} | "
                       f"{r.years_same_sign:.0%} |")
        return out

    leads = df[df["lead"]]
    lines += [f"## Leads ({len(leads)})", ""] + (table(leads.head(60)) if len(leads) else ["none"])
    if len(port):
        pl = port[port["lead"]]
        sig = port[port["q"] <= Q_MAX]
        t_need = f"{sig['t'].abs().min():.2f}" if len(sig) else f"> {port['t'].abs().max():.2f} (none reached q)"
        lines += ["", f"## Portfolio tests ({len(port)} cells, their own BH; |t| needed for q <= {Q_MAX}: {t_need})",
                  "", "One basket per asset class and over all instruments, each signal sized to 1 % volatility over "
                  "the horizon, beyond holding the same instruments; mean / net in bps of the basket per sample "
                  "(module docstring). `tsmom_<n>` = daily time-series momentum over n days (CTA trend).", "",
                  f"### Portfolio leads ({len(pl)})", ""] + (table(pl.head(40)) if len(pl) else ["none"])
        lines += ["", "### Strongest 20 portfolio cells by |t|", ""]
        lines += table(port.reindex(port["t"].abs().sort_values(ascending=False).index).head(20))
    lines += ["", "## Strongest 40 by |t| (incl. non-leads)", ""]
    lines += table(df.reindex(df["t"].abs().sort_values(ascending=False).index).head(40))
    tests = pd.crosstab(df["rule"], df["filter"]).reindex(columns=list(FILTERS), fill_value=0)
    found = df[df["lead"]]
    found = pd.crosstab(found["rule"], found["filter"]).reindex(index=tests.index, columns=list(FILTERS),
                                                                  fill_value=0)
    lines += ["", "## Per rule (tests / leads by filter)", "",
              "| rule | " + " | ".join(FILTERS) + " |", "|---|" + "---|" * len(FILTERS)]
    for rule in found.sum(axis=1).sort_values(ascending=False, kind="stable").index:
        cells = [f"{tests.at[rule, f]} / {found.at[rule, f]}" if tests.at[rule, f] else "" for f in FILTERS]
        lines.append(f"| {rule} | " + " | ".join(cells) + " |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def run_sweep(cfg: dict, data_dir=None, now_ms: int | None = None, out: Path | None = None,
              on_cells=None) -> tuple[Path, int, int]:
    """on_cells(df): called with the full table (`botterter fx sweep` passes the demo lab's sync, fx/lab.py)."""
    g = gate_config(cfg)
    now_ms = now_ms or int(time.time() * 1000)
    end = now_ms - int(float(g["holdout_days"]) * 86_400_000)
    hist = FxHistory.load(cfg, data_dir, respect_cutoff=True)
    df = sweep(cfg, hist, end)
    p = write_report(df, end, out)
    if on_cells is not None:
        on_cells(df)
    return p, int(len(df)), int(df["lead"].sum()) if len(df) else 0
