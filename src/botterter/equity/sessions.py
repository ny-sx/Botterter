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
    import duckdb

    files = sorted((Path(data_dir) / "eq_klines" / f"ktype={EXT_KTYPE}").glob("year=*/*.parquet"))
    out = {}
    if not files or len(index) == 0:
        return out
    factor = (close / raw_close).ffill()
    targets = {p: fill_targets(index, p) for p in ("pre", "post")}
    want = pd.DataFrame({"ts_close": np.unique(np.concatenate(list(targets.values())))})
    con = duckdb.connect()
    con.register("want", want)
    flist = ", ".join(f"'{p.as_posix()}'" for p in files)
    syms = ", ".join(f"'{s}'" for s in symbols)
    bars = con.execute(f"select k.symbol, k.ts_close, k.close from read_parquet([{flist}], union_by_name=true) k "
                       f"join want w on k.ts_close = w.ts_close where k.symbol in ({syms})").df()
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
