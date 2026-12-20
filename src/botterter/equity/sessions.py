"""When an equity strategy trades: its EXECUTION point (human request 2026-12-15: extended hours are in scope).

A strategy or hypothesis decides on day t's row (data known at the close of t, plus anything known before its
information cut) and trades at its execution point, the first one after the close of t:

  point   information cut (ET)   fill price used by screens / the gate          live order window (ET)
  close   16:00 t                regular close of t+1 (the default)              t+1, close - 15 min .. close - 3 min
  post    17:00 t                last trade 19:00-20:00 t (post-market)          t, 19:00 .. 19:50 (no half days)
  pre     06:30 t+1              last trade 08:00-09:00 t+1 (pre-market)         t+1, 08:00 .. 08:50
  open    06:30 t+1              regular open of t+1                             t+1, 09:31 .. 09:45

The position is held until the same point of a later day, so returns run fill to fill. Information after the close
of t that a strategy may use (post / pre / open): earnings releases accepted before the cut (`md.pending_earnings()`).
Fills outside the regular session pay a wider spread: config/moomoo.yaml costs.session_spread_mult (an assumption
until paper fills measure it). pre / post prices come from the all-session 60m bars (eq_klines ktype=60m_ext, since
~2019); a strategy on them has a shorter history than the 2015+ daily bars.
"""
from __future__ import annotations

from datetime import time
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from ..fsutil import replace_atomic

NY = ZoneInfo("America/New_York")
POINTS = ("close", "post", "pre", "open")
# (information cut: day offset, time), (fill bar end: day offset, time) and live window (day offset, start, deadline)
SPEC = {
    "close": {"cut": (0, time(16, 0)), "fill": (1, None), "window": (1, None, None), "moomoo_session": "RTH"},
    "post": {"cut": (0, time(17, 0)), "fill": (0, time(20, 0)), "window": (0, time(19, 0), time(19, 50)),
             "moomoo_session": "ETH"},
    "pre": {"cut": (1, time(6, 30)), "fill": (1, time(9, 0)), "window": (1, time(8, 0), time(8, 50)),
            "moomoo_session": "ETH"},
    "open": {"cut": (1, time(6, 30)), "fill": (1, None), "window": (1, time(9, 31), time(9, 45)),
             "moomoo_session": "RTH"},
}
EXT_KTYPE = "60m_ext"


ORDER = {"pre": 0, "open": 1, "close": 2, "post": 3}      # within a US trading day
ENTRY_DAY = {"pre": 1, "open": 1, "close": 1, "post": 0}   # trading days from decision row t to the entry


def check_exit(entry: str, exit: str | None) -> str | None:
    """A session-holding exit point: None (hold to the next entry) or another point."""
    if exit is None:
        return None
    check_point(exit)
    if exit == entry:
        raise ValueError(f"EXIT {exit!r} equals EXECUTION: leave EXIT None to hold from one {entry} to the next")
    return exit


def check_point(point: str) -> str:
    if point not in POINTS:
        raise ValueError(f"EXECUTION must be one of {POINTS}, not {point!r}")
    return point


def _at(days: pd.DatetimeIndex, t: time) -> np.ndarray:
    d = pd.DatetimeIndex(days).tz_localize(None).normalize() + pd.Timedelta(hours=t.hour, minutes=t.minute)
    return d.tz_localize(NY).tz_convert("UTC").as_unit("ms").asi8.astype("int64")


def next_days(index: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The next trading day of each row (the following row; the last row: the next business day)."""
    idx = pd.DatetimeIndex(index)
    if len(idx) == 0:
        return idx
    last = idx[-1] + pd.offsets.BDay(1)
    return pd.DatetimeIndex(list(idx[1:]) + [last])


def cut_ms(index: pd.DatetimeIndex, point: str) -> np.ndarray:
    """UTC ms of each row's information cut."""
    off, t = SPEC[point]["cut"]
    days = next_days(index) if off else pd.DatetimeIndex(index)
    return _at(days, t)


def fill_targets(index: pd.DatetimeIndex, point: str) -> np.ndarray:
    """UTC ms of the END of the 60m_ext bar whose close is the fill price of each row (pre / post only)."""
    off, t = SPEC[point]["fill"]
    days = next_days(index) if off else pd.DatetimeIndex(index)
    return _at(days, t)


def load_ext_fills(data_dir: Path, index: pd.DatetimeIndex, symbols: list[str], raw_close: pd.DataFrame,
                   close: pd.DataFrame, end_ms: int | None, half_days: set[str] | None = None) -> dict[str, pd.DataFrame]:
    """{'pre': frame, 'post': frame} of adjusted fill prices (index = decision day t). Unadjusted bar closes are
    scaled by the daily adjustment factor (close / raw close) of the fill's own trading day. Rows whose fill would be
    after end_ms, half-day post sessions and hours without trades are NaN."""
    from ..data.query import duck

    files = sorted((Path(data_dir) / "eq_klines" / f"ktype={EXT_KTYPE}").glob("year=*/*.parquet"))
    out = {}
    if not files or len(index) == 0:
        return out
    factor = (close / raw_close).ffill()
    targets = {p: fill_targets(index, p) for p in ("pre", "post")}
    want = pd.DataFrame({"ts_close": np.unique(np.concatenate(list(targets.values())))})
    con = duck()
    con.register("want", want)
    flist = ", ".join(f"'{p.as_posix()}'" for p in files)
    syms = ", ".join(f"'{s}'" for s in symbols)
    bars = con.execute(f"select k.symbol, k.ts_close, k.close from read_parquet([{flist}], union_by_name=true) k "
                       f"join want w on k.ts_close = w.ts_close where k.symbol in ({syms}) and k.close > 0").df()
    con.close()
    piv = bars.pivot_table(index="ts_close", columns="symbol", values="close", aggfunc="last")
    nxt = next_days(index)
    for p, tg in targets.items():
        raw = piv.reindex(index=tg, columns=symbols)
        raw.index = index
        fday = index if SPEC[p]["fill"][0] == 0 else nxt
        f = factor.reindex(index=fday, columns=symbols).ffill()
        f.index = index
        px = raw * f.fillna(1.0)
        if end_ms is not None:
            px[tg > end_ms] = np.nan
        if p == "post" and half_days:
            px[[d.strftime("%Y-%m-%d") in half_days for d in index]] = np.nan
        out[p] = px
    return out


def live_window(day: str, point: str, close_ts: float) -> tuple[float, float]:
    """(start, deadline) epoch seconds of the live order window on `day` (the execution day). close_ts = that day's
    regular close (the calendar knows half days); the close point is handled by the runtime's own settings."""
    _, start, end = SPEC[point]["window"]
    d = pd.Timestamp(day).normalize()

    def ts(t: time) -> float:
        return pd.Timestamp(d.year, d.month, d.day, t.hour, t.minute, tz=NY).timestamp()

    return ts(start), ts(end)


# ---- daily extended-session summary (features) ---------------------------------------------------------------------
EXT_DAILY_FILE = "eq_ext_daily.parquet"
EXT_DAILY_COLS = ("pre_last", "pre_vol", "post_last", "post_vol", "on_last", "on_vol", "reg_vol")


def summarize_ext_bars(bars: pd.DataFrame) -> pd.DataFrame:
    """One row per (symbol, date) from 60m_ext bars (unadjusted): the last price and the volume (shares) of the
    overnight part before the date (bars ending 00:00-04:00), pre (04:00-09:30), regular and post (16:00-20:00)."""
    if bars.empty:
        return pd.DataFrame(columns=["symbol", "date", *EXT_DAILY_COLS])
    end = pd.to_datetime(bars["ts_close"], unit="ms", utc=True).dt.tz_convert(NY)
    hm = end.dt.hour * 100 + end.dt.minute
    sess = np.select([(hm > 0) & (hm <= 400), (hm > 400) & (hm <= 930), (hm > 930) & (hm <= 1600),
                      (hm > 1600) & (hm <= 2000)], ["on", "pre", "reg", "post"], "late")
    df = pd.DataFrame({"symbol": bars["symbol"].to_numpy(), "date": end.dt.strftime("%Y-%m-%d").to_numpy(),
                       "sess": sess, "ts": bars["ts_close"].to_numpy(), "close": bars["close"].to_numpy(),
                       "volume": bars["volume"].to_numpy()})
    df = df[(df["sess"] != "late") & (df["close"] > 0)].sort_values("ts")     # all-zero bars: no trade
    g = df.groupby(["symbol", "date", "sess"])
    agg = pd.DataFrame({"last": g["close"].last(), "vol": g["volume"].sum()}).unstack("sess")
    out = pd.DataFrame(index=agg.index)
    for s in ("pre", "post", "on"):
        out[f"{s}_last"] = agg["last"][s] if ("last", s) in agg.columns else np.nan
        out[f"{s}_vol"] = agg["vol"][s] if ("vol", s) in agg.columns else np.nan
    out["reg_vol"] = agg["vol"]["reg"] if ("vol", "reg") in agg.columns else np.nan
    return out.reset_index()


def build_ext_daily(data_dir: Path) -> int:
    """Rebuild data/eq_ext_daily.parquet from every 60m_ext file (one file at a time: low memory). Returns rows."""
    files = sorted((Path(data_dir) / "eq_klines" / f"ktype={EXT_KTYPE}").glob("year=*/*.parquet"))
    parts = [summarize_ext_bars(pd.read_parquet(p, columns=["symbol", "ts_close", "close", "volume"])) for p in files]
    out = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=["symbol", "date", *EXT_DAILY_COLS])
    out = out.drop_duplicates(["symbol", "date"], keep="last")
    tmp = Path(data_dir) / (EXT_DAILY_FILE + ".tmp")
    out.to_parquet(tmp, index=False)
    replace_atomic(tmp, Path(data_dir) / EXT_DAILY_FILE)
    return len(out)


def load_ext_daily(data_dir: Path, index: pd.DatetimeIndex, symbols: list[str], end_ms: int | None
                   ) -> dict[str, pd.DataFrame]:
    """{column: days x symbols} of the daily extended-session summary, unadjusted. Rows of dates after end_ms are
    dropped (a date's post session ends at 20:00 ET: the caller shifts post columns by one row)."""
    p = Path(data_dir) / EXT_DAILY_FILE
    if not p.exists() or len(index) == 0:
        return {}
    d = pd.read_parquet(p)
    d = d[d["symbol"].isin(symbols)]
    if end_ms is not None:
        cut = pd.Timestamp(end_ms, unit="ms", tz="UTC").tz_convert(NY).strftime("%Y-%m-%d")
        d = d[d["date"] <= cut]
    d = d.assign(t=pd.to_datetime(d["date"], utc=True))
    return {c: d.pivot_table(index="t", columns="symbol", values=c, aggfunc="last").reindex(index=index,
                                                                                         columns=symbols)
            for c in EXT_DAILY_COLS}
