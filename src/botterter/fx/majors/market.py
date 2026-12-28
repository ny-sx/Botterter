"""What an idea of the major currencies lane sees: the pairs' M1 bars with the clocks of Tokyo, London and New York, and
the releases of one era. Eras: `old` (2018-10 .. 2020) and `new` (2024 to the newest hidden days) are for research; the
sealed ones (2015-2016 and 2021-2023) are loaded only by lab.seal_idea.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from ...data.query import (MAJORS_FROM, MAJORS_SEALED, MAJORS_SEALED_VIEW, MAJORS_VIEW, connect, majors_visible_end_ms)
from ..servertime import server_to_utc_ms, utc_to_server_ms

ERAS = ("old", "new")
SEALED = ("sealed_2015", "sealed_2021")
CURRENCIES = ("EUR", "GBP", "JPY", "USD")
MIN_MS, HOUR_MS, DAY_MS = 60_000, 3_600_000, 86_400_000
FIRST_BAR_SHARE = 0.20           # of a day's ticks in its first bar: that bar is the day. Since 2018-10 at most 9 %
HOURLY_RUN = 6                   # so many bars in a row an hour apart are no M1 bars
STALE_MS = 10 * MIN_MS           # a price older than this is no price
CLOCKS = {"tk": "Asia/Tokyo", "ldn": "Europe/London", "ny": "America/New_York"}
RELEASE = 3                      # the calendar's highest importance
ALL_DAY = 1                      # its time_mode for an event with a date only


@dataclass(frozen=True)
class Market:
    """Every frame is sorted by ts (bar open, UTC ms); a bar is known at ts + 60,000.
    bars: by pair: ts, open, high, low, close (bid), tick_volume, day (the currency day, which begins at 17:00 New York;
        Sunday evening is Monday), tk, ldn, ny (the clocks of Tokyo, London and New York as hhmm, 0530 = 530)
    events: ts, currency, code, importance (2 or 3), actual, forecast, prev: released by now
    schedule: day, currency, code, importance: which releases a day has, known beforehand; without their time"""
    bars: dict[str, pd.DataFrame]
    events: pd.DataFrame
    schedule: pd.DataFrame

    def until(self, now_ms: int) -> Market:
        """The market as it was at now_ms: closed bars and past releases only."""
        cut = {p: f.iloc[:int(np.searchsorted(f["ts"].to_numpy(), now_ms - MIN_MS, side="right"))].copy()
               for p, f in self.bars.items()}
        return replace(self, bars=cut, events=self.events[self.events["ts"] <= now_ms].copy())

    def closes(self, step_min: int) -> pd.DataFrame:
        """The pairs side by side: the last price known at every full step (index: UTC ms). NaN where the last bar is
        more than ten minutes old, as at weekends."""
        step = step_min * MIN_MS
        ends = [(int(f["ts"].iloc[0]), int(f["ts"].iloc[-1])) for f in self.bars.values() if len(f)]
        if not ends:
            return pd.DataFrame(columns=list(self.bars), dtype=float)
        at = np.arange(-(-min(a for a, _ in ends) // step) * step, max(b for _, b in ends) + MIN_MS + 1, step)
        side = {p: price_at(f["ts"].to_numpy(), f["close"].to_numpy(float), at) for p, f in self.bars.items()}
        return pd.DataFrame(side, index=pd.Index(at, name="ts")).dropna(how="all")


def price_at(ts: np.ndarray, close: np.ndarray, at: np.ndarray) -> np.ndarray:
    """The last close known at each instant, NaN when it is stale."""
    if not len(ts):
        return np.full(len(at), np.nan)
    i = np.searchsorted(ts, at - MIN_MS, side="right") - 1
    ok = (i >= 0) & (at - ts[i] - MIN_MS <= STALE_MS)
    return np.where(ok, close[i], np.nan)


def point(pair: str) -> float:
    return 0.001 if pair.endswith("JPY") else 0.00001


def currency_day(ts: np.ndarray) -> np.ndarray:
    """Days since 1970 of the currency day an instant belongs to: it begins at 17:00 in New York."""
    return np.atleast_1d(utc_to_server_ms(np.asarray(ts, dtype="int64"), "ny_close")) // DAY_MS


def day_start(day: np.ndarray) -> np.ndarray:
    """The instant a currency day begins."""
    return np.atleast_1d(server_to_utc_ms(np.asarray(day, dtype="int64") * DAY_MS, "ny_close"))


def clocks(ts: np.ndarray) -> pd.DataFrame:
    """day, tk, ldn and ny of UTC instants. The offsets are looked up once per hour: they change at full hours only."""
    ts = np.asarray(ts, dtype="int64")
    code, hours = pd.factorize(ts // HOUR_MS)
    utc = pd.to_datetime(hours * HOUR_MS, unit="ms", utc=True)
    out = {"day": pd.to_datetime(currency_day(hours * HOUR_MS)[code], unit="D")}
    for name, zone in CLOCKS.items():
        offset = (utc.tz_convert(zone).tz_localize(None) - utc.tz_localize(None)).total_seconds().to_numpy()
        minute = (ts // MIN_MS + (offset // 60).astype("int64")[code]) % 1440
        out[name] = (minute // 60 * 100 + minute % 60).astype("int16")
    return pd.DataFrame(out)


def minutes_only(bars: pd.DataFrame, rule: str) -> pd.DataFrame:
    """The bars without the daily and hourly ones the terminal mixes into its M1 history before 2018-10. Taken for a
    minute, such a bar tells its close up to a day early, and the check against looking ahead cannot see it.

    Daily: the first bar of a server day holds a large part of the day's ticks; what follows on that day is made up, so
    the whole day goes. Sundays whose first bar is the evening's hour go the same way. The made-up bars have 0 ticks,
    but not GBPJPY's, so that mark alone misses days (2026-12-28); it is kept for a day whose first bar lies before the era.
    Hourly: known by their distance. No bar since 2018-10 is taken out."""
    if bars.empty:
        return bars
    day = utc_to_server_ms(bars["ts"].to_numpy(), rule) // DAY_MS
    ticks = bars["tick_volume"].groupby(day)
    large = ticks.transform("first") > FIRST_BAR_SHARE * ticks.transform("sum")
    bad = (large | (ticks.transform("min") == 0)).to_numpy()
    bars = bars[~bad].reset_index(drop=True)
    ts = bars["ts"].to_numpy()
    if len(ts) < HOURLY_RUN:
        return bars
    apart = np.diff(ts) >= HOUR_MS
    alone = (ts % HOUR_MS == 0) & (np.append(apart, False) | np.append(False, apart))
    run = np.cumsum(np.append(True, alone[1:] != alone[:-1]))
    hourly = alone & (np.bincount(run)[run] >= HOURLY_RUN)
    return bars[~hourly].reset_index(drop=True)


def era_range(era: str) -> tuple[int, int]:
    day = lambda d: int(pd.Timestamp(d, tz="UTC").timestamp() * 1000)  # noqa: E731
    (a1, b1), (a2, b2) = ((day(a), day(b)) for a, b in MAJORS_SEALED)
    return {"sealed_2015": (a1, b1), "old": (day(MAJORS_FROM), a2), "sealed_2021": (a2, b2),
            "new": (b2, majors_visible_end_ms())}[era]


def load(era: str, j: dict[str, Any], data_dir: Path | None = None, material: tuple[str, ...] = ()) -> Market:
    """The market of a research era: the traded pairs and the named pairs to look at."""
    if era not in ERAS:
        raise ValueError(f"era must be one of {ERAS}: the sealed years are only for `botterter fx majors seal`")
    return without_spread(_load(era, j, data_dir, material))


def without_spread(m: Market) -> Market:
    """The recorded spread is not the real one (config costs), so no idea sees it."""
    return replace(m, bars={p: f.drop(columns="spread", errors="ignore") for p, f in m.bars.items()})


def _load(era: str, j: dict[str, Any], data_dir: Path | None = None, material: tuple[str, ...] = ()) -> Market:
    a, b = era_range(era)
    view = MAJORS_SEALED_VIEW if era in SEALED else MAJORS_VIEW
    con = connect(data_dir, respect_cutoff=False)      # cut here by the lane's own rule, the calendar too
    try:
        have = {r[0] for r in con.execute("show tables").fetchall()}
        bars = {p: con.execute(f"select ts, open, high, low, close, tick_volume, spread from {view} where symbol = ? "
                               "and ts >= ? and ts < ? order by ts", [p + j["symbol_suffix"], a, b]).df()
                for p in (*j["pairs"], *material)} if view in have else {}
        if not bars or any(f.empty for f in bars.values()):
            raise ValueError("no bars: `botterter fx majors bars` reads them")
        e = con.execute("select ts, currency, event_code as code, importance, actual, forecast, prev, time_mode from "
                        f"fx_calendar where ts >= ? and ts < ? and currency in {CURRENCIES} and importance >= 2 "
                        "order by ts, currency, code", [a, b]).df()
    finally:
        con.close()
    for p, f in bars.items():
        f = minutes_only(f, j["server_time"])
        bars[p] = pd.concat([f, clocks(f["ts"].to_numpy())], axis=1)
    # an event with a date only stands at 00:00 of that date
    day = np.where(e["time_mode"] == ALL_DAY, e["ts"] // DAY_MS, currency_day(e["ts"].to_numpy()))
    plan = pd.DataFrame({"day": pd.to_datetime(day, unit="D"), "currency": e["currency"], "code": e["code"],
                         "importance": e["importance"]})
    events = e[e["time_mode"] != ALL_DAY].drop(columns="time_mode").reset_index(drop=True)
    return Market(bars=bars, events=events, schedule=plan.drop_duplicates().reset_index(drop=True))


def releases(m: Market) -> np.ndarray:
    """The instants of the releases of the highest importance."""
    return np.unique(m.events.loc[m.events["importance"] >= RELEASE, "ts"].to_numpy("int64"))


def spread_and_slippage(pair: str, f: pd.DataFrame, at: np.ndarray,
                        costs: dict[str, Any]) -> tuple[np.ndarray, np.ndarray]:
    """Price units per bar: the spread, and the slippage of each fill. at: releases(m)."""
    table = costs["spread_bps"][pair]
    ny = f["ny"].to_numpy().astype("int64")
    half = ny // 100 * 100 + np.where(ny % 100 >= 30, 30, 0)
    bps = np.full(len(f), float(table["day"]))
    for hm, v in table.items():
        if hm != "day":
            bps[half == int(hm)] = float(v)
    spread = np.maximum(bps / 1e4 * f["open"].to_numpy(float),
                        f["spread"].to_numpy(float) * point(pair) * costs["real_over_recorded"][pair])
    ts = f["ts"].to_numpy()
    if len(at):
        i = np.clip(np.searchsorted(at, ts), 0, len(at) - 1)
        spread = spread * np.where((at[i] >= ts) & (at[i] < ts + MIN_MS), costs["release_factor"], 1.0)
    return spread, costs["slippage_share"] * spread
