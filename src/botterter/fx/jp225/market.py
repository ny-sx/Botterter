"""What an idea of the Nikkei lane sees: JP225's M1 bars with Tokyo's clock, the context markets and the releases of one
era. Eras: `old` (2018-2020) and `new` (2024 to the newest hidden days) are for research, `sealed` (2021-2023) is loaded
only by lab.seal_idea.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ...data.query import JP225_SEALED, connect, jp225_visible_end_ms
from ..servertime import utc_to_server_ms
from .holidays import tse_open

ERAS = ("old", "new")
SEALED = "sealed"
JST_MS = 9 * 3_600_000
MIN_MS = 60_000
CASH_CLOSE_LATER_FROM = date(2024, 11, 5)          # Tokyo closes at 15:30 instead of 15:00 since that day
CONTEXT = {"US500Cash": "us500", "US100Cash": "us100", "USDJPY": "usdjpy"}
HOUR_MS = 3_600_000
HOURLY_RUN = 6                                     # so many bars in a row an hour apart are no M1 bars
RANGE_BARS = 480                                   # M15 bars, about five trading days (GOLD's old_years.py does the same)


@dataclass(frozen=True)
class Market:
    """Every frame is sorted by ts (bar open, UTC ms); a bar is known at ts + 60,000.
    jp: ts, open, high, low, close, tick_volume, day (Tokyo date of the session, which begins at 07:00), hm (Tokyo clock as
        hhmm, 0530 = 530), cash_day (the stock exchange is open), cash_close (1500 or 1530)
    us500, us100, usdjpy: ts, open, high, low, close, tick_volume
    events: ts, currency, code, actual, forecast, prev: released by now
    schedule: day (Tokyo date), currency, code: which releases a day has, known beforehand; without their time"""
    jp: pd.DataFrame
    us500: pd.DataFrame
    us100: pd.DataFrame
    usdjpy: pd.DataFrame
    events: pd.DataFrame
    schedule: pd.DataFrame

    def until(self, now_ms: int) -> Market:
        """The market as it was at now_ms: closed bars and past releases only."""
        cut = {k: getattr(self, k) for k in ("jp", *CONTEXT.values())}
        cut = {k: f.iloc[:int(np.searchsorted(f["ts"].to_numpy(), now_ms - MIN_MS, side="right"))].copy()
               for k, f in cut.items()}
        return replace(self, **cut, events=self.events[self.events["ts"] <= now_ms].copy())


def tokyo(ts: np.ndarray) -> pd.DataFrame:
    """day, hm, cash_day and cash_close of UTC instants."""
    local = np.asarray(ts, dtype="int64") + JST_MS
    minute = local // MIN_MS % 1440
    day = pd.to_datetime((local - 7 * 3_600_000) // 86_400_000, unit="D")
    codes, days = pd.factorize(day)
    is_open = np.array([tse_open(d.date()) for d in days], dtype=bool)
    late = np.array([d.date() >= CASH_CLOSE_LATER_FROM for d in days], dtype=bool)
    return pd.DataFrame({"day": day, "hm": minute // 60 * 100 + minute % 60, "cash_day": is_open[codes],
                         "cash_close": np.where(late[codes], 1530, 1500)})


def era_range(era: str) -> tuple[int, int]:
    a, b = (int(pd.Timestamp(d, tz="UTC").timestamp() * 1000) for d in JP225_SEALED)
    return {"old": (0, a), SEALED: (a, b), "new": (b, jp225_visible_end_ms())}[era]


def minutes_only(bars: pd.DataFrame) -> pd.DataFrame:
    """The bars without the coarser ones the terminal mixes into its M1 history of USDJPY. Taken for a minute, such a bar
    tells its close up to a day early, and the check against looking ahead does not see it (found 2026-12-28).
    - 2018-01-02, 01-25, 02-01, 02-07, 02-08, 02-13, 03-11, 03-18: one bar with the prices and ticks of the whole session,
      then minutes without a tick. A real minute has one, so these go, and the bar before them.
    - 2018-05-02 to 2018-09-27: a bar an hour."""
    filled = (bars["tick_volume"] == 0).to_numpy()
    bars = bars[~(filled | np.append(filled[1:], False))].reset_index(drop=True)
    ts = bars["ts"].to_numpy()
    if len(ts) < HOURLY_RUN:
        return bars
    apart = np.diff(ts) >= HOUR_MS
    alone = (ts % HOUR_MS == 0) & (np.append(apart, False) | np.append(False, apart))
    run = np.cumsum(np.append(True, alone[1:] != alone[:-1]))
    hourly = alone & (np.bincount(run)[run] >= HOURLY_RUN)
    return bars[~hourly].reset_index(drop=True)


def _events(con, a: int, b: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    e = con.execute("select ts, currency, event_code as code, actual, forecast, prev from fx_calendar where ts >= ? and "
                    "ts < ? and currency in ('JPY', 'USD') and importance >= 2 order by ts, code", [a, b]).df()
    plan = pd.DataFrame({"day": tokyo(e["ts"].to_numpy())["day"], "currency": e["currency"], "code": e["code"]})
    return e, plan.drop_duplicates().reset_index(drop=True)


def load(era: str, data_dir: Path | None = None) -> Market:
    """The market of a research era."""
    if era not in ERAS:
        raise ValueError(f"era must be one of {ERAS}: the sealed years are only for `botterter fx jp225 seal`")
    return _load(era, data_dir)


def _load(era: str, data_dir: Path | None = None) -> Market:
    a, b = era_range(era)
    con = connect(data_dir, respect_cutoff=False)      # cut here by the lane's own rule: the calendar's usual cut is a year
    try:
        cols = "ts, open, high, low, close, tick_volume"
        jp = con.execute(f"select {cols}, spread from fx_jp225_m1 where ts >= ? and ts < ? order by ts", [a, b]).df()
        ctx = {v: con.execute(f"select {cols} from fx_jp225_ctx where symbol like ? and ts >= ? and ts < ? order by ts",
                              [f"{k}%", a, b]).df() for k, v in CONTEXT.items()}
        if jp.empty or any(f.empty for f in ctx.values()):
            raise ValueError("no bars: `botterter fx jp225 bars` reads them")
        events, schedule = _events(con, int(jp["ts"].iloc[0]), b)     # the calendar begins years before the bars
    finally:
        con.close()
    jp, ctx = minutes_only(jp), {k: minutes_only(f) for k, f in ctx.items()}
    return Market(jp=pd.concat([jp, tokyo(jp["ts"].to_numpy())], axis=1), events=events, schedule=schedule, **ctx)


def spread_and_slippage(jp: pd.DataFrame, costs: dict[str, Any], era: str) -> tuple[np.ndarray, np.ndarray]:
    """Points per bar: the spread, and the slippage of each fill.

    New era: the recorded spread. Before it (old, sealed) a share of the recent M15 range as large as today's: the recorded
    one was several times today's against the range. The slippage is such a share everywhere. Around the reopening and
    Tokyo's opening the real spread was wider than the M1 bars say (14 days of ticks, 2026-12-27): morning_excess adds
    that, as a factor by Tokyo half hour."""
    q = jp["ts"].to_numpy() // (15 * MIN_MS)
    g = jp.groupby(q)
    r = (g["high"].max() - g["low"].min()).rolling(RANGE_BARS, min_periods=20).median().shift(1).bfill()
    rng = r.reindex(q).to_numpy()
    factor = np.ones(len(jp))
    half = jp["hm"].to_numpy() // 100 * 100 + np.where(jp["hm"].to_numpy() % 100 >= 30, 30, 0)
    for hm, f in costs["morning_excess"].items():
        factor[half == int(hm)] = float(f)
    spread = jp["spread"].to_numpy(float) if era == "new" else costs["range_share"] * rng
    return spread * factor, costs["slippage_share"] * rng


def session_ends(ts: np.ndarray, rule: str) -> np.ndarray:
    """For each bar the index of the bar at whose close a position is closed at the latest: the last one before the
    daily break (23:50 server time, or the last bar before a pause of an hour)."""
    minute = utc_to_server_ms(ts, rule) // MIN_MS % 1440
    last = np.append(np.diff(ts) > 3_600_000, True) | (minute == 23 * 60 + 49)
    at = np.where(last)[0]
    return at[np.searchsorted(at, np.arange(len(ts)))]
