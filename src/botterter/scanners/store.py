"""Candidate store (SQLite) with cooldown-based dedup, plus a markdown digest for the research agent."""
from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

from ..config import PROJECT_ROOT
from .base import Candidate

# new -> picked (agent took it) -> tested (strategy written & gated) | dismissed (agent judged not worth testing)
STATUSES = ("new", "picked", "tested", "dismissed", "expired")

SCHEMA = """
create table if not exists candidates (
    id integer primary key autoincrement, ts real, scanner text, family text, symbol text,
    score real, headline text, metrics_json text, status text default 'new', note text);
create index if not exists ix_cand_key on candidates (scanner, symbol, ts);
create index if not exists ix_cand_status on candidates (status, ts);
"""


class CandidateStore:
    def __init__(self, path: Path | None = None):
        self.path = path or PROJECT_ROOT / "state" / "candidates.sqlite"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def add(self, cands: list[Candidate], cooldown_hours: float, rescore_ratio: float) -> list[Candidate]:
        """Insert candidates not seen recently (or much stronger than last time). Returns inserted."""
        added = []
        for c in cands:
            prev = self.db.execute(
                "select score from candidates where scanner = ? and symbol = ? and ts > ? order by ts desc limit 1",
                (c.scanner, c.symbol, c.ts - cooldown_hours * 3600)).fetchone()
            if prev is not None and abs(c.score) < abs(prev["score"]) * rescore_ratio:
                continue
            self.db.execute(
                "insert into candidates (ts, scanner, family, symbol, score, headline, metrics_json) values (?,?,?,?,?,?,?)",
                (c.ts, c.scanner, c.family, c.symbol, c.score, c.headline, json.dumps(c.metrics)))
            added.append(c)
        self.db.commit()
        return added

    def expire(self, older_than_hours: float = 72) -> int:
        cur = self.db.execute("update candidates set status = 'expired' where status = 'new' and ts < ?",
                              (time.time() - older_than_hours * 3600,))
        self.db.commit()
        return cur.rowcount

    def list(self, status: str | None = "new", limit: int = 50, hours: float | None = None) -> list[sqlite3.Row]:
        q, args = "select * from candidates where 1=1", []
        if status:
            q += " and status = ?"
            args.append(status)
        if hours:
            q += " and ts > ?"
            args.append(time.time() - hours * 3600)
        q += " order by ts desc limit ?"
        args.append(limit)
        return self.db.execute(q, args).fetchall()

    def set_status(self, cand_id: int, status: str, note: str = "") -> None:
        if status not in STATUSES:
            raise ValueError(status)
        self.db.execute("update candidates set status = ?, note = ? where id = ?", (status, note, cand_id))
        self.db.commit()

    def write_digest(self, path: Path | None = None, per_scanner: int = 5) -> Path:
        """state/candidates/latest.md: top new candidates per scanner — the research agent's inbox."""
        path = path or PROJECT_ROOT / "state" / "candidates" / "latest.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = self.db.execute("""
            select * from (
              select *, row_number() over (partition by scanner order by abs(score) desc) as rk
              from candidates where status = 'new')
            where rk <= ? order by family, scanner, abs(score) desc""", (per_scanner,)).fetchall()
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        lines = [f"# Candidate inbox ({now})", "",
                 "Top `new` candidates per scanner. Mark what you take with "
                 "`botterter candidates --set <id> picked|tested|dismissed --note \"...\"`.", "",
                 "Every hit (also those not shown here) is tested forward automatically: confirmed hypotheses are in "
                 "`state/discovery/leads.md` — read that first.", ""]
        fam = None
        for r in rows:
            if r["family"] != fam:
                fam = r["family"]
                lines += ["", f"## {fam}", "", "| id | when (UTC) | scanner | symbol | score | headline |", "|---|---|---|---|---|---|"]
            when = datetime.fromtimestamp(r["ts"], tz=timezone.utc).strftime("%m-%d %H:%M")
            lines.append(f"| {r['id']} | {when} | {r['scanner']} | {r['symbol']} | {r['score']:.2f} | {r['headline']} |")
        if not rows:
            lines.append("_(no new candidates)_")
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path
