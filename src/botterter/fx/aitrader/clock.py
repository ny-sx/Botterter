"""When the AI trader looks, when an entry is not allowed and when a position must be closed."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pandas as pd

from ..servertime import offset_s, server_to_utc_ms, utc_to_server_ms

JST = timezone(timedelta(hours=9))
MIN_MS, DAY_MS = 60_000, 86_400_000


def slot_at(now_ms: int, c: dict) -> int:
    """The newest hourly mark (minute `times.minute`) at or before now."""
    m = c["times"]["minute"] * MIN_MS
    return (now_ms - m) // 3_600_000 * 3_600_000 + m


def kind(slot_ms: int, c: dict) -> str | None:
    """trade | lessons | None (nothing to do). The hours after midnight belong to the day before."""
    t = datetime.fromtimestamp(slot_ms / 1000, JST)
    if t.weekday() == 5 and t.hour == c["times"]["lessons_saturday_hour"]:
        return "lessons"
    day = (t - timedelta(days=1)) if t.hour < 6 else t
    return "trade" if day.weekday() < 5 and t.hour in c["times"]["hours"] else None


def slots_between(after_ms: int, before_ms: int, c: dict) -> list[int]:
    """The trade slots after `after_ms` and before `before_ms`."""
    return [s for s in range(slot_at(after_ms, c) + 3_600_000, before_ms, 3_600_000) if kind(s, c) == "trade"]


def day_start(day: str) -> int:
    """00:00 Tokyo of a date (UTC ms)."""
    return int(datetime.fromisoformat(str(day)).replace(tzinfo=JST).timestamp() * 1000)


def count_start(c: dict) -> int:
    """The morning of the first counted day: the hours after midnight still belong to the evening before."""
    return day_start(c["count_from"]) + 6 * 3_600_000


def end_of_count(exits: list[int], now_ms: int, c: dict) -> int:
    """The first moment that no longer counts: after judge.deadline, or after the later one when fewer than
    judge.pace_per_week trades a week had closed up to judge.pace_check. Only the number of trades is used."""
    j = c["judge"]
    first, check = day_start(c["count_from"]), day_start(j["pace_check"]) + DAY_MS
    slow = now_ms >= check and sum(first <= e < check for e in exits) / ((check - first) / (7 * DAY_MS)) < j["pace_per_week"]
    return day_start(j["extended_deadline"] if slow else j["deadline"]) + DAY_MS


def server_day(ts_ms: int, rule: str) -> str:
    return pd.Timestamp(utc_to_server_ms(ts_ms, rule), unit="ms").strftime("%Y-%m-%d")


def _summer_gap_ms(utc_ms: int) -> int:
    """The exchange follows New York: in the weeks when only the US is on summer time it closes an hour earlier on the
    server's clock (the EAs do the same)."""
    return (offset_s("ny_close", utc_ms) - offset_s("eet", utc_ms)) * 1000


def forced_close(ts_ms: int, c: dict, early: dict[str, str]) -> int:
    """The next time (UTC ms) after ts at which every position is closed: Friday evening, or before an early close."""
    rule = c["data"]["server_time"]
    day = pd.Timestamp(utc_to_server_ms(ts_ms, rule), unit="ms").normalize()
    for k in range(9):
        d = day + pd.Timedelta(days=k)
        key = d.strftime("%Y-%m-%d")
        if key in early:
            wall = pd.Timestamp(f"{key} {early[key]}") - pd.Timedelta(minutes=c["rules"]["early_flat_min"])
        elif d.weekday() == 4:
            wall = pd.Timestamp(f"{key} {c['rules']['friday_flat']}")
        else:
            continue
        utc = server_to_utc_ms(int(wall.value // 1_000_000), rule)
        utc -= _summer_gap_ms(utc)
        if utc > ts_ms:
            return utc
    raise ValueError("no closing time within nine days")


def market_closed(ts_ms: int, c: dict, lim: dict) -> bool:
    """The daily break and the weekend, with the quiet minutes after the open."""
    s = pd.Timestamp(utc_to_server_ms(ts_ms, c["data"]["server_time"]) + _summer_gap_ms(ts_ms), unit="ms")
    m = s.hour * 60 + s.minute
    return (s.weekday() >= 5 or m < lim["daily_open_hour"] * 60 + lim["daily_open_minute"] + lim["open_quiet_min"]
            or m >= lim["daily_close_hour"] * 60 + lim["daily_close_minute"] - lim["no_entry_before_close_min"])


def no_entry(ts_ms: int, c: dict, lim: dict, windows: list[dict]) -> str | None:
    """Why no trade may start at this time, or None. windows: releases.ahead()."""
    if market_closed(ts_ms, c, lim):
        return "market closed"
    if forced_close(ts_ms, c, lim["early_closes"]) - ts_ms < c["rules"]["before_forced_min"] * MIN_MS:
        return "close before the weekend or an early close"
    s = ts_ms / 1000
    w = next((w for w in windows if w["from"] <= s <= w["to"]), None)
    return f"US release: {w['name']}" if w else None
