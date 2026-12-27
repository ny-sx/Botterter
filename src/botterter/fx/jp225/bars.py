"""XM KIWAMI's M1 bars of JP225 and its context markets: data/fx_jp225_m1/<YYYY-MM>.parquet and
data/fx_jp225_ctx/<SYMBOL>/<YYYY-MM>.parquet (columns of fx/gold/m1.py, ts = bar open in UTC ms).

Read from the tester's terminal like GOLD's bars: under the tester lock, only while that terminal is closed, never from
the demo or live terminals. The files hold the sealed years and the newest days too; the views (data/query.py) hide
them. A week-old copy is enough, as the newest 90 days are hidden anyway.
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ...fsutil import write_json
from ..gold import m1
from ..gold.settings import load_gold_settings, paths as gold_paths
from ..gold.tester import Launcher, TesterLock, lock_stale_s
from ..servertime import utc_to_server_s

log = logging.getLogger(__name__)
DIR, CONTEXT_DIR = "fx_jp225_m1", "fx_jp225_ctx"
KEEP_SELECTED = ("GOLD#", "USDJPY#")       # what the tester terminal's Market Watch holds for the GOLD lane


def dataset(symbol: str, main: str) -> str:
    return DIR if symbol == main else f"{CONTEXT_DIR}/{symbol.rstrip('#')}"


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def _state(data_dir: Path) -> dict:
    p = data_dir / DIR / "_state.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def age_days(data_dir: Path, now_s: float | None = None) -> float | None:
    """Days since the bars were read completely; None: never."""
    at = _state(Path(data_dir)).get("at")
    return None if at is None else ((time.time() if now_s is None else now_s) - float(at)) / 86400


def _todo(data_dir: Path, symbol: str, main: str, start: date, today: date) -> list[date]:
    """Months without a file, and the current and the previous one."""
    recent = m1.months((date(today.year, today.month, 1) - timedelta(days=1)).replace(day=1), today)
    return [m for m in m1.months(start, today)
            if m in recent or not m1.month_path(data_dir, m, dataset(symbol, main)).exists()]


def update(cfg: dict, j: dict, data_dir: Path, root: Path | None = None, now_ms: int | None = None,
           opener: Callable[[Path], object] | None = None, launcher: Launcher | None = None) -> str:
    """Read what is missing, one start of the terminal for all symbols. Raises nothing the caller must handle: the
    answer says what happened, and `age_days` whether the bars are complete."""
    g = load_gold_settings(cfg)
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    today = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).date()
    start, rule = date.fromisoformat(str(j["history_from"])), j["server_time"]
    term, launcher = Path(g["tester"]["terminal"]), launcher or Launcher()
    lock = TesterLock(gold_paths(root).tester_lock, lock_stale_s(g))
    if not lock.acquire(0):
        return "jp225 bars: the tester is busy"
    try:
        if launcher.running(term):
            return "jp225 bars: the tester terminal is open"
        free = launcher.free_mb()
        if free < float(g["tester"]["min_free_mb"]):
            return f"jp225 bars: only {free:,.0f} MB of memory free"
        n, empty = 0, []
        with (opener(term) if opener else m1.TerminalSession(term, launcher)) as s:
            for sym in (j["symbol"], *j["context"]):
                try:
                    for m in _todo(data_dir, sym, j["symbol"], start, today):
                        rows = _month(s, sym, rule, m, now_ms)
                        if rows.empty:
                            if m1._next(m) <= today:       # the current month may not have opened yet
                                empty.append(f"{sym} {m:%Y-%m}")
                            continue
                        p = m1.month_path(data_dir, m, dataset(sym, j["symbol"]))
                        p.parent.mkdir(parents=True, exist_ok=True)
                        tmp = p.with_suffix(".tmp")
                        rows.to_parquet(tmp, index=False)
                        tmp.replace(p)
                        n += len(rows)
                finally:
                    if sym not in KEEP_SELECTED:
                        s.mt5.symbol_select(sym, False)
        if empty:
            return f"jp225 bars: {n:,} bars read, nothing for {', '.join(empty[:5])} ({len(empty)} months)"
        write_json(data_dir / DIR / "_state.json", {"at": now_ms / 1000, "rule": rule})
        return f"jp225 bars: {n:,} bars read"
    except Exception as e:  # noqa: BLE001 - the terminal may refuse; the next run tries again and age_days tells
        log.exception("jp225 bars")
        return f"jp225 bars: not read ({type(e).__name__}: {e})"
    finally:
        lock.release()


def _month(s, sym: str, rule: str, m: date, now_ms: int):
    a, b = _ms(m), _ms(m1._next(m)) - 60_000
    df = m1.frame(s.rates(sym, utc_to_server_s(a, rule), utc_to_server_s(b, rule)), sym, rule, now_ms)
    return df[(df["ts"] >= a) & (df["ts"] <= b)]
