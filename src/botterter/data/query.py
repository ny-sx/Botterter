"""DuckDB access to the Parquet lake. Each dataset becomes a view with `exchange` and `date` columns.

Example:
    from botterter.data.query import connect
    con = connect()
    con.sql("select exchange, count(*) from candles group by 1").show()

Research cutoff: when the environment variable BOTTERTER_RESEARCH_CUTOFF_MS is set (the unattended research
agent runs with it), every view only shows rows with ts <= cutoff. The most recent days are the gate's holdout,
which nobody looks at while forming an idea. The gate itself (`botterter backtest`) reads past the cutoff.
The XM datasets fx_bars / fx_quotes are cut like the bulk data (2026-12-20): they hold the FX gate's holdout year.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

import duckdb

from ..config import load_settings
from .schemas import DEDUP_KEYS, SCHEMAS

CUTOFF_ENV = "BOTTERTER_RESEARCH_CUTOFF_MS"
# Binance bulk history (data/bulk.py): research sessions see only rows older than this; the newest year is kept
# for confirming hypotheses (`botterter screen --confirm`), see wiki/methods/discovery.md.
BULK_CUTOFF_ENV = "BOTTERTER_BULK_CUTOFF_MS"
BULK_DATASETS = ("bn_klines", "bn_metrics", "bn_premium", "bn_funding", "up_klines")   # up_klines: data/upbit.py
# moomoo equity domain (src/botterter/equity, stage 1): view -> (glob under data_dir, hive partitioning). Shown with
# the same cutoff as the bulk datasets (research sessions see up to `bulk.confirm_days` before now).
EQ_DATASETS = {
    "eq_klines": ("eq_klines/ktype=*/year=*/*.parquet", True),
    "eq_universe": ("eq_universe/*.parquet", True),
    "eq_calendar": ("eq_calendar.parquet", False),
    "usdjpy": ("usdjpy.parquet", False),
    "eq_fund": ("eq_fund/pit.parquet", False),          # point-in-time fundamentals (ts = known ms)
    "eq_filings": ("eq_fund/filings.parquet", False),   # SEC filings (ts = accepted ms; 8-K item 2.02 = earnings)
    # MT5 domain (src/botterter/fx, 2026-12-18): Dukascopy bid / ask candles, the long history for explore / confirm
    # (tf and symbol come from the folder names)
    "fx_duka": ("fx_duka/tf=*/symbol=*/*.parquet", True),
    # MT5's economic calendar (fx/calendar.py; ts = release time UTC): cut like fx_duka so research on the long
    # history never sees the newest year's releases
    "fx_calendar": ("fx_calendar/calendar.parquet", False),
    # XM's GOLD# M1 bars (fx/gold/m1.py, the GOLD EA lane, 2026-12-20): cut like fx_duka (GOLD runs: the GOLD cut)
    "fx_gold_m1": ("fx_gold_m1/*.parquet", False),
    # the same bars before the tester's real ticks, 2015-08 .. 2023-12 (fx/gold/old_years.py, 2026-12-24): see below
    "fx_gold_m1_old": ("fx_gold_m1_old/*.parquet", False),
}
# Nikkei 225 lane (fx/jp225, 2026-12-27): XM's M1 bars of JP225 and of its context markets. Two stretches are hidden from
# everyone who does not ask for them (respect_cutoff=False), interactive sessions too: the sealed years, on which an idea
# is judged once, and the newest days (rolling)
JP225_DATASETS = {"fx_jp225_m1": "fx_jp225_m1/*.parquet", "fx_jp225_ctx": "fx_jp225_ctx/*/*.parquet"}
JP225_SEALED = ("2021-01-01", "2024-01-01")        # [from, to)
JP225_HOLDOUT_DAYS = 90
# set by agent/jp225_run.py for its research runs: XM's daily and hourly bars, Dukascopy's and the daily USDJPY show the
# sealed years and the newest days, so they have no view there (until 2026-12-30 only the rules said so)
JP225_RUN_ENV = "BOTTERTER_JP225_RUN"
JP225_HIDDEN_VIEWS = ("fx_bars", "fx_quotes", "fx_duka", "usdjpy")
# Major currencies lane (fx/majors, 2026-12-28): XM's M1 bars of the traded and the observed pairs. The sealed years lie
# in a dataset of their own, whose view exists only for who asks for it (respect_cutoff=False: lab.seal_idea);
# the newest days and the years with daily bars among the minutes (2017 to 2018-09) are not even read from the terminal
MAJORS_VIEW, MAJORS_SEALED_VIEW = "fx_majors_m1", "fx_majors_sealed"
MAJORS_FROM = "2018-10-01"
MAJORS_SEALED = (("2015-01-01", "2017-01-01"), ("2021-01-01", "2024-01-01"))        # [from, to)
MAJORS_HOLDOUT_DAYS = 90
# set by agent/majors_run.py for its research runs: the other datasets with currency prices, which show the sealed years
# and the newest days, have no view there
MAJORS_RUN_ENV = "BOTTERTER_MAJORS_RUN"
MAJORS_HIDDEN_VIEWS = ("fx_bars", "fx_quotes", "fx_duka", "usdjpy", *JP225_DATASETS)
# (human decision 2026-12-24) research sessions see the old GOLD# bars up to here: 2021-2023 are kept unseen, the gate
# checks the modules with few trades on them (fx/gold/old_years.py)
GOLD_OLD_VIEW = "fx_gold_m1_old"
GOLD_OLD_HIDDEN_FROM = "2021-01-01"
# XM's history of 2015-08 .. 2018-04 holds 658 "minutes" at 00:00 server time with the range, the volume and the close
# of the whole day that begins there (26,000 ticks and more; a real minute of those years has up to 1,034): left out
GOLD_OLD_MAX_TICKS = 20_000
# GOLD EA lane research runs only (human decision 2026-12-20, "gold-python-data-cutoff" (b)): fx_duka's XAUUSD rows
# and fx_calendar end where the GOLD gate's holdout starts (gold.history.xm_real_from) instead of at the bulk cut,
# so Python sees the same days as the tester. Set by agent/research.py for `--domain gold` only; never longer than
# the HL research cutoff when that is set too.
GOLD_CUTOFF_ENV = "BOTTERTER_GOLD_CUTOFF_MS"
GOLD_INSTRUMENTS = ("XAUUSD",)
# Collected XM datasets (exchange= / date= partitions) shown with the bulk cutoff, not the HL holdout cutoff
# (2026-12-20, human decision after the design re-review): XM's bars (`fx backfill`: D1 since ~2007, H1 since ~2021-12)
# and quotes are the FX gate's history and its holdout (the newest year, fx/history.py), so research must not see
# that year in them either.
BULK_CUT_COLLECTED = ("fx_bars", "fx_quotes")
# Collected datasets whose price columns are hidden (NULL) in research sessions: fx_symbols keeps the specs, swaps
# and leverage research needs, but its 6-hourly `price` (and the notional / margin of one lot derived from it) would
# show the FX holdout year's prices.
PRICE_COLUMNS_HIDDEN = {"fx_symbols": ("price", "notional_1lot", "margin_1lot")}
# Thread cap for DuckDB in the resident processes (2026-12-20, operating-PC memory work): `botterter collect`, `signals`,
# `ops`, `scan` and `fx bridge | collect | engine` set it (cli.RESIDENT_ENV); unset elsewhere (gate, screens, sweeps,
# research), where DuckDB keeps its default (every core). Fewer threads only cap the per-thread buffers: results are
# the same (row order of a query without ORDER BY and float sums' last digit already depend on the core count).
# 0 = DuckDB's default (a service can set it to undo the cap: setdefault in cli keeps a value that is already set).
DUCKDB_THREADS_ENV = "BOTTERTER_DUCKDB_THREADS"


def duck() -> duckdb.DuckDBPyConnection:
    """An in-memory DuckDB connection: `duckdb.connect()`, with `threads` = BOTTERTER_DUCKDB_THREADS when that is set
    (a positive integer). Every connection in src/ is made here."""
    try:
        n = int(os.environ.get(DUCKDB_THREADS_ENV, "").strip() or 0)
    except ValueError:
        n = 0
    return duckdb.connect(config={"threads": n}) if n > 0 else duckdb.connect()


def _env_ms(name: str) -> int | None:
    v = os.environ.get(name, "").strip()
    try:
        return int(float(v)) if v else None
    except ValueError:
        return None


def research_cutoff_ms() -> int | None:
    return _env_ms(CUTOFF_ENV)


def bulk_cutoff_ms() -> int | None:
    return _env_ms(BULK_CUTOFF_ENV)


def bulk_glob(data_dir: Path, dataset: str) -> str:
    return (data_dir / dataset).as_posix() + "/month=*/*.parquet"


def dataset_glob(data_dir: Path, dataset: str) -> str:
    return (data_dir / dataset).as_posix() + "/*/*/*.parquet"


def has_files(data_dir: Path, dataset: str) -> bool:
    d = data_dir / dataset
    return d.exists() and any(d.glob("*/*/*.parquet"))


def _flist(files: list[Path]) -> str:
    return ", ".join(f"'{p.as_posix()}'" for p in files)


def _dedup_sql(src: str, keys: list[str]) -> str:
    """Keep one row per (exchange, keys). Deterministic: the row from the newest file wins (part files carry a
    millisecond timestamp in their name; a compacted file sorts before parts written after it)."""
    part = ", ".join(["exchange", *keys])
    return (f"select * exclude (_rn, filename) from (select *, row_number() over (partition by {part} "
            f"order by filename desc) as _rn from {src}) where _rn = 1")


def range_sql(data_dir: Path, dataset: str, start_ms: int, end_ms: int, exchange: str | None = None,
              dedup: bool = True) -> str | None:
    """SQL subquery over only the date partitions overlapping [start_ms, end_ms] (fast for recent windows
    on big datasets like trades). Returns None if no files. Rows are filtered to the ts range and deduped."""
    from datetime import datetime, timedelta, timezone

    cut = research_cutoff_ms()
    if cut is not None:
        end_ms = min(end_ms, cut)
    bcut = bulk_cutoff_ms() if dataset in BULK_CUT_COLLECTED else None
    if bcut is not None:
        end_ms = min(end_ms, bcut)
    d0 = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc).date()
    d1 = datetime.fromtimestamp(max(end_ms, start_ms) / 1000, tz=timezone.utc).date()
    ex_dirs = [data_dir / dataset / f"exchange={exchange}"] if exchange else sorted((data_dir / dataset).glob("exchange=*"))
    files = []
    for exd in ex_dirs:
        d = d0
        while d <= d1:
            files += sorted((exd / f"date={d.isoformat()}").glob("*.parquet"))
            d += timedelta(days=1)
    if not files:
        return None
    src = (f"(select * from read_parquet([{_flist(files)}], hive_partitioning=true, union_by_name=true, "
           f"filename=true) where ts between {int(start_ms)} and {int(end_ms)})")
    keys = DEDUP_KEYS.get(dataset)
    if dedup and keys:
        return f"({_dedup_sql(src, keys)})"
    return f"(select * exclude (filename) from {src})"


def _split_partitions(data_dir: Path, dataset: str) -> tuple[list[Path], list[Path]]:
    """(files of compacted partitions = already deduplicated, files that may still hold duplicates)."""
    clean, dirty = [], []
    for part in sorted((data_dir / dataset).glob("exchange=*/date=*")):
        files = sorted(part.glob("*.parquet"))
        if len(files) == 1 and files[0].name.startswith("compact-"):
            clean += files
        else:
            dirty += files
    return clean, dirty


def _day_ms(day: str) -> int:
    from datetime import datetime, timezone

    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)


def _gold_where(ds: str, gcut: int, bcut: int | None) -> str:
    """The view filter of a GOLD research run: XAUUSD in fx_duka, fx_calendar and fx_gold_m1 end before gcut, the rest
    as usual."""
    other = f"ts <= {int(bcut)}" if bcut is not None else "true"
    if ds == "fx_duka":
        names = ", ".join(f"'{s}'" for s in GOLD_INSTRUMENTS)
        return f" where (symbol in ({names}) and ts < {int(gcut)}) or (symbol not in ({names}) and {other})"
    if ds in ("fx_calendar", "fx_gold_m1"):
        return f" where ts < {int(gcut)}"
    return f" where {other}" if bcut is not None else ""


def jp225_visible_end_ms(now_ms: int | None = None) -> int:
    """The UTC midnight JP225_HOLDOUT_DAYS ago: nothing of the Nikkei lane is shown from there on."""
    now = int(time.time() * 1000) if now_ms is None else int(now_ms)
    return (now // 86_400_000 - JP225_HOLDOUT_DAYS) * 86_400_000


def majors_visible_end_ms(now_ms: int | None = None) -> int:
    """The UTC midnight MAJORS_HOLDOUT_DAYS ago: nothing of the major currencies lane is read or shown from there on."""
    now = int(time.time() * 1000) if now_ms is None else int(now_ms)
    return (now // 86_400_000 - MAJORS_HOLDOUT_DAYS) * 86_400_000


def _majors_views(con: duckdb.DuckDBPyConnection, data_dir: Path, respect_cutoff: bool) -> None:
    for ds in (MAJORS_VIEW, MAJORS_SEALED_VIEW):
        if not any(data_dir.glob(f"{ds}/*/*.parquet")) or (respect_cutoff and ds == MAJORS_SEALED_VIEW):
            continue
        w = ""
        if respect_cutoff:         # also a file in the wrong folder shows nothing
            w = f" where ts >= {_day_ms(MAJORS_FROM)} and ts < {majors_visible_end_ms()}" + "".join(
                f" and (ts < {_day_ms(a)} or ts >= {_day_ms(b)})" for a, b in MAJORS_SEALED)
        con.execute(f"create view {ds} as select * from read_parquet('{(data_dir / ds).as_posix()}/*/*.parquet', "
                    f"hive_partitioning=false, union_by_name=true){w}")
    for env, hidden in ((MAJORS_RUN_ENV, MAJORS_HIDDEN_VIEWS),
                        (JP225_RUN_ENV, (*JP225_HIDDEN_VIEWS, MAJORS_VIEW))):
        if respect_cutoff and os.environ.get(env):
            for ds in hidden:
                con.execute(f"drop view if exists {ds}")


def connect(data_dir: Path | None = None, dedup: bool = True, respect_cutoff: bool = True) -> duckdb.DuckDBPyConnection:
    """In-memory DuckDB with one view per dataset that has data.

    With dedup=True, duplicate rows (same DEDUP_KEYS) that may exist before compaction are hidden. Only
    partitions that are not compacted yet pay for the dedup window, so the cost stays flat as history grows.
    respect_cutoff=False ignores BOTTERTER_RESEARCH_CUTOFF_MS (used by the gate and the runtimes).
    """
    data_dir = data_dir or load_settings().data_dir
    cut = research_cutoff_ms() if respect_cutoff else None
    where = f" where ts <= {int(cut)}" if cut is not None else ""
    bcut = bulk_cutoff_ms() if respect_cutoff else None
    if cut is not None:            # never show more than the HL holdout cutoff either
        bcut = cut if bcut is None else min(bcut, cut)
    bwhere = f" where ts <= {int(bcut)}" if bcut is not None else ""
    gcut = _env_ms(GOLD_CUTOFF_ENV) if respect_cutoff else None
    if gcut is not None and cut is not None:
        gcut = min(gcut, cut)
    con = duck()
    for ds in SCHEMAS:
        if not has_files(data_dir, ds):
            continue
        keys = DEDUP_KEYS.get(ds)
        opts = "hive_partitioning=true, union_by_name=true"
        if dedup and keys:
            clean, dirty = _split_partitions(data_dir, ds)
            parts = []
            if clean:
                parts.append(f"select * from read_parquet([{_flist(clean)}], {opts})")
            if dirty:
                src = f"(select * from read_parquet([{_flist(dirty)}], {opts}, filename=true))"
                parts.append(_dedup_sql(src, keys))
            sql = " union all by name ".join(f"({p})" for p in parts)
        else:
            sql = f"select * from read_parquet('{dataset_glob(data_dir, ds)}', {opts})"
        sel = "select *"
        hide = PRICE_COLUMNS_HIDDEN.get(ds)
        if hide and (cut is not None or bcut is not None):        # a research session
            have = {r[0] for r in con.execute(f"describe select * from ({sql})").fetchall()}
            nulls = [f"cast(null as double) as {c}" for c in hide if c in have]
            if nulls:
                sel = f"select * replace ({', '.join(nulls)})"
        con.execute(f"create view {ds} as {sel} from ({sql}){bwhere if ds in BULK_CUT_COLLECTED else where}")
    # Binance bulk history: one file per coin-month, written by one process -> no dedup needed
    for ds in BULK_DATASETS:
        if (data_dir / ds).exists() and any((data_dir / ds).glob("month=*/*.parquet")):
            con.execute(f"create view {ds} as select * from read_parquet('{bulk_glob(data_dir, ds)}', "
                        f"hive_partitioning=false){bwhere}")
    for ds, (pattern, hive) in EQ_DATASETS.items():
        if any(data_dir.glob(pattern)):
            src = (data_dir / pattern).as_posix()
            w = _gold_where(ds, gcut, bcut) if gcut is not None else bwhere
            if ds == GOLD_OLD_VIEW:
                w = f" where tick_volume < {GOLD_OLD_MAX_TICKS}"
                if gcut is not None or bcut is not None:                # any research session
                    w += f" and ts < {_day_ms(GOLD_OLD_HIDDEN_FROM)}"
            con.execute(f"create view {ds} as select * from read_parquet('{src}', hive_partitioning={str(hive).lower()}, "
                        f"union_by_name=true){w}")
    for ds, pattern in JP225_DATASETS.items():
        if any(data_dir.glob(pattern)):
            a, b = (_day_ms(d) for d in JP225_SEALED)
            w = f" where ts < {jp225_visible_end_ms()} and (ts < {a} or ts >= {b})" if respect_cutoff else ""
            con.execute(f"create view {ds} as select * from read_parquet('{(data_dir / pattern).as_posix()}', "
                        f"hive_partitioning=false, union_by_name=true){w}")
    _majors_views(con, data_dir, respect_cutoff)
    # HL builder-code fills (data/builder_fills.py): cut like the HL-collected data (the research holdout), not like
    # the bulk data: the files start ~2025-12, so a reserved newest year would leave research nothing (human
    # decision 2026-12-16). Hypotheses on them are judged by the gate holdout, the forward ledger and paper.
    if any(data_dir.glob("builder_fills/builder=*/*.parquet")):
        src = (data_dir / "builder_fills" / "builder=*" / "*.parquet").as_posix()
        con.execute(f"create view builder_fills as select * from read_parquet('{src}', hive_partitioning=false, "
                    f"union_by_name=true){where}")
    return con
