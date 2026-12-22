"""XM's own bars as the FX history where Dukascopy has none (design review C, human decision 2026-12-19).

Dukascopy's download stopped with HTTP 503 after EURUSD (2026-12-18/19), which left the FX sweep and gate with one
instrument. The bridges' backfill (`fx backfill`, config/fx.yaml bars.backfill_days) already holds XM's bars in
`fx_bars`: D1 since 2007 (most instruments since ~2010-2015), H1 on the standard account since ~2021-12. They are
the bars the engine itself sees (bid, MT5 server clock, broker spread), but: no delisted CFDs, H1 only ~5 years.

`fx_bars` is ~130,000 small files (one per date x refresh): reading it per symbol through the DuckDB view is slow and
memory hungry. build() reads the date folders once, keeps the H1 and D1 rows of the wanted symbols and writes one
file per (tf, symbol) under data/fx_xm_hist/exchange=<bridge>/tf=<tf>/symbol=<sym>.parquet; later runs read only
the date folders since the last run (minus 3 days: late refreshes). FxHistory reads these files when Dukascopy has
no candles for a symbol (fx/history.py).
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

log = logging.getLogger(__name__)
DIR = "fx_xm_hist"
TFS = ("H1", "D1")
COLS = ["ts", "symbol", "tf", "open", "high", "low", "close", "tick_volume", "spread"]
SCHEMA = pa.schema([("ts", pa.int64()), ("symbol", pa.string()), ("tf", pa.string()), ("open", pa.float64()),
                    ("high", pa.float64()), ("low", pa.float64()), ("close", pa.float64()),
                    ("tick_volume", pa.int64()), ("spread", pa.int64())])
OVERLAP_DAYS = 3
# Dukascopy instrument -> XM symbol, where the names differ (the sweep's instrument list uses Dukascopy names)
XM_FOR_DUKA = {"XAUUSD": "GOLD", "XAGUSD": "SILVER", "USA500IDXUSD": "US500Cash", "USATECHIDXUSD": "US100Cash",
               "USA30IDXUSD": "US30Cash", "JPNIDXJPY": "JP225Cash", "DEUIDXEUR": "GER40Cash", "GBRIDXGBP": "UK100Cash",
               "FRAIDXEUR": "FRA40Cash", "EUSIDXEUR": "EU50Cash", "HKGIDXHKD": "HK50Cash", "AUSIDXAUD": "AUS200Cash",
               "BRENTCMDUSD": "BRENTCash", "LIGHTCMDUSD": "OILCash", "GASCMDUSD": "NGASCash"}
# auto-fix 2026-12-23: XM symbol -> first usable bar (UTC ms). XM's BTCUSD D1 follows another price source until
# 2014-02-24 (it falls to ~103-164 USD in the last week, the shape of the Mt. Gox collapse) and resumes on 2014-03-03
# (server date) at ~672 USD: a +426 % "day" that no position could earn and that lifted every hold baseline. The two
# parts are not one price series, so the older one is dropped on reading (the files keep all of XM's bars).
FIRST_TS = {"BTCUSD": int(pd.Timestamp("2014-03-01", tz="UTC").timestamp() * 1000)}


def xm_name(sym: str) -> str:
    return XM_FOR_DUKA.get(sym, sym)


def path(data_dir: Path, bridge: str, tf: str, sym: str) -> Path:
    return Path(data_dir) / DIR / f"exchange={bridge}" / f"tf={tf}" / f"symbol={sym}.parquet"


def default_symbols(cfg: dict) -> list[str]:
    """The XM names of the Dukascopy instrument list (the sweep's universe)."""
    return sorted({xm_name(s) for s in (cfg.get("dukascopy") or {}).get("instruments") or {}})


def _state_file(data_dir: Path) -> Path:
    return Path(data_dir) / DIR / "_state.json"


def build(data_dir: Path, bridge: str, symbols: list[str], tfs=TFS, full: bool = False,
          chunk: int = 200) -> dict:
    """Bring the per-symbol files of `bridge` up to date for `symbols` x `tfs`. A symbol not built before (or
    full=True) is read from the first date folder."""
    data_dir = Path(data_dir)
    root = data_dir / "fx_bars" / f"exchange={bridge}"
    if not root.exists():
        return {"bridge": bridge, "error": f"no {root}"}
    st_path = _state_file(data_dir)
    state = json.loads(st_path.read_text(encoding="utf-8")) if st_path.exists() else {}
    bst = state.setdefault(bridge, {"last_date": None, "symbols": []})
    syms = sorted(set(symbols))
    new = full or bst["last_date"] is None or not set(syms) <= set(bst["symbols"])
    if new:
        syms = sorted(set(syms) | set(bst["symbols"]))
    dates = sorted(p.name.split("=", 1)[1] for p in root.glob("date=*"))
    if not new:
        since = (pd.Timestamp(bst["last_date"]) - pd.Timedelta(days=OVERLAP_DAYS)).strftime("%Y-%m-%d")
        dates = [d for d in dates if d >= since]
    t0 = time.monotonic()
    parts: dict[tuple[str, str], list[pd.DataFrame]] = {}
    want_s, want_tf = pa.array(syms), pa.array(list(tfs))
    for i in range(0, len(dates), chunk):
        files = sorted(str(f) for d in dates[i:i + chunk] for f in (root / f"date={d}").glob("*.parquet"))
        tabs = []
        for f in files:                                  # file order = write order (part-<ms>): newest last
            try:
                t = pq.read_table(f, columns=COLS).select(COLS).cast(SCHEMA)
            except Exception as e:  # noqa: BLE001 - a half-written file of the running collector
                log.warning("skip %s: %s", f, e)
                continue
            m = pc.and_(pc.is_in(t["symbol"], value_set=want_s), pc.is_in(t["tf"], value_set=want_tf))
            t = t.filter(m)
            if t.num_rows:
                tabs.append(t)
        if tabs:
            df = pa.concat_tables(tabs, promote_options="default").to_pandas()
            for (tf, s), g in df.groupby(["tf", "symbol"], sort=False):
                parts.setdefault((tf, s), []).append(g.drop(columns=["tf", "symbol"]))
        log.info("fx_xm_hist %s: %d / %d date folders read", bridge, min(i + chunk, len(dates)), len(dates))
    written = 0
    for (tf, s), ps in parts.items():
        p = path(data_dir, bridge, tf, s)
        old = [pd.read_parquet(p)] if p.exists() and not full else []
        d = pd.concat(old + ps, ignore_index=True).drop_duplicates("ts", keep="last").sort_values("ts")
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        d.reset_index(drop=True).to_parquet(tmp, index=False)
        tmp.replace(p)
        written += 1
    if dates:
        bst["last_date"] = dates[-1]
    bst["symbols"] = syms
    st_path.parent.mkdir(parents=True, exist_ok=True)
    st_path.write_text(json.dumps(state, indent=1), encoding="utf-8")
    return {"bridge": bridge, "date_folders": len(dates), "files_written": written, "symbols": len(syms),
            "seconds": round(time.monotonic() - t0)}


def load(data_dir: Path, bridge: str, tf: str, sym: str, end_ms: int | None = None) -> pd.DataFrame:
    """One symbol's XM bars (ts = bar open UTC ms, bid OHLC, spread in points, tick_volume); empty when absent.
    Bars before FIRST_TS (another price source) are left out."""
    p = path(data_dir, bridge, tf, sym)
    if not p.exists():
        return pd.DataFrame(columns=[c for c in COLS if c not in ("symbol", "tf")])
    d = pd.read_parquet(p)
    if sym in FIRST_TS:
        d = d[d["ts"] >= FIRST_TS[sym]]
    if end_ms is not None:
        d = d[d["ts"] <= end_ms]
    return d.reset_index(drop=True)
