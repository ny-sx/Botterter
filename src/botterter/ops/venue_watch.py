"""Venue safety watchers for live trading (survey proposal #9, human decision 2026-12-16).

Hyperliquid incidents of 2025-26 (wiki/sources/global_survey_2026-12-16.md, section 2) that the runtime did not see:
- API wallets expire (`validUntil`): the bot then stops silently -> alarm `agent_expiry_days` before;
- a coin we hold or target is delisted (settles at the 1 h oracle TWAP), its max leverage is cut (bites on the next
  modify), or it sits at its open-interest cap (new orders rejected) -> alarm once per change;
- optional dead man's switch (`live.schedule_cancel_seconds` > 0, off by default): `scheduleCancel` every minute so
  that resting orders are cancelled if this process dies. UNVERIFIED whether HL also cancels trigger orders (our
  protective stops): test on testnet before enabling it on mainnet (wiki/methods/safety.md).

Read-only info requests only, except scheduleCancel (which can only cancel). Never places orders.
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path

from .protected import RUNTIME_DIR

log = logging.getLogger(__name__)


def agent_expiry_problems(agents: list[dict], signer: str, now_ms: int, warn_days: float) -> list[str]:
    """Messages for our signing API wallet: missing from the account's agents, or expiring within warn_days."""
    signer = (signer or "").lower()
    mine = [a for a in agents or [] if str(a.get("address", "")).lower() == signer]
    if not signer:
        return []
    if not mine:
        return ["the signing API wallet is not among the account's approved agents (expired or revoked?)"]
    vu = mine[0].get("validUntil")
    if vu is None:
        return []
    left = (int(vu) - now_ms) / 86_400_000
    if left <= warn_days:
        return [f"API wallet '{mine[0].get('name', '')}' expires in {left:.1f} days "
                f"({time.strftime('%Y-%m-%d', time.gmtime(int(vu) / 1000))} UTC): renew it (human: approve a new API wallet)"]
    return []


def venue_changes(universe: list[dict], coins: set[str], seen: dict, oi_capped: set[str]) -> tuple[list[str], dict]:
    """Messages for delisting / max-leverage cuts / OI caps on `coins`; `seen` = last known {coin: {maxLeverage,
    isDelisted, capped}} (returned updated, so each change is reported once)."""
    out, new = [], dict(seen)
    by = {u.get("name"): u for u in universe or []}
    for c in sorted(coins):
        u = by.get(c)
        if u is None:
            continue
        prev = seen.get(c, {})
        lev, dl, cap = int(u.get("maxLeverage") or 0), bool(u.get("isDelisted")), c in oi_capped
        if dl and not prev.get("isDelisted"):
            out.append(f"{c} is DELISTED on Hyperliquid (settles at the oracle TWAP): flatten or check the position")
        if prev.get("maxLeverage") and lev and lev < int(prev["maxLeverage"]):
            out.append(f"{c} max leverage cut {prev['maxLeverage']}x -> {lev}x (margin rises on the next modify)")
        if cap and not prev.get("capped"):
            out.append(f"{c} is at its open-interest cap: new orders that add exposure will be rejected")
        new[c] = {"maxLeverage": lev, "isDelisted": dl, "capped": cap}
    return out, new


class VenueWatch:
    def __init__(self, live, state_path: Path | None = None):
        self.live = live
        cfg = live.s.get("live", {}) or {}
        self.warn_days = float(cfg.get("agent_expiry_warn_days", 14))
        self.schedule_cancel_s = float(cfg.get("schedule_cancel_seconds", 0) or 0)
        self.state_path = state_path or RUNTIME_DIR / "venue_watch.json"
        try:
            self.state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            self.state = {}

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=1), encoding="utf-8")

    def _coins(self) -> set[str]:
        coins = set(self.live.managed_coins()) if hasattr(self.live, "managed_coins") else set()
        try:
            coins |= {r[0] for r in self.live.ledger.db.execute("select distinct symbol from positions")}
        except Exception:  # noqa: BLE001
            pass
        return coins

    async def check(self, now: float | None = None) -> None:
        now = now or time.time()
        c = self.live.client
        if c is None or not hasattr(c, "info"):
            return
        info = c.info
        msgs = []
        if now - self.state.get("agent_ts", 0) >= 86400:          # daily
            self.state["agent_ts"] = now
            try:
                agents = await asyncio.to_thread(info.post, "/info", {"type": "extraAgents", "user": c.address})
                signer = getattr(getattr(c.ex, "wallet", None), "address", "")
                msgs += agent_expiry_problems(agents, signer, int(now * 1000), self.warn_days)
            except Exception as e:  # noqa: BLE001
                log.info("extraAgents failed: %s", e)
        coins = self._coins()
        if coins:
            try:
                meta = await asyncio.to_thread(info.meta)
                capped = set(await asyncio.to_thread(info.post, "/info", {"type": "perpsAtOpenInterestCap"}) or [])
                m, self.state["coins"] = venue_changes(meta.get("universe", []), coins, self.state.get("coins", {}),
                                                       capped)
                msgs += m
            except Exception as e:  # noqa: BLE001
                log.info("venue meta check failed: %s", e)
        self._save()
        for m in msgs:
            await self.live.emit("alert", f"🛡 venue watch: {m}")

    async def heartbeat(self) -> None:
        """Dead man's switch: cancel resting orders `schedule_cancel_seconds` after the last heartbeat."""
        c = self.live.client
        if self.schedule_cancel_s <= 0 or c is None or not getattr(self.live, "enabled", False):
            return
        t = int((time.time() + max(self.schedule_cancel_s, 5)) * 1000)
        try:
            await asyncio.to_thread(c.ex.schedule_cancel, t)
        except Exception as e:  # noqa: BLE001
            await self.live.emit("alert", f"venue watch: scheduleCancel heartbeat failed: {type(e).__name__}: {e}")

    async def run(self) -> None:
        last = 0.0
        while True:
            try:
                if self.live._connect():
                    await self.heartbeat()
                    if time.time() - last >= 3600:
                        last = time.time()
                        await self.check()
            except Exception as e:  # noqa: BLE001
                log.exception("venue watch failed")
                await self.live.emit("alert", f"venue watch error: {type(e).__name__}: {e}")
            await asyncio.sleep(60)
