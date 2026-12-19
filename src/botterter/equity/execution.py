"""Equity order planning and execution (stage 3/4). Pure functions plus one synchronous executor; the ops runtime
(ops/eq_runtime.py) decides when and for whom.

Timing matches the gate: weights decided at the close of day t (the signal's asof) are traded on day t+1 shortly
before the close (`exec_minutes_before_close`), with marketable limit orders (ask + offset / bid - offset), polled
until `order_deadline_minutes_before_close`, then the remainder is cancelled. Whole shares only.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

import pandas as pd

from .broker import BrokerError, signed_qty


class SkipDay(Exception):
    """The strategy does not trade today (reason in the message); positions are kept."""


@dataclass
class Leg:
    code: str
    side: str
    qty: int
    limit: float
    mid: float
    position_id: str | None = None


@dataclass
class ExecReport:
    strategy: str
    legs: list = field(default_factory=list)          # (code, side, qty, dealt, avg_px, status)
    errors: list = field(default_factory=list)

    @property
    def filled_any(self) -> bool:
        return any(x[3] for x in self.legs)


def mid_of(q: dict) -> float | None:
    bid, ask, last = (float(q.get(k) or 0) for k in ("bid", "ask", "last"))
    if bid > 0 and ask > 0 and ask >= bid:
        return (bid + ask) / 2
    return last if last > 0 else None


def limit_price(side: str, q: dict, offset_bps: float) -> float:
    o = offset_bps / 1e4
    bid, ask, last = (float(q.get(k) or 0) for k in ("bid", "ask", "last"))
    if side in ("BUY", "BUY_BACK"):                  # round to the cent away from the market (marketable)
        ref = ask if ask > 0 else last
        return math.ceil(round(ref * (1 + o) * 100, 6)) / 100
    ref = bid if bid > 0 else last
    return max(0.01, math.floor(round(ref * (1 - o) * 100, 6)) / 100)


def target_shares(weights: pd.Series, equity_usd: float, prices: dict[str, float], rt) -> dict[str, int]:
    """Whole-share targets. Raises SkipDay when a price is missing or rounding loses too much of the book."""
    out, want = {}, 0.0
    for code, w in weights.items():
        if w == 0:
            continue
        px = prices.get(code)
        if not px or px <= 0:
            raise SkipDay(f"no price for {code}")
        want += abs(w) * equity_usd
        n = int(math.trunc(w * equity_usd / px))
        if abs(n) * px < rt("min_position_usd"):
            n = 0
        if n:
            out[code] = n
    got = sum(abs(n) * prices[c] for c, n in out.items())
    if want > 0 and got < rt("min_target_survival") * want:
        raise SkipDay(f"whole shares keep only {got:.0f} of {want:.0f} USD (allotment too small for this book)")
    return out


def plan(current: dict[str, float], target: dict[str, int]) -> list[tuple[str, str, int]]:
    """(code, side, qty) to move current -> target. A sign change closes first, then opens."""
    out = []
    for code in sorted(set(current) | set(target)):
        cur, tgt = int(round(current.get(code, 0))), int(target.get(code, 0))
        if cur == tgt:
            continue
        if cur > 0 > tgt:
            out += [(code, "SELL", cur), (code, "SELL_SHORT", -tgt)]
        elif cur < 0 < tgt:
            out += [(code, "BUY_BACK", -cur), (code, "BUY", tgt)]
        elif cur >= 0 and tgt >= 0:
            out.append((code, "BUY" if tgt > cur else "SELL", abs(tgt - cur)))
        else:
            out.append((code, "SELL_SHORT" if tgt < cur else "BUY_BACK", abs(tgt - cur)))
    return out


def check(target: dict[str, int], orders: list[tuple[str, str, int]], prices: dict[str, float], equity_usd: float,
          rt, allow_short: bool) -> list[str]:
    """Violations of the runtime limits (empty = ok). One share of slack per name for rounding."""
    bad = []
    if equity_usd <= 0:
        return [f"strategy equity {equity_usd:.2f} USD <= 0"]
    gross = sum(abs(n) * prices[c] for c, n in target.items())
    if gross > rt("max_gross") * equity_usd + max([prices[c] for c in target] or [0]):
        bad.append(f"gross {gross:.0f} > {rt('max_gross'):g} x equity {equity_usd:.0f}")
    for c, n in target.items():
        if abs(n) * prices[c] > rt("max_weight_per_name") * equity_usd + prices[c]:
            bad.append(f"{c}: {abs(n) * prices[c]:.0f} USD > {rt('max_weight_per_name'):g} x equity")
        if n < 0 and not allow_short:
            bad.append(f"{c}: short while allow_short is false")
    turnover = sum(q * prices[c] for c, _, q in orders)
    if turnover > rt("max_daily_turnover") * equity_usd + max([prices[c] for c, _, _ in orders] or [0]):
        bad.append(f"turnover {turnover:.0f} > {rt('max_daily_turnover'):g} x equity")
    return bad


def legs_for(orders: list[tuple[str, str, int]], quotes: dict[str, dict], offset_bps: float,
             lots: pd.DataFrame | None = None) -> list[Leg]:
    """Priced legs. Closing orders (SELL / BUY_BACK) are split over the account's position lots when the account
    reports lot ids (moomoo JP margin positions are closed by lot)."""
    out = []
    for code, side, qty in orders:
        q = quotes.get(code) or {}
        mid = mid_of(q)
        if mid is None:
            raise SkipDay(f"no quote for {code}")
        lim = limit_price(side, q, offset_bps)
        if side in ("SELL", "BUY_BACK") and lots is not None and len(lots):
            sign = 1 if side == "SELL" else -1
            mine = lots[(lots["code"] == code) & (lots["qty"] * sign > 0)]
            ids = [x for x in mine["position_id"].tolist() if x not in (None, "", "N/A")]
            if ids:
                left = qty
                for pid, lq in zip(mine["position_id"], mine["qty"].abs()):
                    take = int(min(left, lq))
                    if take > 0:
                        out.append(Leg(code, side, take, lim, mid, str(pid)))
                        left -= take
                    if left <= 0:
                        break
                if left > 0:
                    raise SkipDay(f"{code}: account lots hold less than the app closes ({qty})")
                continue
        out.append(Leg(code, side, int(qty), lim, mid))
    return out


def fee_usd(notional: float, ccfg: dict, qty: float = 0.0) -> float:
    """Commission recorded for one order's fills (costs.order_fee_usd: basic = share of value, advanced = per share
    with per-order minimums)."""
    from .costs import order_fee_usd

    return order_fee_usd(notional, qty, ccfg)


def execute(broker, ledger, strategy: str, legs: list[Leg], exec_day: str, deadline_ts: float, remark: str,
            ccfg: dict, poll_s: float = 20.0, sleep=time.sleep, now=time.time, session: str = "RTH") -> ExecReport:
    """Place every leg, poll until all are done or the deadline, cancel the rest, record the fills. Blocking."""
    rep = ExecReport(strategy)
    placed: dict[str, Leg] = {}
    for leg in legs:
        try:
            oid = broker.place(leg.code, leg.side, leg.qty, leg.limit, remark, leg.position_id, session=session)
        except BrokerError as e:
            rep.errors.append(f"{leg.code} {leg.side} x{leg.qty}: {e}")
            continue
        ledger.add_order(strategy, leg.code, leg.side, leg.qty, leg.limit, leg.mid, oid, exec_day)
        placed[oid] = leg
    pending = dict(placed)
    cancelled = False
    while pending:
        for oid in list(pending):
            try:
                st = broker.order(oid)
            except BrokerError as e:
                rep.errors.append(f"order {oid}: {e}")
                continue
            if st.done:
                leg = pending.pop(oid)
                dealt = signed_qty(leg.side, st.dealt_qty)
                ledger.finish_order(oid, st.status, dealt, st.dealt_avg_price,
                                    fee_usd(st.dealt_qty * st.dealt_avg_price, ccfg, st.dealt_qty))
                rep.legs.append((leg.code, leg.side, leg.qty, st.dealt_qty, st.dealt_avg_price, st.status))
        if not pending:
            break
        if now() >= deadline_ts and not cancelled:
            for oid in list(pending):
                try:
                    broker.cancel(oid)
                except BrokerError as e:
                    rep.errors.append(f"cancel {oid}: {e}")
            cancelled = True
        elif cancelled and now() >= deadline_ts + 120:
            rep.errors.append(f"orders still open 2 min after cancel: {list(pending)}")
            break
        sleep(poll_s)
    return rep


def recover(broker, ledger, ccfg: dict) -> list[str]:
    """Orders left open by a crash: record their final state (cancel if still working)."""
    out = []
    for oid in ledger.open_order_ids():
        try:
            st = broker.order(oid)
            if not st.done:
                broker.cancel(oid)
                st = broker.order(oid)
            if st.done:
                row = ledger.db.execute("select side from orders where order_id = ?", (oid,)).fetchone()
                ledger.finish_order(oid, st.status, signed_qty(row["side"], st.dealt_qty), st.dealt_avg_price,
                                    fee_usd(st.dealt_qty * st.dealt_avg_price, ccfg, st.dealt_qty))
                out.append(f"recovered {oid}: {st.status} dealt {st.dealt_qty}")
        except BrokerError as e:
            out.append(f"recover {oid}: {e}")
    return out
