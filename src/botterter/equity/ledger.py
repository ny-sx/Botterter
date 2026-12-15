"""The app's own record of its equity orders, fills and daily equity (stage 3/4).

One database per environment: SIMULATE (paper) in state/eq_paper.sqlite, REAL in secrets/runtime/eq_live.sqlite
(SYSTEM / Administrators only, like the HL live ledger). Positions and P&L of each strategy come from its fills here,
never from the account balance: the allotment is the app's whole world.

P&L (USD) of a strategy = sum over fills of (-qty x price - fee) + sum over open positions of qty x mark.
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

SCHEMA = """
create table if not exists orders (
    id integer primary key autoincrement, ts real, strategy text, code text, side text, qty real, limit_px real,
    arrival_mid real, order_id text, status text, dealt_qty real, dealt_avg_px real, exec_day text);
create table if not exists fills (
    id integer primary key autoincrement, ts real, strategy text, code text, qty real, px real, fee real,
    order_id text, exec_day text, arrival_mid real);
create table if not exists days (
    strategy text, day text, equity_usd real, pnl_usd real, gross_usd real, base_usd real, ret real,
    traded integer, primary key (strategy, day));
create table if not exists events (
    id integer primary key autoincrement, ts real, strategy text, kind text, detail text);
"""


class EqLedger:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.db = sqlite3.connect(path, timeout=30, check_same_thread=False)   # used from one thread at a time
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)

    # ---------------------------------------------------------------------------------------------- writes
    def add_order(self, strategy: str, code: str, side: str, qty: float, limit_px: float, arrival_mid: float,
                  order_id: str, exec_day: str) -> int:
        cur = self.db.execute(
            "insert into orders (ts, strategy, code, side, qty, limit_px, arrival_mid, order_id, status, dealt_qty, "
            "dealt_avg_px, exec_day) values (?,?,?,?,?,?,?,?,?,?,?,?)",
            (time.time(), strategy, code, side, qty, limit_px, arrival_mid, order_id, "SUBMITTED", 0.0, 0.0, exec_day))
        self.db.commit()
        return int(cur.lastrowid)

    def finish_order(self, order_id: str, status: str, signed_dealt: float, avg_px: float, fee: float) -> None:
        """Record the final state of an order and its fill (once per order)."""
        row = self.db.execute("select * from orders where order_id = ?", (order_id,)).fetchone()
        if row is None:
            raise KeyError(order_id)
        if row["status"] in ("DONE",):
            return
        self.db.execute("update orders set status = 'DONE', dealt_qty = ?, dealt_avg_px = ? where order_id = ?",
                        (abs(signed_dealt), avg_px, order_id))
        if signed_dealt != 0:
            self.db.execute("insert into fills (ts, strategy, code, qty, px, fee, order_id, exec_day, arrival_mid) "
                            "values (?,?,?,?,?,?,?,?,?)", (time.time(), row["strategy"], row["code"], signed_dealt,
                                                          avg_px, fee, order_id, row["exec_day"], row["arrival_mid"]))
        self.db.commit()

    def adjust(self, strategy: str, code: str, qty: float, reason: str) -> None:
        """A zero-price position change (stock split: shares change, value does not). Human-triggered only."""
        self.db.execute("insert into fills (ts, strategy, code, qty, px, fee, order_id, exec_day, arrival_mid) "
                        "values (?,?,?,?,0,0,?,?,NULL)", (time.time(), strategy, code, qty, f"adjust:{reason}", ""))
        self.event(strategy, "adjust", {"code": code, "qty": qty, "reason": reason})
        self.db.commit()

    def event(self, strategy: str, kind: str, detail: dict) -> None:
        self.db.execute("insert into events (ts, strategy, kind, detail) values (?,?,?,?)",
                        (time.time(), strategy, kind, json.dumps(detail, ensure_ascii=False, default=str)))
        self.db.commit()

    def record_day(self, strategy: str, day: str, equity_usd: float, pnl_usd: float, gross_usd: float,
                   base_usd: float, traded: bool) -> None:
        prev = self.db.execute("select pnl_usd from days where strategy = ? and day < ? order by day desc limit 1",
                               (strategy, day)).fetchone()
        # the day's P&L over today's base capital: a change of the base (another strategy joins, pilot -> full) is
        # not a return
        ret = ((pnl_usd - float(prev["pnl_usd"])) / base_usd) if prev is not None and base_usd > 0 else None
        self.db.execute("insert or replace into days (strategy, day, equity_usd, pnl_usd, gross_usd, base_usd, ret, "
                        "traded) values (?,?,?,?,?,?,?,?)",
                        (strategy, day, equity_usd, pnl_usd, gross_usd, base_usd, ret, int(traded)))
        self.db.commit()

    # ---------------------------------------------------------------------------------------------- reads
    def open_order_ids(self) -> list[str]:
        return [r[0] for r in self.db.execute("select order_id from orders where status <> 'DONE'")]

    def positions(self, strategy: str | None = None) -> dict:
        """strategy -> {code: qty} (or {code: qty} for one strategy). Zero positions omitted."""
        q = "select strategy, code, sum(qty) q from fills group by strategy, code having abs(sum(qty)) > 1e-9"
        out: dict[str, dict[str, float]] = {}
        for r in self.db.execute(q):
            out.setdefault(r["strategy"], {})[r["code"]] = float(r["q"])
        return out.get(strategy, {}) if strategy is not None else out

    def totals(self) -> dict[str, float]:
        """code -> net qty over all strategies (what the account should hold)."""
        q = "select code, sum(qty) q from fills group by code having abs(sum(qty)) > 1e-9"
        return {r["code"]: float(r["q"]) for r in self.db.execute(q)}

    def cash_flow(self, strategy: str) -> float:
        r = self.db.execute("select coalesce(sum(-qty * px - fee), 0) from fills where strategy = ?",
                            (strategy,)).fetchone()
        return float(r[0])

    def pnl(self, strategy: str, marks: dict[str, float]) -> float:
        pos = self.positions(strategy)
        missing = [c for c in pos if not (marks.get(c) or 0) > 0]
        if missing:
            raise ValueError(f"no mark for {missing}")
        return self.cash_flow(strategy) + sum(q * marks[c] for c, q in pos.items())

    def strategies(self) -> list[str]:
        return [r[0] for r in self.db.execute("select distinct strategy from fills union select distinct strategy "
                                              "from days")]

    def days(self, strategy: str) -> list[sqlite3.Row]:
        return self.db.execute("select * from days where strategy = ? order by day", (strategy,)).fetchall()

    def fills(self, strategy: str | None = None) -> list[sqlite3.Row]:
        if strategy is None:
            return self.db.execute("select * from fills order by id").fetchall()
        return self.db.execute("select * from fills where strategy = ? order by id", (strategy,)).fetchall()

    def first_day(self, strategy: str) -> str | None:
        r = self.db.execute("select min(day) from days where strategy = ?", (strategy,)).fetchone()
        return r[0] if r else None
