"""The lane's records (state/jp225/registry.sqlite, append-only): every measured version of an idea is one trial, whatever
came out, and every look at the sealed years is one seal. The limits of config/fx.yaml `jp225.limits` are kept here, so a
research run cannot measure more than it was given.
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from ...data.query import JP225_RUN_ENV as RUN_ENV
from . import lab
from .settings import paths

WEEK_S = 7 * 86400
MEASURE_WAIT_S = 1800.0         # a measurement started while another one runs waits for it this long
DDL = """
create table if not exists trials (id integer primary key, ts real not null, run_id text, name text not null,
    version text not null unique, kind text not null, passed integer not null, result_json text not null,
    source text not null);
create table if not exists seals (id integer primary key, ts real not null, run_id text, name text not null,
    version text not null unique, passed integer not null);
"""


class Refused(RuntimeError):
    """A limit of the lane or an earlier record says no."""


class Jp225Registry:
    judge = lab                 # the major currencies lane keeps its records the same way (fx/majors/registry.py)
    run_env = RUN_ENV

    @staticmethod
    def file(root: Path | None) -> Path:
        return paths(root).registry

    def __init__(self, root: Path | None = None):
        self.root = root
        p = self.file(root)
        p.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(p, timeout=60)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(DDL)

    def __enter__(self) -> Jp225Registry:
        return self

    def __exit__(self, *exc) -> None:
        self.db.close()

    @contextmanager
    def _alone(self) -> Iterator[None]:
        """One measurement of the lane at a time, from the look at the limits to the record: started together, seven
        ideas passed a limit of three (found 2026-12-30). The lock is a transaction on a file of its own, so it ends with
        the process that holds it, whatever happens to it, and the records stay readable meanwhile."""
        lock = sqlite3.connect(self.file(self.root).with_name("measuring.lock"), timeout=MEASURE_WAIT_S, isolation_level=None)
        try:
            try:
                lock.execute("begin exclusive")
            except sqlite3.OperationalError as e:
                raise Refused(f"別の案を測っている途中です。終わってからもう一度試してください（{e}）") from None
            yield
        finally:
            lock.close()

    def trials(self) -> list[sqlite3.Row]:
        return self.db.execute("select * from trials order by id").fetchall()

    def seals(self) -> list[sqlite3.Row]:
        return self.db.execute("select * from seals order by id").fetchall()

    def trial(self, version: str) -> sqlite3.Row | None:
        return self.db.execute("select * from trials where version = ?", (version,)).fetchone()

    def stop_reason(self, limits: dict[str, Any], now_s: float | None = None) -> str | None:
        """Why the lane is over until a human decides (Japanese: it is posted), or None."""
        now_s = time.time() if now_s is None else now_s
        t, s = self.trials(), self.seals()
        if len(t) >= limits["tests"]:
            return f"試した案が {len(t)} 件になり、決めた上限の {limits['tests']} 件に達しました"
        if len(s) >= limits["seals"]:
            return f"封印期間での確認が {len(s)} 回になり、決めた上限の {limits['seals']} 回に達しました"
        if t and now_s - t[0]["ts"] >= limits["weeks"] * WEEK_S:
            return f"最初の案から {limits['weeks']} 週間がたちました"
        return None

    def test(self, idea: lab.Idea, source: str, j: dict, data_dir: Path | None = None) -> tuple[dict, bool]:
        """(result, measured now). A version that was measured before is answered from the record."""
        with self._alone():
            return self._test(idea, source, j, data_dir)

    def _test(self, idea: lab.Idea, source: str, j: dict, data_dir: Path | None) -> tuple[dict, bool]:
        old = self.trial(idea.version)
        if old is not None:
            return json.loads(old["result_json"]), False
        why = self.stop_reason(j["limits"])
        if why:
            raise Refused(why)
        run = os.environ.get(self.run_env)
        if run:
            n = self.db.execute("select count(*) from trials where run_id = ?", (run,)).fetchone()[0]
            if n >= j["limits"]["tests_per_run"]:
                raise Refused(f"この回はもう {n} 件試しました（1 回の上限）")
        res = self.judge.test_idea(idea, j, data_dir)
        with self.db:
            self.db.execute("insert into trials (ts, run_id, name, version, kind, passed, result_json, source) "
                            "values (?, ?, ?, ?, ?, ?, ?, ?)",
                            (time.time(), run, idea.name, idea.version, idea.kind, int(res["passed"]),
                             json.dumps(res, default=float), source))
        return res, True

    def seal(self, idea: lab.Idea, j: dict, data_dir: Path | None = None) -> bool:
        """The one look at the sealed years. A crash is no look: it is raised by its type only and not counted."""
        with self._alone():
            return self._seal(idea, j, data_dir)

    def _seal(self, idea: lab.Idea, j: dict, data_dir: Path | None) -> bool:
        old = self.db.execute("select passed from seals where version = ?", (idea.version,)).fetchone()
        if old is not None:
            return bool(old["passed"])
        t = self.trial(idea.version)
        if t is None or not t["passed"]:
            raise Refused("研究期間に合格した版だけを封印期間で確かめられます")
        if self.db.execute("select 1 from seals where name = ?", (idea.name,)).fetchone():
            raise Refused("この案は、別の版がもう封印期間で確かめられています")
        why = self.stop_reason(j["limits"])
        if why:
            raise Refused(why)
        try:
            ok = self.judge.seal_idea(idea, j, data_dir)
        except Exception as e:  # noqa: BLE001 - its text could tell about the sealed years
            raise Refused(f"封印期間の計算が途中で止まりました（{type(e).__name__}）。回数には数えていません") from None
        with self.db:
            self.db.execute("insert into seals (ts, run_id, name, version, passed) values (?, ?, ?, ?, ?)",
                            (time.time(), os.environ.get(self.run_env), idea.name, idea.version, int(ok)))
        return ok
