"""Split / dividend adjustment of eq_klines from moomoo's corporate-action events (2026-12-16).

Why: moomoo's backward-adjusted (HFQ) prices are ADDITIVE for cash dividends (hfq = A x raw + B, B = the dividends
paid since the start), so hfq / raw changes every day and close x (hfq / raw) understates the returns of dividend
payers (found by the equity research run 2026-12-16: T's daily returns came out at ~0.44x, KO ~0.72x, SPY ~0.92x).

Here: the events (`request_rehab`: ex-date, split ratio, cash dividend, moomoo's per-event forward factors A / B)
are stored in data/eq_rehab.parquet, and adj_factor becomes a MULTIPLICATIVE backward factor: 1 on the first stored
day, and on each ex-date every later day is divided by f = A + B / (raw close of the day before). For a cash
dividend f = 1 - dividend / previous close, for a 2:1 split f = 0.5. So close x adj_factor is a total-return series:
raw returns on ordinary days, the split or the dividend added back on its ex-date. Past factors never change when a
new event happens (it only scales the days from its ex-date on).
"""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from ..fsutil import replace_atomic
from . import klines

log = logging.getLogger(__name__)

REHAB_FILE = "eq_rehab.parquet"
COLS = ["symbol", "ex_date", "fwd_a", "fwd_b", "split_ratio", "per_cash_div", "special_dividend"]
NO_EVENTS = "0000-00-00"      # ex_date of the marker row of a code fetched without any event (no split, no dividend)


def normalize_events(df: pd.DataFrame, code: str) -> pd.DataFrame:
    """moomoo request_rehab frame -> COLS (one row per ex-date; NaN where moomoo gives none)."""
    if df is None or df.empty:
        return pd.DataFrame(columns=COLS)
    out = pd.DataFrame({"symbol": code, "ex_date": df["ex_div_date"].astype(str).str.slice(0, 10)})
    for c, src in (("fwd_a", "forward_adj_factorA"), ("fwd_b", "forward_adj_factorB"), ("split_ratio", "split_ratio"),
                   ("per_cash_div", "per_cash_div"), ("special_dividend", "special_dividend")):
        out[c] = pd.to_numeric(df[src], errors="coerce").astype("float64") if src in df else np.nan
    out = out[out["ex_date"].str.match(r"^\d{4}-\d{2}-\d{2}$")]
    return out.drop_duplicates("ex_date", keep="last").sort_values("ex_date").reset_index(drop=True)


def load(data_dir: Path) -> pd.DataFrame:
    p = Path(data_dir) / REHAB_FILE
    return pd.read_parquet(p) if p.exists() else pd.DataFrame(columns=COLS)


def events_of(events: pd.DataFrame, code: str) -> pd.DataFrame | None:
    """The code's events, or None when the code was never fetched (keep the stored factors then)."""
    if events is None or events.empty or code not in set(events["symbol"]):
        return None
    e = events[(events["symbol"] == code) & (events["ex_date"] != NO_EVENTS)]
    return e.sort_values("ex_date").reset_index(drop=True)


def refresh(client, data_dir: Path, codes: list[str]) -> tuple[set[str], list[str]]:
    """Fetch every code's events and store them. Returns (codes whose events changed, errors). A failed code keeps
    its old rows."""
    old = load(data_dir)
    keep, errors, fresh = [], [], {}
    for code in codes:
        try:
            f = normalize_events(client.rehab(code), code)
            fresh[code] = f if not f.empty else pd.DataFrame([{"symbol": code, "ex_date": NO_EVENTS}],
                                                             columns=COLS)
        except Exception as e:  # noqa: BLE001 - one symbol must not stop the rest
            errors.append(f"{code} rehab: {e}")
    if not old.empty:
        keep.append(old[~old["symbol"].isin(list(fresh))])
    new = pd.concat(keep + [f for f in fresh.values() if not f.empty], ignore_index=True) if (keep or fresh) else old
    new = new.reindex(columns=COLS) if not new.empty else pd.DataFrame(columns=COLS)
    changed = set()
    for code, f in fresh.items():
        o = events_of(old, code)
        if o is None or not _same(o, events_of(f, code)):
            changed.add(code)
    if fresh:
        p = Path(data_dir) / REHAB_FILE
        tmp = p.with_suffix(".parquet.tmp")
        new.sort_values(["symbol", "ex_date"]).reset_index(drop=True).to_parquet(tmp, index=False)
        replace_atomic(tmp, p)
    return changed, errors


def _same(a: pd.DataFrame, b: pd.DataFrame) -> bool:
    a, b = a.reindex(columns=COLS).reset_index(drop=True), b.reindex(columns=COLS).reset_index(drop=True)
    if len(a) != len(b) or list(a["ex_date"]) != list(b["ex_date"]):
        return False
    x, y = a[["fwd_a", "fwd_b"]].to_numpy(float), b[["fwd_a", "fwd_b"]].to_numpy(float)
    return bool(np.allclose(x, y, rtol=1e-9, atol=1e-12, equal_nan=True))


def event_factor(ev, prev_raw: float) -> float | None:
    """moomoo's forward factor of one event at the previous raw close: forward price = A x raw + B, so the
    multiplicative equivalent is A + B / prev_raw. None when unusable."""
    a = ev.fwd_a if np.isfinite(ev.fwd_a) else 1.0
    b = ev.fwd_b if np.isfinite(ev.fwd_b) else 0.0
    if not (np.isfinite(prev_raw) and prev_raw > 0):
        return None
    f = a + b / prev_raw
    return float(f) if np.isfinite(f) and 0.0 < f < 1e6 and f != 1.0 else None


def factors(dates: list[str] | np.ndarray, raw_close: np.ndarray, events: pd.DataFrame) -> np.ndarray:
    """Backward multiplicative factor of each (sorted, unique) date: 1 on the first date; the days from an event's
    ex-date on are divided by its factor. Events on or before the first date, or after the last, do not matter."""
    dates = np.asarray(dates, dtype=object)
    g = np.ones(len(dates))
    if len(dates) == 0 or events is None or events.empty:
        return g
    raw = np.asarray(raw_close, dtype=float)
    for ev in events.itertuples(index=False):
        i = int(np.searchsorted(dates, ev.ex_date, side="left"))     # first trading day on / after the ex-date
        if i == 0 or i >= len(dates):
            continue
        f = event_factor(ev, raw[i - 1])
        if f is None:
            continue
        g[i:] /= f
    return g


def _read(files: list[Path]) -> pd.DataFrame:
    return pd.concat([pq.read_table(p).to_pandas() for p in files], ignore_index=True) if files else pd.DataFrame()


def _rewrite(p: Path, part: pd.DataFrame) -> None:
    tmp = p.with_suffix(".parquet.tmp")
    pq.write_table(pa.Table.from_pandas(part[klines.COLS], schema=klines.SCHEMA, preserve_index=False), tmp,
                   compression="zstd")
    replace_atomic(tmp, p)


def _apply_files(files: list[Path], new_factor, drop_bad: bool) -> int:
    n = 0
    for p in files:
        part = pq.read_table(p).to_pandas()
        bad = ~(part["close"] > 0) if drop_bad else pd.Series(False, index=part.index)
        f = new_factor(part)
        old = part["adj_factor"].to_numpy(float)
        if not bad.any() and np.allclose(old, f, rtol=1e-12, atol=0.0, equal_nan=True):
            continue
        part = part.assign(adj_factor=f)[~bad.to_numpy()].reset_index(drop=True)
        _rewrite(p, part)
        n += 1
    return n


def apply_daily(data_dir: Path, code: str, ev: pd.DataFrame | None) -> dict[str, float] | None:
    """Recompute adj_factor of the code's daily bars from its events (rewrites only changed files). Returns
    date -> factor, or None when there are no events for the code (stored factors untouched)."""
    files = sorted((Path(data_dir) / klines.DATASET / "ktype=1d").glob(f"year=*/{code}.parquet"))
    if ev is None or not files:
        return None
    d = _read(files).drop_duplicates("date", keep="last").sort_values("date")
    d = d[d["close"] > 0]
    g = factors(d["date"].to_numpy(), d["close"].to_numpy(), ev)
    day = dict(zip(d["date"], g))
    _apply_files(files, lambda part: part["date"].map(day).to_numpy(float), drop_bad=False)
    return day


def apply_intraday(data_dir: Path, code: str, day: dict[str, float]) -> int:
    """Set every intraday file's adj_factor of the code to its date's daily factor (the last known one for dates
    without a daily bar: overnight bars on Sunday evening, today's bars) and drop bars without a positive close
    (moomoo returns all-zero extended-hours bars on some days). Returns files rewritten."""
    if not day:
        return 0
    s = pd.Series(day).sort_index()
    keys, vals = s.index.to_numpy(dtype=object), s.to_numpy(float)

    def fac(part: pd.DataFrame) -> np.ndarray:
        i = np.searchsorted(keys, part["date"].to_numpy(dtype=object), side="right") - 1
        return np.where(i >= 0, vals[np.clip(i, 0, None)], vals[0])

    n = 0
    for kdir in sorted((Path(data_dir) / klines.DATASET).glob("ktype=*")):
        if kdir.name == "ktype=1d":
            continue
        n += _apply_files(sorted(kdir.glob(f"year=*/{code}.parquet")), fac, drop_bad=True)
    return n


def readjust(data_dir: Path, codes: list[str], events: pd.DataFrame | None = None) -> dict:
    """Recompute every stored factor of `codes` (daily and intraday). For the migration and after events changed."""
    events = load(data_dir) if events is None else events
    out = {"symbols": 0, "intraday_files": 0, "skipped": []}
    for code in codes:
        day = apply_daily(data_dir, code, events_of(events, code))
        if day is None:
            out["skipped"].append(code)
            continue
        out["symbols"] += 1
        out["intraday_files"] += apply_intraday(data_dir, code, day)
    return out


def dividends(events: pd.DataFrame, index: pd.DatetimeIndex, symbols: list[str]) -> pd.DataFrame:
    """Cash dividend per share (unadjusted USD; regular + special) on the first trading day on / after each
    ex-date, NaN elsewhere (index = trading days)."""
    out = pd.DataFrame(np.nan, index=index, columns=symbols)
    if events is None or events.empty or len(index) == 0:
        return out
    days = np.asarray(index.strftime("%Y-%m-%d"), dtype=object)
    e = events[events["symbol"].isin(symbols)]
    cash = e["per_cash_div"].fillna(0.0) + e["special_dividend"].fillna(0.0)
    for sym, ex, c in zip(e["symbol"], e["ex_date"], cash):
        if not c > 0:
            continue
        i = int(np.searchsorted(days, ex, side="left"))
        if i < len(days) and not (i == 0 and ex < days[0]):
            prev = out.iat[i, out.columns.get_loc(sym)]
            out.iat[i, out.columns.get_loc(sym)] = c + (prev if np.isfinite(prev) else 0.0)
    return out
