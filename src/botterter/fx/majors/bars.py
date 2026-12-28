"""XM KIWAMI's M1 bars of the major currencies: data/fx_majors_m1/<PAIR>/<YYYY-MM>.parquet for the research years,
data/fx_majors_sealed/<PAIR>/<YYYY-MM>.parquet for the sealed ones (columns of fx/gold/m1.py, ts = bar open in UTC ms).

Read from the tester's terminal like GOLD's bars: under the tester lock, only while that terminal is closed, never from
the demo or live terminals. The newest 90 days and the years nobody may use (2017 to 2018-09, before 2015) are never
read at all, so they are not on the disk. The files keep what the terminal gave; market.py leaves the bad bars out.
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ...data.query import MAJORS_FROM, MAJORS_SEALED, MAJORS_SEALED_VIEW, MAJORS_VIEW, majors_visible_end_ms
from ...fsutil import write_json
from ..gold import m1
from ..gold.settings import load_gold_settings, paths as gold_paths
from ..gold.tester import Launcher, TesterLock, lock_stale_s
from ..jp225.bars import KEEP_SELECTED
from ..servertime import utc_to_server_s

log = logging.getLogger(__name__)
MIN_MS = 60_000


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def _state(data_dir: Path) -> dict:
    p = Path(data_dir) / MAJORS_VIEW / "_state.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def age_days(data_dir: Path, now_s: float | None = None) -> float | None:
    """Days since the bars were read completely; None: never."""
    at = _state(data_dir).get("at")
    return None if at is None else ((time.time() if now_s is None else now_s) - float(at)) / 86400


def path(data_dir: Path, pair: str, month: date) -> Path:
    sealed = any(date.fromisoformat(a) <= month < date.fromisoformat(b) for a, b in MAJORS_SEALED)
    return m1.month_path(data_dir, month, f"{MAJORS_SEALED_VIEW if sealed else MAJORS_VIEW}/{pair}")


def months(until: date) -> list[date]:
    """The months the lane may read: the sealed years and the research years up to the hidden days."""
    out = [m for a, b in MAJORS_SEALED
           for m in m1.months(date.fromisoformat(a), date.fromisoformat(b) - timedelta(days=1))]
    return sorted({*out, *m1.months(date.fromisoformat(MAJORS_FROM), until)})


def update(cfg: dict, j: dict, data_dir: Path, root: Path | None = None, now_ms: int | None = None,
           opener: Callable[[Path], object] | None = None, launcher: Launcher | None = None) -> str:
    """Read what is missing, one start of the terminal for all pairs. Raises nothing the caller must handle: the answer
    says what happened, and `age_days` whether the bars are complete. cfg: load_fx_settings() (the tester)."""
    g = load_gold_settings(cfg)
    now_ms = int(time.time() * 1000) if now_ms is None else now_ms
    end_ms = majors_visible_end_ms(now_ms)
    until = datetime.fromtimestamp((end_ms - MIN_MS) / 1000, tz=timezone.utc).date()
    before = _state(data_dir).get("until")
    # the month the last complete reading ended in was only half there, however long ago that is
    again = date.fromisoformat(before).replace(day=1) if before else until
    term, launcher = Path(g["tester"]["terminal"]), launcher or Launcher()
    lock = TesterLock(gold_paths(root).tester_lock, lock_stale_s(g))
    if not lock.acquire(0):
        return "majors bars: the tester is busy"
    try:
        if launcher.running(term):
            return "majors bars: the tester terminal is open"
        free = launcher.free_mb()
        if free < float(g["tester"]["min_free_mb"]):
            return f"majors bars: only {free:,.0f} MB of memory free"
        n, empty = 0, []
        with (opener(term) if opener else m1.TerminalSession(term, launcher)) as s:
            for pair in (*j["pairs"], *j["material"]):
                sym = pair + j["symbol_suffix"]
                try:
                    for m in months(until):
                        p = path(data_dir, pair, m)
                        if p.exists() and m < again:
                            continue
                        a, b = _ms(m), min(_ms(m1._next(m)), end_ms) - MIN_MS
                        rule = j["server_time"]
                        rates = s.rates(sym, utc_to_server_s(a, rule), utc_to_server_s(b, rule))
                        df = m1.frame(rates, sym, rule, now_ms)
                        df = df[(df["ts"] >= a) & (df["ts"] <= b)]
                        if df.empty:
                            if m1._next(m) <= until:       # the last month may begin with a weekend
                                empty.append(f"{pair} {m:%Y-%m}")
                            continue
                        p.parent.mkdir(parents=True, exist_ok=True)
                        tmp = p.with_suffix(".tmp")
                        df.to_parquet(tmp, index=False)
                        tmp.replace(p)
                        n += len(df)
                finally:
                    if sym not in KEEP_SELECTED:
                        s.mt5.symbol_select(sym, False)
        if empty:
            return f"majors bars: {n:,} bars read, nothing for {', '.join(empty[:5])} ({len(empty)} months)"
        write_json(Path(data_dir) / MAJORS_VIEW / "_state.json", {"at": now_ms / 1000, "until": until.isoformat()})
        return f"majors bars: {n:,} bars read"
    except Exception as e:  # noqa: BLE001 - the terminal may refuse; the next run tries again and age_days tells
        log.exception("majors bars")
        return f"majors bars: not read ({type(e).__name__}: {e})"
    finally:
        lock.release()
