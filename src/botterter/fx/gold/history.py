"""Dukascopy tick history for the GOLD EA lane's tester (plan 1, human decision 2026-12-20).

Why: XM serves GOLD# real ticks to MT5's tester only from 2026-07-13 (checked on the operating PC 2026-12-20; before
that MT5 replays ticks it generates from M1 bars). The human wants the last one to two years, not older gold, so:
  - the walk-forward runs on a custom symbol (`gold.history.custom_symbol`, GOLD_DK) holding Dukascopy's XAUUSD
    real ticks from `gold.history.from` to the day before `gold.history.xm_real_from`;
  - the holdout is XM's own real ticks on GOLD# from `xm_real_from` on (the most realistic data judges last);
  - research sessions test on the custom symbol only (they never see the XM period).

Pipeline:
  1. download(): Dukascopy hourly tick files (bi5: LZMA, 20-byte big-endian records: uint32 ms from the hour,
     uint32 ask, uint32 bid, float32 ask / bid volume; prices / scale; times UTC) -> one parquet per UTC day under
     data/fx_gold_ticks/dukascopy/<instrument>/. Slow and resumable: paced requests, a run stops at the first refusal
     (the datafeed blocks an IP that asks too fast) and the next run carries on. A day is written only complete.
  2. day_arrays(): server-clock times (fx/servertime, the tester's clock), prices rounded outwards to the symbol's
     0.01 tick, spread widened symmetrically to at least `spread_floor_points` (KIWAMI's measured median, 23 points:
     Dukascopy's own spread is kept when wider), plus M1 bid bars.
  3. import_days(): binary day files in Common\\Files\\botterter_gold\\import\\, a manifest, and the tester terminal
     started with a [StartUp] script (mql5/Scripts/Botterter/Gold/GoldImportTicks.mq5) that creates the custom
     symbol from GOLD# (contract, tick value, margin, sessions) and replaces each day's ticks and M1 bars, then closes
     the terminal. Imported days are listed in state/fx/gold/history_imported.json.
"""
from __future__ import annotations

import json
import logging
import lzma
import struct
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..dukascopy import BASE, DukaThrottled, Fetcher
from ..servertime import utc_to_server_ms
from .settings import common_files, paths

log = logging.getLogger(__name__)

TICK_REC = np.dtype([("t", ">u4"), ("a", ">u4"), ("b", ">u4"), ("av", ">f4"), ("bv", ">f4")])
IMPORT_DIR = "botterter_gold\\import"
SCRIPT_NAME = "GoldImportTicks"
TICK = 0.01                       # GOLD#: 2 digits


# ------------------------------------------------------------------ plan
def dukascopy_on(g: dict) -> bool:
    return g["history"]["source"] == "dukascopy"


def _d(x) -> date:
    return x if isinstance(x, date) else date.fromisoformat(str(x))


def xm_real_from(g: dict) -> date:
    return _d(g["history"]["xm_real_from"])


def holdout_start(g: dict, end: date) -> date:
    """The holdout's first day for a gate run ending at `end` (or a research session on that day: it sees the days
    before it). A fixed xm_real_from (plan A, 2026-12-20) or, without one, the newest gold.holdout_days (rolling,
    human decision 2026-12-21: research sees the recent past, the gate judges the newest days)."""
    if g["history"].get("xm_real_from"):
        return xm_real_from(g)
    return end - timedelta(days=int(g["holdout_days"]))


def plan(g: dict, end: date) -> dict:
    """The gate's data: segments [(symbol, from, to)] (to exclusive) and the holdout's first day."""
    if not dukascopy_on(g):
        if g["history"].get("xm_real_from"):        # plan A (2026-12-20): XM's own ticks, holdout from a fixed day
            return {"segments": [(g["symbol"], _d(g["history"]["from"]), end)], "holdout_start": xm_real_from(g)}
        # 2026-12-21: XM's own ticks from gold.history.from, the holdout the newest holdout_days (rolling)
        f = max(_d(g["tester"]["history_from"]), _d(g["history"]["from"]))
        return {"segments": [(g["symbol"], f, end)], "holdout_start": holdout_start(g, end)}
    h = g["history"]
    x = xm_real_from(g)
    return {"segments": [(h["custom_symbol"], _d(h["from"]), x), (g["symbol"], x, end)], "holdout_start": x}


def wanted_days(g: dict) -> list[date]:
    """UTC days of Dukascopy ticks the custom symbol needs: `prehistory_days` before `from` .. xm_real_from, without
    Saturdays (gold is closed; Sunday's evening hours open the week). MT5's tester spends the first day of a symbol's
    history as warm-up when nothing precedes the start date (dry run 2026-12-20: a test from the first imported day
    started a day later), so the custom symbol holds a little more than the gate's window."""
    h = g["history"]
    d, end, out = _d(h["from"]) - timedelta(days=int(h["prehistory_days"])), xm_real_from(g), []
    while d < end:
        if d.weekday() != 5:
            out.append(d)
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ download
def ticks_dir(g: dict, root: Path | None = None) -> Path:
    return paths(root).root / "data" / "fx_gold_ticks" / "dukascopy" / str(g["history"]["instrument"])


def day_path(g: dict, day: date, root: Path | None = None) -> Path:
    return ticks_dir(g, root) / f"{day:%Y}" / f"{day:%Y-%m-%d}.parquet"


def tick_url(inst: str, day: date, hour: int) -> str:
    return f"{BASE}/{inst}/{day.year}/{day.month - 1:02d}/{day.day:02d}/{hour:02d}h_ticks.bi5"


def decode_ticks(raw: bytes | None, hour_start_ms: int, scale: float) -> pd.DataFrame:
    """One hourly tick file -> ts (UTC ms), bid, ask. None / empty -> no rows (a closed hour)."""
    if not raw:
        return pd.DataFrame({"ts": np.array([], "int64"), "bid": np.array([]), "ask": np.array([])})
    rec = np.frombuffer(lzma.decompress(raw), dtype=TICK_REC)
    return pd.DataFrame({"ts": hour_start_ms + rec["t"].astype("int64"), "bid": rec["b"] / scale,
                         "ask": rec["a"] / scale})


def _day_ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def fetch_day(f: Fetcher, g: dict, day: date) -> pd.DataFrame:
    h = g["history"]
    parts = []
    for hour in range(24):
        raw = f.get(tick_url(h["instrument"], day, hour))
        parts.append(decode_ticks(raw, _day_ms(day) + hour * 3_600_000, float(h["scale"])))
    df = pd.concat(parts, ignore_index=True)
    return df[(df["bid"] > 0) & (df["ask"] >= df["bid"])].sort_values("ts", kind="stable").reset_index(drop=True)


def missing_days(g: dict, root: Path | None = None) -> list[date]:
    return [d for d in wanted_days(g) if not day_path(g, d, root).exists()]


def status_path(root: Path | None = None) -> Path:
    return paths(root).state / "history_status.json"


def _status(root: Path | None) -> dict:
    p = status_path(root)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _set_status(root: Path | None, **kw) -> None:
    s = {**_status(root), **kw}
    p = status_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(s, indent=1, default=str), encoding="utf-8")


def download(g: dict, root: Path | None = None, budget_files: int | None = None, fetcher: Fetcher | None = None,
             budget_s: float | None = None) -> str:
    """Fetch missing days, newest first, 24 hourly files each, until the budget or the first refusal."""
    h = g["history"]
    todo = sorted(missing_days(g, root), reverse=True)
    if not todo:
        return f"Dukascopy {h['instrument']}: all {len(wanted_days(g))} days present"
    f = fetcher or Fetcher(sleep_s=float(h["sleep_s"]), retries=1, backoff_s=10.0)
    files = int(budget_files if budget_files is not None else h["files_per_run"])
    t0, done = time.time(), []
    for day in todo:
        if f.requests + 24 > files or (budget_s is not None and time.time() - t0 > budget_s):
            break
        try:
            df = fetch_day(f, g, day)
        except DukaThrottled as e:
            _set_status(root, blocked_at=time.time(), blocked_msg=str(e)[:300])
            log.warning("gold history: Dukascopy refused (%s): resumes next run", e)
            return (f"Dukascopy {h['instrument']}: {len(done)} day(s) fetched, then refused (blocked?): "
                    f"{len(todo) - len(done)} missing, resumes next run")
        p = day_path(g, day, root)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        df.to_parquet(tmp, index=False)
        tmp.replace(p)
        done.append(day)
    if done:
        _set_status(root, blocked_at=None, last_fetch=time.time())
    return (f"Dukascopy {h['instrument']}: {len(done)} day(s) fetched ({f.requests} requests), "
            f"{len(todo) - len(done)} missing of {len(wanted_days(g))}")


# ------------------------------------------------------------------ to the tester's clock and tick size
def day_arrays(df: pd.DataFrame, g: dict) -> dict[str, np.ndarray]:
    """Ticks of one day for the custom symbol: server-clock ms, bid / ask on the 0.01 grid (outwards) with the spread
    floor; M1 bid bars (server-clock seconds) with tick counts and the median spread in points."""
    floor = float(g["history"]["spread_floor_points"]) * TICK
    t = utc_to_server_ms(df["ts"].to_numpy("int64"), g["server_time"]) if len(df) else np.array([], "int64")
    bid, ask = df["bid"].to_numpy(float), df["ask"].to_numpy(float)
    mid, half = (bid + ask) / 2, np.maximum(ask - bid, floor) / 2
    b = np.floor((mid - half) / TICK + 1e-6) * TICK
    a = np.ceil((mid + half) / TICK - 1e-6) * TICK
    b, a = np.round(b, 2), np.round(a, 2)
    out = {"time_msc": np.asarray(t, "int64"), "bid": b, "ask": a}
    if len(t):
        m = pd.DataFrame({"m": t // 60000 * 60, "bid": b, "sp": np.round((a - b) / TICK)})
        gb = m.groupby("m", sort=True)
        out.update({"bar_time": gb.size().index.to_numpy("int64"), "open": gb["bid"].first().to_numpy(float),
                    "high": gb["bid"].max().to_numpy(float), "low": gb["bid"].min().to_numpy(float),
                    "close": gb["bid"].last().to_numpy(float), "tick_volume": gb.size().to_numpy("int64"),
                    "spread": gb["sp"].median().round().to_numpy("int32")})
    else:
        out.update({k: np.array([], "int64") for k in ("bar_time", "tick_volume")})
        out.update({k: np.array([]) for k in ("open", "high", "low", "close")})
        out["spread"] = np.array([], "int32")
    return out


def write_day_file(p: Path, a: dict[str, np.ndarray]) -> None:
    """Little-endian: int32 n, int64[n] time_msc, double[n] bid, double[n] ask, int32 m, int64[m] bar time (s),
    double[m] open, high, low, close, int64[m] tick volume, int32[m] spread. GoldImportTicks.mq5 reads it with
    FileReadArray."""
    n, m = len(a["time_msc"]), len(a["bar_time"])
    with open(p, "wb") as f:
        f.write(struct.pack("<i", n))
        for k, dt in (("time_msc", "<i8"), ("bid", "<f8"), ("ask", "<f8")):
            f.write(np.ascontiguousarray(a[k], dtype=dt).tobytes())
        f.write(struct.pack("<i", m))
        for k, dt in (("bar_time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"),
                      ("tick_volume", "<i8"), ("spread", "<i4")):
            f.write(np.ascontiguousarray(a[k], dtype=dt).tobytes())


# ------------------------------------------------------------------ import into the tester terminal
def imported_path(root: Path | None = None) -> Path:
    return paths(root).state / "history_imported.json"


def imported(root: Path | None = None) -> dict[str, int]:
    """{YYYY-MM-DD: ticks} of the days the custom symbol holds (as the import script reported)."""
    p = imported_path(root)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def pending_imports(g: dict, root: Path | None = None) -> list[date]:
    have = imported(root)
    return [d for d in wanted_days(g) if d.isoformat() not in have and day_path(g, d, root).exists()]


def readiness(g: dict, root: Path | None = None) -> str | None:
    """None when every wanted day is downloaded and imported; else why the custom symbol is not complete."""
    if not dukascopy_on(g):
        return None
    want = wanted_days(g)
    have = imported(root)
    n_imp = sum(1 for d in want if d.isoformat() in have)
    if n_imp == len(want):
        return None
    n_dl = sum(1 for d in want if day_path(g, d, root).exists())
    return (f"the Dukascopy history is not complete: {n_dl} of {len(want)} days downloaded, {n_imp} imported into "
            f"{g['history']['custom_symbol']}")


def first_imported(root: Path | None = None) -> date | None:
    days = [date.fromisoformat(k) for k, n in imported(root).items() if n > 0]
    return min(days) if days else None


def imported_range(root: Path | None = None) -> tuple[date, date] | None:
    """[first, last] day with ticks in the custom symbol."""
    days = sorted(date.fromisoformat(k) for k, n in imported(root).items() if n > 0)
    return (days[0], days[-1]) if days else None


def script_source(root: Path | None = None) -> str:
    return (paths(root).mql5 / "Scripts" / "Botterter" / "Gold" / f"{SCRIPT_NAME}.mq5").read_text(encoding="utf-8")


def startup_ini(g: dict, set_name: str) -> str:
    return "\n".join(["[Experts]", "AllowLiveTrading=0", "AllowDllImport=0", "Enabled=1", "",
                      "[StartUp]", f"Script=Botterter\\Gold\\{SCRIPT_NAME}", f"ScriptParameters={set_name}",
                      f"Symbol={g['symbol']}", "Period=M1", ""])


def import_days(cfg: dict, g: dict, root: Path | None = None, launcher=None, days: list[date] | None = None,
                max_days: int = 60, lock_wait_s: float = 0.0) -> str:
    """Write the day files and run the import script in the tester terminal (closed by the script)."""
    import hashlib

    from .tester import (RUN_RETRY_S, Launcher, Tester, TesterBusy, TesterUnavailable, compile_mq5, read_text_any,
                         terminal_dir)

    h = g["history"]
    todo = (days if days is not None else pending_imports(g, root))[:max_days]
    if not todo:
        return f"{h['custom_symbol']}: nothing to import"
    t = Tester(cfg, g, root, launcher=launcher or Launcher())
    if not t.lock.acquire(lock_wait_s):
        raise TesterBusy("another tester job is running (state/fx/gold/tester.lock)")
    try:
        why = t.available()
        if why:
            raise TesterUnavailable(why)
        mql5 = terminal_dir(g) / "MQL5"
        src = script_source(root)
        compile_mq5(src, mql5 / "Scripts" / "Botterter" / "Gold", SCRIPT_NAME, g, t.launcher,
                    hashlib.sha256(src.encode()).hexdigest())
        t._wait_free(lock_wait_s)
        d = common_files(g) / IMPORT_DIR
        d.mkdir(parents=True, exist_ok=True)
        run = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        lines = [f"SYMBOL\t{h['custom_symbol']}\t{g['symbol']}"]
        counts: dict[str, int] = {}
        for day in todo:
            df = pd.read_parquet(day_path(g, day, root))
            a = day_arrays(df, g)
            counts[day.isoformat()] = len(a["time_msc"])
            if not len(a["time_msc"]):
                continue
            name = f"{run}_{day:%Y%m%d}.bin"
            write_day_file(d / name, a)
            lines.append(f"DAY\t{name}\t{int(a['time_msc'][0])}\t{int(a['time_msc'][-1])}\t{len(a['time_msc'])}")
        manifest = f"{run}.txt"
        (d / manifest).write_text("\n".join(lines) + "\n", encoding="ascii")
        result = d / f"{run}.result.txt"
        result.unlink(missing_ok=True)
        set_name = f"botterter_import_{run}.set"
        p = mql5 / "Presets" / set_name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"\xff\xfe" + f"Manifest={manifest}\r\n".encode("utf-16-le"))
        ini = paths(root).state / "history_import.ini"
        ini.parent.mkdir(parents=True, exist_ok=True)
        ini.write_text(startup_ini(g, set_name), encoding="utf-8")
        outcome = t.launcher.run_terminal(Path(g["tester"]["terminal"]), ini, float(h["import_timeout_min"]) * 60)
        if outcome == "timeout":
            return f"{h['custom_symbol']}: the import did not finish within {h['import_timeout_min']} min"
        if not result.exists():
            time.sleep(RUN_RETRY_S)
            t.launcher.close(Path(g["tester"]["terminal"]))     # MT5 may have opened itself again (Launcher.close)
            return f"{h['custom_symbol']}: the import script wrote no result ({result.name}): see the terminal's journal"
        ok, errors = parse_result(read_text_any(result))
        have = imported(root)
        for day in todo:
            k = day.isoformat()
            name = f"{run}_{day:%Y%m%d}.bin"
            if counts[k] == 0:
                have[k] = 0
            elif ok.get(name, -1) >= counts[k]:
                have[k] = counts[k]
        ip = imported_path(root)
        ip.write_text(json.dumps(dict(sorted(have.items())), indent=0), encoding="utf-8")
        for f in d.glob(f"{run}_*.bin"):
            f.unlink(missing_ok=True)
        n_ok = sum(1 for day in todo if day.isoformat() in have)
        msg = f"{h['custom_symbol']}: {n_ok} of {len(todo)} day(s) imported"
        return msg + (f"; errors: {'; '.join(errors[:5])}" if errors else "")
    finally:
        t.lock.release()


def parse_result(text: str) -> tuple[dict[str, int], list[str]]:
    """The import script's result file: 'OK <file> <ticks> <bars>' / 'ERROR ...' lines, 'END' last."""
    ok, errors, ended = {}, [], False
    for line in text.splitlines():
        parts = line.strip().split("\t")
        if parts[0] == "OK" and len(parts) >= 3:
            ok[parts[1]] = int(parts[2])
        elif parts[0] == "ERROR":
            errors.append(" ".join(parts[1:]))
        elif parts[0] == "END":
            ended = True
    if not ended:
        errors.append("the script did not reach its end")
    return ok, errors


# ------------------------------------------------------------------ the worker step and the status
def worker_step(cfg: dict, g: dict, root: Path | None = None, launcher=None) -> list[str]:
    if not dukascopy_on(g):
        return []
    from .tester import TesterBusy, TesterUnavailable

    h = g["history"]
    out = [download(g, root, budget_s=float(h["download_budget_min"]) * 60)]
    if len(pending_imports(g, root)) >= int(h["import_min_days"]) or (pending_imports(g, root) and not
                                                                      missing_days(g, root)):
        try:
            out.append(import_days(cfg, g, root, launcher))
        except (TesterBusy, TesterUnavailable) as e:
            out.append(f"{h['custom_symbol']}: import waits ({e})")
    return out


def status_text(g: dict, root: Path | None = None) -> str:
    if not dukascopy_on(g):
        if g["history"].get("xm_real_from"):
            return (f"XM's own real ticks on {g['symbol']}: walk-forward {g['history']['from']} .. "
                    f"{g['history']['xm_real_from']}, holdout from {g['history']['xm_real_from']} (plan A, "
                    "human decision 2026-12-20); research tests end at the holdout")
        return (f"XM's own real ticks on {g['symbol']} from {g['history']['from']}: the holdout is the newest "
                f"{g['holdout_days']} days before the gate day (rolling, human decision 2026-12-21); research sees "
                "the days before today's holdout start")
    h = g["history"]
    want = wanted_days(g)
    n_dl = sum(1 for d in want if day_path(g, d, root).exists())
    have = imported(root)
    n_imp = sum(1 for d in want if d.isoformat() in have)
    st = _status(root)
    lines = [f"Dukascopy {h['instrument']} -> {h['custom_symbol']}: {h['from']} .. {h['xm_real_from']} (walk-forward); "
             f"holdout = {g['symbol']} from {h['xm_real_from']} (XM real ticks)",
             f"- downloaded {n_dl} / {len(want)} days, imported {n_imp}",
             f"- spread floor {h['spread_floor_points']} points (KIWAMI median), server clock {g['server_time']}"]
    if st.get("blocked_at"):
        lines.append(f"- last refusal {datetime.fromtimestamp(st['blocked_at']):%Y-%m-%d %H:%M}: "
                     f"{st.get('blocked_msg', '')[:160]}")
    r = readiness(g, root)
    lines.append(f"- gate: {'ready' if r is None else 'waits: ' + r}")
    return "\n".join(lines) + "\n"
