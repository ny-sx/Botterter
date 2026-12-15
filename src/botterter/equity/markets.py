"""Market sessions and time conversion for the moomoo domain.

moomoo K-line `time_key` strings are local exchange time ("YYYY-MM-DD HH:MM:SS"): Asia/Tokyo for JP, America/New_York
for US (DST handled by the zone). Daily bars carry 00:00:00. botterter stores UTC epoch ms:
- ts        bar open (daily: the session open of that date)
- ts_close  when the bar is final and may be used. Daily: the session close, taken CONSERVATIVELY as the latest
            regular close (JP 15:30 since 2024-11-05, 15:00 before; US 16:00, also on 13:00 early-close days), so a
            cross-market rule never sees a close before it existed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import time
from zoneinfo import ZoneInfo

import pandas as pd


@dataclass(frozen=True)
class Session:
    market: str
    tz: str
    open: time
    close: time            # conservative (latest) regular close
    currency: str


SESSIONS = {
    "JP": Session("JP", "Asia/Tokyo", time(9, 0), time(15, 30), "JPY"),
    "US": Session("US", "America/New_York", time(9, 30), time(16, 0), "USD"),
}

# botterter bar names -> (moomoo KLType attribute, bar length in minutes; 0 = one session)
KTYPES = {"1d": ("K_DAY", 0), "60m": ("K_60M", 60), "30m": ("K_30M", 30), "15m": ("K_15M", 15),
          "5m": ("K_5M", 5), "1m": ("K_1M", 1),
          # all sessions (2026-12-15): overnight 20:00-04:00, pre 04:00-09:30, regular, post 16:00-20:00 ET.
          # moomoo history: pre / post since ~2019, overnight since ~2023.
          "60m_ext": ("K_60M", 60)}


def is_extended(ktype: str) -> bool:
    return ktype.endswith("_ext")


def us_session(local_close_hhmm: int) -> str:
    """Session of a US bar from its END time (HHMM, New York): overnight | pre | regular | post."""
    t = local_close_hhmm
    if 400 < t <= 930:
        return "pre"
    if 930 < t <= 1600:
        return "regular"
    if 1600 < t <= 2000:
        return "post"
    return "overnight"


def market_of(code: str) -> str:
    """'US.AAPL' -> 'US', 'JP.7203' -> 'JP'."""
    mk = code.split(".", 1)[0].upper()
    if mk not in SESSIONS:
        raise ValueError(f"unsupported market in code {code!r} (expected JP.* or US.*)")
    return mk


def local_to_utc_ms(local: pd.Series, tz: str) -> pd.Series:
    """Naive local timestamps -> UTC epoch ms. Nonexistent / ambiguous DST instants never occur in session hours."""
    t = pd.to_datetime(local).dt.tz_localize(ZoneInfo(tz), nonexistent="shift_forward", ambiguous="raise")
    return t.dt.tz_convert("UTC").astype("datetime64[ms, UTC]").astype("int64")


def at_local_time(dates: pd.Series, t: time, tz: str) -> pd.Series:
    """Dates ('YYYY-MM-DD') at local wall time t -> UTC epoch ms."""
    return local_to_utc_ms(pd.to_datetime(dates) + pd.Timedelta(hours=t.hour, minutes=t.minute), tz)
