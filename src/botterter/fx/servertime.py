"""MT5 trade-server clock <-> UTC.

MetaTrader 5 returns bar and tick times as seconds / milliseconds since 1970 *in the trade server's wall clock*, as if
that clock were UTC, and it reads the from / to arguments of history requests the same way. XM's servers run at
UTC+2 in winter and UTC+3 in summer. Everything in the lake is UTC epoch ms, so every MT5 time passes through this
module and nowhere else.

Rules (config/fx.yaml `server_time`):
- ny_close: server clock = New York wall clock + 7 h (00:00 server = 17:00 New York, the FX day roll); the DST switch
  follows the US. The usual broker convention; XM's is not verified yet: `botterter fx check` measures today's offset.
- eet: Europe/Athens wall clock (the DST switch follows the EU, ~3 weeks a year differ from ny_close).
- fixed:+H: a constant offset of H hours (e.g. fixed:+2).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

_NY = ZoneInfo("America/New_York")
_ATHENS = ZoneInfo("Europe/Athens")
_FIXED = re.compile(r"^fixed:([+-]\d+(?:\.\d+)?)$")


def check_rule(rule: str) -> str:
    if rule in ("ny_close", "eet") or _FIXED.match(rule):
        return rule
    raise ValueError(f"server_time must be ny_close, eet or fixed:+H, got {rule!r}")


def offset_s(rule: str, utc_ms: int) -> int:
    """Server clock minus UTC, in seconds, at the UTC instant `utc_ms`."""
    check_rule(rule)
    t = datetime.fromtimestamp(utc_ms / 1000, tz=timezone.utc)
    if rule == "ny_close":
        return int(t.astimezone(_NY).utcoffset().total_seconds()) + 7 * 3600
    if rule == "eet":
        return int(t.astimezone(_ATHENS).utcoffset().total_seconds())
    return int(round(float(_FIXED.match(rule).group(1)) * 3600))


def utc_to_server_s(utc_ms: int, rule: str) -> int:
    """UTC instant -> the server-clock epoch seconds MT5 expects in history requests."""
    return int(utc_ms // 1000) + offset_s(rule, utc_ms)


def utc_to_server_ms(utc_ms, rule: str):
    """UTC epoch ms (scalar or array-like) -> server-clock epoch ms (same shape, int64): the vector form of
    utc_to_server_s, for history (bars resampled on the server clock, rollovers)."""
    check_rule(rule)
    scalar = np.ndim(utc_ms) == 0
    arr = np.atleast_1d(np.asarray(utc_ms, dtype="int64"))
    m = _FIXED.match(rule)
    if m:
        out = arr + int(round(float(m.group(1)) * 3600)) * 1000
    else:
        t = pd.to_datetime(arr, unit="ms", utc=True)
        if rule == "ny_close":
            wall = t.tz_convert("America/New_York").tz_localize(None) + pd.Timedelta(hours=7)
        else:
            wall = t.tz_convert("Europe/Athens").tz_localize(None)
        out = wall.as_unit("ms").asi8.astype("int64")
    return int(out[0]) if scalar else out


def server_to_utc_ms(server_ms, rule: str):
    """Server-clock epoch ms (scalar or array-like) -> UTC epoch ms (same shape, int64).

    The wall-clock hour that repeats when DST ends maps to its first occurrence (only weekend-trading symbols ever
    print in it); a wall-clock time that does not exist (DST start) is shifted forward."""
    check_rule(rule)
    scalar = np.ndim(server_ms) == 0
    arr = np.atleast_1d(np.asarray(server_ms, dtype="int64"))
    m = _FIXED.match(rule)
    if m:
        out = arr - int(round(float(m.group(1)) * 3600)) * 1000
    else:
        wall = pd.to_datetime(arr, unit="ms")
        if rule == "ny_close":
            wall, tz = wall - pd.Timedelta(hours=7), "America/New_York"
        else:
            tz = "Europe/Athens"
        loc = wall.tz_localize(tz, ambiguous=np.ones(len(arr), dtype=bool), nonexistent="shift_forward")
        out = loc.tz_convert("UTC").tz_localize(None).as_unit("ms").asi8.astype("int64")
    return int(out[0]) if scalar else out


def measured_offset_s(server_tick_ms: int, now_utc_ms: int, round_to_s: int = 1800) -> int:
    """The offset a fresh tick implies (its server time minus the real clock), rounded to the half hour. Only
    meaningful while the market of that symbol is open (a weekend tick is days old)."""
    return int(round((server_tick_ms - now_utc_ms) / 1000 / round_to_s)) * round_to_s


def fmt_offset(s: int) -> str:
    sign = "+" if s >= 0 else "-"
    h, rem = divmod(abs(int(s)), 3600)
    return f"UTC{sign}{h}" + (f":{rem // 60:02d}" if rem else "")


