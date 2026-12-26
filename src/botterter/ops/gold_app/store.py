"""What the GOLD app keeps: its devices, their notification addresses and choices, and the inbox.

The file is in secrets/runtime/ (SYSTEM and elevated Administrators only): the inbox holds gate results with their
holdout and the forward demo's P&L, which a research run must not see, and a device's address is all it takes to send
it a notification. Of a device's cookie only the SHA-256 is kept, of the PIN a salted scrypt hash (actions.py)."""
from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time
from collections.abc import Collection, Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA = """
create table if not exists meta (key text primary key, value text);
create table if not exists devices (
  id integer primary key autoincrement, name text, phone integer, token_hash text unique, created real, seen real,
  push_json text, origin text, push_ok real, push_error text, prefs_json text);
create table if not exists inbox (
  id integer primary key autoincrement, ts real, category text, text text, ref text, file text,
  read integer default 0);
create index if not exists inbox_category on inbox (category, id);
"""
KEEP_DAYS = 365

# what a device is notified of: (key, its name in the app, a phone's first choice). A PC starts with everything off,
# or each notification would ring twice
CATEGORIES = (("live", "本番の警報・動き", True), ("todo", "答えが要るもの", True), ("result", "本番の成績", True),
              ("research", "研究の知らせ", True), ("gate", "ゲートの結果", True), ("fault", "アプリ・故障", True),
              ("test", "バックテスト", False), ("forward", "フォワードの状況", False),
              ("modules", "戦略の一覧", False))


FIRST = [key for key, _, first in CATEGORIES if first]


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        """One short connection per call. ops' event loop waits for it: only a backup ever holds the file."""
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        finally:
            db.close()

    def meta(self, key: str) -> str | None:
        with self._db() as db:
            r = db.execute("select value from meta where key = ?", (key,)).fetchone()
        return r["value"] if r else None

    def set_meta(self, key: str, value: str) -> None:
        with self._db() as db:
            db.execute("insert or replace into meta (key, value) values (?, ?)", (key, value))

    # ---- devices
    def add_device(self, name: str, phone: bool, now_s: float | None = None, origin: str | None = None) -> str:
        """Register a device; the token for its cookie, which is not kept. origin: the app's address there."""
        token, now = secrets.token_urlsafe(32), time.time() if now_s is None else now_s
        with self._db() as db:
            db.execute("insert into devices (name, phone, token_hash, created, seen, origin, prefs_json) values "
                       "(?, ?, ?, ?, ?, ?, ?)", (name, int(phone), _hash(token), now, now, origin,
                                                 json.dumps({k: phone and first for k, _, first in CATEGORIES})))
        return token

    @staticmethod
    def _device(r: sqlite3.Row) -> dict:
        d = dict(r)
        d.pop("token_hash")
        d["push"] = json.loads(d.pop("push_json") or "null")
        d["prefs"] = json.loads(d.pop("prefs_json") or "{}")
        return d

    def device(self, token: str) -> dict | None:
        with self._db() as db:
            r = db.execute("select * from devices where token_hash = ?", (_hash(token),)).fetchone()
        return self._device(r) if r else None

    def devices(self) -> list[dict]:
        with self._db() as db:
            return [self._device(r) for r in db.execute("select * from devices order by id")]

    def _set(self, device_id: int, **values) -> None:
        with self._db() as db:
            db.execute(f"update devices set {', '.join(f'{k} = ?' for k in values)} where id = ?",
                       (*values.values(), device_id))

    def seen(self, device_id: int, now_s: float) -> None:
        self._set(device_id, seen=now_s)

    def rename(self, device_id: int, name: str) -> None:
        self._set(device_id, name=name)

    def set_prefs(self, device_id: int, prefs: dict[str, bool]) -> None:
        self._set(device_id, prefs_json=json.dumps(prefs))

    def set_push(self, device_id: int, sub: dict | None, origin: str | None = None) -> None:
        """Where the device's notifications go (origin: the app's address there), or None: nowhere any more."""
        self._set(device_id, push_json=json.dumps(sub) if sub else None, origin=origin, push_error=None)

    def pushed(self, device_id: int, sub: dict, error: str | None, now_s: float, gone: bool = False) -> bool:
        """The outcome of one notification to `sub`; gone: that address is dead and is forgotten. True when a fault of
        this device began or ended with it (the outcome of an address given up meanwhile says nothing)."""
        with self._db() as db:
            r = db.execute("select push_json, push_error from devices where id = ?", (device_id,)).fetchone()
            if r is None or r["push_json"] != json.dumps(sub):
                return False
            db.execute("update devices set push_error = ?, push_ok = coalesce(?, push_ok), push_json = ? where id = ?",
                       (error, None if error else now_s, None if gone else r["push_json"], device_id))
        return gone or bool(error) != bool(r["push_error"])

    def remove_device(self, device_id: int) -> None:
        with self._db() as db:
            db.execute("delete from devices where id = ?", (device_id,))

    def remove_all(self) -> int:
        with self._db() as db:
            return db.execute("delete from devices").rowcount

    # ---- the inbox
    def add(self, category: str, text: str, ref: str | None = None, file: str | None = None,
            now_s: float | None = None) -> int:
        now = time.time() if now_s is None else now_s
        with self._db() as db:
            db.execute("delete from inbox where ts < ?", (now - KEEP_DAYS * 86400,))
            return int(db.execute("insert into inbox (ts, category, text, ref, file) values (?, ?, ?, ?, ?)",
                                  (now, category, text, ref, file)).lastrowid)

    def inbox(self, before: int | None = None, categories: Collection[str] = (), limit: int = 40) -> list[dict]:
        """The newest first; categories: only these kinds."""
        where, args = ["1"], []
        if before is not None:
            where, args = where + ["id < ?"], args + [before]
        if categories:
            where, args = where + [f"category in ({', '.join('?' * len(categories))})"], args + [*categories]
        with self._db() as db:
            return [dict(r) for r in db.execute(f"select * from inbox where {' and '.join(where)} order by id desc "
                                                "limit ?", (*args, limit))]

    def item(self, item_id: int) -> dict | None:
        with self._db() as db:
            r = db.execute("select * from inbox where id = ?", (item_id,)).fetchone()
        return dict(r) if r else None

    def last_post(self, ref: str) -> dict | None:
        """An open question as it was posted last: {id, text}."""
        with self._db() as db:
            r = db.execute("select id, text from inbox where ref = ? and category = 'todo' order by id desc limit 1",
                           (ref,)).fetchone()
        return dict(r) if r else None

    def unread_questions(self) -> list[str]:
        """What the unread posts of 答えが要るもの are about."""
        with self._db() as db:
            return [r["ref"] for r in db.execute("select distinct ref from inbox where category = 'todo' and read = 0 "
                                                 "and ref is not null")]

    def answered(self, ref: str) -> None:
        """The posts of a question that has its answer now need not be read any more."""
        with self._db() as db:
            db.execute("update inbox set read = 1 where ref = ? and category = 'todo'", (ref,))

    def mark_read(self, item_id: int, all_before: bool = False) -> None:
        with self._db() as db:
            db.execute(f"update inbox set read = 1 where id {'<=' if all_before else '='} ?", (item_id,))

    @staticmethod
    def counted(device: dict) -> list[str]:
        """What counts as unread on a device: what it is notified of; on a PC with everything off, a phone's kinds."""
        on = [k for k, v in device["prefs"].items() if v]
        return on or ([] if device["phone"] else list(FIRST))

    def unread(self, device: dict) -> int:
        """The number on the app's icon."""
        on = self.counted(device)
        if not on:
            return 0
        with self._db() as db:
            return int(db.execute(f"select count(*) from inbox where read = 0 and category in "
                                  f"({', '.join('?' * len(on))})", on).fetchone()[0])
