"""MetaTrader 5's economic calendar (human decision 2026-12-18: positions are cleared around releases).

The MetaTrader5 Python package has no calendar functions, so a read-only MQL5 service in the terminal
(mql5/BotterterCalendar.mq5) writes it to <terminal>/MQL5/Files every 10 minutes:
  botterter_calendar.tsv          the last 3 and next 14 days, importance >= low  -> the engine's event rule
  botterter_calendar_history.tsv  since 2015, importance >= moderate, once a day  -> the lake view fx_calendar
Times there are the server clock; here they are UTC ms (`ts` = the release time). Enums are MQL5's: importance
0 none, 1 low, 2 moderate, 3 high; time_mode 0 exact time, 1 all day, 2 no time, 3 tentative (only exact times open
a window). Values are the calendar's integers / 1e6 (`multiplier` 0 none, 1 thousands, 2 millions, ...).

The engine's rule (fx/engine.py): from `event_before_min` before to `event_after_min` after a release of importance
>= `event_min_importance`, every symbol with that currency as base or quote (currency "ALL": every symbol) is held
at most at `event_scale` x its target and never increased (config/fx_risk_limits.yaml: 0 = flatten, 1 = only freeze).
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd

from ..fsutil import replace_atomic
from .servertime import offset_s

log = logging.getLogger(__name__)
ROLLING = "botterter_calendar.tsv"
HISTORY = "botterter_calendar_history.tsv"
LAKE_FILE = Path("fx_calendar") / "calendar.parquet"
EXACT = 0
COLUMNS = ["ts", "value_id", "event_id", "time_mode", "currency", "country", "importance", "sector", "event_code",
           "name", "actual", "forecast", "prev", "revised_prev", "unit", "multiplier"]
_INT = ("value_id", "event_id", "time_server", "time_mode", "importance", "sector", "unit", "multiplier")
_VAL = ("actual", "forecast", "prev", "revised_prev")


# US releases always published at 08:30 New York: they show the offset a file was exported with
ANCHOR_CODES = ("nonfarm-payrolls", "initial-jobless-claims")
ANCHOR_N = 60                      # the newest anchors that vote
EXPORT_OFFSETS_S = (0, 2 * 3600, 3 * 3600)      # no server offset known yet (exported as UTC), winter, summer


class CalendarOffsetError(ValueError):
    """An exported file's times fit no offset the trade server can have: the file is not used."""


def anchor_utc_s(day) -> np.ndarray:
    """08:30 New York on each of these calendar days, in UTC epoch seconds."""
    t = (pd.DatetimeIndex(day).normalize() + pd.Timedelta(hours=8, minutes=30)).tz_localize("America/New_York")
    return t.tz_convert("UTC").tz_localize(None).as_unit("s").asi8


def export_offset_s(d: pd.DataFrame) -> int | None:
    """The one offset (s) the file's times carry over UTC, by majority of its newest anchor releases; None when it
    holds none. Found 2026-12-23: the terminal started at 15:22:25, the service exported the history 3 s later with no
    server offset yet (as UTC), and reading it with the clock rule put every release of the tester 2 h early."""
    if "event_code" not in d:
        return None
    a = d[d["event_code"].isin(ANCHOR_CODES) & (d["currency"] == "USD") & (d["time_mode"] == EXACT)]
    if a.empty:
        return None
    t = a["time_server"].sort_values().to_numpy(dtype="int64")[-ANCHOR_N:]
    off = pd.Series(t - anchor_utc_s(pd.to_datetime(t, unit="s"))).value_counts()
    best = int(off.index[0])
    if best not in EXPORT_OFFSETS_S or off.iloc[0] * 2 <= len(t):
        raise CalendarOffsetError(f"the US 08:30 releases sit {best / 3600:+.2f} h from UTC ({off.iloc[0]} of {len(t)})"
                                  ": no known server offset")
    return best


def anchors_ok(cal: pd.DataFrame) -> bool | None:
    """True when most of the newest payrolls / jobless claims of a UTC calendar (`ts`) are at 08:30 New York; None
    without any."""
    if "event_code" not in cal:
        return None
    a = cal[cal["event_code"].isin(ANCHOR_CODES) & (cal["currency"] == "USD") & (cal["time_mode"] == EXACT)]
    if a.empty:
        return None
    t = a["ts"].sort_values().to_numpy(dtype="int64")[-ANCHOR_N:] // 1000
    return bool((t == anchor_utc_s(pd.to_datetime(t, unit="s"))).mean() > 0.5)


def files_dir(cfg: dict, bridge: str) -> Path:
    """A portable terminal keeps its data (MQL5/Files) in its own folder."""
    return Path(cfg["bridges"][bridge]["terminal"]).parent / "MQL5" / "Files"


def read_tsv(path: Path, rule: str, export_ms: int | None = None) -> pd.DataFrame | None:
    """One exported file -> DataFrame(COLUMNS), or None if it does not exist.

    MT5's calendar gives every time at the server's offset AT EXPORT, not at the release (seen on XM 2026-12-19, in
    winter: summer NFPs at 14:30, winter ones at 15:30 server time; ECB and FOMC alike). So one offset, that of the
    export, converts the whole file: since 2026-12-23 read from the file itself (export_offset_s: a file exported
    before the terminal knew its server's offset is in UTC), else the clock rule at `export_ms` (default the file's
    modification time); converting by each release's own date put every summer release an hour early. To re-check in summer (does the file then use +3?)."""
    path = Path(path)
    if not path.exists():
        return None
    d = pd.read_csv(path, sep="\t", encoding="utf-8-sig", dtype=str, keep_default_na=False)
    if d.empty:
        return pd.DataFrame(columns=COLUMNS)
    for c in _INT:
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(-1).astype("int64")
    for c in _VAL:
        d[c] = pd.to_numeric(d[c], errors="coerce") / 1e6
    off = export_offset_s(d) if export_ms is None else None
    if off is None:
        off = offset_s(rule, int(path.stat().st_mtime * 1000) if export_ms is None else export_ms)
    d["ts"] = (d["time_server"] - off) * 1000
    return d[COLUMNS].reset_index(drop=True)


def load_rolling(cfg: dict, bridge: str, path: Path | None = None) -> tuple[pd.DataFrame | None, float | None]:
    """The engine's calendar: (rows, file modification time in s) or (None, None)."""
    p = Path(path) if path else files_dir(cfg, bridge) / ROLLING
    if not p.exists():
        return None, None
    try:
        return read_tsv(p, cfg["server_time"]), p.stat().st_mtime
    except CalendarOffsetError as e:
        log.error("%s not used: %s", p, e)
        return None, None


def ingest(cfg: dict, data_dir: Path, bridges: list[str] | None = None) -> int:
    """History + rolling file of the first terminal that has them -> data/fx_calendar/calendar.parquet (the rolling
    file wins for the same release: it carries the latest actual values). Returns the rows written, 0 if no file."""
    for name in bridges or list(cfg["bridges"]):
        d = files_dir(cfg, name)
        parts = []
        for f in (HISTORY, ROLLING):
            try:
                x = read_tsv(d / f, cfg["server_time"])
            except CalendarOffsetError as e:        # keep what the lake has rather than write shifted releases
                log.error("calendar ingest: %s of %s not used: %s", f, name, e)
                parts = []
                break
            if x is not None and len(x):
                parts.append(x)
        if not parts:
            continue
        df = pd.concat(parts, ignore_index=True).drop_duplicates("value_id", keep="last").sort_values("ts")
        out = Path(data_dir) / LAKE_FILE
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(".parquet.tmp")
        df.to_parquet(tmp, index=False)
        replace_atomic(tmp, out)
        return len(df)
    return 0


def windows(cal: pd.DataFrame | None, now_ms: int, min_importance: int, before_ms: int, after_ms: int
            ) -> pd.DataFrame:
    """Releases whose window [ts - before, ts + after] contains now."""
    if cal is None or cal.empty:
        return pd.DataFrame(columns=COLUMNS)
    m = ((cal["importance"] >= min_importance) & (cal["time_mode"] == EXACT)
         & (cal["ts"] - before_ms <= now_ms) & (now_ms <= cal["ts"] + after_ms))
    return cal[m]


def upcoming(cal: pd.DataFrame | None, now_ms: int, min_importance: int, n: int = 5) -> pd.DataFrame:
    if cal is None or cal.empty:
        return pd.DataFrame(columns=COLUMNS)
    m = (cal["importance"] >= min_importance) & (cal["time_mode"] == EXACT) & (cal["ts"] > now_ms)
    return cal[m].sort_values("ts").head(n)


def affected(currencies: set[str], info: dict) -> set[str]:
    """Symbols (canonical) whose base or quote currency has a release in its window; "ALL" = every symbol."""
    if not currencies:
        return set()
    if "ALL" in currencies:
        return set(info)
    return {s for s, i in info.items() if i.base in currencies or i.quote in currencies}


def event_scale_for(limits: dict, tf: str) -> float:
    """The release-window scale of a strategy on timeframe tf (human decision 2026-12-19, design review C: H1 and
    faster flatten, H4 / D1 keep their position and add nothing). Limits without the by-timeframe keys (older
    configs, tests) use event_scale for every timeframe."""
    from .settings import TIMEFRAMES_S

    slow = limits.get("event_scale_slow")
    min_h = limits.get("event_slow_min_tf_hours")
    if slow is None or min_h is None or TIMEFRAMES_S[tf] < float(min_h) * 3600:
        return float(limits["event_scale"])
    return float(slow)


def window_target(fast: float, slow: float, current: float, limits: dict) -> float:
    """The target allowed inside a release window when a symbol's target is the sum of `fast` (strategies faster
    than event_slow_min_tf_hours) and `slow` lots: each part scaled by its timeframe's scale, the sum only toward
    zero from the current position (no new position, no increase, no flip)."""
    fs = float(limits["event_scale"])
    ss = float(limits.get("event_scale_slow", fs))
    return freeze(fs * fast + ss * slow, current, 1.0)


def freeze(target: float, current: float, scale: float) -> float:
    """The target allowed inside a window: scale x target, and only toward zero from the current position (no new
    position, no increase, no flip)."""
    t = target * scale
    return float(np.clip(t, min(0.0, current), max(0.0, current)))
