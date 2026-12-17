"""Buffered Parquet sink with hive partitioning (exchange=/date=)."""
from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from ..fsutil import replace_atomic
from .schemas import SCHEMAS

log = logging.getLogger(__name__)


def utc_date(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


def partition_dir(data_dir: Path, dataset: str, exchange: str, date: str) -> Path:
    return data_dir / dataset / f"exchange={exchange}" / f"date={date}"


def write_rows(data_dir: Path, dataset: str, exchange: str, rows: list[dict]) -> int:
    """Write rows synchronously, one file per UTC date. Returns rows written."""
    if not rows:
        return 0
    schema = SCHEMAS[dataset]
    by_date: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_date[utc_date(r["ts"])].append(r)
    for date, part in by_date.items():
        d = partition_dir(data_dir, dataset, exchange, date)
        d.mkdir(parents=True, exist_ok=True)
        table = pa.Table.from_pylist(part, schema=schema)
        name = f"part-{int(time.time() * 1000)}-{uuid.uuid4().hex[:8]}.parquet"
        tmp = d / (name + ".tmp")
        pq.write_table(table, tmp, compression="zstd")
        replace_atomic(tmp, d / name)  # atomic: readers never see half-written files
    return len(rows)


class ParquetSink:
    """Collect rows in memory and flush them periodically (or when a buffer grows large)."""

    def __init__(self, data_dir: Path, max_buffer_rows: int = 200_000):
        self.data_dir = data_dir
        self.max_buffer_rows = max_buffer_rows
        self._buf: dict[tuple[str, str], list[dict]] = defaultdict(list)
        self._lock = asyncio.Lock()
        self.written: dict[str, int] = defaultdict(int)

    def add(self, dataset: str, exchange: str, rows: list[dict]) -> None:
        if dataset not in SCHEMAS:
            raise KeyError(f"unknown dataset {dataset}")
        if rows:
            self._buf[(dataset, exchange)].extend(rows)

    def buffered(self) -> int:
        return sum(len(v) for v in self._buf.values())

    async def flush(self) -> int:
        async with self._lock:
            buf, self._buf = self._buf, defaultdict(list)
            total = 0
            for (dataset, exchange), rows in buf.items():
                try:
                    n = await asyncio.to_thread(write_rows, self.data_dir, dataset, exchange, rows)
                    self.written[f"{dataset}/{exchange}"] += n
                    total += n
                except Exception:
                    log.exception("flush failed for %s/%s (%d rows) - re-buffering", dataset, exchange, len(rows))
                    self._buf[(dataset, exchange)].extend(rows)
            return total

    async def maybe_flush(self) -> None:
        if self.buffered() >= self.max_buffer_rows:
            await self.flush()
