"""Fast lane (2026-12-15, human decision; spec wiki/methods/fast_lane.md): trade a confirmed, structurally explained
event live at a small size under a lane-wide loss budget, before the strategy gate and paper floors.

Why: the main line proves an edge before money goes in (147 hypotheses -> 1 confirmation -> 0 gate passes). The fast
lane bounds what it costs to learn instead: a fixed dollar budget for the whole lane, a small fixed notional per trade,
a human approval per bot. The main line (forward ledger, confirmations, gate) is unchanged and never reads fast-lane
results; they count as main-line evidence only through the pre-registered rule in `evidence()` (a Discord question to
the human, never an automatic promotion).

Flow (ops service, every `step_seconds`):
  1. events of mode-`fast` bots from state/signals/_events.json (the worker detects them; numbers only) become
     `pending` trades with entry_due = the first HH:`entry_minute` >= burst + `entry_wait_minutes` (the confirmed
     hypothesis' hourly entry, so the live trade is the object that was confirmed).
  2. at entry_due: approval (scanner fingerprint + bot + lane limits as approved on Discord), LIVE_ENABLED, kill switch,
     lane budget, max_open, one trade per coin. Entry = IOC (mid +- max_slippage) of `notional_usd` in the event's
     direction, then the BTC hedge leg of the same notional the other way (the confirmed return is coin minus BTC);
     if the hedge fails the coin leg is closed at once. A reduce-only catastrophe stop sits on the exchange at
     `catastrophe_stop_pct` (only against ruin: a normal stop would change the confirmed pay-off).
  3. at exit_due (entry + horizon): both legs closed IOC reduce-only, stop cancelled. A leg that vanished from the
     account (stop hit, kill switch flatten) is booked from our fills, and the other leg is closed.
  4. P&L = both legs, taker fees, funding actually settled. Lane budget: realised + unrealised <= -loss_budget_usd
     -> every fast position closed, every fast bot stopped (`fast_stop`); trading again needs a larger budget in
     config/risk_limits.yaml (human-only) and a new approval.
  5. bot stop: the forward ledger's `hyp:<hypothesis>@<horizon>m` turns significantly against the trade
     (e >= `stop_e` on the losing side), or the lane's own sequential test does.
The hourly LiveRuntime treats fast-lane positions and stops as someone else's (`LiveRuntime.fast`).
Ledger: secrets/runtime/fast_lane.sqlite; summary: state/fast_lane_summary.json (`botterter fastlane`).
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import sqlite3
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import yaml

from ..config import PROJECT_ROOT, Settings
from .alerts import Incident, clean_text, explain, is_transient
from .events import _slip, event_bots, read_events, scanner_fingerprint
from .protected import FAST_PREFIX, RUNTIME_DIR, fast_approvals, record_approval

log = logging.getLogger(__name__)
MIN = 60_000
HOUR = 3_600_000
SUMMARY_PATH = PROJECT_ROOT / "state" / "fast_lane_summary.json"

SCHEMA = """
create table if not exists trades (
  id text primary key, bot text, symbol text, direction integer, horizon_min integer, event_ts integer,
  burst_ts integer, entry_due integer, status text, note text, fp text, cost_model_bps real, metrics_json text,
  notional real, qty real, entry_ts integer, entry_px real, entry_mid real,
  hedge_qty real, hedge_entry_px real, hedge_entry_mid real, stop_oid integer,
  exit_due integer, exit_ts integer, exit_px real, exit_mid real, hedge_exit_px real, hedge_exit_mid real,
  fees real default 0, funding real default 0, pnl_usd real, net_bps real);
create table if not exists meta (k text primary key, v text);
"""
HEDGE = "BTC"


@dataclass
class FastLimits:
    enabled: bool = False
    loss_budget_usd: float = 0.0
    notional_usd: float = 15.0
    max_open: int = 3
    catastrophe_stop_pct: float = 40.0
    max_entry_delay_minutes: float = 60.0
    entry_wait_minutes: float = 15.0
    entry_minute: int = 11
    hedge_btc: bool = True
    stop_e: float = 20.0                 # e-value at which a bot stops (forward ledger or the lane's own test)
    promote_e: float = 20.0              # sec. 6: ask the human about pilot size at e >= this ...
    promote_min_closed: int = 30         # ... after at least this many closed trades ...
    promote_max_cost_ratio: float = 1.5  # ... with median realised cost <= this x the ledger's cost model

    @classmethod
    def load(cls, path: Path | None = None) -> FastLimits:
        d = yaml.safe_load((path or PROJECT_ROOT / "config" / "risk_limits.yaml").read_text(encoding="utf-8")) or {}
        f = d.get("fast_lane") or {}
        out = cls()
        for k, v in f.items():
            if hasattr(out, k):
                cur = getattr(out, k)
                setattr(out, k, type(cur)(v) if not isinstance(cur, bool) else bool(v))
        out.enabled = bool(f.get("enabled")) and out.loss_budget_usd > 0
        return out


def entry_due(burst_ms: int, wait_min: float, minute: int) -> int:
    """First HH:`minute` at or after burst + wait (the hypothesis' hourly entry)."""
    t = int(burst_ms + wait_min * MIN)
    h = t // HOUR * HOUR + minute * MIN
    return h if h >= t else h + HOUR


def burst_ts(e: dict) -> int:
    ago = (e.get("metrics") or {}).get("minutes_ago")
    return int(e["ts"] - ago * MIN) if isinstance(ago, (int, float)) and 0 <= ago <= 24 * 60 else int(e["ts"])


def approval_params(bot: dict, limits: FastLimits) -> dict:
    """What an approval pins besides the scanner fingerprint: the bot and the lane limits."""
    return {"bot": dict(sorted(bot.items())), "limits": asdict(limits)}


def evidence(net_bps: list[float]) -> tuple[float, float]:
    """(e for net > 0, e for net < 0) over closed trades in order: the ledger's e-process (estats.evidence_path,
    data-driven scale, upward clipping) on realised net bps with cost 0 (costs are already in the net)."""
    from ..discovery.estats import evidence_path

    if not net_bps:
        return 1.0, 1.0
    f, d, _ = evidence_path(net_bps, 0.0, None)
    return float(f[-1]), float(d[-1])


class FastLane:
    def __init__(self, settings: Settings, events: asyncio.Queue | None, live, db_path: Path | None = None,
                 limits_path: Path | None = None, sig_dir: Path | None = None, approvals_path: Path | None = None,
                 ledger_check=None, step_seconds: float = 30.0):
        self.s = settings
        self.events = events
        self.live = live                       # LiveRuntime: client, connection, order helpers, kill switch, lock
        live.fast = self
        self.limits_path = limits_path
        self.sig_dir = sig_dir
        self.approvals_path = approvals_path
        self.ledger_check = ledger_check       # (hypothesis, horizon) -> (e_follow, e_fade) | None; None = real ledger
        self.step_seconds = step_seconds
        say = lambda text: self.emit("alert", text, once=True)   # noqa: E731
        self.incident = Incident(say, "高速レーンの売買処理",
                                 "新規の建玉と満期の決済が遅れます（取引所側のストップは有効）", grace_s=900)
        self.hourly_incident = Incident(say, "高速レーンの停止ルールの確認（1時間ごと）",
                                        "成績が悪い bot の自動停止が遅れます", grace_s=3000, settle_s=0)
        path = db_path or (RUNTIME_DIR / "fast_lane.sqlite")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.commit()

    # ---- small helpers ----------------------------------------------------------------------------------------
    def limits(self) -> FastLimits:
        try:
            return FastLimits.load(self.limits_path)
        except Exception as e:                  # unreadable limits = no new trades
            log.warning("fast lane limits unreadable: %s", e)
            return FastLimits()

    def bots(self) -> dict[str, dict]:
        return event_bots(self.s, "fast")

    def meta(self, k: str, default=None):
        r = self.db.execute("select v from meta where k = ?", (k,)).fetchone()
        return json.loads(r[0]) if r else default

    def set_meta(self, k: str, v) -> None:
        self.db.execute("insert or replace into meta (k, v) values (?, ?)", (k, json.dumps(v)))
        self.db.commit()

    async def emit(self, kind: str, text: str, **extra) -> None:
        log.info("[%s] %s", kind, text)
        if self.events is not None:
            await self.events.put({"kind": kind, "text": text, **extra})

    def open_trades(self) -> list[sqlite3.Row]:
        return self.db.execute("select * from trades where status = 'open'").fetchall()

    def open_positions(self) -> dict[str, float]:
        """coin -> signed size the fast lane holds (both legs). LiveRuntime subtracts it from the account."""
        out: dict[str, float] = {}
        for t in self.open_trades():
            out[t["symbol"]] = out.get(t["symbol"], 0.0) + (t["qty"] or 0.0)
            if t["hedge_qty"]:
                out[HEDGE] = out.get(HEDGE, 0.0) + t["hedge_qty"]
        return {c: q for c, q in out.items() if q != 0}

    def stop_oids(self) -> set[int]:
        return {int(t["stop_oid"]) for t in self.open_trades() if t["stop_oid"] is not None}

    def approval_problem(self, name: str, bot: dict, limits: FastLimits, event_fp: str | None) -> str | None:
        """None if this bot may open a trade for an event stamped event_fp, else why not."""
        a = fast_approvals(self.approvals_path).get(name)
        if a is None:
            return "not approved"
        cur = scanner_fingerprint(bot["scanner"])
        if a.get("code_hash") != cur:
            return f"scanner code/config changed since approval ({a.get('code_hash')} -> {cur})"
        if event_fp != cur:
            return f"event fingerprint {event_fp} != approved {cur} (worker ran other code/config)"
        if a.get("params") != json.loads(json.dumps(approval_params(bot, limits))):
            return "bot or lane limits changed since approval"
        return None

    def pnl(self, mids: dict[str, float] | None = None) -> tuple[float, float]:
        """(realised P&L of closed trades, unrealised P&L of open ones incl. fees and funding so far), USD."""
        realised = self.db.execute("select coalesce(sum(pnl_usd), 0) from trades where status = 'closed'").fetchone()[0]
        unreal = 0.0
        for t in self.open_trades():
            m, mb = (mids or {}).get(t["symbol"]), (mids or {}).get(HEDGE)
            leg = t["qty"] * (m - t["entry_px"]) if m else 0.0
            hedge = t["hedge_qty"] * (mb - t["hedge_entry_px"]) if (t["hedge_qty"] and mb) else 0.0
            unreal += leg + hedge - (t["fees"] or 0.0) + (t["funding"] or 0.0)
        return float(realised), float(unreal)

    def budget_left(self, limits: FastLimits, mids: dict | None = None) -> float:
        r, u = self.pnl(mids)
        return limits.loss_budget_usd + r + u

    # ---- events -> pending --------------------------------------------------------------------------------------
    def ingest(self, now: int, limits: FastLimits) -> int:
        bots = self.bots()
        seen = {r[0] for r in self.db.execute("select id from trades")}
        n = 0
        for e in read_events(now, self.sig_dir):
            if e["bot"] not in bots or e["id"] in seen:
                continue
            b = burst_ts(e)
            self.db.execute(
                "insert into trades (id, bot, symbol, direction, horizon_min, event_ts, burst_ts, entry_due, status, fp, "
                "cost_model_bps, metrics_json) values (?,?,?,?,?,?,?,?, 'pending', ?,?,?)",
                (e["id"], e["bot"], e["symbol"], e["direction"], e["horizon_min"], e["ts"], b,
                 entry_due(b, limits.entry_wait_minutes, limits.entry_minute), e.get("fp"), e.get("cost_model_bps"),
                 json.dumps(e.get("metrics") or {})))
            n += 1
        self.db.commit()
        return n

    def _skip(self, t, why: str) -> None:
        self.db.execute("update trades set status = 'skipped', note = ? where id = ?", (why[:300], t["id"]))
        self.db.commit()

    # ---- the loop ----------------------------------------------------------------------------------------------
    async def step(self, now_ms: int | None = None) -> None:
        now = int(now_ms or time.time() * 1000)
        limits = self.limits()
        self.ingest(now, limits)
        pending = self.db.execute("select * from trades where status = 'pending' and entry_due <= ?", (now,)).fetchall()
        if not pending and not self.open_trades():
            return
        if not self.live._connect():
            for t in pending:
                self._skip(t, "LIVE_ENABLED off")
            if self.open_trades():
                await self._alert_once("fast_live_off", "⚠ 高速レーン: LIVE_ENABLED がオフですが建玉が残っています"
                                                        "（オンに戻すか手で決済するまで残ります）")
            return
        async with self.live._lock:
            await self._book_funding()
            await self._manage_open(now)
            await self._check_budget(limits)
            for t in pending:
                await self._enter(t, now, limits)
        self.write_summary(limits)

    async def _alert_once(self, key: str, text: str, every_s: float = 6 * 3600) -> None:
        seen = self.meta("alerted", {})
        if time.time() - float(seen.get(key, 0)) >= every_s:
            seen[key] = time.time()
            self.set_meta("alerted", seen)
            await self.emit("alert", text, once=True)

    async def _enter(self, t, now: int, limits: FastLimits) -> None:
        from .live import PlannedOrder, round_size, round_size_up, valid_px, limit_price

        bot = self.bots().get(t["bot"])
        why = None
        if bot is None:
            why = "bot no longer configured as fast"
        elif now - t["entry_due"] > limits.max_entry_delay_minutes * MIN:
            why = "late"
        elif not limits.enabled:
            why = "fast lane disabled (risk_limits.yaml)"
        elif self.live.kill.engaged or self.live.risk.lost:
            why = "kill switch"
        else:
            why = self.approval_problem(t["bot"], bot, limits, t["fp"])
        if why is None and len(self.open_trades()) >= limits.max_open:
            why = "max open"
        if why is None and any(o["symbol"] == t["symbol"] for o in self.open_trades()):
            why = "already open on this coin"
        if why is not None:
            return self._skip(t, why)
        client = self.live.client
        mids = await asyncio.to_thread(client.mids)
        szd = client.sz_decimals()
        c = t["symbol"]
        if c not in mids or c not in szd or (limits.hedge_btc and (HEDGE not in mids or HEDGE not in szd)):
            return self._skip(t, "not tradable on this network")
        if self.budget_left(limits, mids) <= 0:
            return self._skip(t, "lane loss budget spent")
        min_usd = self.live.risk.limits.min_order_usd * (1 + self.live.max_slippage + 0.005)
        qty = round_size(t["direction"] * limits.notional_usd / mids[c], szd[c])
        if abs(qty) * mids[c] < min_usd:
            qty = round_size_up(math.copysign(min_usd, t["direction"]) / mids[c], szd[c])
        r = await self.live._ioc(PlannedOrder(c, qty, False), mids, szd)
        if not r.filled:
            return self._skip(t, f"entry not filled: {r.error or 'no fill'}")
        fee_rate = self.live.fee_rate
        px = r.avg_px or mids[c]
        fees = abs(r.filled) * px * fee_rate
        hq = hpx = None
        if limits.hedge_btc and c != HEDGE:
            hq = round(-r.filled * px / mids[HEDGE], szd[HEDGE])          # nearest step: same notional
            if abs(hq) * mids[HEDGE] < min_usd:
                hq = round_size_up(math.copysign(min_usd, -r.filled) / mids[HEDGE], szd[HEDGE])
            h = await self.live._ioc(PlannedOrder(HEDGE, hq, False), mids, szd)
            if not h.filled:
                back = await self.live._ioc(PlannedOrder(c, -r.filled, True), mids, szd)
                bpx = back.avg_px or mids[c]
                loss = r.filled * (bpx - px) - fees - abs(back.filled) * bpx * fee_rate
                self.db.execute("update trades set status = 'closed', note = ?, notional = ?, qty = ?, entry_ts = ?, "
                                "entry_px = ?, entry_mid = ?, exit_ts = ?, exit_px = ?, exit_mid = ?, fees = ?, pnl_usd = ?, "
                                "net_bps = null where id = ?",
                                (f"hedge failed ({h.error}); coin leg closed", abs(r.filled) * px, r.filled, now, px,
                                 mids[c], now, bpx, mids[c], fees + abs(back.filled) * bpx * fee_rate, loss, t["id"]))
                self.db.commit()
                closed = abs(back.filled + r.filled) < 1e-9
                await self.emit("alert", f"{'⚠' if closed else '🛑'} 高速レーン `{t['bot']}` {c}: BTC ヘッジに失敗したため"
                                         f"建玉を閉じました（{loss:+.2f} USD、{clean_text(h.error)}）"
                                         + ("" if closed else "。**閉じきれていません。口座を確認してください**"))
                return
            hq, hpx = h.filled, h.avg_px or mids[HEDGE]
            fees += abs(hq) * hpx * fee_rate
        oid = None
        if limits.catastrophe_stop_pct > 0 and hasattr(client, "stop"):
            k = limits.catastrophe_stop_pct / 100
            trig = valid_px(px * (1 + k) if r.filled < 0 else px * (1 - k), szd[c])
            lim = limit_price(trig, r.filled < 0, self.live.max_slippage, szd[c])
            try:
                s = await asyncio.to_thread(client.stop, c, -r.filled, trig, lim)
                oid = s.oid
                if s.error:
                    await self.emit("alert", f"🛑 高速レーン {c}: 取引所側の破綻防止ストップを置けませんでした: {clean_text(s.error)}")
            except Exception as e:
                await self.emit("alert", f"🛑 高速レーン {c}: 取引所側の破綻防止ストップを置けませんでした: {explain(e)}")
        self.db.execute("update trades set status = 'open', notional = ?, qty = ?, entry_ts = ?, entry_px = ?, "
                        "entry_mid = ?, hedge_qty = ?, hedge_entry_px = ?, hedge_entry_mid = ?, stop_oid = ?, "
                        "exit_due = ?, fees = ? where id = ?",
                        (abs(r.filled) * px, r.filled, now, px, mids[c], hq, hpx, mids.get(HEDGE), oid,
                         now + t["horizon_min"] * MIN, fees, t["id"]))
        self.db.commit()
        side = "ショート" if r.filled < 0 else "ロング"
        await self.emit("paper", f"⚡ 高速レーン `{t['bot']}`：{c} を {side}（${abs(r.filled) * px:,.2f} @ {px:g}"
                                 + (f"、BTC ヘッジ {hq:+g}" if hq else "") + f"）。{t['horizon_min'] // 60}時間後に決済。"
                                 f"レーン予算の残り ${self.budget_left(limits, mids):,.2f}")

    async def _manage_open(self, now: int) -> None:
        """Close what is due; book legs that vanished from the account (stop hit, kill-switch flatten)."""
        opened = self.open_trades()
        if not opened:
            return
        client = self.live.client
        acct = await asyncio.to_thread(client.account)
        mids = await asyncio.to_thread(client.mids)
        szd = client.sz_decimals()
        others = {r[0]: r[1] for r in self.live.ledger.db.execute(
            "select symbol, sum(qty) from positions group by symbol")}
        for t in opened:
            mine = sum(o["qty"] for o in opened if o["symbol"] == t["symbol"])
            left = acct.positions.get(t["symbol"], 0.0) - others.get(t["symbol"], 0.0)
            gone = left * math.copysign(1, t["qty"]) < 0.5 * abs(mine)
            if gone or now >= t["exit_due"] or self.live.kill.engaged:
                await self._close(t, mids, szd, now, coin_gone=gone)

    async def _fill_px(self, coin: str, sign: float, since_ms: int) -> float | None:
        """Average price of our fills on coin with this sign since since_ms (a stop or a flatten closed the leg)."""
        if not hasattr(self.live.client, "fills_since"):
            return None
        try:
            fills = await asyncio.to_thread(self.live.client.fills_since, since_ms)
        except Exception:
            return None
        f = [x for x in fills if x["coin"] == coin and x["sz"] * sign > 0]
        q = sum(abs(x["sz"]) for x in f)
        return sum(abs(x["sz"]) * x["px"] for x in f) / q if q else None

    async def _close(self, t, mids: dict, szd: dict, now: int, coin_gone: bool = False) -> None:
        from .live import PlannedOrder

        fee_rate = self.live.fee_rate
        c = t["symbol"]
        fees = t["fees"] or 0.0
        notes = []
        if coin_gone:
            px = await self._fill_px(c, -t["qty"], t["entry_ts"]) or mids.get(c, t["entry_px"])
            fees += abs(t["qty"]) * px * fee_rate
            notes.append("coin leg closed outside the lane (stop or kill switch)")
        else:
            r = await self.live._ioc(PlannedOrder(c, -t["qty"], True), mids, szd)
            if abs(r.filled) < 0.5 * abs(t["qty"]):
                await self._alert_once(f"fast_close:{t['id']}", f"⚠ 高速レーン: {c} を決済できませんでした"
                                                               f"（{r.error or '約定なし'}）。自動で再試行します")
                return
            px = r.avg_px or mids[c]
            fees += abs(r.filled) * px * fee_rate
        hpx = None
        if t["hedge_qty"]:
            r = await self.live._ioc(PlannedOrder(HEDGE, -t["hedge_qty"], True), mids, szd)
            if r.filled:
                hpx = r.avg_px or mids[HEDGE]
                fees += abs(r.filled) * hpx * fee_rate
            else:
                hpx = await self._fill_px(HEDGE, -t["hedge_qty"], t["entry_ts"]) or mids.get(HEDGE)
                notes.append(f"hedge close: {r.error or 'no fill'} (booked at mid)")
        if t["stop_oid"] is not None and not coin_gone and hasattr(self.live.client, "cancel"):
            try:
                await asyncio.to_thread(self.live.client.cancel, c, int(t["stop_oid"]))
            except Exception as e:
                log.info("fast lane: cancel stop %s %s: %s", c, t["stop_oid"], e)
        pnl = t["qty"] * (px - t["entry_px"]) + ((t["hedge_qty"] or 0.0) * ((hpx or 0) - (t["hedge_entry_px"] or 0))
                                                 if t["hedge_qty"] else 0.0) - fees + (t["funding"] or 0.0)
        net = 1e4 * pnl / t["notional"] if t["notional"] else None
        if self.live.kill.engaged and now < t["exit_due"] and not coin_gone:
            notes.append("kill switch")
        self.db.execute("update trades set status = 'closed', exit_ts = ?, exit_px = ?, exit_mid = ?, hedge_exit_px = ?, "
                        "hedge_exit_mid = ?, fees = ?, pnl_usd = ?, net_bps = ?, note = ? where id = ?",
                        (now, px, mids.get(c), hpx, mids.get(HEDGE), fees, pnl, net, "; ".join(notes) or None, t["id"]))
        self.db.commit()
        r_all, _ = self.pnl()
        await self.emit("paper", f"⚡ 高速レーン `{t['bot']}`：{c} を決済 {pnl:+.2f} USD（{net:+.0f} bps、手数料・"
                                 f"funding・BTC ヘッジ込み）" + (f"［{'; '.join(notes)}］" if notes else "")
                                 + f"。レーン累計 {r_all:+.2f} USD")

    async def _book_funding(self) -> None:
        """Funding settled on fast-lane legs since the last call, from the exchange's history (pro rata on the
        account position it was charged on, as LiveRuntime.book_funding does for strategy books)."""
        client = self.live.client
        if not hasattr(client, "funding_since"):
            return
        opened = self.open_trades()
        now = int(time.time() * 1000)
        start = self.meta("funding_ms")
        if start is None or not opened:
            self.set_meta("funding_ms", now)
            return
        if now - int(start) < HOUR:
            return
        try:
            rows = await asyncio.to_thread(client.funding_since, int(start))
        except Exception as e:
            log.warning("fast lane funding history unavailable: %s", e)
            return
        for ts, coin, usdc, szi in rows:
            if szi == 0 or ts < int(start):
                continue
            per_unit = usdc / szi                    # USDC received per unit of signed position
            for t in opened:
                if t["entry_ts"] and ts >= t["entry_ts"]:
                    q = t["qty"] if coin == t["symbol"] else (t["hedge_qty"] or 0.0) if coin == HEDGE else 0.0
                    if q:
                        self.db.execute("update trades set funding = coalesce(funding, 0) + ? where id = ?",
                                        (per_unit * q, t["id"]))
        self.set_meta("funding_ms", max([now] + [r[0] + 1 for r in rows]))

    async def _check_budget(self, limits: FastLimits) -> None:
        if not self.open_trades() or limits.loss_budget_usd <= 0:
            return
        mids = await asyncio.to_thread(self.live.client.mids)
        left = self.budget_left(limits, mids)
        if left > 0:
            return
        szd = self.live.client.sz_decimals()
        now = int(time.time() * 1000)
        for t in self.open_trades():
            await self._close(t, mids, szd, now)
        for name in self.bots():
            if name in fast_approvals(self.approvals_path):
                record_approval(FAST_PREFIX + name, "fast_stop", 0, params={"reason": "lane loss budget spent"})
        await self.emit("alert", f"🛑 高速レーン：損失予算 ${limits.loss_budget_usd:,.2f} に達したため、全建玉を決済して"
                                 "全 bot を停止しました。続けるには config/risk_limits.yaml の fast_lane.loss_budget_usd を"
                                 "上げてから Discord で再承認してください。")

    # ---- hourly: approvals, stop rules, evidence ---------------------------------------------------------------
    def _ledger_e(self, hypothesis: str, horizon: int) -> tuple[float, float] | None:
        if self.ledger_check is not None:
            return self.ledger_check(hypothesis, horizon)
        from ..discovery.ledger import SignalLedger

        led = SignalLedger()
        try:
            res = led.evaluate()
        finally:
            led.close()
        key = f"hyp:{hypothesis}@{horizon}m"
        h = next((x for x in res.hypotheses if x.key == key), None)
        return (h.e_follow, h.e_fade) if h else None

    async def hourly(self) -> None:
        limits = self.limits()
        approved = fast_approvals(self.approvals_path)
        requested = self.meta("requested", {})
        for name, bot in self.bots().items():
            fp = scanner_fingerprint(bot["scanner"])
            if name not in approved and limits.enabled and fp and self.budget_left(limits) > 0:
                key = f"{fp}|{json.dumps(approval_params(bot, limits), sort_keys=True)}"
                if requested.get(name) != key:
                    requested[name] = key
                    self.set_meta("requested", requested)
                    await self.emit("fast", self.approval_text(name, bot, limits), strategy=name)
                continue
            if name not in approved:
                continue
            # stop rules: the forward ledger or the lane's own sequential test against the trade's side
            closed = [r["net_bps"] for r in self.db.execute(
                "select net_bps from trades where bot = ? and status = 'closed' and net_bps is not null "
                "order by exit_ts", (name,))]
            e_for, e_against = evidence(closed)
            why = None
            if e_against >= limits.stop_e:
                why = f"lane's own test: realised net is significantly negative (e {e_against:.1f} over {len(closed)} trades)"
            elif bot.get("hypothesis"):
                try:
                    ev = await asyncio.to_thread(self._ledger_e, bot["hypothesis"], bot["horizon_min"])
                except Exception:
                    log.exception("fast lane: forward ledger unavailable")
                    ev = None
                # bot side fade = against the scanner direction; the hypothesis' events already carry the trade
                # direction (follow = the trade), so the losing side is always e_fade
                if ev is not None and ev[1] >= limits.stop_e:
                    why = (f"forward ledger hyp:{bot['hypothesis']}@{bot['horizon_min']}m is significantly against "
                           f"the trade (e {ev[1]:.1f})")
            if why:
                record_approval(FAST_PREFIX + name, "fast_stop", 0, params={"reason": why})
                await self.emit("alert", f"🛑 高速レーン `{name}` を停止しました（新規なし、建玉は満期まで）：{why}")
                continue
            costs = [c for c in self._cost_ratios(name) if c is not None]
            med = sorted(costs)[len(costs) // 2] if costs else None
            asked = self.meta("promote_asked", [])
            if (len(closed) >= limits.promote_min_closed and e_for >= limits.promote_e and med is not None
                    and med <= limits.promote_max_cost_ratio and name not in asked):
                self.set_meta("promote_asked", asked + [name])
                await self.emit("alert", f"📈 高速レーン `{name}` が事前登録の基準を満たしました：決済 {len(closed)}件、"
                                         f"e {e_for:.1f}（基準 {limits.promote_e:g}）、実コスト/モデル中央値 {med:.2f}。"
                                         "本線の pilot 規模（リスク予算の25%）に上げるかは人間の判断です："
                                         "config/risk_limits.yaml の fast_lane.notional_usd / loss_budget_usd を変更して"
                                         "再承認してください（gate の合格扱いにはなりません）。")
        self.write_summary(limits)

    def _cost_ratios(self, name: str) -> list[float | None]:
        out = []
        for t in self.db.execute("select * from trades where bot = ? and status = 'closed' and exit_px is not null",
                                 (name,)):
            if not t["cost_model_bps"] or not t["notional"]:
                out.append(None)
                continue
            coin_fees = self.live.fee_rate * 2 * 1e4
            real = coin_fees + _slip(t["qty"], t["entry_px"], t["entry_mid"]) + _slip(-t["qty"], t["exit_px"],
                                                                                      t["exit_mid"])
            out.append(real / t["cost_model_bps"] if math.isfinite(real) else None)
        return out

    def approval_text(self, name: str, bot: dict, limits: FastLimits) -> str:
        hyp = bot.get("hypothesis") or "—"
        worst = limits.notional_usd * limits.catastrophe_stop_pct / 100
        return (f"⚡ **高速レーンの承認依頼：`{name}`**\n"
                f"・仮説: `{hyp}`（{bot['scanner']} のイベントで {bot['horizon_min'] // 60}時間 "
                f"{'逆張り' if bot['side'] == 'fade' else '順張り'}、BTC で同額ヘッジ）\n"
                f"・エントリー: 急騰から {limits.entry_wait_minutes:g}分以上後の最初の HH:{limits.entry_minute:02d}"
                f"（確認された仮説と同じ）、遅れが {limits.max_entry_delay_minutes:g}分を超えたら見送り\n"
                f"・1件 ${limits.notional_usd:g}、同時に最大 {limits.max_open}件、取引所側の破綻防止 stop "
                f"+{limits.catastrophe_stop_pct:g}%（1件の最悪損失は概ね ${worst:,.2f} + 手数料）\n"
                f"・レーン全体の損失予算 ${limits.loss_budget_usd:,.2f}（残り ${self.budget_left(limits):,.2f}）。"
                f"到達で全決済・全停止\n"
                f"・停止: フォワード台帳 `hyp:{hyp}` かレーン自身の検定で e ≥ {limits.stop_e:g}（取引に不利な側）\n"
                f"・本線への格上げの問い合わせ: 決済 {limits.promote_min_closed}件以上・e ≥ {limits.promote_e:g}・"
                f"実コスト/モデル ≤ {limits.promote_max_cost_ratio:g}\n"
                f"承認は scanner のコードと設定（{scanner_fingerprint(bot['scanner'])}）、bot 設定、レーンの上限に"
                f"固定されます。どれかが変わると新規エントリーは止まり、再承認を求めます。")

    def summary(self, limits: FastLimits | None = None) -> dict:
        limits = limits or self.limits()
        rows = self.db.execute("select * from trades order by event_ts").fetchall()
        r, u = self.pnl()
        approved = fast_approvals(self.approvals_path)
        bots = {}
        for name in self.bots():
            closed = [t["net_bps"] for t in rows if t["bot"] == name and t["status"] == "closed"
                      and t["net_bps"] is not None]
            e_for, e_against = evidence(closed)
            costs = [c for c in self._cost_ratios(name) if c is not None]
            bots[name] = {"approved": name in approved,
                          "pending": sum(1 for t in rows if t["bot"] == name and t["status"] == "pending"),
                          "open": sum(1 for t in rows if t["bot"] == name and t["status"] == "open"),
                          "closed": len(closed),
                          "skipped": sum(1 for t in rows if t["bot"] == name and t["status"] == "skipped"),
                          "mean_net_bps": round(sum(closed) / len(closed), 1) if closed else None,
                          "e_for": round(e_for, 3), "e_against": round(e_against, 3),
                          "median_cost_ratio": round(sorted(costs)[len(costs) // 2], 2) if costs else None}
        return {"updated": int(time.time() * 1000), "enabled": limits.enabled,
                "loss_budget_usd": limits.loss_budget_usd, "realised_usd": round(r, 2),
                "unrealised_usd_at_entry_px": round(u, 2), "budget_left_usd": round(limits.loss_budget_usd + r + u, 2),
                "bots": bots,
                "recent": [{k: t[k] for k in ("id", "status", "note", "net_bps", "pnl_usd", "entry_ts", "exit_ts")}
                           for t in rows[-15:]]}

    def write_summary(self, limits: FastLimits | None = None) -> None:
        try:
            SUMMARY_PATH.write_text(json.dumps(self.summary(limits), indent=1, ensure_ascii=False), encoding="utf-8")
        except Exception:
            log.exception("fast lane summary failed")

    async def run(self) -> None:
        last_hour = 0.0
        while True:
            try:
                await self.step()
                await self.incident.ok()
            except Exception as e:
                # an outage the guard already posted is the same fault: do not tell it twice
                if is_transient(e) and self.live.api.posted_at is not None:
                    log.warning("fast lane step failed (HL API outage): %s", explain(e))
                else:
                    await self.incident.fail(e)
            if time.time() - last_hour >= 3600:         # on its own: a failing step does not hold up the stop rules
                last_hour = time.time()
                try:
                    await self.hourly()
                    await self.hourly_incident.ok()
                except Exception as e:
                    await self.hourly_incident.fail(e)
            await asyncio.sleep(self.step_seconds)
