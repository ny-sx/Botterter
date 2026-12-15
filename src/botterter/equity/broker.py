"""moomoo trading API (stage 3/4, 2026-12-15): the ONLY module of the equity domain that can place orders.

Accounts (found on 2026-12-15 with get_acc_list, security firm FUTUJP, market US):
- REAL / MARGIN with US rights: the account the human entrusts to the app (own account id, separate from the
  human's cash account). jp_acc_type JP_GENERAL | JP_TOKUTEI for longs, <type>_SHORT for shorts.
- SIMULATE / MARGIN with US rights: moomoo's paper account (USD 1,000,000 of play money) for stage 3.

Safety (tests enforce it):
- REAL needs allow_real=True, which the runtime passes only when config/moomoo_risk_limits.yaml says
  trading_enabled: true AND trd_env: REAL. REAL orders also need the trade unlock (password from secrets/, read by the
  ops service only).
- every order carries a remark starting with the configured prefix; orders and positions without it are never
  modified by the app.
- quantities are whole shares; a sell or buy-back never exceeds the position it closes (the caller checks against
  its ledger and the account).
Order sides: BUY (open / add long), SELL (reduce long), SELL_SHORT (open / add short), BUY_BACK (reduce short).
"""
from __future__ import annotations

import logging
import math
import socket
import time
from dataclasses import dataclass

import pandas as pd

log = logging.getLogger(__name__)

SIDES = ("BUY", "SELL", "SELL_SHORT", "BUY_BACK")
OPEN_STATUSES = {"UNSUBMITTED", "WAITING_SUBMIT", "SUBMITTING", "SUBMITTED", "FILLED_PART", "CANCELLING_PART",
                 "CANCELLING_ALL"}
DONE_STATUSES = {"FILLED_ALL", "CANCELLED_PART", "CANCELLED_ALL", "FAILED", "SUBMIT_FAILED", "DISABLED", "DELETED",
                 "FILL_CANCELLED", "TIMEOUT"}


class BrokerError(RuntimeError):
    pass


@dataclass
class OrderState:
    order_id: str
    code: str
    side: str
    qty: float
    price: float
    status: str
    dealt_qty: float
    dealt_avg_price: float
    remark: str = ""

    @property
    def done(self) -> bool:
        return self.status in DONE_STATUSES


def signed_qty(side: str, qty: float) -> float:
    return qty if side in ("BUY", "BUY_BACK") else -qty


class MoomooBroker:
    """Thin wrapper around OpenSecTradeContext. Tests use a fake with the same methods."""

    def __init__(self, env: str, host: str = "127.0.0.1", port: int = 11111, jp_acc_type: str = "JP_TOKUTEI",
                 allow_real: bool = False, remark_prefix: str = "botterter", acc_id: int | None = None,
                 read_only: bool = False):
        env = env.upper()
        if env not in ("SIMULATE", "REAL"):
            raise BrokerError(f"unknown trd_env {env}")
        self.read_only = read_only
        if env == "REAL" and not (allow_real or read_only):
            raise BrokerError("REAL trading is not enabled (config/moomoo_risk_limits.yaml trading_enabled / trd_env)")
        try:
            socket.create_connection((host, port), timeout=3).close()
        except OSError as e:
            raise BrokerError(f"OpenD not reachable at {host}:{port}: {e}") from e
        import moomoo as m

        self.m = m
        self.env = env
        self.jp_acc_type = jp_acc_type
        self.prefix = remark_prefix
        self.ctx = m.OpenSecTradeContext(filter_trdmarket=m.TrdMarket.US, host=host, port=port,
                                         security_firm=m.SecurityFirm.FUTUJP)
        self.acc_id = acc_id or self._find_account()
        self.unlocked = env == "SIMULATE"

    # ---------------------------------------------------------------------------------------------- plumbing
    def _ok(self, ret, data, what: str):
        if ret != self.m.RET_OK:
            raise BrokerError(f"{what}: {data}")
        return data

    def _find_account(self) -> int:
        acc = self._ok(*self.ctx.get_acc_list(), "get_acc_list")
        acc = acc[(acc["trd_env"] == self.env) & (acc["acc_type"] == "MARGIN")
                  & acc["trdmarket_auth"].map(lambda x: "US" in list(x or []))
                  & (acc["acc_status"].astype(str) == "ACTIVE")]
        if len(acc) != 1:
            raise BrokerError(f"expected exactly one active {self.env} MARGIN account with US rights, found {len(acc)}")
        return int(acc["acc_id"].iloc[0])

    def close(self) -> None:
        try:
            self.ctx.close()
        except Exception:  # noqa: BLE001
            pass

    def unlock(self, password: str | None = None, password_md5: str | None = None) -> None:
        if self.env == "SIMULATE":
            return
        if not (password or password_md5):
            raise BrokerError("REAL orders need the trade password (MOOMOO_TRADE_PASSWORD[_MD5] in secrets)")
        self._ok(*self.ctx.unlock_trade(password=password, password_md5=password_md5), "unlock_trade")
        self.unlocked = True

    # ---------------------------------------------------------------------------------------------- reads
    def account_info(self) -> dict:
        d = self._ok(*self.ctx.accinfo_query(trd_env=self.env, acc_id=self.acc_id, currency=self.m.Currency.USD,
                                             refresh_cache=True), "accinfo_query")
        r = d.iloc[0].to_dict()

        def num(k):
            try:
                v = float(r.get(k))
                return v if math.isfinite(v) else None
            except (TypeError, ValueError):
                return None
        return {"power": num("power"), "max_power_short": num("max_power_short"), "total_assets": num("total_assets"),
                "cash": num("cash"), "long_mv": num("long_mv"), "short_mv": num("short_mv"),
                "risk_status": str(r.get("risk_status")), "maintenance_margin": num("maintenance_margin")}

    def positions(self) -> pd.DataFrame:
        """One row per position lot: code, qty (signed: short < 0), position_id, jp_acc_type."""
        d = self._ok(*self.ctx.position_list_query(trd_env=self.env, acc_id=self.acc_id, refresh_cache=True),
                     "position_list_query")
        if d.empty:
            return pd.DataFrame(columns=["code", "qty", "position_id", "jp_acc_type"])
        qty = d["qty"].astype(float).abs() * d["position_side"].map(lambda s: -1.0 if str(s) == "SHORT" else 1.0)
        return pd.DataFrame({"code": d["code"], "qty": qty, "position_id": d.get("position_id"),
                             "jp_acc_type": d.get("jp_acc_type")})

    def net_positions(self) -> dict[str, float]:
        p = self.positions()
        return {} if p.empty else p.groupby("code")["qty"].sum().loc[lambda s: s != 0].to_dict()

    def max_qty(self, code: str, price: float) -> dict:
        """Read-only: moomoo's maximum buy / sell / short / buy-back quantity for this order (no order is placed)."""
        kw = {} if self.env == "SIMULATE" else {"jp_acc_type": self.jp_acc_type}
        d = self._ok(*self.ctx.acctradinginfo_query(order_type=self.m.OrderType.NORMAL, code=code, price=price,
                                                    trd_env=self.env, acc_id=self.acc_id, **kw), "acctradinginfo_query")
        return {k: d.iloc[0][k] for k in ("max_cash_buy", "max_cash_and_margin_buy", "max_position_sell",
                                          "max_sell_short", "max_buy_back")}

    def order(self, order_id: str) -> OrderState:
        d = self._ok(*self.ctx.order_list_query(order_id=str(order_id), trd_env=self.env, acc_id=self.acc_id,
                                                refresh_cache=True), "order_list_query")
        if d.empty:
            raise BrokerError(f"order {order_id} not found")
        r = d.iloc[0]
        return OrderState(str(r["order_id"]), str(r["code"]), str(r["trd_side"]), float(r["qty"]), float(r["price"]),
                          str(r["order_status"]), float(r.get("dealt_qty") or 0), float(r.get("dealt_avg_price") or 0),
                          str(r.get("remark") or ""))

    def open_orders(self) -> list[OrderState]:
        d = self._ok(*self.ctx.order_list_query(trd_env=self.env, acc_id=self.acc_id, refresh_cache=True),
                     "order_list_query")
        out = []
        for _, r in d.iterrows():
            if str(r["order_status"]) in OPEN_STATUSES:
                out.append(OrderState(str(r["order_id"]), str(r["code"]), str(r["trd_side"]), float(r["qty"]),
                                      float(r["price"]), str(r["order_status"]), float(r.get("dealt_qty") or 0),
                                      float(r.get("dealt_avg_price") or 0), str(r.get("remark") or "")))
        return out

    # ---------------------------------------------------------------------------------------------- writes
    def place(self, code: str, side: str, qty: int, price: float, remark: str,
              position_id: str | None = None, session: str = "RTH") -> str:
        """Limit order, good for the day. session "ETH": pre / post market (extended hours, limit orders only)."""
        if self.read_only:
            raise BrokerError("read-only broker")
        if side not in SIDES:
            raise BrokerError(f"bad side {side}")
        if self.env == "REAL" and not self.unlocked:
            raise BrokerError("trade not unlocked")
        if not remark.startswith(self.prefix):
            raise BrokerError("app orders must carry the remark prefix")
        if qty != int(qty) or qty <= 0 or not (price > 0 and math.isfinite(price)):
            raise BrokerError(f"bad order {code} {side} qty={qty} price={price}")
        if session not in ("RTH", "ETH"):
            raise BrokerError(f"bad session {session}")
        kw = {}
        if session == "ETH":
            kw["fill_outside_rth"] = True
            kw["session"] = self.m.Session.ETH
        if self.env == "REAL":
            kw["jp_acc_type"] = self.jp_acc_type + ("_SHORT" if side in ("SELL_SHORT", "BUY_BACK") else "")
            if position_id not in (None, "", "N/A"):
                kw["position_id"] = position_id
        d = self._ok(*self.ctx.place_order(price=round(price, 2), qty=int(qty), code=code,
                                           trd_side=getattr(self.m.TrdSide, side), order_type=self.m.OrderType.NORMAL,
                                           trd_env=self.env, acc_id=self.acc_id, remark=remark[:64],
                                           time_in_force=self.m.TimeInForce.DAY, **kw), "place_order")
        oid = str(d["order_id"].iloc[0])
        log.info("[%s] order %s %s %s x%d @ %.2f %s (%s)", self.env, oid, side, code, qty, price, session, remark)
        return oid

    def cancel(self, order_id: str) -> None:
        if self.read_only:
            raise BrokerError("read-only broker")
        st = self.order(order_id)
        if not st.remark.startswith(self.prefix):
            raise BrokerError(f"order {order_id} is not the app's")
        if st.done:
            return
        self._ok(*self.ctx.modify_order(self.m.ModifyOrderOp.CANCEL, str(order_id), 0, 0, trd_env=self.env,
                                        acc_id=self.acc_id), "modify_order cancel")


def wait_s(seconds: float) -> None:
    time.sleep(seconds)
