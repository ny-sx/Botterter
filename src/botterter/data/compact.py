"""Merge small part files of finished UTC days into one deduplicated file per partition."""
from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

import duckdb

from ..fsutil import replace_atomic
from .schemas import DEDUP_KEYS, SCHEMAS

log = logging.getLogger(__name__)


def compact_partition(part_dir: Path, dataset: str) -> tuple[int, int] | None:
    files = sorted(p for p in part_dir.glob("*.parquet"))
    if len(files) <= 1:
        return None
    file_list = ", ".join(f"'{p.as_posix()}'" for p in files)
    src = f"read_parquet([{file_list}], union_by_name=true, filename=true)"
    keys = DEDUP_KEYS.get(dataset)
    if keys:
        k = ", ".join(keys)
        # deterministic: the row from the newest file wins (same rule as the query views)
        query = (f"select * exclude (_rn, filename) from (select *, row_number() over (partition by {k} "
                 f"order by filename desc) as _rn from {src}) where _rn = 1 order by {k}")
    else:
        query = f"select * exclude (filename) from {src} order by ts"
    out = part_dir / f"compact-{uuid.uuid4().hex[:8]}.parquet"
    tmp = out.with_suffix(".parquet.tmp")
    con = duckdb.connect()
    try:
        con.execute(f"copy ({query}) to '{tmp.as_posix()}' (format parquet, compression zstd)")
        n_out = con.execute(f"select count(*) from read_parquet('{tmp.as_posix()}')").fetchone()[0]
    finally:
        con.close()
    replace_atomic(tmp, out)
    for p in files:  # remove only the files we merged; parts written meanwhile survive
        p.unlink()
    return len(files), n_out


def compact_all(data_dir: Path, include_today: bool = False) -> int:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    done = 0
    for ds in SCHEMAS:
        for part_dir in sorted((data_dir / ds).glob("exchange=*/date=*")):
            date = part_dir.name.split("=", 1)[1]
            if date >= today and not include_today:
                continue
            res = compact_partition(part_dir, ds)
            if res:
                done += 1
                log.info("compacted %s/%s/%s: %d files -> %d rows", ds, part_dir.parent.name, part_dir.name, *res)
    return done
