"""From target notionals to orders on a hedging MT5 account (pure functions; the engine sends the orders).

The engine keeps one NET position per symbol under its magic number: the strategies' targets are netted first, so
two strategies on opposite sides of a symbol never both pay the spread. A hedging account opens a new ticket for
every order, so an increase opens a ticket, a decrease closes tickets oldest first (partially if needed) and a sign
flip closes everything before opening the other side.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class LotSpec:
    mt5_symbol: str
    notional_1lot: float          # account currency, at `price`
    price: float
    volume_min: float
    volume_step: float
    volume_max: float
    digits: int
    point: float
    stops_level: int = 0


@dataclass(frozen=True)
class Order:
    kind: str                     # open | close
    mt5_symbol: str
    side: str                     # buy | sell (open); for close: the side of the closing deal
    volume: float
    ticket: int | None = None


def _round_step(v: float, step: float) -> float:
    n = math.floor(abs(v) / step + 0.5)
    return math.copysign(round(n * step, 8), v) if n else 0.0


def target_lots(notional: float, spec: LotSpec, mid: float) -> float:
    """Signed lots for a notional (account currency) at the current mid. Below half the minimum volume -> 0; between
    half and the minimum -> the minimum (the closest size the broker allows)."""
    if spec.notional_1lot <= 0 or spec.price <= 0 or mid <= 0:
        return 0.0
    per_lot = spec.notional_1lot * mid / spec.price
    lots = notional / per_lot
    if abs(lots) < spec.volume_min / 2:
        return 0.0
    if abs(lots) < spec.volume_min:
        return math.copysign(spec.volume_min, lots)
    return _round_step(lots, spec.volume_step)


def net_position(positions: list[dict]) -> float:
    """Signed lots of the given positions (type 0 = buy)."""
    return sum(p["volume"] if p["type"] == 0 else -p["volume"] for p in positions)


def plan(target: float, positions: list[dict], spec: LotSpec) -> list[Order]:
    """Orders that move this symbol's positions (ours only) to `target` signed lots."""
    cur = net_position(positions)
    eps = spec.volume_step / 2
    if abs(target - cur) < eps:
        return []
    orders: list[Order] = []
    same_side = cur == 0 or (target != 0 and math.copysign(1, target) == math.copysign(1, cur))
    if same_side and abs(target) > abs(cur):
        return _opens(target - cur, spec)
    # reduce (same side, or to zero) or flip: close oldest tickets first
    to_close = abs(cur) if not same_side or target == 0 else abs(cur) - abs(target)
    for p in sorted(positions, key=lambda p: (p.get("time_msc", 0), p["ticket"])):
        if to_close < eps:
            break
        v = min(float(p["volume"]), _round_step(to_close, spec.volume_step) or spec.volume_step)
        orders.append(Order("close", spec.mt5_symbol, "sell" if p["type"] == 0 else "buy", round(v, 8),
                            int(p["ticket"])))
        to_close -= v
    if not same_side and target != 0:
        orders += _opens(target, spec)
    return orders


def _opens(delta: float, spec: LotSpec) -> list[Order]:
    side = "buy" if delta > 0 else "sell"
    left = abs(_round_step(delta, spec.volume_step))
    out = []
    while left >= spec.volume_step / 2:
        v = min(left, spec.volume_max)
        out.append(Order("open", spec.mt5_symbol, side, round(v, 8)))
        left = round(left - v, 8)
    return out


def catastrophe_stop(side: str, price: float, symbol_leverage: float, loss_frac: float, spec: LotSpec) -> float:
    """Server-side stop for a new ticket: where the symbol's whole position would lose `loss_frac` of equity at its
    current leverage (it protects the account while the engine or the PC is down), never closer than the broker's
    stops level."""
    dist = price * loss_frac / max(abs(symbol_leverage), 1e-9)
    dist = max(dist, (spec.stops_level + 1) * spec.point)
    sl = price - dist if side == "buy" else price + dist
    return round(max(sl, spec.point), spec.digits)
