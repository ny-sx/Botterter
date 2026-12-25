"""XM's GOLD# M1 bars for Python research: the `fx_gold_m1` view (human request 2026-12-20).

Dukascopy refused this PC, so GOLD research had no XAUUSD bars in Python. XM serves GOLD# M1 history back to 2010,
but a terminal hands Python only "Max bars in chart" bars (100,000 = ~70 days of M1). update() starts the tester
terminal (botterter's own; under the tester lock, only when it is closed and memory is free) with a startup config
raising MaxBars for that session only (common.ini keeps its value), reads GOLD# M1 month by month with the
MetaTrader5 package, and stops the terminal again. Files: data/fx_gold_m1/<YYYY-MM>.parquet, ts = bar open (UTC ms),
bid OHLC, tick_volume, spread (points). A month is done once it holds enough bars; the current and the previous
month are refreshed once a day (the worker). Research sees the view only up to the GOLD holdout (data/query.py).
The months before the tester's real ticks go into a dataset of their own, read once (old_years.py, 2026-12-24).
"""
from __future__ import annotations

import json
import logging
import subprocess
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from ...child import background_window, fast_cores
from ..servertime import server_to_utc_ms, utc_to_server_ms, utc_to_server_s
from .settings import paths
from .tester import Launcher, TesterLock, lock_stale_s

log = logging.getLogger(__name__)
DIR = "fx_gold_m1"
COLS = ["ts", "symbol", "open", "high", "low", "close", "tick_volume", "spread"]
MINUTES_PER_DAY = 1380                 # 23 h of GOLD trading a weekday
DONE_FRACTION = 0.7                    # a month with fewer bars than this share of its weekdays is fetched again
MAX_BARS = 5_000_000
START_TRIES = 3
START_CHECK_S = 15.0                   # the terminal also needs this long before it answers
START_RETRY_S = 30.0


def month_path(data_dir: Path, month: date, dataset: str = DIR) -> Path:
    return Path(data_dir) / dataset / f"{month:%Y-%m}.parquet"


def _state_path(data_dir: Path, dataset: str = DIR) -> Path:
    return Path(data_dir) / dataset / "_state.json"


def months(start: date, today: date) -> list[date]:
    m, out = date(start.year, start.month, 1), []
    while m <= today:
        out.append(m)
        m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
    return out


def _next(m: date) -> date:
    return date(m.year + (m.month == 12), m.month % 12 + 1, 1)


def expected_bars(month: date, today: date) -> int:
    end = min(_next(month), today)
    days = sum(1 for i in range((end - month).days) if (month + timedelta(i)).weekday() < 5)
    return int(days * MINUTES_PER_DAY * DONE_FRACTION)


def frame(rates, symbol: str, rule: str, now_ms: int) -> pd.DataFrame:
    """Rates (dicts or a numpy record array with server-clock `time` in s) -> COLS, bars still forming dropped."""
    df = pd.DataFrame(list(rates) if not hasattr(rates, "dtype") else rates)
    if df.empty:
        return pd.DataFrame(columns=COLS)
    ts = server_to_utc_ms(np.asarray(df["time"], dtype="int64") * 1000, rule)
    out = pd.DataFrame({"ts": np.asarray(ts, dtype="int64"), "symbol": symbol,
                        "open": df["open"].astype(float), "high": df["high"].astype(float),
                        "low": df["low"].astype(float), "close": df["close"].astype(float),
                        "tick_volume": df["tick_volume"].astype("int64"), "spread": df["spread"].astype("int64")})
    out = out[out["ts"] + 60_000 <= now_ms]
    return out.drop_duplicates("ts").sort_values("ts").reset_index(drop=True)


class TerminalSession:
    """The tester terminal started by us with MaxBars raised for this session; closed again on exit.

    (2026-12-25) Whatever runs in its folder then is closed, not only the process started here, and also when the start
    failed: MT5 opens itself again after an update, and the MetaTrader5 package opens a terminal of its own after a
    crash at start (Launcher.close). The caller holds the tester lock and saw the terminal closed (update)."""

    def __init__(self, terminal: Path, launcher: Launcher | None = None):
        self.terminal, self.launcher = Path(terminal), launcher or Launcher()
        self.proc, self.mt5, self._ini = None, None, None

    def __enter__(self):
        import MetaTrader5 as mt5

        self._ini = Path(tempfile.mkdtemp(prefix="gold_m1_")) / "m1.ini"
        self._ini.write_text(f"[Charts]\nMaxBars={MAX_BARS}\n", encoding="utf-16")
        try:
            self._start()
            self.mt5 = mt5
            if not mt5.initialize(path=str(self.terminal), portable=True, timeout=90_000):
                raise RuntimeError(f"the tester terminal did not answer: {mt5.last_error()}")
        except BaseException:
            self.__exit__()
            raise
        return self

    def _start(self) -> None:
        """Our process must still run START_CHECK_S later. It ends at once when it crashes (0x80000004) and when MT5
        puts in an update; the terminal the updater opens has no MaxBars and is closed for the next try."""
        for i in range(START_TRIES):
            if i:
                time.sleep(START_RETRY_S)
                self.launcher.close(self.terminal)
            with fast_cores():
                self.proc = subprocess.Popen([str(self.terminal), "/portable", f"/config:{self._ini}"],
                                             startupinfo=background_window())
            time.sleep(START_CHECK_S)
            if self.proc.poll() is None:
                return
            log.warning("m1 bars: the tester terminal ended at its start (code %s)", self.proc.returncode)
        raise RuntimeError(f"the tester terminal was started {START_TRIES} times and ended at once")

    def rates(self, symbol: str, from_s: int, to_s: int):
        mt5 = self.mt5
        mt5.symbol_select(symbol, True)
        r = None
        for _ in range(6):               # the terminal may still be loading history on the first calls
            r = mt5.copy_rates_range(symbol, mt5.TIMEFRAME_M1, int(from_s), int(to_s))
            if r is not None and len(r) > 0:
                return r
            time.sleep(5)
        return [] if r is None or len(r) == 0 else r

    def __exit__(self, *exc):
        try:
            if self.mt5 is not None:
                self.mt5.shutdown()              # it only disconnects: the terminal stays open
        finally:
            if self.proc is not None and self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(60)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            self.launcher.close(self.terminal)
            try:
                self._ini.unlink(missing_ok=True)
                self._ini.parent.rmdir()
            except OSError:
                pass
        return False


OLD_RULE = "ny_close"        # the rule of the files written before the state file named one (2026-12-23)


def reclock(data_dir: Path, old: str, new: str, dataset: str = DIR) -> int:
    """The bars on disk were converted to UTC with server-clock rule `old`: converted back and again with `new`, and
    put into their months again (every file replaced once the whole set is ready). Returns the bars."""
    files = sorted((Path(data_dir) / dataset).glob("*.parquet"))
    if not files:
        return 0
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    srv = utc_to_server_ms(df["ts"].to_numpy("int64"), old)
    df["ts"] = np.asarray(server_to_utc_ms(srv, new), dtype="int64")
    df = df.drop_duplicates("ts").sort_values("ts").reset_index(drop=True)
    month = pd.to_datetime(df["ts"], unit="ms").dt.strftime("%Y-%m")
    tmps = []
    for m, part in df.groupby(month):
        p = Path(data_dir) / dataset / f"{m}.parquet"
        tmp = p.with_suffix(".tmp")
        part.reset_index(drop=True).to_parquet(tmp, index=False)
        tmps.append((tmp, p))
    for tmp, p in tmps:
        tmp.replace(p)
    log.info("m1 bars: %s bars moved from the clock rule %s to %s", len(df), old, new)
    return len(df)


def update(cfg: dict, g: dict, data_dir: Path | None = None, root: Path | None = None, now_ms: int | None = None,
           opener: Callable[[Path], object] | None = None, launcher: Launcher | None = None,
           force: bool = False, dataset: str = DIR, start: date | None = None, end: date | None = None) -> str:
    """Fetch the months not yet done (and refresh the current and previous month), once a day. dataset, start and end
    (exclusive): a fixed range into a folder of its own, every month of it read once (old_years.py)."""
    from ...config import load_settings

    data_dir = Path(data_dir) if data_dir else (Path(root) / "data" if root else load_settings().data_dir)
    now_ms = int(now_ms if now_ms is not None else time.time() * 1000)
    today = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).date()
    sp = _state_path(data_dir, dataset)
    st = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
    rule = g.get("server_time") or cfg["server_time"]
    if st and st.get("rule", OLD_RULE) != rule:
        reclock(data_dir, st.get("rule", OLD_RULE), rule, dataset)
        st["rule"] = rule
        _save(sp, st)
    st["rule"] = rule
    if not force and st.get("day") == today.isoformat():
        return "m1 bars: done today"
    start = start or date.fromisoformat(str(g["tester"].get("history_from") or "2024-01-01"))
    done = set(st.get("done", []))
    cur = date(today.year, today.month, 1)
    prev = cur - timedelta(days=1)
    recent = {cur, date(prev.year, prev.month, 1)}
    last = min(today, end - timedelta(days=1)) if end else today
    todo = [m for m in months(start, last) if m.isoformat() not in done or m in recent]
    if not todo:
        st["day"] = today.isoformat()
        _save(sp, st)
        return "m1 bars: up to date"
    t = g["tester"]
    term = Path(t["terminal"])
    if not term.exists():
        return f"m1 bars: tester terminal not installed ({term})"
    launcher = launcher or Launcher()
    lock = TesterLock(paths(root).tester_lock, lock_stale_s(g))
    if not lock.acquire(0):
        return "m1 bars: the tester is busy: next run"
    try:
        if launcher.running(term):
            return "m1 bars: the tester terminal is open: next run"
        free = launcher.free_mb()
        if free < float(t["min_free_mb"]):
            return f"m1 bars: only {free:,.0f} MB of memory free: next run"
        sym = g["symbol"]
        n_rows, n_done = 0, 0
        with (opener(term) if opener else TerminalSession(term, launcher)) as s:
            for m in todo:
                f_ms = int(datetime(m.year, m.month, 1, tzinfo=timezone.utc).timestamp() * 1000)
                nm = _next(m)
                t_ms = int(datetime(nm.year, nm.month, 1, tzinfo=timezone.utc).timestamp() * 1000) - 60_000
                df = frame(s.rates(sym, utc_to_server_s(f_ms, rule), utc_to_server_s(t_ms, rule)), sym, rule, now_ms)
                df = df[(df["ts"] >= f_ms) & (df["ts"] <= t_ms)]
                if df.empty:
                    continue
                p = month_path(data_dir, m, dataset)
                p.parent.mkdir(parents=True, exist_ok=True)
                tmp = p.with_suffix(".tmp")
                df.to_parquet(tmp, index=False)
                tmp.replace(p)
                n_rows += len(df)
                if len(df) >= expected_bars(m, today) and nm <= today:
                    done.add(m.isoformat())
                    n_done += 1
        st.update({"day": today.isoformat(), "done": sorted(done)})
        _save(sp, st)
        return f"m1 bars: {len(todo)} month(s) read, {n_rows:,} bars, {len(done)} month(s) complete"
    except Exception as e:  # noqa: BLE001 - the terminal may refuse: try again next run
        log.warning("m1 bars: %s", e)
        return f"m1 bars: not read ({e}): next run"
    finally:
        lock.release()


def _save(p: Path, st: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, indent=1), encoding="utf-8")
