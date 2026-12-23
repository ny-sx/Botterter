"""Strategy registry (SQLite): every gate run, and each strategy's place on the deployment ladder.

Ladder: candidate -> rejected | paper -> live_small -> live -> retired
Transitions into live_small / live require human approval (Phase 4, via Discord).
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

from ..config import PROJECT_ROOT

# start of the reason of a -> rejected transition made only because the check ended in an error (2026-12-23)
NOT_JUDGED = "not judged"
STATUSES = ("candidate", "rejected", "paper", "live_small", "live", "retired")
# who may perform a transition: 'gate' (automatic), 'monitor' (automatic), 'human'
TRANSITIONS = {
    ("candidate", "rejected"): "gate",
    ("candidate", "paper"): "gate",
    ("rejected", "paper"): "gate",      # re-run after a fix may pass
    ("paper", "rejected"): "gate",      # re-run on new data may fail
    ("paper", "paper"): "gate",
    ("rejected", "rejected"): "gate",
    ("paper", "live_small"): "human",
    ("live_small", "live"): "human",
    ("paper", "retired"): "monitor",
    ("live_small", "retired"): "monitor",
    ("live", "retired"): "monitor",
}

SCHEMA = """
create table if not exists strategies (
    name text primary key, family text, path text, status text not null,
    params_json text, created real, updated real, last_report text);
create table if not exists runs (
    id integer primary key autoincrement, name text, ts real, passed integer,
    n_trials integer, params_json text, oos_json text, dsr_json text, checks_json text, report text);
create table if not exists transitions (
    id integer primary key autoincrement, name text, ts real, from_status text, to_status text,
    actor text, reason text);
create table if not exists gate_calls (
    id integer primary key autoincrement, name text, family text, code_hash text, grid integer, ts real,
    mode text);
"""


def default_path() -> Path:
    return PROJECT_ROOT / "state" / "registry.sqlite"


class Registry:
    def __init__(self, path: Path | None = None):
        self.path = path or default_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, check_same_thread=False)   # equity runtime: one worker thread at a time
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def get(self, name: str) -> sqlite3.Row | None:
        return self.db.execute("select * from strategies where name = ?", (name,)).fetchone()

    def list(self) -> list[sqlite3.Row]:
        return self.db.execute("select * from strategies order by updated desc").fetchall()

    def total_trials(self, family: str | None = None) -> int:
        """All parameter combinations ever tested (optionally per family) — input for honest DSR."""
        q = "select coalesce(sum(r.n_trials), 0) from runs r join strategies s on s.name = r.name"
        args: tuple = ()
        if family:
            q += " where s.family = ?"
            args = (family,)
        return int(self.db.execute(q, args).fetchone()[0])

    def log_gate_call(self, name: str, family: str, code_hash: str, grid: int, mode: str) -> None:
        """Every full gate evaluation (recorded, re-validation, or a direct call from Python) is logged with
        a hash of the strategy file. Each distinct version of a strategy that saw out-of-sample results is
        a separate trial."""
        self.db.execute("insert into gate_calls (name, family, code_hash, grid, ts, mode) values (?,?,?,?,?,?)",
                        (name, family, code_hash, int(grid), time.time(), mode))
        self.db.commit()

    def variant_trials(self, name: str, code_hash: str) -> int:
        """Grid sizes of EARLIER versions of this same strategy that were evaluated with out-of-sample
        results visible (editing a strategy after seeing its OOS result and re-running it is another trial)."""
        row = self.db.execute(
            "select coalesce(sum(g), 0) from (select code_hash, max(grid) g from gate_calls "
            "where name = ? and code_hash != ? group by code_hash)", (name, code_hash)).fetchone()
        return int(row[0])

    def prior_family_trials(self, name: str, family: str) -> int:
        """Parameter combinations already tried in this family by OTHER strategies before this strategy's
        first gate run (all of them so far if it has none). Each strategy counts at its largest grid, or at
        the sum over its evaluated code versions if that is larger. Added to the strategy's own grid for the
        deflated Sharpe."""
        firsts = [r[0] for r in (self.db.execute("select min(ts) from runs where name = ?", (name,)).fetchone(),
                                 self.db.execute("select min(ts) from gate_calls where name = ?", (name,)).fetchone())
                  if r[0] is not None]
        cutoff = min(firsts) if firsts else time.time() + 1
        old = dict(self.db.execute(
            "select name, m from (select r.name, max(r.n_trials) m, min(r.ts) f from runs r "
            "join strategies s on s.name = r.name where s.family = ? and r.name != ? group by r.name) where f < ?",
            (family, name, cutoff)).fetchall())
        new = dict(self.db.execute(
            "select name, sum(g) from (select name, code_hash, max(grid) g, min(ts) f from gate_calls "
            "where family = ? and name != ? group by name, code_hash) where f < ? group by name",
            (family, name, cutoff)).fetchall())
        return int(sum(max(old.get(n, 0), new.get(n, 0)) for n in set(old) | set(new)))

    def not_judged(self, name: str) -> bool:
        """rejected only because its re-validation ended in an error: run the gate again, no evidence against it."""
        r = self.db.execute("select to_status, reason from transitions where name = ? order by rowid desc limit 1",
                            (name,)).fetchone()
        return bool(r) and r["to_status"] == "rejected" and str(r["reason"] or "").startswith(NOT_JUDGED)

    def transition(self, name: str, to: str, actor: str, reason: str = "") -> None:
        row = self.get(name)
        if row is None:
            raise KeyError(name)
        frm = row["status"]
        allowed = TRANSITIONS.get((frm, to))
        if allowed is None:
            raise ValueError(f"transition {frm} -> {to} not allowed")
        if allowed != actor:
            raise PermissionError(f"{frm} -> {to} requires actor '{allowed}', got '{actor}'")
        now = time.time()
        self.db.execute("update strategies set status = ?, updated = ? where name = ?", (to, now, name))
        self.db.execute("insert into transitions (name, ts, from_status, to_status, actor, reason) values (?,?,?,?,?,?)",
                        (name, now, frm, to, actor, reason))
        self.db.commit()

    def record_gate(self, report, path: str, report_file: str) -> str:
        """Store a gate run and move the strategy to paper / rejected. Returns the new status."""
        now = time.time()
        row = self.get(report.strategy)
        if row is None:
            self.db.execute(
                "insert into strategies (name, family, path, status, params_json, created, updated, last_report) "
                "values (?,?,?,?,?,?,?,?)",
                (report.strategy, report.family, path, "candidate", json.dumps(report.final_params), now, now,
                 report_file))
            self.db.commit()
            row = self.get(report.strategy)
        elif row["status"] in ("live_small", "live", "retired"):
            raise PermissionError(f"{report.strategy} is {row['status']}; gate re-runs only apply before live")
        self.db.execute(
            "insert into runs (name, ts, passed, n_trials, params_json, oos_json, dsr_json, checks_json, report) "
            "values (?,?,?,?,?,?,?,?,?)",
            (report.strategy, now, int(report.passed), report.n_trials, json.dumps(report.final_params),
             json.dumps(report.oos, default=float), json.dumps(report.dsr),
             json.dumps({k: [bool(v[0]), v[1]] for k, v in report.checks.items()}), report_file))
        self.db.execute("update strategies set params_json = ?, last_report = ?, path = ? where name = ?",
                        (json.dumps(report.final_params), report_file, path, report.strategy))
        self.db.commit()
        to = "paper" if report.passed else "rejected"
        failed = ", ".join(report.failed_checks())
        self.transition(report.strategy, to, "gate", "passed gate" if report.passed else f"failed: {failed}")
        return to
