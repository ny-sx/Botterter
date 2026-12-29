"""state/fx/gold/registry.sqlite: every tester run, gate request and result, forward event, taint and approval of
the GOLD EA lane.

Record tables are insert-only (agent/integrity.py APPEND_ONLY verifies them after every research run): a row is
written once, when its fact is known, and never updated. The worker's working state (gate_jobs) is the only mutable
table; a module version's status is derived from the records, never stored:

  tester_runs     one row per finished tester run (kind test | gate | probe | old; manual imports too)
  gate_calls      one row per gate request: the "one gate run per file version" rule (unique name + version)
  gate_results    one row per finished gate job (written by the worker, never during a gold research run)
  forward_events  the worker's: entered, alarm (= a live candidate), removed (also by the reviewer step of the research
                  wrapper), live_entered, live_trial_passed, live_retired, the looks of the renewal (renewal.py
                  LOOKS); and two that change no status: regraded (the gate's evidence, forward.grade_passes),
                  old_years (the tester on 2018-07 .. 2023, old_years.py)
  forward_slots   the magic number of each version that entered the forward host (78000 + id)
  taints          versions whose tester journal shows a run botterter did not record: the gate refuses them
  approvals       a human's Discord decision on a live candidate (approve | decline), written by the ops service;
                  each is also appended to the journal (JOURNAL_DIR, which only ops can write): the live builds and the
                  research wrapper trust an approval only when the journal has it too. A human's live_retired event is
                  journaled there as well (retire)
"""
from __future__ import annotations

import json
import sqlite3
import time
from datetime import date
from pathlib import Path

from ...config import PROJECT_ROOT
from .settings import MAGIC_BASE, MAGIC_MAX, paths

# The approvals journal of the real registry. Until 2026-12-25 it was meant for secrets/, which the GOLD worker (the
# normal user) cannot read when secrets/ is locked as it should be: the first promotion would have stopped the worker.
# Here everybody reads and only SYSTEM and Administrators write (scripts/setup_secrets.ps1 makes the folder; watched by
# ops/secret_access.py)
JOURNAL_DIR = Path("C:/ProgramData/botterter")
JOURNAL_FILE = "gold_approvals.jsonl"

SCHEMA = """
create table if not exists tester_runs (
  id integer primary key autoincrement, run_id text unique, kind text, name text, version text, params_json text,
  from_date text, to_date text, research_run text, job_id integer, started real, finished real, status text,
  trades integer, net real, net_r real, quality real, result_json text);
create table if not exists gate_calls (
  id integer primary key autoincrement, name text, version text, family text, grid integer, ts real,
  research_run text, unique (name, version));
create table if not exists gate_results (
  id integer primary key autoincrement, job_id integer, name text, version text, family text, passed integer,
  checks_json text, summary_json text, report text, ts real);
create table if not exists forward_events (
  id integer primary key autoincrement, ts real, name text, version text, event text, detail_json text);
create table if not exists forward_slots (
  id integer primary key autoincrement, name text, version text, ts real, unique (name, version));
create table if not exists taints (
  id integer primary key autoincrement, ts real, name text, version text, reason text);
create table if not exists approvals (
  id integer primary key autoincrement, ts real, name text, version text, decision text, user_id text,
  module_hash text);
create table if not exists gate_jobs (
  id integer primary key autoincrement, name text, version text, requested real, status text, updated real,
  state_json text, research_run text);
"""
RECORD_TABLES = ("tester_runs", "gate_calls", "gate_results", "forward_events", "forward_slots", "taints",
                 "approvals")


class GoldRegistry:
    def __init__(self, path: Path | None = None, root: Path | None = None):
        self.path = Path(path) if path else paths(root).registry
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=60)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    def close(self) -> None:
        self.db.close()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def _one(self, sql: str, args=()) -> sqlite3.Row | None:
        return self.db.execute(sql, args).fetchone()

    def _all(self, sql: str, args=()) -> list[sqlite3.Row]:
        return self.db.execute(sql, args).fetchall()

    # ---- tester runs
    def record_run(self, run: dict) -> int:
        cols = ("run_id", "kind", "name", "version", "params_json", "from_date", "to_date", "research_run", "job_id",
                "started", "finished", "status", "trades", "net", "net_r", "quality", "result_json")
        row = {k: run.get(k) for k in cols}
        if isinstance(row["params_json"], dict):
            row["params_json"] = json.dumps(row["params_json"], sort_keys=True)
        if isinstance(row["result_json"], dict):
            row["result_json"] = json.dumps(row["result_json"], default=float)
        cur = self.db.execute(f"insert into tester_runs ({', '.join(cols)}) values ({', '.join('?' * len(cols))})",
                              [row[k] for k in cols])
        self.db.commit()
        return int(cur.lastrowid)

    def runs(self, name: str | None = None, version: str | None = None, kind: str | None = None,
             job_id: int | None = None) -> list[sqlite3.Row]:
        q, a = "select * from tester_runs where 1=1", []
        for col, v in (("name", name), ("version", version), ("kind", kind), ("job_id", job_id)):
            if v is not None:
                q += f" and {col} = ?"
                a.append(v)
        return self._all(q + " order by id", a)

    def count_tests(self, version: str | None = None, research_run: str | None = None) -> int:
        # runs whose tester agent never started (status not_run, 2026-12-20) and failed runs for which the framework
        # wrote no summary (human decision gold-nosummary-test-budget (a), 2026-12-21) give no information: not counted
        q = ("select count(*) from tester_runs where kind = 'test' and coalesce(status, '') != 'not_run' and not "
             "(status = 'failed' and coalesce(result_json, '') like '%the framework wrote no summary%')")
        a: list = []
        if version is not None:
            q += " and version = ?"
            a.append(version)
        if research_run is not None:
            q += " and research_run = ?"
            a.append(research_run)
        return int(self._one(q, a)[0])

    def known_run_ids(self) -> set[str]:
        return {r[0] for r in self._all("select run_id from tester_runs")}

    # ---- gate
    def gate_called(self, name: str, version: str) -> bool:
        return self._one("select 1 from gate_calls where name = ? and version = ?", (name, version)) is not None

    def request_gate(self, name: str, version: str, family: str, grid: int, research_run: str | None) -> int:
        """Record the one gate call of this version and queue its job. Raises ValueError when already called."""
        if self.gate_called(name, version):
            raise ValueError(f"{name} v{version} was already sent to the gate (one gate run per file version)")
        now = time.time()
        self.db.execute("insert into gate_calls (name, version, family, grid, ts, research_run) values (?, ?, ?, ?, "
                        "?, ?)", (name, version, family, grid, now, research_run))
        cur = self.db.execute("insert into gate_jobs (name, version, requested, status, updated, state_json, "
                              "research_run) values (?, ?, ?, 'queued', ?, '{}', ?)",
                              (name, version, now, now, research_run))
        self.db.commit()
        return int(cur.lastrowid)

    def returned_job(self, name: str, version: str) -> sqlite3.Row | None:
        """The gate job of this version when the red team sent it back before the gate (agent/redteam.py)."""
        job = self._one("select * from gate_jobs where name = ? and version = ? order by id desc limit 1",
                        (name, version))
        return job if job is not None and job["status"] == "returned" else None

    def resend(self, name: str, version: str, research_run: str | None) -> int:
        """Queue a returned version again, once: its gate run was never used. The next check starts afresh."""
        job = self.returned_job(name, version)
        st = json.loads(job["state_json"] or "{}") if job is not None else {}
        if job is None or "resent" in st:
            raise ValueError(f"{name} v{version} cannot be sent again")
        st["resent"] = {"run": research_run, "ts": time.time(), "after": st.pop("redteam", None)}
        self.db.execute("update gate_jobs set status = 'queued', updated = ?, state_json = ? where id = ?",
                        (time.time(), json.dumps(st, default=float), job["id"]))
        self.db.commit()
        return int(job["id"])

    def resent_by(self, research_run: str) -> int:
        """How many returned versions this research run has sent again (they count in its budget of gate calls)."""
        states = (json.loads(j["state_json"] or "{}") for j in self.jobs())
        return sum((s.get("resent") or {}).get("run") == research_run for s in states)

    def gate_calls_since(self, ts: float) -> list[sqlite3.Row]:
        return self._all("select * from gate_calls where ts >= ? order by id", (ts,))

    def lane_trials(self, name: str, version: str) -> int:
        """Grid points of every other gate call of the lane, whatever its family (in the DSR's N with the version's own
        grid and gate.research_ideas; human decision 2026-12-24, before: the same family only). Families are labels the
        research run picks, so counting one of them made the first module of a new family look as if nothing had been
        tried before."""
        return int(self._one("select coalesce(sum(grid), 0) from gate_calls where not (name = ? and version = ?)",
                             (name, version))[0])

    def ideas_counted(self) -> int:
        """The most research ideas a gate result or a grading has counted so far (gate.research_ideas)."""
        rows = self._all("select summary_json from gate_results union all "
                         "select detail_json from forward_events where event = 'regraded'")
        return max((int(json.loads(r[0] or "{}").get("n_ideas") or 0) for r in rows), default=0)

    def jobs(self, status: str | tuple | None = None) -> list[sqlite3.Row]:
        if status is None:
            return self._all("select * from gate_jobs order by id")
        st = (status,) if isinstance(status, str) else tuple(status)
        return self._all(f"select * from gate_jobs where status in ({','.join('?' * len(st))}) order by id", st)

    def job(self, job_id: int) -> sqlite3.Row | None:
        return self._one("select * from gate_jobs where id = ?", (job_id,))

    def update_job(self, job_id: int, status: str | None = None, state: dict | None = None) -> None:
        cur = self.job(job_id)
        if cur is None:
            raise KeyError(job_id)
        st = json.loads(cur["state_json"] or "{}")
        if state:
            st.update(state)
        self.db.execute("update gate_jobs set status = ?, updated = ?, state_json = ? where id = ?",
                        (status or cur["status"], time.time(), json.dumps(st, default=float), job_id))
        self.db.commit()

    def record_gate_result(self, job_id: int, name: str, version: str, family: str, passed: bool, checks: dict,
                           summary: dict, report: str) -> int:
        cur = self.db.execute("insert into gate_results (job_id, name, version, family, passed, checks_json, "
                              "summary_json, report, ts) values (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (job_id, name, version, family, int(bool(passed)), json.dumps(checks, default=float),
                               json.dumps(summary, default=float), report, time.time()))
        self.db.commit()
        return int(cur.lastrowid)

    def gate_result(self, name: str, version: str) -> sqlite3.Row | None:
        return self._one("select * from gate_results where name = ? and version = ? order by id desc limit 1",
                         (name, version))

    def gate_results(self, passed: bool | None = None) -> list[sqlite3.Row]:
        if passed is None:
            return self._all("select * from gate_results order by id")
        return self._all("select * from gate_results where passed = ? order by id", (int(passed),))

    def holdout_uses(self, name: str, version: str, start: date, end: date) -> int:
        """How many versions, this one included, were judged on a holdout that covers at least half of the days [start,
        end) (human decision 2026-12-28): the same hidden days are used again and again, and with every use a pass is a
        little more likely to be luck. A gate that failed before its holdout was looked at does not count."""
        seen = {(name, version)}
        for r in self.gate_results():
            s = json.loads(r["summary_json"] or "{}")
            if "holdout_net" not in s:
                continue
            a, b = date.fromisoformat(s["holdout_start"]), date.fromisoformat(s["window"][1])
            if 2 * (min(b, end) - max(a, start)).days >= (end - start).days:
                seen.add((r["name"], r["version"]))
        return len(seen)

    def max_id(self, table: str) -> int:
        if table not in RECORD_TABLES + ("gate_jobs",):
            raise ValueError(table)
        return int(self._one(f"select coalesce(max(id), 0) from {table}")[0])

    def delete_after(self, table: str, max_id: int, after_ts: float | None = None) -> int:
        """Rows inserted after max_id (and, with after_ts, stamped after it): the research wrapper removes records
        only the worker or the ops service may write. A human's decisions the journal confirms are kept."""
        if table not in ("gate_results", "forward_events", "forward_slots", "approvals"):
            raise ValueError(table)
        rows = self._all(f"select * from {table} where id > ?" + (" and ts > ?" if after_ts is not None else ""),
                         (max_id,) + ((after_ts,) if after_ts is not None else ()))
        if table in ("approvals", "forward_events"):
            rows = [r for r in rows if not self.journaled(r)]
        for r in rows:
            self.db.execute(f"delete from {table} where id = ?", (r["id"],))
        self.db.commit()
        return len(rows)

    # ---- taints
    def taint(self, name: str, version: str, reason: str) -> None:
        if self.tainted(name, version):
            return
        self.db.execute("insert into taints (ts, name, version, reason) values (?, ?, ?, ?)",
                        (time.time(), name, version, reason))
        self.db.commit()

    def tainted(self, name: str, version: str) -> str | None:
        r = self._one("select reason from taints where name = ? and version = ?", (name, version))
        return r[0] if r else None

    # ---- forward
    def forward_event(self, name: str, version: str, event: str, detail: dict | None = None) -> None:
        self.db.execute("insert into forward_events (ts, name, version, event, detail_json) values (?, ?, ?, ?, ?)",
                        (time.time(), name, version, event, json.dumps(detail or {}, default=float)))
        self.db.commit()

    def forward_events(self, name: str | None = None, version: str | None = None) -> list[sqlite3.Row]:
        q, a = "select * from forward_events where 1=1", []
        if name is not None:
            q += " and name = ?"
            a.append(name)
        if version is not None:
            q += " and version = ?"
            a.append(version)
        return self._all(q + " order by id", a)

    def slot(self, name: str, version: str) -> int:
        """The version's magic number (78000 + its slot id), assigned once."""
        r = self._one("select id from forward_slots where name = ? and version = ?", (name, version))
        if r is None:
            cur = self.db.execute("insert into forward_slots (name, version, ts) values (?, ?, ?)",
                                  (name, version, time.time()))
            self.db.commit()
            sid = int(cur.lastrowid)
        else:
            sid = int(r[0])
        magic = MAGIC_BASE + sid
        if magic > MAGIC_MAX:
            raise ValueError(f"no magic number left ({magic} > {MAGIC_MAX})")
        return magic

    def slots(self) -> dict[int, tuple[str, str]]:
        return {MAGIC_BASE + int(r["id"]): (r["name"], r["version"]) for r in self._all("select * from forward_slots")}

    # ---- approvals (ops, Discord)
    @property
    def journal_path(self) -> Path:
        root = self.path.parents[3]                       # <root>/state/fx/gold/registry.sqlite
        if root.resolve() == PROJECT_ROOT.resolve():
            return JOURNAL_DIR / JOURNAL_FILE
        return root / "secrets" / JOURNAL_FILE            # a rehearsal's books, a test

    def _journal(self, name: str, version: str, decision: str, user_id, module_hash: str | None = None) -> float:
        """Append a human's decision to the journal; the time stamp its table row must carry."""
        ts = round(time.time(), 3)
        p = self.journal_path
        if p.parent != JOURNAL_DIR:
            p.parent.mkdir(parents=True, exist_ok=True)
        elif not p.parent.is_dir():       # made here it would be open to every program of the user
            raise RuntimeError(f"{p.parent} がありません。管理者の PowerShell で scripts/setup_secrets.ps1 を実行してください")
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": ts, "name": name, "version": version, "decision": decision,
                                "user_id": str(user_id), "module_hash": module_hash}) + "\n")
        return ts

    def approve(self, name: str, version: str, decision: str, user_id, module_hash: str | None) -> None:
        if decision not in ("approve", "decline"):
            raise ValueError(decision)
        ts = self._journal(name, version, decision, user_id, module_hash)
        self.db.execute("insert into approvals (ts, name, version, decision, user_id, module_hash) values "
                        "(?, ?, ?, ?, ?, ?)", (ts, name, version, decision, str(user_id), module_hash))
        self.db.commit()

    def retire(self, name: str, version: str, user_id, why: str = "人間が Discord で外しました") -> None:
        """A human's このモジュールを外す on Discord or in the GOLD app: `live_retired`, journaled like an approval. Until
        2026-12-24 it was not, and the clean-up after a research run put a module taken out during the run back into the
        live host."""
        ts = self._journal(name, version, "retire", user_id)
        self.db.execute("insert into forward_events (ts, name, version, event, detail_json) values (?, ?, ?, ?, ?)",
                        (ts, name, version, "live_retired",
                         json.dumps({"why": why, "user_id": str(user_id)}, ensure_ascii=False)))
        self.db.commit()

    def journaled(self, row) -> bool:
        """True when the approvals journal holds this decision of a human (the ops service wrote both): an
        approvals row, or a live_retired event of retire()."""
        p = self.journal_path
        if "event" in row.keys():
            if row["event"] != "live_retired":
                return False
            decision, user = "retire", json.loads(row["detail_json"] or "{}").get("user_id")
        else:
            decision, user = row["decision"], row["user_id"]
        if not p.exists():
            return False
        key = (round(float(row["ts"]), 3), row["name"], row["version"], decision, str(user))
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                j = json.loads(line)
            except ValueError:
                continue
            if (round(float(j["ts"]), 3), j["name"], j["version"], j["decision"], str(j["user_id"])) == key:
                return True
        return False

    def approval(self, name: str, version: str) -> sqlite3.Row | None:
        """The latest journaled decision on this version."""
        for r in self._all("select * from approvals where name = ? and version = ? order by id desc",
                           (name, version)):
            if self.journaled(r):
                return r
        return None

    def approved(self) -> list[sqlite3.Row]:
        """The latest journaled decision per version, where it is approve."""
        rows = [r for r in self._all("select * from approvals order by id") if self.journaled(r)]
        last: dict[tuple, sqlite3.Row] = {}
        for r in rows:
            last[(r["name"], r["version"])] = r
        return [r for r in last.values() if r["decision"] == "approve"]

    # ---- derived status
    def on_live(self, name: str, version: str) -> bool:
        """The version was built into the live host and has not left it since (its records, not its approval)."""
        last = next((r["event"] for r in reversed(self.forward_events(name, version))
                     if r["event"] in ("live_entered", "live_benched", "live_retired")), None)
        return last == "live_entered"

    def status(self, name: str, version: str) -> str:
        """tainted | not gated | gate queued | gate running | gate manual | gate returned (by the red team, before the
        gate) | gate failed | waiting (passed, no host
        slot yet) | forward | candidate | approved | live (in the live build, 2026-12-22) | bench (taken out of
        live by a look of the renewal, its demo goes on, 2026-12-29) | bench ready (a later look asks the human
        whether it goes back) | retired (taken out of live for good) | declined | removed."""
        if self.tainted(name, version):
            return "tainted"
        res = self.gate_result(name, version)
        if res is None:
            job = self._one("select status from gate_jobs where name = ? and version = ? order by id desc limit 1",
                            (name, version))
            if job is None:
                return "not gated"
            return {"queued": "gate queued", "running": "gate running", "manual": "gate manual"}.get(
                job["status"], f"gate {job['status']}")
        if not res["passed"]:
            return "gate failed"
        rows = self.forward_events(name, version)
        evs = [r["event"] for r in rows]
        if "removed" in evs:
            return "removed"
        if "live_retired" in evs:
            return "retired"
        a = self.approval(name, version)
        if a is not None:
            if a["decision"] != "approve":
                return "declined"
            left = max((i for i, e in enumerate(evs) if e == "live_benched"), default=None)
            if left is not None:                        # back on the live account only by a decision made after it
                if a["ts"] <= rows[left]["ts"]:
                    last = next(e for e in reversed(evs) if e in ("live_benched", "bench_ready", "bench_waits"))
                    return "bench ready" if last == "bench_ready" else "bench"
                evs = evs[left:]
            return "live" if "live_entered" in evs else "approved"
        if "alarm" in evs:
            return "candidate"
        if "entered" in evs:
            return "forward"
        return "waiting"
