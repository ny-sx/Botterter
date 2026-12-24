"""Live runtime (Phase 4b): trades approved strategies on Hyperliquid with an API wallet (no withdraw rights).

Safety layers, all deterministic and outside the LLM:
  1. Eligibility: registry status live_small/live AND a matching Discord approval in secrets/ AND LIVE_ENABLED=1
     in secrets/botterter.env. Network (testnet/mainnet) also comes from secrets, default testnet.
  2. Sizing (RiskManager.size): per-bot allocation from risk_limits.yaml, positions under the $10 HL minimum
     are dropped, a strategy whose targets mostly cannot be represented is skipped, account gross is capped at
     max_leverage x equity, at most max_concurrent_bots run.
  3. Account guard (every 30 s): drawdown from the equity high-water mark or the daily loss beyond the limits
     engages the kill switch (needs a human /resume on Discord).
  4. Kill switch: cancel open orders and close every position reduce-only.
  5. Execution: post-only (ALO) at our side's best price for `maker_wait_seconds`, then the remainder as IOC limit
     orders capped at max_slippage from mid (never an unbounded market order). execution: taker skips the ALO step.
  6. Integrity: target weights come from the signal worker as numbers (this process never runs strategy code);
     the code hash the worker executed must equal the hash the human approved on Discord. The weights are not
     signed: only the folder ACL keeps other accounts from writing them (see ops/signals.py, open item: HMAC).
  7. Protective stops: reduce-only stop-market orders on the exchange at protective_stop_pct from entry, so a
     position is bounded even when this PC is off.
  8. Reconciliation: per-strategy books are booked from actual fills; book total vs exchange position is checked
     every cycle and mismatches are alerted.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import numpy as np
import pandas as pd
import yaml

from ..fsutil import replace_atomic
from ..config import PROJECT_ROOT, Settings
from ..pipeline.registry import Registry
from .alerts import Incident, Incidents, clean_text, explain, same_text_key
from .paper import HOUR, Fill, PaperLedger
from .protected import (RUNTIME_DIR, KillSwitch, SecretsUnavailable, approval_matches, approvals,
                        load_secrets, pilots)

log = logging.getLogger(__name__)
LIVE_STATUSES = ("live_small", "live")


# ---- exchange access ---------------------------------------------------------------------------------------
@dataclass
class Account:
    equity: float
    positions: dict[str, float]          # coin -> signed size
    detail: str = ""                     # how equity was computed (shown in live_test / status)


@dataclass
class OrderResult:
    filled: float                        # signed filled size
    avg_px: float | None
    error: str | None = None
    maker_filled: float = 0.0            # part of `filled` that filled as a resting post-only order


@dataclass
class PostResult:
    oid: int | None                      # resting order id (None if it filled at once or was rejected)
    filled: float = 0.0                  # filled immediately (should not happen for ALO)
    error: str | None = None


class ExchangeClient(Protocol):
    network: str

    def account(self) -> Account: ...
    def mids(self) -> dict[str, float]: ...
    def sz_decimals(self) -> dict[str, int]: ...
    def ioc(self, coin: str, size: float, limit_px: float, reduce_only: bool) -> OrderResult: ...
    def cancel_all(self) -> int: ...
    # optional (maker execution / protective stops); a client without them trades taker-only, without stops
    # def best(self, coin) -> tuple[float, float]; def alo(coin, size, px, reduce_only) -> PostResult
    # def cancel(coin, oid) -> None; def stop(coin, size, trigger_px) -> PostResult; def open_orders() -> list[dict]
    # def funding_since(start_ms) -> list[(time_ms, coin, usdc, szi)]   (live funding booked per strategy)


class HyperliquidClient:
    """Thin synchronous wrapper over the official SDK. Call from a worker thread."""

    # Hyperliquid REST weights (docs): exchange actions 1; l2Book / allMids / clearinghouseState /
    # spotClearinghouseState 2; most other info requests (meta, openOrders, userFunding, ...) 20.
    W_ACTION, W_LIGHT, W_HEAVY = 1, 2, 20
    limiter = None

    def __init__(self, secrets: dict[str, str], limiter=None):
        import eth_account
        from hyperliquid.exchange import Exchange
        from hyperliquid.utils import constants

        self.network = (secrets.get("HL_NETWORK") or "testnet").strip().lower()
        if self.network not in ("testnet", "mainnet"):
            raise SecretsUnavailable(f"HL_NETWORK must be testnet or mainnet, got {self.network!r}")
        # each network has its own keys; no fallback (2026-12-09, review): testnet used to fall back to the HL_*
        # (mainnet) keys when the HL_TESTNET_* ones were empty, which hid a mis-set network
        prefix = "HL_TESTNET_" if self.network == "testnet" else "HL_"
        key = secrets.get(f"{prefix}API_WALLET_PRIVATE_KEY", "")
        self.address = secrets.get(f"{prefix}ACCOUNT_ADDRESS", "")
        if not key or not self.address:
            raise SecretsUnavailable(f"HL_NETWORK={self.network} but {prefix}ACCOUNT_ADDRESS / "
                                     f"{prefix}API_WALLET_PRIVATE_KEY are not set")
        url = constants.TESTNET_API_URL if self.network == "testnet" else constants.MAINNET_API_URL
        wallet = eth_account.Account.from_key(key)
        # shared with the paper engine's REST budget in the same process (review round 2: live calls used to
        # bypass it); the SDK constructor itself reads meta + spot meta
        self.limiter = limiter
        self._w(2 * self.W_HEAVY)
        self.ex = Exchange(wallet, url, account_address=self.address)
        self.info = self.ex.info
        self._w(self.W_HEAVY)
        self._szd = {a["name"]: int(a["szDecimals"]) for a in self.info.meta()["universe"]}

    def _w(self, weight: float) -> None:
        if self.limiter is not None:
            self.limiter.acquire_blocking(weight)

    def account(self) -> Account:
        """Equity = the whole account in USDC terms. HL accounts in unified / portfolio-margin mode keep the
        collateral as SPOT USDC and the perp clearinghouse shows ~0 accountValue (2026-12-08: a funded testnet
        account read $0.00), so perp accountValue alone is wrong there.
          standard ('default'/'disabled'/other): perp accountValue + spot USDC (separate pools, no overlap)
          unified / portfolio margin:            spot USDC + unrealised PnL of open perp positions
        Other spot tokens are ignored (the bots trade perps only)."""
        self._w(2 * self.W_LIGHT + self.W_HEAVY)          # clearinghouse + spot state + userAbstraction
        st = self.info.user_state(self.address)
        pos = {p["position"]["coin"]: float(p["position"]["szi"]) for p in st.get("assetPositions", [])
               if float(p["position"]["szi"]) != 0}
        perp_av = float(st["marginSummary"]["accountValue"])
        upnl = sum(float(p["position"].get("unrealizedPnl") or 0) for p in st.get("assetPositions", []))
        spot = self.info.spot_user_state(self.address)
        usdc = sum(float(b["total"]) for b in spot.get("balances", []) if b.get("coin") == "USDC")
        try:
            mode = str(self.info.post("/info", {"type": "userAbstraction", "user": self.address}))
        except Exception:
            mode = "unknown"
        if "unified" in mode.lower() or "portfolio" in mode.lower():
            equity = usdc + upnl
            how = f"mode={mode}: spot USDC {usdc:,.2f} + uPnL {upnl:+,.2f}"
        else:
            equity = perp_av + usdc
            how = f"mode={mode}: perp {perp_av:,.2f} + spot USDC {usdc:,.2f}"
        return Account(equity=equity, positions=pos, detail=how)

    def mids(self) -> dict[str, float]:
        self._w(self.W_LIGHT)
        return {k: float(v) for k, v in self.info.all_mids().items() if not k.startswith("@")}

    def sz_decimals(self) -> dict[str, int]:
        return self._szd

    def ioc(self, coin: str, size: float, limit_px: float, reduce_only: bool) -> OrderResult:
        self._w(self.W_ACTION)
        r = self.ex.order(coin, size > 0, abs(size), limit_px, {"limit": {"tif": "Ioc"}}, reduce_only=reduce_only)
        if r.get("status") != "ok":
            return OrderResult(0.0, None, str(r)[:300])
        st = r["response"]["data"]["statuses"][0]
        if "filled" in st:
            f = st["filled"]
            return OrderResult(math.copysign(float(f["totalSz"]), size), float(f["avgPx"]))
        return OrderResult(0.0, None, str(st.get("error", st))[:300])

    def cancel_all(self) -> int:
        self._w(self.W_HEAVY)
        oo = self.info.open_orders(self.address)
        for o in oo:
            self._w(self.W_ACTION)
            self.ex.cancel(o["coin"], o["oid"])
        return len(oo)

    def best(self, coin: str) -> tuple[float, float]:
        self._w(self.W_LIGHT)
        lv = self.info.l2_snapshot(coin)["levels"]
        return float(lv[0][0]["px"]), float(lv[1][0]["px"])

    @staticmethod
    def _cloid(cloid: str | None):
        if not cloid:
            return None
        from hyperliquid.utils.types import Cloid

        return Cloid.from_str(cloid)

    def _post(self, coin: str, size: float, px: float, order_type: dict, reduce_only: bool,
              cloid: str | None = None) -> PostResult:
        self._w(self.W_ACTION)
        r = self.ex.order(coin, size > 0, abs(size), px, order_type, reduce_only=reduce_only, cloid=self._cloid(cloid))
        if r.get("status") != "ok":
            return PostResult(None, 0.0, str(r)[:300])
        st = r["response"]["data"]["statuses"][0]
        if "resting" in st:
            return PostResult(int(st["resting"]["oid"]))
        if "filled" in st:
            return PostResult(None, math.copysign(float(st["filled"]["totalSz"]), size))
        return PostResult(None, 0.0, str(st.get("error", st))[:300])

    def alo(self, coin: str, size: float, px: float, reduce_only: bool, cloid: str | None = None) -> PostResult:
        return self._post(coin, size, px, {"limit": {"tif": "Alo"}}, reduce_only, cloid)

    def oid_by_cloid(self, cloid: str) -> int | None:
        """The exchange order id of an order we sent with this client order id (None if it never arrived)."""
        self._w(self.W_LIGHT)
        r = self.info.query_order_by_cloid(self.address, self._cloid(cloid))
        try:
            return int(r["order"]["order"]["oid"])
        except (KeyError, TypeError, ValueError):
            return None

    def fills_since(self, start_ms: int) -> list[dict]:
        """Our fills from start_ms on: {oid, coin, sz (signed, + = bought), px}."""
        self._w(self.W_HEAVY)
        out = []
        for f in self.info.user_fills_by_time(self.address, int(start_ms)) or []:
            sz = float(f["sz"]) * (1.0 if f.get("side") == "B" else -1.0)
            out.append({"oid": int(f["oid"]), "coin": str(f["coin"]), "sz": sz, "px": float(f["px"])})
        return out

    def stop(self, coin: str, size: float, trigger_px: float, limit_px: float, is_market: bool = True) -> PostResult:
        """Reduce-only stop (trigger) order: closes `size` when the mark crosses trigger_px. is_market=False makes
        it a stop-LIMIT at limit_px (live.stop_order: limit): HL fills market stops with up to 10 % slippage on thin
        books, a limit caps that but may leave the position open in a gap (survey section 2)."""
        return self._post(coin, size, limit_px, {"trigger": {"triggerPx": trigger_px, "isMarket": bool(is_market),
                                                             "tpsl": "sl"}}, True)

    def cancel(self, coin: str, oid: int) -> None:
        self._w(self.W_ACTION)
        self.ex.cancel(coin, oid)

    def open_orders(self) -> list[dict]:
        self._w(self.W_HEAVY)
        return self.info.frontend_open_orders(self.address)

    def funding_since(self, start_ms: int) -> list[tuple[int, str, float, float]]:
        """Settled funding payments from start_ms on: (time ms, coin, usdc received (+) / paid (-), position size
        it was charged on)."""
        self._w(self.W_HEAVY)
        out = []
        for e in self.info.user_funding_history(self.address, int(start_ms)) or []:
            d = e.get("delta") or {}
            if d.get("type", "funding") != "funding" or "coin" not in d:
                continue
            out.append((int(e["time"]), str(d["coin"]), float(d.get("usdc") or 0), float(d.get("szi") or 0)))
        return out


# ---- price / size rounding (HL rules) ----------------------------------------------------------------------
def round_size(size: float, sz_decimals: int) -> float:
    q = 10 ** sz_decimals
    return math.copysign(math.floor(abs(size) * q + 1e-9) / q, size)


def round_size_up(size: float, sz_decimals: int) -> float:
    q = 10 ** sz_decimals
    return math.copysign(math.ceil(abs(size) * q - 1e-9) / q, size)


def valid_px(px: float, sz_decimals: int) -> float:
    """HL price rules: at most 5 significant figures and at most 6 - szDecimals decimals."""
    return round(float(f"{px:.5g}"), max(0, 6 - sz_decimals))


def limit_price(mid: float, is_buy: bool, max_slippage: float, sz_decimals: int) -> float:
    px = mid * (1 + max_slippage) if is_buy else mid * (1 - max_slippage)
    return valid_px(px, sz_decimals)


# ---- risk -------------------------------------------------------------------------------------------------
@dataclass
class RiskLimits:
    capital_usd: float
    max_drawdown_pct: float
    daily_loss_pct: float
    per_bot_alloc_pct_max: float
    max_leverage: float
    max_concurrent_bots: int
    min_order_usd: float = 10.0
    min_deployable: float = 0.5
    per_bot_loss_budget_pct: float = 0.0      # 0 = legacy fixed allocation
    dd_stress_factor: float = 1.5
    min_dd_assumed: float = 0.05
    max_bot_capital_pct: float = 150.0
    round_up_ratio: float = 1.0
    data_confidence_sizing: bool = False      # scale bot capital by the gate's data confidence (MinBTL)
    min_data_confidence: float = 0.25         # floor of the data-confidence multiplier
    # pilot (2026-12-08): a paper strategy trades live at a small size in parallel with paper, on human approval
    pilot_loss_budget_pct: float = 0.0        # its loss budget, % of the base (0 = pilots disabled)
    pilot_max_scale_ratio: float = 2.0        # skip if the smallest deployable size exceeds this x the pilot size
    pilot_max_concurrent: int = 4

    @classmethod
    def load(cls, path: Path | None = None) -> RiskLimits:
        d = yaml.safe_load((path or PROJECT_ROOT / "config" / "risk_limits.yaml").read_text(encoding="utf-8"))
        req = {k: d[k] for k in ("capital_usd", "max_drawdown_pct", "daily_loss_pct", "per_bot_alloc_pct_max",
                                 "max_leverage", "max_concurrent_bots")}
        opt = {k: float(d[k]) for k in ("min_order_usd", "min_deployable", "per_bot_loss_budget_pct", "dd_stress_factor",
                                        "min_dd_assumed", "max_bot_capital_pct", "round_up_ratio",
                                        "min_data_confidence") if k in d}
        if "data_confidence_sizing" in d:
            opt["data_confidence_sizing"] = bool(d["data_confidence_sizing"])
        p = d.get("pilot") or {}
        if p.get("enabled"):
            opt["pilot_loss_budget_pct"] = float(p.get("loss_budget_pct", 2.5))
            opt["pilot_max_scale_ratio"] = float(p.get("max_scale_ratio", 2.0))
            opt["pilot_max_concurrent"] = int(p.get("max_concurrent", 4))
        return cls(**req, **opt)

    def pilot_scale(self) -> float:
        """Pilot size as a fraction of the full risk-budget size: same stressed-drawdown logic, smaller budget."""
        if self.pilot_loss_budget_pct <= 0 or self.per_bot_loss_budget_pct <= 0:
            return 0.0
        return min(1.0, self.pilot_loss_budget_pct / self.per_bot_loss_budget_pct)

    def pilot_budget_usd(self, equity: float | None = None) -> float:
        return self.base(equity) * self.pilot_loss_budget_pct / 100

    def base(self, equity: float | None = None) -> float:
        """Sizing base: the configured capital, or less if the account is smaller (losses shrink every bot)."""
        return self.capital_usd if equity is None else max(0.0, min(self.capital_usd, equity))

    def bot_capital(self, oos_max_dd: float | None, equity: float | None = None) -> float:
        """Capital a bot's weights refer to. Risk budget: a stressed repeat of the backtest's worst drawdown
        costs at most per_bot_loss_budget_pct of the base."""
        base = self.base(equity)
        if self.per_bot_loss_budget_pct <= 0 or oos_max_dd is None:
            return base * self.per_bot_alloc_pct_max / 100
        dd = max(abs(oos_max_dd), self.min_dd_assumed) * self.dd_stress_factor
        cap = base * self.per_bot_loss_budget_pct / 100 / dd
        return min(cap, base * self.max_bot_capital_pct / 100)


def deployability(weights: pd.Series, capital_usd: float, min_order_usd: float,
                  round_up_ratio: float = 1.0) -> tuple[pd.Series, float]:
    """Target notional per coin for a bot with this capital. Positions under the exchange minimum are
    dropped, except those within round_up_ratio of it, which are rounded up to the minimum.
    Returns (kept notional, kept gross / intended gross)."""
    notional = weights.fillna(0.0) * capital_usd
    intended = notional.abs().sum()
    a = notional.abs()
    kept = notional.where(a >= min_order_usd, 0.0)
    near = (a < min_order_usd) & (a >= round_up_ratio * min_order_usd)
    kept[near] = np.sign(notional[near]) * min_order_usd
    frac = min(kept.abs().sum(), intended) / intended if intended > 0 else 1.0
    return kept[kept != 0], frac


SCALE_STEP = 0.05


def min_deployable_scale(weights: pd.Series, full_capital: float, target_scale: float, L: RiskLimits) -> float:
    """Smallest scale on a FIXED 5% grid, >= target_scale, at which the strategy is deployable (1.0 if none).
    The fixed grid makes it monotonic: a smaller target never gives a larger size."""
    if target_scale >= 1.0:
        return 1.0
    s = math.ceil(round(target_scale / SCALE_STEP, 6)) * SCALE_STEP
    while s < 1.0:
        if deployability(weights, full_capital * s, L.min_order_usd, L.round_up_ratio)[1] >= L.min_deployable:
            return round(s, 4)
        s = round(s + SCALE_STEP, 4)
    return 1.0


def subset_weights(weights: pd.Series, full_capital: float, target_scale: float, L: RiskLimits) -> pd.Series | None:
    """Shrink a wide basket for real when scaling every leg down would push the legs under the minimum order:
    trade fewer names (the largest weights, alternating long and short to keep the book's balance), each scaled
    so the gross exposure is target_scale x the full gross. None if no subset works."""
    w = weights[weights != 0].fillna(0.0)
    if w.empty:
        return None
    longs = w[w > 0].abs().sort_values(ascending=False).index.tolist()
    shorts = w[w < 0].abs().sort_values(ascending=False).index.tolist()
    order = []
    while longs or shorts:
        a = abs(w[longs[0]]) if longs else -1
        b = abs(w[shorts[0]]) if shorts else -1
        first, second = (longs, shorts) if a >= b else (shorts, longs)
        for side in (first, second):
            if side:
                order.append(side.pop(0))
    target_gross = target_scale * float(w.abs().sum())
    for k in range(len(order), 0, -1):
        sub = w[order[:k]]
        sub = sub * target_gross / float(sub.abs().sum())
        if deployability(sub, full_capital, L.min_order_usd, L.round_up_ratio)[1] >= L.min_deployable:
            return sub
    return None


def fit_to_scale(weights: pd.Series, full_capital: float, target_scale: float,
                 L: RiskLimits) -> tuple[pd.Series, float, str]:
    """(weights, bot capital, note) that trade the strategy at about target_scale of full size.
    1. every leg scaled down, if that is deployable;
    2. else fewer legs at the same gross (a REAL shrink: the monitor's 'halve' must lower exposure);
    3. else the smallest deployable size on the fixed grid (only used to apply the data-confidence floor)."""
    if target_scale >= 1.0:
        return weights, full_capital, ""
    if deployability(weights, full_capital * target_scale, L.min_order_usd, L.round_up_ratio)[1] >= L.min_deployable:
        return weights, full_capital * target_scale, f"size {target_scale:.0%}"
    sub = subset_weights(weights, full_capital, target_scale, L)
    if sub is not None:
        return sub, full_capital, f"size {target_scale:.0%} via {len(sub)} of {int((weights != 0).sum())} names"
    s = min_deployable_scale(weights, full_capital, target_scale, L)
    return weights, full_capital * s, f"size {s:.0%} (smallest deployable >= {target_scale:.0%})"


def pilot_fit(weights: pd.Series, full_capital: float, scale: float,
              L: RiskLimits) -> tuple[pd.Series, float, str] | None:
    """fit_to_scale for a pilot, or None if the result would be more than pilot_max_scale_ratio x the pilot size
    (a wide basket whose smallest deployable size is close to full size is not a pilot)."""
    if scale <= 0:
        return None
    w2, cap, note = fit_to_scale(weights, full_capital, scale, L)
    intended = float(weights.abs().sum()) * full_capital
    effective = float(w2.abs().sum()) * cap / intended if intended > 0 else 0.0
    if effective > L.pilot_max_scale_ratio * scale + 1e-9:
        return None
    if deployability(w2, cap, L.min_order_usd, L.round_up_ratio)[1] < L.min_deployable:
        return None
    return w2, cap, note or f"size {scale:.0%}"


def capital_needed(weights: pd.Series, oos_max_dd: float | None, conf: float, L: RiskLimits,
                   pilot: bool, max_factor: float = 200.0) -> float | None:
    """Smallest sizing base (risk_limits capital_usd) at which the strategy would trade: as a pilot, or at its
    data-confidence size. Every size is proportional to the base, so this scans the base upwards (x1.1 steps).
    None if even max_factor x the current base is not enough."""
    from dataclasses import replace

    if weights.empty or not (weights != 0).any() or (pilot and L.pilot_scale() <= 0):
        return None
    k = 1.0
    while k <= max_factor:
        Lk = replace(L, capital_usd=L.capital_usd * k)
        full = Lk.bot_capital(oos_max_dd)
        if pilot:
            ok = pilot_fit(weights, full, min(max(conf, L.min_data_confidence), L.pilot_scale()), Lk) is not None
        else:
            w2, cap, _ = fit_to_scale(weights, full, max(conf, L.min_data_confidence), Lk)
            ok = deployability(w2, cap, L.min_order_usd, L.round_up_ratio)[1] >= L.min_deployable
        if ok:
            return math.ceil(Lk.capital_usd / 50) * 50
        k *= 1.1
    return None


def strategy_gate_oos(name: str, registry: Registry | None = None) -> dict | None:
    """OOS stats of the strategy's latest passing gate run (None if there is none)."""
    reg = registry or Registry()
    row = reg.db.execute("select oos_json from runs where name = ? and passed = 1 order by ts desc limit 1",
                         (name,)).fetchone()
    return None if row is None else json.loads(row[0])


def strategy_oos_max_dd(name: str, registry: Registry | None = None) -> float | None:
    """OOS max drawdown of the strategy's latest passing gate run (None if there is none)."""
    oos = strategy_gate_oos(name, registry)
    dd = None if oos is None else oos.get("max_drawdown")
    return None if dd is None else float(dd)


def strategy_data_confidence(name: str, registry: Registry | None = None) -> float:
    """Evidence years / MinBTL from the latest passing gate run (1.0 for runs recorded before 2026-12-07)."""
    oos = strategy_gate_oos(name, registry) or {}
    c = oos.get("data_confidence")
    return 1.0 if c is None else float(c)


@dataclass
class SizingResult:
    targets: dict[str, float]                         # coin -> signed notional USD (all strategies)
    per_strategy: dict[str, dict[str, float]]         # strategy -> coin -> notional
    skipped: dict[str, str] = field(default_factory=dict)
    scale: float = 1.0


class RiskManager:
    def __init__(self, limits: RiskLimits, state_path: Path | None = None):
        self.limits = limits
        self.state_path = state_path or RUNTIME_DIR / "live_state.json"
        # Set when the saved high-water mark could not be read: the guard engages the kill switch instead of
        # silently restarting the drawdown limit from the current equity (2026-12-09, review).
        self.lost: str | None = None
        self.state = self._load()

    @property
    def backup_path(self) -> Path:
        return self.state_path.with_name(self.state_path.name + ".bak")

    def _load(self) -> dict:
        """The state file, else its backup (the previous save). Both missing = first run. A file that exists but
        cannot be parsed is kept aside as *.corrupt-<ts> and reported through `lost`."""
        problems = []
        for p in (self.state_path, self.backup_path):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                if not isinstance(d, dict):
                    raise ValueError("not an object")
            except FileNotFoundError:
                continue
            except Exception as e:
                problems.append(f"{p.name}: {type(e).__name__}")
                try:
                    p.replace(p.with_name(f"{p.name}.corrupt-{int(time.time())}"))
                except OSError:
                    pass
                continue
            if p != self.state_path:
                log.warning("live risk state restored from %s (%s)", p.name, "; ".join(problems) or "main file missing")
            return d
        if problems:
            self.lost = "リスク管理の記録（最高値）を読み取れません: " + "; ".join(problems)
            log.error(self.lost)
        return {}

    def _save(self) -> None:
        """Atomic: write a temp file, keep the previous version as the backup, then move the new one in."""
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_name(self.state_path.name + ".tmp")
        tmp.write_text(json.dumps(self.state, indent=1), encoding="utf-8")
        if self.state_path.exists():
            self.state_path.replace(self.backup_path)
        replace_atomic(tmp, self.state_path)

    def size(self, signals: dict[str, pd.Series], equity: float, capital: dict[str, float]) -> SizingResult:
        """signals: strategy -> target weights; capital: strategy -> bot capital (RiskLimits.bot_capital)."""
        L = self.limits
        per, skipped = {}, {}
        for name in sorted(signals)[: L.max_concurrent_bots]:
            kept, frac = deployability(signals[name], capital[name], L.min_order_usd, L.round_up_ratio)
            if frac < L.min_deployable:
                skipped[name] = (f"bot資金 ${capital[name]:.0f} と最小注文 ${L.min_order_usd:.0f} では目標の建玉の "
                                 f"{frac:.0%} しか再現できません")
                continue
            per[name] = kept.to_dict()
        for name in sorted(signals)[L.max_concurrent_bots:]:
            skipped[name] = f"同時に動かせる bot の上限（max_concurrent_bots={L.max_concurrent_bots}）に達しています"
        total: dict[str, float] = {}
        for book in per.values():
            for c, n in book.items():
                total[c] = total.get(c, 0.0) + n
        gross = sum(abs(v) for v in total.values())
        cap = L.max_leverage * max(equity, 0.0)
        scale = min(1.0, cap / gross) if gross > 0 else 1.0
        if scale < 1.0:
            total = {c: v * scale for c, v in total.items()}
            per = {s: {c: v * scale for c, v in b.items()} for s, b in per.items()}
        return SizingResult(targets=total, per_strategy=per, skipped=skipped, scale=scale)

    def check_account(self, equity: float, now: float | None = None, account_id: str | None = None) -> list[str]:
        """Update high-water mark / day start; return breaches (empty = fine).
        account_id (network:address): the marks restart when it changes, so a testnet high-water mark never
        trips the drawdown limit on mainnet (or after an account switch)."""
        now = now or time.time()
        day = time.strftime("%Y-%m-%d", time.gmtime(now))
        if account_id is not None and self.state.get("account") != account_id:
            self.state = {"account": account_id}
        if self.state.get("day") != day or (self.state.get("day_start_equity", 0) <= 0 < equity):
            self.state["day"] = day
            self.state["day_start_equity"] = equity
        self.state["hwm"] = max(self.state.get("hwm", equity), equity)
        self.state["last_equity"] = equity
        self._save()
        out = []
        dd = equity / self.state["hwm"] - 1 if self.state["hwm"] > 0 else 0.0
        if dd <= -self.limits.max_drawdown_pct / 100:
            out.append(f"最高値 ${self.state['hwm']:.2f} からの下落 {dd:.1%}（上限 {self.limits.max_drawdown_pct}%）")
        dl = equity / self.state["day_start_equity"] - 1 if self.state["day_start_equity"] > 0 else 0.0
        if dl <= -self.limits.daily_loss_pct / 100:
            out.append(f"当日（UTC 0時から）の損失 {dl:.1%}（上限 {self.limits.daily_loss_pct}%）")
        return out


# ---- order planning ----------------------------------------------------------------------------------------
@dataclass
class PlannedOrder:
    coin: str
    size: float
    reduce_only: bool


def plan_orders(targets_usd: dict[str, float], account: Account, mids: dict[str, float], szd: dict[str, int],
                managed: set[str], min_order_usd: float, buffer: float = 1.0) -> tuple[list[PlannedOrder], list[str]]:
    """Orders that move the account from its actual positions to the targets. Only coins that strategies manage
    (now or before) are touched; anything else on the account is reported, not traded.

    A target that sizing kept (>= the minimum, or rounded up to it) is rounded UP to the size step so the order
    really clears the minimum at the order's price (buffer >= 1 covers the limit price being away from mid).
    Before 2026-12-07 sizes were floored, so every $10 target became $9.9x and was then dropped: 0 of 38 orders."""
    orders, notes = [], []
    coins = set(targets_usd) | (managed & set(account.positions))
    for c in sorted(set(account.positions) - coins):
        notes.append(f"unmanaged position on account: {c} {account.positions[c]:+g} (left untouched)")
    for c in sorted(coins):
        if c not in mids or c not in szd:
            notes.append(f"{c}: not tradable on this network (no mid/meta)")
            continue
        cur = account.positions.get(c, 0.0)
        usd = targets_usd.get(c, 0.0)
        floor_usd = min_order_usd * buffer
        tgt = round_size(usd / mids[c], szd[c])
        if usd != 0 and abs(usd) >= min_order_usd * 0.999 and abs(tgt) * mids[c] < floor_usd:
            tgt = round_size_up(math.copysign(floor_usd, usd) / mids[c], szd[c])
        delta = round_size(tgt - cur, szd[c])
        if delta == 0:
            continue
        closing_fully = tgt == 0
        reducing = abs(tgt) < abs(cur) and (tgt == 0 or math.copysign(1, tgt) == math.copysign(1, cur))
        if not closing_fully and abs(delta) * mids[c] < floor_usd:
            continue                                   # too small to send; HL rejects < $10 orders
        orders.append(PlannedOrder(c, delta, reduce_only=closing_fully or reducing))
    return orders, notes


# ---- runtime ------------------------------------------------------------------------------------------------
class LiveRuntime:
    def __init__(self, settings: Settings, events: asyncio.Queue | None, kill: KillSwitch | None = None,
                 client: ExchangeClient | None = None, risk: RiskManager | None = None,
                 ledger: PaperLedger | None = None, secrets: dict | None = None, limiter=None):
        self.s = settings
        self.limiter = limiter            # REST weight budget shared with the paper engine (adapters/ratelimit.py)
        cfg = settings.get("live", {}) or {}
        self.max_slippage = float(cfg.get("max_slippage", 0.01))
        self.fee_rate = float(cfg.get("fee_bps", 4.5)) / 1e4
        self.maker_fee_rate = float(cfg.get("maker_fee_bps", 1.5)) / 1e4
        self.execution = str(cfg.get("execution", "maker"))
        self.maker_wait_s = float(cfg.get("maker_wait_seconds", 120))
        self.signal_wait_s = float(cfg.get("signal_wait_seconds", 300))
        self.stop_pct = float(cfg.get("protective_stop_pct", 0) or 0) / 100
        self.stop_market = str(cfg.get("stop_order", "market")) != "limit"     # survey #9: limit caps stop slippage
        self.reconcile_tol_usd = float(cfg.get("reconcile_tolerance_usd", 2.0))
        self.guard_seconds = float(cfg.get("guard_seconds", 30))
        self.events = events
        self.kill = kill or KillSwitch()
        self.risk = risk or RiskManager(RiskLimits.load())
        self.ledger = ledger or PaperLedger(RUNTIME_DIR / "live_books.sqlite")
        self._secrets = secrets
        self.client = client
        self.enabled = False
        self._lock = asyncio.Lock()
        self._capital: dict[str, float] = {}
        self._flattened_for_kill = False
        self._flatten_attempts = 0
        say = lambda text: self.emit("alert", text, once=True)   # noqa: E731 - late bound: tests replace emit
        # the HL API as every live loop sees it (guard, fast lane, venue watch): one outage = one message
        self.api = Incident(say, "本番口座の監視（Hyperliquid API への接続）")
        self.cycle_incident = Incident(say, "本番の定時売買", "この時間のリバランスを飛ばしました。建玉はそのままで、"
                                       "取引所側のストップは有効です。次の定時にやり直します", grace_s=0, settle_s=0)
        self.signal_incidents = Incidents(say, grace_s=0, hard_grace_s=0, settle_s=0)
        self.monitor = None       # LiveMonitor sets itself here; supplies per-bot size multipliers
        self.fast = None          # FastLane sets itself here: its positions and stops are not ours (ops/fastlane.py)

    def _own(self, acct: Account) -> Account:
        """The account without the fast lane's positions: strategies plan, reconcile and stop only their own part."""
        ext = self.fast.open_positions() if self.fast is not None else {}
        if not ext:
            return acct
        pos = {c: round(q - ext.get(c, 0.0), 10) for c, q in acct.positions.items()}
        return Account(acct.equity, {c: q for c, q in pos.items() if q != 0}, acct.detail)

    async def emit(self, kind: str, text: str, **extra) -> None:
        log.info("[%s] %s", kind, text)
        if self.events is not None:
            await self.events.put({"kind": kind, "text": text, **extra})

    def exposed(self) -> bool:
        """The books (strategies or fast lane) hold positions: an outage matters sooner."""
        try:
            return bool(self.managed_coins() or (self.fast is not None and self.fast.open_positions()))
        except Exception:  # noqa: BLE001 - unknown counts as exposed
            return True

    async def api_failed(self, e: BaseException) -> None:
        """A failed account read of the guard loop. With positions (or a flatten under way) the human hears of it
        after 2 minutes, without after 10."""
        if self.kill.engaged:
            await self.api.fail(e, grace_s=60, impact="**キルスイッチ ON の全決済を完了できていません**。建玉が残っている"
                                                      "可能性があります。取引所の画面で確認してください")
        elif self.exposed():
            await self.api.fail(e, grace_s=120, impact="**建玉がある状態で**口座の損失上限を確認できません"
                                                       "（取引所側のストップは有効）")
        else:
            await self.api.fail(e, impact="口座の損失上限を確認できません（本番の建玉はありません）")

    async def _alert_daily(self, key: str, text: str) -> None:
        """Alert at most once per UTC day per key (hourly cycles would repeat it)."""
        day = time.strftime("%Y-%m-%d", time.gmtime())
        seen = self.risk.state.setdefault("alerted_daily", {})
        if seen.get(key) != day:
            seen[key] = day
            self.risk._save()
            await self.emit("alert", text, once=True)

    def _connect(self) -> bool:
        secrets = self._secrets if self._secrets is not None else load_secrets()
        self.enabled = secrets.get("LIVE_ENABLED", "").strip() in ("1", "true", "yes")
        if not self.enabled:
            return False
        if self.client is None:
            self.client = HyperliquidClient(secrets, self.limiter)
        return True

    def eligible(self) -> list:
        """Registry live_small/live AND an approval in secrets/, or registry paper AND a pilot approval
        (pilot: live at a small size in parallel with paper). The code hash is checked per cycle against
        the signal (the worker reports the hash of the bytes it executed)."""
        approved, piloted = approvals(), self.pilot_names()
        return [r for r in Registry().list()
                if (r["status"] in LIVE_STATUSES and r["name"] in approved)
                or (r["status"] == "paper" and r["name"] in piloted)]

    def pilot_names(self) -> set[str]:
        return set(pilots()) if self.risk.limits.pilot_loss_budget_pct > 0 else set()

    def managed_coins(self) -> set[str]:
        return {r[0] for r in self.ledger.db.execute("select distinct symbol from positions where qty != 0")}

    async def _ioc(self, o: PlannedOrder, mids: dict, szd: dict) -> OrderResult:
        px = limit_price(mids[o.coin], o.size > 0, self.max_slippage, szd[o.coin])
        r = await asyncio.to_thread(self.client.ioc, o.coin, o.size, px, o.reduce_only)
        if r.error:
            await self.emit("alert", f"⚠ 本番の注文に失敗しました: {o.coin} {o.size:+g}（{clean_text(r.error)}）")
        return r

    async def _execute(self, orders: list[PlannedOrder], mids: dict, szd: dict,
                       maker: bool | None = None) -> dict[str, OrderResult]:
        """maker: post-only at our best price, wait, cancel, then take the remainder (IOC). The maker fill is
        measured from the account position (exact, whatever the exchange's partial-fill reporting)."""
        maker = (self.execution == "maker") if maker is None else maker
        maker = maker and all(hasattr(self.client, m) for m in ("best", "alo", "cancel"))
        sent = set(self.risk.state.get("sent_coins", []))
        if not {o.coin for o in orders} <= sent:          # coins the next cycle's stale-order sweep covers
            self.risk.state["sent_coins"] = sorted(sent | {o.coin for o in orders})
            self.risk._save()
        if not maker or not orders:
            return {o.coin: await self._ioc(o, mids, szd) for o in orders}
        # per-order attribution (review round 2, 2026-12-09): each ALO carries a client order id; its fill is
        # read from the exchange's fills of that order. Clients without fills_since fall back to the account
        # position difference (also used if the fills query fails).
        by_fills = hasattr(self.client, "fills_since")
        t_start = int(time.time() * 1000) - 5_000
        before = (await asyncio.to_thread(self.client.account)).positions
        posted: dict[str, tuple[PlannedOrder, float, int]] = {}
        # every coin an ALO was SENT for, with its price: a call that raised (timeout) may still have reached the
        # exchange and be resting there, so its fill is measured like a posted one
        attempted: dict[str, float] = {}
        cloids: dict[str, str] = {}
        for o in orders:
            try:
                bid, ask = await asyncio.to_thread(self.client.best, o.coin)
                px = valid_px(bid if o.size > 0 else ask, szd[o.coin])
            except Exception as e:
                log.warning("ALO %s: no book: %s", o.coin, e)
                continue
            attempted[o.coin] = px
            try:
                if by_fills:
                    cloids[o.coin] = "0x" + os.urandom(16).hex()
                    pr = await asyncio.to_thread(self.client.alo, o.coin, o.size, px, o.reduce_only, cloids[o.coin])
                else:
                    pr = await asyncio.to_thread(self.client.alo, o.coin, o.size, px, o.reduce_only)
            except Exception as e:
                log.warning("ALO %s failed: %s", o.coin, e)
                continue
            if pr.oid is not None:
                posted[o.coin] = (o, px, pr.oid)
        if posted:
            await asyncio.sleep(self.maker_wait_s)
            for c, (o, _, oid) in posted.items():
                try:
                    await asyncio.to_thread(self.client.cancel, c, oid)
                except Exception as e:                   # already filled / gone
                    log.info("cancel %s %s: %s", c, oid, e)
        if attempted:
            # anything still resting on these coins (a cancel that failed, an ALO whose reply was lost) would
            # fill later, outside the books, and the IOC below would double the trade
            await self.sweep_orders(set(attempted))
        maker_fills = await self._maker_fills(attempted, posted, cloids, t_start) if by_fills else None
        after = (await asyncio.to_thread(self.client.account)).positions if maker_fills is None else {}
        out = {}
        mids2 = await asyncio.to_thread(self.client.mids)
        for o in orders:
            if maker_fills is not None:
                made, mpx_fill = maker_fills.get(o.coin, (0.0, None))
                if mpx_fill:
                    attempted[o.coin] = mpx_fill            # the exchange's average fill price, not our post price
            else:
                made = after.get(o.coin, 0.0) - before.get(o.coin, 0.0) if o.coin in attempted else 0.0
            made = math.copysign(min(abs(made), abs(o.size)), o.size) if made * o.size > 0 else 0.0
            rest = round_size(o.size - made, szd[o.coin])
            m = mids2.get(o.coin, mids[o.coin])
            r_taker = OrderResult(0.0, None)
            if rest != 0 and (o.reduce_only or abs(rest) * m >= self.risk.limits.min_order_usd):
                r_taker = await self._ioc(PlannedOrder(o.coin, rest, o.reduce_only), {**mids, o.coin: m}, szd)
            filled = made + r_taker.filled
            px = None
            if filled:
                mpx = attempted.get(o.coin, 0.0)
                px = (abs(made) * mpx + abs(r_taker.filled) * (r_taker.avg_px or m)) / abs(filled)
            out[o.coin] = OrderResult(filled, px, r_taker.error, maker_filled=made)
        return out

    async def _maker_fills(self, attempted: dict[str, float], posted: dict, cloids: dict[str, str],
                           t_start: int) -> dict[str, tuple[float, float | None]] | None:
        """{coin: (signed size filled by our ALO, average fill price)} from the exchange's fills of those exact
        orders. An ALO whose reply was lost is found by its client order id. None = could not tell (the caller
        falls back to the account position difference)."""
        oids = {c: posted[c][2] for c in posted}
        try:
            for c in attempted:
                if c not in oids and c in cloids:
                    oid = await asyncio.to_thread(self.client.oid_by_cloid, cloids[c])
                    if oid is not None:              # None: the order never reached the exchange
                        oids[c] = oid
            fills = await asyncio.to_thread(self.client.fills_since, t_start) if oids else []
        except Exception as e:
            await self._alert_daily("fills_failed", f"live: could not read our fills ({type(e).__name__}: {e}); "
                                                    "maker fills measured from the account position instead")
            return None
        out = {}
        for c, oid in oids.items():
            fs = [f for f in fills if f["oid"] == oid and f["coin"] == c]
            sz = sum(f["sz"] for f in fs)
            n = sum(abs(f["sz"]) for f in fs)
            out[c] = (sz, sum(abs(f["sz"]) * f["px"] for f in fs) / n if n else None)
        return out

    async def sweep_orders(self, coins: set[str] | None = None) -> int:
        """Cancel resting NON-trigger orders on `coins` (None = every coin); protective stops stay. Catches maker
        orders orphaned by a lost reply or a failed cancel before they fill outside the books."""
        if not all(hasattr(self.client, m) for m in ("open_orders", "cancel")):
            return 0
        try:
            oo = await asyncio.to_thread(self.client.open_orders)
        except Exception as e:
            await self._alert_daily("sweep_failed", f"live: could not list open orders to clear stale ones: "
                                                    f"{type(e).__name__}: {e}")
            return 0
        n = 0
        for o in oo:
            if o.get("isTrigger") or (coins is not None and o.get("coin") not in coins):
                continue
            try:
                await asyncio.to_thread(self.client.cancel, o["coin"], o["oid"])
                n += 1
            except Exception as e:
                log.info("sweep cancel %s %s: %s", o.get("coin"), o.get("oid"), e)
        if n:
            log.warning("live: cancelled %d stale resting order(s) on %s", n, sorted(coins) if coins else "all coins")
        return n

    async def book_funding(self) -> int:
        """Book the funding the exchange actually settled since the last call into the strategy ledgers (paper
        does this from the hourly rate; live used to leave it out, so a strategy's live P&L missed its carry).
        A payment is split by each strategy's share of the position it was charged on (funding is linear in
        size, so opposite books netting on one coin each get their own sign). Positions change only inside
        cycles, which book funding first, so the ledger holds the positions the payments were charged on."""
        if not hasattr(self.client, "funding_since"):
            return 0
        now_ms = int(time.time() * 1000)
        start = self.risk.state.get("funding_ms")
        if start is None:                        # first run on this account: start counting now
            self.risk.state["funding_ms"] = now_ms
            self.risk._save()
            return 0
        holders: dict[str, list[tuple[str, float]]] = {}
        for s, c, q in self.ledger.db.execute("select strategy, symbol, qty from positions where qty != 0"):
            holders.setdefault(c, []).append((s, q))
        n, cursor = 0, int(start)
        for _ in range(20):                      # the endpoint pages (~500 rows per reply)
            try:
                rows = await asyncio.to_thread(self.client.funding_since, cursor)
            except Exception as e:
                log.warning("live funding history unavailable: %s", e)
                break
            rows = [r for r in rows if r[0] >= cursor]
            if not rows:
                break
            for t, coin, usdc, szi in rows:
                if szi == 0:
                    continue
                paid_per_unit = -usdc / szi          # ledger convention: amount > 0 = paid by us
                for s, q in holders.get(coin, []):
                    self.ledger.apply_funding(s, coin, paid_per_unit * q)
                    n += 1
            cursor = max(r[0] for r in rows) + 1
            if len(rows) < 500:
                break
        if cursor != int(start):
            self.risk.state["funding_ms"] = cursor
            self.risk._save()
            self.ledger.commit()
        return n

    async def flatten_all(self, reason: str) -> bool:
        """Cancel everything and close every position reduce-only. Returns True when the account is flat (the
        guard retries until it is). A failing cancel no longer stops the closes."""
        async with self._lock:
            ok, problems = True, []
            try:
                await self.book_funding()
            except Exception:
                log.exception("live funding booking failed before flatten")
            try:
                n = await asyncio.to_thread(self.client.cancel_all)
            except Exception as e:
                ok, n = False, 0
                problems.append(f"注文の取消に失敗: {explain(e)}")
            acct = await asyncio.to_thread(self.client.account)
            mids = await asyncio.to_thread(self.client.mids)
            szd = self.client.sz_decimals()
            orders = [PlannedOrder(c, -q, True) for c, q in acct.positions.items() if c in mids and c in szd]
            res = await self._execute(orders, mids, szd, maker=False)      # emergency: take liquidity
            left = {c: q for c, q in (await asyncio.to_thread(self.client.account)).positions.items()}
            if any(c in mids and c in szd for c in left):
                ok = False
            # book the closes into each strategy's ledger at the actual fill price (cash moves with them)
            books = {n: {c: -q for c, q in self.ledger.positions(n).items()}
                     for n in [r[0] for r in self.ledger.db.execute("select strategy from books")]}
            self._book_fills(books, res, mids)
            self.ledger.commit()
            self._flatten_attempts = 0 if ok else self._flatten_attempts + 1
            k = self._flatten_attempts
            if ok or k <= 3 or k % 20 == 0:     # a stuck flatten retries every guard tick: do not flood Discord
                await self.emit("alert", f"🛑 本番の全決済{'が完了しました' if ok else f'が終わっていません（{k} 回目、再試行します）'}"
                                         f"（理由: {reason}）\n注文の取消 {n} 件、決済注文 {len(orders)} 件のうち約定 "
                                         f"{sum(1 for r in res.values() if r.filled)} 件、残りの建玉: {left or 'なし'}"
                                         + (f"\n{'; '.join(problems)}" if problems else ""))
            return ok

    async def smoke_test(self, usd: float = 12.0, hold_seconds: float = 5.0) -> str:
        """TESTNET ONLY: open BTC long / ETH short of ~$usd each, then close both reduce-only. Exercises
        signing, rounding, IOC fills, account reads and closing without involving any strategy."""
        if not self._connect():
            return "LIVE_ENABLED が 1 ではありません（secrets/botterter.env）"
        if self.client.network != "testnet":
            return f"拒否: network={self.client.network}。live_test はテストネット専用です"
        if self.kill.engaged:
            return "キルスイッチ ON のため実行しません（/resume 後に再実行）"
        lines = []
        async with self._lock:
            acct = await asyncio.to_thread(self.client.account)
            mids = await asyncio.to_thread(self.client.mids)
            szd = self.client.sz_decimals()
            lines.append(f"network={self.client.network} equity=${acct.equity:,.2f} ({acct.detail or 'n/a'}) "
                         f"positions={acct.positions or 'none'}")
            if acct.equity <= 0:
                lines.append("⚠ equity が $0 以下: 残高の読み取りを確認してください（サイズ計算とリスク上限が機能しません）")
            targets = {"BTC": usd + acct.positions.get("BTC", 0) * mids["BTC"],
                       "ETH": -usd + acct.positions.get("ETH", 0) * mids["ETH"]}
            orders, _ = plan_orders(targets, acct, mids, szd, {"BTC", "ETH"}, self.risk.limits.min_order_usd)
            res = await self._execute(orders, mids, szd)
            for o in orders:
                r = res[o.coin]
                lines.append(f"open  {o.coin} {o.size:+g}: filled {r.filled:+g} @ {r.avg_px} "
                             f"(mid {mids[o.coin]}, slip {((r.avg_px or mids[o.coin]) / mids[o.coin] - 1) * 1e4 * (1 if o.size > 0 else -1):+.1f} bps)"
                             + (f" ERROR {r.error}" if r.error else ""))
            await asyncio.sleep(hold_seconds)
            mid_acct = await asyncio.to_thread(self.client.account)
            lines.append(f"after open: positions={mid_acct.positions}")
            stops_ok = await self._smoke_stops(mid_acct, mids, szd, lines)
            closes = [PlannedOrder(c, -mid_acct.positions[c] + acct.positions.get(c, 0), True)
                      for c in ("BTC", "ETH") if mid_acct.positions.get(c, 0) != acct.positions.get(c, 0)]
            mids = await asyncio.to_thread(self.client.mids)
            res = await self._execute(closes, mids, szd)
            for o in closes:
                r = res[o.coin]
                lines.append(f"close {o.coin} {o.size:+g}: filled {r.filled:+g} @ {r.avg_px}" + (f" ERROR {r.error}" if r.error else ""))
            if stops_ok is not None:                 # the test's stops must not outlive its positions
                left = [o for o in await asyncio.to_thread(self.client.open_orders)
                        if o.get("isTrigger") and o.get("coin") in ("BTC", "ETH")
                        and not acct.positions.get(o.get("coin"), 0)]
                for o in left:
                    await asyncio.to_thread(self.client.cancel, o["coin"], o["oid"])
                lines.append(f"stops cleaned up: {len(left)}")
            if hasattr(self.client, "funding_since"):
                try:
                    fr = await asyncio.to_thread(self.client.funding_since, int(time.time() * 1000) - 7 * 86_400_000)
                    lines.append(f"funding history readable: {len(fr)} record(s) in 7 days")
                except Exception as e:
                    lines.append(f"funding history ERROR {type(e).__name__}: {e}")
            end = await asyncio.to_thread(self.client.account)
            lines.append(f"end: equity=${end.equity:,.2f} (Δ ${end.equity - acct.equity:+.4f}) positions={end.positions or 'none'}")
        ok = (all(not r.error for r in res.values()) and end.positions == acct.positions and acct.equity > 0
              and stops_ok is not False)
        return ("✅ live_test OK\n" if ok else "⚠ live_test 要確認\n") + "\n".join(lines)

    async def _smoke_stops(self, acct: Account, mids: dict, szd: dict, lines: list[str]) -> bool | None:
        """live_test: place the protective stops twice, as two cycles would. The second round places each new stop
        BEFORE cancelling the old one, so the exchange must accept two stops on one position for a moment.
        Passes when every test position ends with exactly one stop and it is a new one. None = client has no stops."""
        if not all(hasattr(self.client, m) for m in ("stop", "open_orders", "cancel")):
            return None
        coins = {c for c in ("BTC", "ETH") if acct.positions.get(c, 0)}

        async def stops() -> dict[int, str]:
            return {o["oid"]: o["coin"] for o in await asyncio.to_thread(self.client.open_orders)
                    if o.get("isTrigger") and o.get("reduceOnly") and o.get("coin") in coins}
        saved = self.stop_pct
        self.stop_pct = saved or 0.15
        try:
            n1 = await self.place_stops(acct, mids, szd)
            first = await stops()
            n2 = await self.place_stops(acct, mids, szd)
            second = await stops()
        finally:
            self.stop_pct = saved
        per_coin = {c: sum(1 for v in second.values() if v == c) for c in sorted(coins)}
        ok = (n2 == len(coins) and all(v == 1 for v in per_coin.values())
              and not (set(first) & set(second)) and n1 >= 0)
        lines.append(f"stops: round 1 placed {n1}, round 2 placed {n2} (new before old); now per coin {per_coin}, "
                     f"old ones replaced: {not (set(first) & set(second))} -> {'OK' if ok else 'CHECK'}")
        return ok

    async def _signal(self, r, hour_open_ms: int) -> pd.Series | None:
        """Target weights for this bar from the signal worker, or None (alert sent) if unusable."""
        from .signals import SignalError, wait_for_signal

        try:
            sig = await wait_for_signal(r["name"], hour_open_ms, self.risk.limits.max_leverage, self.signal_wait_s)
        except SignalError as e:
            await self.signal_incidents.fail(r["name"], f"本番戦略 `{r['name']}` のシグナル取得", e,
                                             "建玉はそのまま維持し、売買しません。botterter-signals サービスを確認してください")
            return None
        await self.signal_incidents.ok(r["name"])
        rec = approvals().get(r["name"]) or pilots().get(r["name"])
        why = approval_matches(rec, sig["code_hash"], json.loads(r["params_json"] or "{}"))
        if why is None and sig["params"] != json.loads(r["params_json"] or "{}"):
            why = "signal params differ from the registry"
        if why:
            await self.emit("alert", f"🛑 本番戦略 `{r['name']}` を停止し、建玉を決済します: {why}")
            return pd.Series(dtype=float)
        return sig["weights"]

    async def cycle(self, hour_open_ms: int) -> None:
        if not self._connect():
            return
        if self.kill.engaged or self.risk.lost:
            return  # the guard loop flattens; nothing new opens while engaged (or before it engages on `lost`)
        rows = self.eligible()
        if not rows and not self.managed_coins():
            return
        async with self._lock:
            # funding settled since the last cycle, on the positions held since then (before they change)
            await self.book_funding()
            # resting maker orders left over from an earlier cycle (protective stops are kept)
            ever = {r[0] for r in self.ledger.db.execute("select distinct symbol from positions")}
            await self.sweep_orders(ever | set(self.risk.state.get("sent_coins", [])))
            acct = self._own(await asyncio.to_thread(self.client.account))
            mids = await asyncio.to_thread(self.client.mids)
            szd = self.client.sz_decimals()
            L = self.risk.limits
            signals, capital, notes = {}, {}, {}
            piloted = self.pilot_names()
            for r in rows:
                name = r["name"]
                mult = self.monitor.multiplier(name) if self.monitor else 1.0
                full = L.bot_capital(strategy_oos_max_dd(name), acct.equity)
                w = await self._signal(r, hour_open_ms)
                if w is None:                       # hold the book's current positions
                    w = pd.Series({c: q * mids.get(c, 0) / (full or 1.0)
                                   for c, q in self.ledger.positions(name).items()}, dtype=float)
                    signals[name], capital[name] = w, full
                    continue
                conf = strategy_data_confidence(name) if L.data_confidence_sizing else 1.0
                target = mult * max(conf, L.min_data_confidence)
                if name in piloted:
                    fitted = pilot_fit(w, full, min(target, L.pilot_scale()), L)
                    if fitted is None:
                        await self._alert_daily(f"pilot_unfit:{name}",
                                                f"🧪 パイロット `{name}` は取引しません: 銘柄数が多く、最小注文 "
                                                f"${L.min_order_usd:.0f} を満たすサイズがパイロットの "
                                                f"{L.pilot_max_scale_ratio:g} 倍を超えます。ペーパー運用は続けます。")
                        continue
                    signals[name], capital[name], notes[name] = fitted
                    notes[name] = "pilot " + notes[name]
                    continue
                signals[name], capital[name], notes[name] = fit_to_scale(w, full, target, L)
            self._capital = capital
            sizing = self.risk.size(signals, acct.equity, capital)
            for name, why in sizing.skipped.items():
                await self._alert_daily(f"skipped:{name}:{same_text_key(str(why))}",
                                        f"⚠ 本番戦略 `{name}` はこの回の売買を見送りました: {why}")
            orders, plan_notes = plan_orders(sizing.targets, acct, mids, szd, self.managed_coins(),
                                             L.min_order_usd, buffer=1 + self.max_slippage + 0.005)
            for n in plan_notes:
                log.warning("live: %s", n)
            results = await self._execute(orders, mids, szd)
            self._attribute(sizing, results, mids)
            after = self._own(await asyncio.to_thread(self.client.account))
            for name in sizing.per_strategy:
                self.ledger.book(name, capital[name], {})
                self.ledger.mark(name, mids)
            self.ledger.commit()
            await self.reconcile(after, mids)
            await self.place_stops(after, mids, szd)
            self.write_summary(after, sizing, notes)
            if orders:
                filled = sum(1 for r in results.values() if r.filled)
                maker = sum(1 for r in results.values() if r.maker_filled)
                from .report_text import previous_balance, trade_report

                env = "mainnet" if self.client.network == "mainnet" else "testnet"
                prev = previous_balance(f"{env}:account", after.equity)
                if prev is None:
                    prev, note = acct.equity, "今回の売買の前から（手数料・スリッページ）"
                else:
                    note = "前回の売買から"
                gross = sum(abs(q) * mids.get(c, 0) for c, q in after.positions.items())
                await self.emit("paper", trade_report(
                    env, f"自動売買：注文 {filled}/{len(orders)}件が約定（うち指値 {maker}件）",
                    after.equity - prev, note, after.equity,
                    extra=[f"保有: {len(after.positions)}銘柄、建玉 ${gross:,.0f}（戦略: {', '.join(sizing.per_strategy) or '—'}）"]))

    def _book_fills(self, deltas: dict[str, dict[str, float]], results: dict[str, OrderResult], mids: dict) -> None:
        """Book what ACTUALLY happened per coin into the strategies' ledgers.

        deltas: strategy -> coin -> intended qty change. For each coin the account moved by the order's fill A
        (0 if no order). Strategies whose changes cancel each other trade internally at mid without fees; the
        net part is booked only as far as it filled, spread over the strategies on the net side in proportion to
        their intended change, at the fill price with the fee actually paid (maker or taker)."""
        coins = {c for d in deltas.values() for c in d}
        for c in coins:
            if c not in mids:
                continue
            d = {n: v.get(c, 0.0) for n, v in deltas.items() if abs(v.get(c, 0.0)) * mids[c] >= 0.01}
            if not d:
                continue
            net = sum(d.values())
            r = results.get(c)
            filled = r.filled if r else 0.0
            shortfall = net - filled
            side = [n for n, v in d.items() if v * net > 0]
            tot = sum(abs(d[n]) for n in side)
            px_fill = r.avg_px if (r and r.avg_px) else mids[c]
            fee_rate = 0.0
            if r and r.filled:
                maker_share = abs(r.maker_filled) / abs(r.filled)
                fee_rate = maker_share * self.maker_fee_rate + (1 - maker_share) * self.fee_rate
            booked = {n: d[n] - shortfall * abs(d[n]) / tot for n in side} if tot > 0 else {}
            side_total = sum(abs(b) for b in booked.values())
            for n, v in d.items():
                if n in booked:
                    b = booked[n]
                    if abs(b) * mids[c] < 0.01:
                        continue
                    # the part of b that went through the exchange; the rest matched opposite strategies at mid
                    ext = min(abs(b), abs(filled) * abs(b) / side_total) if side_total > 0 else 0.0
                    px = (ext * px_fill + (abs(b) - ext) * mids[c]) / abs(b)
                    liq = "maker" if r and r.maker_filled and abs(r.maker_filled) >= abs(r.filled) / 2 else "taker"
                    self.ledger.apply_fill(n, c, Fill(qty=b, px=px, mid=mids[c], liquidity=liq),
                                           fee_rate * ext / abs(b))
                else:
                    self.ledger.apply_fill(n, c, Fill(qty=v, px=mids[c], mid=mids[c], liquidity="internal"), 0.0)

    def _attribute(self, sizing: SizingResult, results: dict[str, OrderResult], mids: dict) -> None:
        """Per-strategy books move toward their targets by what actually filled (see _book_fills)."""
        existing = [r[0] for r in self.ledger.db.execute("select strategy from books")]
        books = {**{n: {} for n in existing}, **sizing.per_strategy}   # not traded this cycle -> target flat
        deltas = {}
        for name, book in books.items():
            self.ledger.book(name, self._capital.get(name, 0.0), {})
            cur = self.ledger.positions(name)
            deltas[name] = {c: book.get(c, 0.0) / mids[c] - cur.get(c, 0.0) for c in set(cur) | set(book) if c in mids}
        self._book_fills(deltas, results, mids)

    async def reconcile(self, acct: Account, mids: dict) -> dict[str, float]:
        """Sum of the strategy books vs the exchange position, per coin. Alert on gaps (once per coin per day)."""
        books: dict[str, float] = {}
        for (c, q) in self.ledger.db.execute("select symbol, sum(qty) from positions group by symbol"):
            books[c] = q
        gaps = {}
        for c in set(books) | (set(acct.positions) & set(books)):
            diff = acct.positions.get(c, 0.0) - books.get(c, 0.0)
            if abs(diff) * mids.get(c, 0.0) > self.reconcile_tol_usd:
                gaps[c] = diff
        if gaps:
            day = time.strftime("%Y-%m-%d", time.gmtime())
            seen = self.risk.state.setdefault("reconcile_alerted", {})
            new = {c: d for c, d in gaps.items() if seen.get(c) != day}
            if new:
                for c in new:
                    seen[c] = day
                self.risk._save()
                await self.emit("alert", "⚠ 本番の台帳と取引所の建玉が一致しません（取引所 − 台帳）: " + ", ".join(
                    f"{c} {d:+g} (${d * mids.get(c, 0):+,.2f})" for c, d in new.items()), once=True)
        return gaps

    async def place_stops(self, acct: Account, mids: dict, szd: dict) -> int:
        """Exchange-side reduce-only stop for every position, protective_stop_pct beyond the current mid.
        Replaced each cycle (sized to the current position) so they protect while this machine is off."""
        if self.stop_pct <= 0 or not all(hasattr(self.client, m) for m in ("stop", "open_orders", "cancel")):
            return 0
        try:
            theirs = self.fast.stop_oids() if self.fast is not None else set()
            old = [o for o in await asyncio.to_thread(self.client.open_orders)
                   if o.get("isTrigger") and o.get("reduceOnly") and o.get("oid") not in theirs]
        except Exception as e:
            await self.emit("alert", f"⚠ 本番の保護ストップを更新できませんでした（既存のストップは有効です）: "
                                     f"{explain(e)}")
            return 0
        # new stop first, then remove the old one: a position is never without a stop between the two calls,
        # and if the new one fails the old one (reduce-only, so it can only close) keeps protecting
        placed: set[str] = set()
        for c, q in acct.positions.items():
            if c not in mids or c not in szd or q == 0:
                continue
            trig = valid_px(mids[c] * (1 - self.stop_pct) if q > 0 else mids[c] * (1 + self.stop_pct), szd[c])
            lim = limit_price(trig, q < 0, self.max_slippage, szd[c])
            try:
                r = await asyncio.to_thread(self.client.stop, c, -q, trig, lim,
                                            **({} if self.stop_market else {"is_market": False}))
            except Exception as e:
                r = PostResult(None, 0.0, explain(e))
            if r.error:
                kept = any(o.get("coin") == c for o in old)
                await self.emit("alert", f"{'⚠' if kept else '🛑'} 本番の {c} に保護ストップを置けませんでした: "
                                         f"{clean_text(r.error)}。"
                                         + ("前回のストップが残っています" if kept else
                                            "**この建玉には取引所側のストップがありません**"))
            else:
                placed.add(c)
        for o in old:
            if o.get("coin") in placed or not acct.positions.get(o.get("coin"), 0):
                try:
                    await asyncio.to_thread(self.client.cancel, o["coin"], o["oid"])
                except Exception as e:
                    log.info("cancel old stop %s %s: %s", o.get("coin"), o.get("oid"), e)
        return len(placed)

    def write_summary(self, acct: Account, sizing: SizingResult | None = None, notes: dict | None = None) -> None:
        out = {"updated": time.time(), "network": self.client.network if self.client else None,
               "enabled": self.enabled, "equity": acct.equity, "positions": acct.positions,
               "hwm": self.risk.state.get("hwm"), "day_start_equity": self.risk.state.get("day_start_equity"),
               "strategies": [self.ledger.stats(r[0]) for r in self.ledger.db.execute("select strategy from books")],
               "skipped": sizing.skipped if sizing else {}, "sizing_notes": notes or {}}
        p = PROJECT_ROOT / "state" / "live_summary.json"
        p.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")

    async def guard(self) -> None:
        """Every guard_seconds: account limits -> kill switch; kill switch -> flatten (once per engagement)."""
        while True:
            try:
                if self._connect():
                    if self.risk.lost and not self.kill.engaged:
                        # the drawdown limit cannot be enforced without the saved high-water mark: stop instead
                        # of silently restarting it from today's equity. /resume starts a new mark knowingly.
                        self.kill.engage(self.risk.lost, "risk_manager")
                        await self.emit("alert", f"🛑 キルスイッチを自動で入れ、全建玉を決済します: {self.risk.lost}\n"
                                                 "`/resume` で再開すると、最高値は今の残高から数え直します。")
                    self.risk.lost = None if self.kill.engaged else self.risk.lost
                    if self.kill.engaged:
                        if not self._flattened_for_kill:
                            self._flattened_for_kill = await self.flatten_all(
                                self.kill.state().get("reason", "kill switch"))
                    else:
                        self._flattened_for_kill = False
                        acct = await asyncio.to_thread(self.client.account)
                        breaches = self.risk.check_account(
                            acct.equity, account_id=f"{self.client.network}:{getattr(self.client, 'address', '')}")
                        if breaches:
                            self.kill.engage("; ".join(breaches), "risk_manager")
                            await self.emit("alert", "🛑 損失上限に達したため、キルスイッチを自動で入れ、全建玉を決済します: "
                                                     + "; ".join(breaches) + "\n原因を確認してから `/resume` で再開してください。")
                    await self.api.ok()
            except SecretsUnavailable as e:
                log.warning("live disabled: %s", e)
                await asyncio.sleep(600)
            except Exception as e:
                await self.api_failed(e)
            await asyncio.sleep(self.guard_seconds)

    async def run(self) -> None:
        delay_ms = int(float((self.s.get("live", {}) or {}).get("run_minute_offset", 13)) * 60_000)
        while True:
            now = int(time.time() * 1000)
            hour_open = (now - delay_ms) // HOUR * HOUR - HOUR
            next_run = hour_open + 2 * HOUR + delay_ms
            try:
                await self.cycle(hour_open)
                await self.cycle_incident.ok()
            except SecretsUnavailable as e:
                log.warning("live disabled: %s", e)
            except Exception as e:
                await self.cycle_incident.fail(e)
            await asyncio.sleep(max(30.0, (next_run - int(time.time() * 1000)) / 1000))
