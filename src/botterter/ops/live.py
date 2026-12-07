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
  5. Execution: IOC limit orders capped at max_slippage from mid (never an unbounded market order).
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import numpy as np
import pandas as pd
import yaml

from ..config import PROJECT_ROOT, Settings
from ..pipeline.registry import Registry
from .paper import HOUR, Fill, PaperLedger, compute_signal
from .protected import RUNTIME_DIR, KillSwitch, SecretsUnavailable, approved_strategies, load_secrets

log = logging.getLogger(__name__)
LIVE_STATUSES = ("live_small", "live")


# ---- exchange access ---------------------------------------------------------------------------------------
@dataclass
class Account:
    equity: float
    positions: dict[str, float]          # coin -> signed size


@dataclass
class OrderResult:
    filled: float                        # signed filled size
    avg_px: float | None
    error: str | None = None


class ExchangeClient(Protocol):
    network: str

    def account(self) -> Account: ...
    def mids(self) -> dict[str, float]: ...
    def sz_decimals(self) -> dict[str, int]: ...
    def ioc(self, coin: str, size: float, limit_px: float, reduce_only: bool) -> OrderResult: ...
    def cancel_all(self) -> int: ...


class HyperliquidClient:
    """Thin synchronous wrapper over the official SDK. Call from a worker thread."""

    def __init__(self, secrets: dict[str, str]):
        import eth_account
        from hyperliquid.exchange import Exchange
        from hyperliquid.utils import constants

        self.network = (secrets.get("HL_NETWORK") or "testnet").strip().lower()
        if self.network not in ("testnet", "mainnet"):
            raise SecretsUnavailable(f"HL_NETWORK must be testnet or mainnet, got {self.network!r}")
        prefix = "HL_TESTNET_" if self.network == "testnet" and secrets.get("HL_TESTNET_API_WALLET_PRIVATE_KEY") else "HL_"
        key = secrets.get(f"{prefix}API_WALLET_PRIVATE_KEY", "")
        self.address = secrets.get(f"{prefix}ACCOUNT_ADDRESS", "")
        if not key or not self.address:
            raise SecretsUnavailable(f"{prefix}ACCOUNT_ADDRESS / {prefix}API_WALLET_PRIVATE_KEY not set")
        url = constants.TESTNET_API_URL if self.network == "testnet" else constants.MAINNET_API_URL
        wallet = eth_account.Account.from_key(key)
        self.ex = Exchange(wallet, url, account_address=self.address)
        self.info = self.ex.info
        self._szd = {a["name"]: int(a["szDecimals"]) for a in self.info.meta()["universe"]}

    def account(self) -> Account:
        st = self.info.user_state(self.address)
        pos = {p["position"]["coin"]: float(p["position"]["szi"]) for p in st.get("assetPositions", [])
               if float(p["position"]["szi"]) != 0}
        return Account(equity=float(st["marginSummary"]["accountValue"]), positions=pos)

    def mids(self) -> dict[str, float]:
        return {k: float(v) for k, v in self.info.all_mids().items() if not k.startswith("@")}

    def sz_decimals(self) -> dict[str, int]:
        return self._szd

    def ioc(self, coin: str, size: float, limit_px: float, reduce_only: bool) -> OrderResult:
        r = self.ex.order(coin, size > 0, abs(size), limit_px, {"limit": {"tif": "Ioc"}}, reduce_only=reduce_only)
        if r.get("status") != "ok":
            return OrderResult(0.0, None, str(r)[:300])
        st = r["response"]["data"]["statuses"][0]
        if "filled" in st:
            f = st["filled"]
            return OrderResult(math.copysign(float(f["totalSz"]), size), float(f["avgPx"]))
        return OrderResult(0.0, None, str(st.get("error", st))[:300])

    def cancel_all(self) -> int:
        oo = self.info.open_orders(self.address)
        for o in oo:
            self.ex.cancel(o["coin"], o["oid"])
        return len(oo)


# ---- price / size rounding (HL rules) ----------------------------------------------------------------------
def round_size(size: float, sz_decimals: int) -> float:
    q = 10 ** sz_decimals
    return math.copysign(math.floor(abs(size) * q + 1e-9) / q, size)


def limit_price(mid: float, is_buy: bool, max_slippage: float, sz_decimals: int) -> float:
    px = mid * (1 + max_slippage) if is_buy else mid * (1 - max_slippage)
    return round(float(f"{px:.5g}"), max(0, 6 - sz_decimals))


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
    min_data_confidence: float = 0.25         # below this the strategy is not traded live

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
        return cls(**req, **opt)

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


def min_deployable_scale(weights: pd.Series, full_capital: float, target_scale: float, L: RiskLimits) -> float:
    """Smallest scale >= target_scale (step 5%) at which the strategy is still deployable. A wide basket cut
    in half may fall under the minimum order everywhere and get closed; this keeps it trading at the
    smallest size that still works (e.g. 0.85 instead of 0.5). Returns 1.0 if only full size works."""
    s = target_scale
    while s < 1.0:
        if deployability(weights, full_capital * s, L.min_order_usd, L.round_up_ratio)[1] >= L.min_deployable:
            return s
        s = round(s + 0.05, 4)
    return 1.0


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
        try:
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            self.state = {}

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=1), encoding="utf-8")

    def size(self, signals: dict[str, pd.Series], equity: float, capital: dict[str, float]) -> SizingResult:
        """signals: strategy -> target weights; capital: strategy -> bot capital (RiskLimits.bot_capital)."""
        L = self.limits
        per, skipped = {}, {}
        for name in sorted(signals)[: L.max_concurrent_bots]:
            kept, frac = deployability(signals[name], capital[name], L.min_order_usd, L.round_up_ratio)
            if frac < L.min_deployable:
                skipped[name] = (f"only {frac:.0%} of target gross is representable with ${capital[name]:.0f} "
                                 f"bot capital and the ${L.min_order_usd:.0f} minimum order")
                continue
            per[name] = kept.to_dict()
        for name in sorted(signals)[L.max_concurrent_bots:]:
            skipped[name] = f"max_concurrent_bots={L.max_concurrent_bots} reached"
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

    def check_account(self, equity: float, now: float | None = None) -> list[str]:
        """Update high-water mark / day start; return breaches (empty = fine)."""
        now = now or time.time()
        day = time.strftime("%Y-%m-%d", time.gmtime(now))
        if self.state.get("day") != day:
            self.state["day"] = day
            self.state["day_start_equity"] = equity
        self.state["hwm"] = max(self.state.get("hwm", equity), equity)
        self.state["last_equity"] = equity
        self._save()
        out = []
        dd = equity / self.state["hwm"] - 1 if self.state["hwm"] > 0 else 0.0
        if dd <= -self.limits.max_drawdown_pct / 100:
            out.append(f"drawdown {dd:.1%} from high-water mark ${self.state['hwm']:.2f} (limit {self.limits.max_drawdown_pct}%)")
        dl = equity / self.state["day_start_equity"] - 1 if self.state["day_start_equity"] > 0 else 0.0
        if dl <= -self.limits.daily_loss_pct / 100:
            out.append(f"daily loss {dl:.1%} since 00:00 UTC (limit {self.limits.daily_loss_pct}%)")
        return out


# ---- order planning ----------------------------------------------------------------------------------------
@dataclass
class PlannedOrder:
    coin: str
    size: float
    reduce_only: bool


def plan_orders(targets_usd: dict[str, float], account: Account, mids: dict[str, float], szd: dict[str, int],
                managed: set[str], min_order_usd: float) -> tuple[list[PlannedOrder], list[str]]:
    """Orders that move the account from its actual positions to the targets. Only coins that strategies manage
    (now or before) are touched; anything else on the account is reported, not traded."""
    orders, notes = [], []
    coins = set(targets_usd) | (managed & set(account.positions))
    for c in sorted(set(account.positions) - coins):
        notes.append(f"unmanaged position on account: {c} {account.positions[c]:+g} (left untouched)")
    for c in sorted(coins):
        if c not in mids or c not in szd:
            notes.append(f"{c}: not tradable on this network (no mid/meta)")
            continue
        cur = account.positions.get(c, 0.0)
        tgt = round_size(targets_usd.get(c, 0.0) / mids[c], szd[c])
        delta = round_size(tgt - cur, szd[c])
        if delta == 0:
            continue
        closing_fully = tgt == 0
        reducing = abs(tgt) < abs(cur) and (tgt == 0 or math.copysign(1, tgt) == math.copysign(1, cur))
        if not closing_fully and abs(delta) * mids[c] < min_order_usd:
            continue                                   # too small to send; HL rejects < $10 opening orders
        orders.append(PlannedOrder(c, delta, reduce_only=closing_fully or reducing))
    return orders, notes


# ---- runtime ------------------------------------------------------------------------------------------------
class LiveRuntime:
    def __init__(self, settings: Settings, events: asyncio.Queue | None, kill: KillSwitch | None = None,
                 client: ExchangeClient | None = None, risk: RiskManager | None = None,
                 ledger: PaperLedger | None = None, secrets: dict | None = None):
        self.s = settings
        cfg = settings.get("live", {}) or {}
        self.max_slippage = float(cfg.get("max_slippage", 0.01))
        self.fee_rate = float(cfg.get("fee_bps", 4.5)) / 1e4
        self.lookback_days = float(cfg.get("lookback_days", 30))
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
        self.monitor = None       # LiveMonitor sets itself here; supplies per-bot size multipliers

    async def emit(self, kind: str, text: str, **extra) -> None:
        log.info("[%s] %s", kind, text)
        if self.events is not None:
            await self.events.put({"kind": kind, "text": text, **extra})

    def _connect(self) -> bool:
        secrets = self._secrets if self._secrets is not None else load_secrets()
        self.enabled = secrets.get("LIVE_ENABLED", "").strip() in ("1", "true", "yes")
        if not self.enabled:
            return False
        if self.client is None:
            self.client = HyperliquidClient(secrets)
        return True

    def eligible(self) -> list:
        approved = approved_strategies()
        return [r for r in Registry().list() if r["status"] in LIVE_STATUSES and r["name"] in approved]

    def managed_coins(self) -> set[str]:
        return {r[0] for r in self.ledger.db.execute("select distinct symbol from positions where qty != 0")}

    async def _execute(self, orders: list[PlannedOrder], mids: dict, szd: dict) -> dict[str, OrderResult]:
        results = {}
        for o in orders:
            px = limit_price(mids[o.coin], o.size > 0, self.max_slippage, szd[o.coin])
            r = await asyncio.to_thread(self.client.ioc, o.coin, o.size, px, o.reduce_only)
            results[o.coin] = r
            if r.error:
                await self.emit("alert", f"live order {o.coin} {o.size:+g} failed: {r.error}")
        return results

    async def flatten_all(self, reason: str) -> None:
        async with self._lock:
            n = await asyncio.to_thread(self.client.cancel_all)
            acct = await asyncio.to_thread(self.client.account)
            mids = await asyncio.to_thread(self.client.mids)
            szd = self.client.sz_decimals()
            orders = [PlannedOrder(c, -q, True) for c, q in acct.positions.items() if c in mids and c in szd]
            res = await self._execute(orders, mids, szd)
            left = {c: q for c, q in (await asyncio.to_thread(self.client.account)).positions.items()}
            for name in [r[0] for r in self.ledger.db.execute("select strategy from books")]:
                for c in list(self.ledger.positions(name)):
                    self.ledger.db.execute("update positions set qty = 0 where strategy = ? and symbol = ?", (name, c))
            self.ledger.commit()
            await self.emit("alert", f"🛑 live flatten ({reason}): cancelled {n} orders, sent {len(orders)} closes, "
                                     f"filled {sum(1 for r in res.values() if r.filled)}; remaining positions: {left or 'none'}")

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
            lines.append(f"network={self.client.network} equity=${acct.equity:,.2f} positions={acct.positions or 'none'}")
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
            closes = [PlannedOrder(c, -mid_acct.positions[c] + acct.positions.get(c, 0), True)
                      for c in ("BTC", "ETH") if mid_acct.positions.get(c, 0) != acct.positions.get(c, 0)]
            mids = await asyncio.to_thread(self.client.mids)
            res = await self._execute(closes, mids, szd)
            for o in closes:
                r = res[o.coin]
                lines.append(f"close {o.coin} {o.size:+g}: filled {r.filled:+g} @ {r.avg_px}" + (f" ERROR {r.error}" if r.error else ""))
            end = await asyncio.to_thread(self.client.account)
            lines.append(f"end: equity=${end.equity:,.2f} (Δ ${end.equity - acct.equity:+.4f}) positions={end.positions or 'none'}")
        ok = all(not r.error for r in res.values()) and end.positions == acct.positions
        return ("✅ live_test OK\n" if ok else "⚠ live_test 要確認\n") + "\n".join(lines)

    async def cycle(self, hour_open_ms: int) -> None:
        if not self._connect():
            return
        if self.kill.engaged:
            return  # the guard loop flattens; nothing new opens while engaged
        rows = self.eligible()
        if not rows and not self.managed_coins():
            return
        async with self._lock:
            acct = await asyncio.to_thread(self.client.account)
            mids = await asyncio.to_thread(self.client.mids)
            szd = self.client.sz_decimals()
            signals, capital = {}, {}
            for r in rows:
                mult = self.monitor.multiplier(r["name"]) if self.monitor else 1.0
                capital[r["name"]] = self.risk.limits.bot_capital(strategy_oos_max_dd(r["name"]), acct.equity) * mult
                sig = await asyncio.to_thread(compute_signal, r, hour_open_ms, self.lookback_days)
                if sig is None:
                    await self.emit("alert", f"live {r['name']}: no signal for this bar (data lag?) — holding positions")
                    cap = capital[r["name"]] or 1.0
                    signals[r["name"]] = pd.Series({c: q * mids.get(c, 0) / cap
                                                    for c, q in self.ledger.positions(r["name"]).items()})
                else:
                    signals[r["name"]] = sig[0]
            for name in list(capital):
                mult = self.monitor.multiplier(name) if self.monitor else 1.0
                full = capital[name] / mult if mult > 0 else 0.0
                conf = strategy_data_confidence(name) if self.risk.limits.data_confidence_sizing else 1.0
                if conf < self.risk.limits.min_data_confidence:
                    capital[name] = 0.0
                    await self.emit("alert", f"live {name} not traded: data confidence {conf:.0%} < "
                                             f"{self.risk.limits.min_data_confidence:.0%} (too little history)")
                    continue
                target = mult * conf
                if target < 1.0:
                    capital[name] = full * min_deployable_scale(signals[name], full, target, self.risk.limits)
            self._capital = capital
            sizing = self.risk.size(signals, acct.equity, capital)
            for name, why in sizing.skipped.items():
                await self.emit("alert", f"live {name} not traded: {why}")
            orders, notes = plan_orders(sizing.targets, acct, mids, szd, self.managed_coins(),
                                        self.risk.limits.min_order_usd)
            for n in notes:
                log.warning("live: %s", n)
            results = await self._execute(orders, mids, szd)
            self._attribute(sizing, results, mids)
            after = await asyncio.to_thread(self.client.account)
            for name in sizing.per_strategy:
                self.ledger.book(name, capital[name], {})
                self.ledger.mark(name, mids)
            self.ledger.commit()
            self.write_summary(after, sizing)
            if orders:
                filled = sum(1 for r in results.values() if r.filled)
                await self.emit("paper", f"💹 live [{self.client.network}] {filled}/{len(orders)} orders filled | "
                                         f"equity ${after.equity:,.2f} | positions {len(after.positions)} | "
                                         f"gross ${sum(abs(q) * mids.get(c, 0) for c, q in after.positions.items()):,.0f}")

    def _attribute(self, sizing: SizingResult, results: dict[str, OrderResult], mids: dict) -> None:
        """Per-strategy books: each strategy's qty moves to its target, at the coin's actual fill price
        (or mid when the change was netted against another strategy without an order)."""
        existing = [r[0] for r in self.ledger.db.execute("select strategy from books")]
        books = {**{n: {} for n in existing}, **sizing.per_strategy}   # not traded this cycle -> target flat
        for name, book in books.items():
            self.ledger.book(name, self._capital.get(name, 0.0), {})
            cur = self.ledger.positions(name)
            for c in set(cur) | set(book):
                if c not in mids:
                    continue
                dq = book.get(c, 0.0) / mids[c] - cur.get(c, 0.0)
                if abs(dq) * mids[c] < 0.01:
                    continue
                r = results.get(c)
                px = r.avg_px if (r and r.avg_px) else mids[c]
                self.ledger.apply_fill(name, c, Fill(qty=dq, px=px, mid=mids[c]), self.fee_rate if r and r.filled else 0.0)

    def write_summary(self, acct: Account, sizing: SizingResult | None = None) -> None:
        out = {"updated": time.time(), "network": self.client.network if self.client else None,
               "enabled": self.enabled, "equity": acct.equity, "positions": acct.positions,
               "hwm": self.risk.state.get("hwm"), "day_start_equity": self.risk.state.get("day_start_equity"),
               "strategies": [self.ledger.stats(r[0]) for r in self.ledger.db.execute("select strategy from books")],
               "skipped": sizing.skipped if sizing else {}}
        p = PROJECT_ROOT / "state" / "live_summary.json"
        p.write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")

    async def guard(self) -> None:
        """Every guard_seconds: account limits -> kill switch; kill switch -> flatten (once per engagement)."""
        while True:
            try:
                if self._connect():
                    if self.kill.engaged:
                        if not self._flattened_for_kill:
                            await self.flatten_all(self.kill.state().get("reason", "kill switch"))
                            self._flattened_for_kill = True
                    else:
                        self._flattened_for_kill = False
                        acct = await asyncio.to_thread(self.client.account)
                        breaches = self.risk.check_account(acct.equity)
                        if breaches:
                            self.kill.engage("; ".join(breaches), "risk_manager")
                            await self.emit("alert", "🛑 RISK LIMIT: " + "; ".join(breaches) +
                                                     " — kill switch engaged, flattening. `/resume` after review.")
            except SecretsUnavailable as e:
                log.warning("live disabled: %s", e)
                await asyncio.sleep(600)
            except Exception as e:
                log.exception("live guard failed")
                await self.emit("alert", f"live guard error: {type(e).__name__}: {e}")
            await asyncio.sleep(self.guard_seconds)

    async def run(self) -> None:
        delay_ms = int(float((self.s.get("live", {}) or {}).get("run_minute_offset", 13)) * 60_000)
        while True:
            now = int(time.time() * 1000)
            hour_open = (now - delay_ms) // HOUR * HOUR - HOUR
            next_run = hour_open + 2 * HOUR + delay_ms
            try:
                await self.cycle(hour_open)
            except SecretsUnavailable as e:
                log.warning("live disabled: %s", e)
            except Exception as e:
                log.exception("live cycle failed")
                await self.emit("alert", f"live cycle failed: {type(e).__name__}: {e}")
            await asyncio.sleep(max(30.0, (next_run - int(time.time() * 1000)) / 1000))
