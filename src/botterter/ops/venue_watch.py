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

from .alerts import Incident
from .protected import RUNTIME_DIR

log = logging.getLogger(__name__)


def agent_expiry_problems(agents: list[dict], signer: str, now_ms: int, warn_days: float) -> list[str]:
    """Messages for our signing API wallet: missing from the account's agents, or expiring within warn_days."""
    signer = (signer or "").lower()
    mine = [a for a in agents or [] if str(a.get("address", "")).lower() == signer]
    if not signer:
        return []
    if not mine:
        return ["署名用の API ウォレットが口座の承認済み一覧にありません（期限切れか取り消し）。新しい API ウォレットの承認が必要です"]
    vu = mine[0].get("validUntil")
    if vu is None:
        return []
    left = (int(vu) - now_ms) / 86_400_000
    if left <= warn_days:
        return [f"API ウォレット '{mine[0].get('name', '')}' の期限まであと {left:.1f} 日です"
                f"（{time.strftime('%Y-%m-%d', time.gmtime(int(vu) / 1000))} UTC）。新しい API ウォレットを承認してください"]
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
            out.append(f"{c} が Hyperliquid で上場廃止になりました（オラクルの TWAP で清算）。建玉を確認してください")
        if prev.get("maxLeverage") and lev and lev < int(prev["maxLeverage"]):
            out.append(f"{c} の最大レバレッジが {prev['maxLeverage']}x → {lev}x に下がりました（次の変更時に必要証拠金が増えます）")
        if cap and not prev.get("capped"):
            out.append(f"{c} が建玉上限に達しています。建玉を増やす注文は拒否されます")
        new[c] = {"maxLeverage": lev, "isDelisted": dl, "capped": cap}
    return out, new


class VenueWatch:
    def __init__(self, live, state_path: Path | None = None):
        self.live = live
        say = lambda text: self.live.emit("alert", text, once=True)   # noqa: E731
        self.incident = Incident(say, "取引所の変更の監視", "API ウォレットの期限・上場廃止・建玉上限の確認が止まっています",
                                 grace_s=3000, settle_s=0)
        self.beat = Incident(say, "注文の自動取消タイマーの更新", "この PC が止まったときの保険です。更新できないと、設定時間後に"
                             "未約定の注文が取り消されます（建玉とは無関係）")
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
            await self.live.emit("alert", f"🛡 取引所の変更: {m}")

    async def heartbeat(self) -> None:
        """Dead man's switch: cancel resting orders `schedule_cancel_seconds` after the last heartbeat."""
        c = self.live.client
        if self.schedule_cancel_s <= 0 or c is None or not getattr(self.live, "enabled", False):
            return
        t = int((time.time() + max(self.schedule_cancel_s, 5)) * 1000)
        try:
            await asyncio.to_thread(c.ex.schedule_cancel, t)
        except Exception as e:  # noqa: BLE001
            await self.beat.fail(e)
        else:
            await self.beat.ok()

    async def run(self) -> None:
        last = 0.0
        while True:
            try:
                if self.live._connect():
                    await self.heartbeat()
                    if time.time() - last >= 3600:
                        last = time.time()
                        await self.check()
                        await self.incident.ok()
            except Exception as e:  # noqa: BLE001
                await self.incident.fail(e)
            await asyncio.sleep(60)
