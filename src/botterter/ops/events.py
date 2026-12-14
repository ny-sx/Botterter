"""Event runtime, phase 3a (2026-12-12): trade scanner events minutes after they fire, in PAPER.

The hourly runtime acts up to an hour late, so minute-scale effects (TWAP pressure, liquidation overshoots) are gone
by HH:11. The forward ledger measures each scanner hit from the 15-minute scan + `entry_delay_seconds` (60 s); this
runtime trades the same thing: the same scanners on the same 15-minute grid, entry within about a minute, exit after
the bot's horizon, taker (IOC) on both sides as the ledger's cost model assumes.

  signal worker (low privilege, as for strategies): every 15 min at minute `events.scan_minute_offset` (mod 15, the
      grid of the botterter-scan task) runs the scanners that enabled event bots use, applies the ledger's refractory
      window per (scanner, symbol, direction), and writes state/signals/_events.json (numbers only). Only the worker
      account can write state/signals/.
  ops service: EventPaper reads that file every few seconds and simulates each event against the REAL HL book:
      entry = market order of `notional_usd` walked through the visible levels, exit the same way after the horizon,
      taker fee both sides, at most `max_concurrent` open per bot, events older than `entry_max_delay_seconds`
      skipped. Ledger: secrets/runtime/event_paper.sqlite; summary state/event_paper_summary.json; `botterter events`.

Bots (config/settings.yaml `events.bots`, human-owned): {name: {scanner, horizon_min, side: follow|fade, mode}}.
mode `paper` is the only mode in phase 3a. Live trading (phase 3b) will need: the bot's (scanner, horizon, side)
promoted by the forward ledger, a human pilot approval on Discord, LIVE_ENABLED, the loss budget and the kill switch;
none of that exists yet, so a bot with any other mode is ignored.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import sqlite3
import threading
import time
from pathlib import Path

from ..config import PROJECT_ROOT, Settings

log = logging.getLogger(__name__)
MIN = 60_000
HOUR = 3_600_000
DAY = 86_400_000
EVENTS_NAME = "_events.json"
STATE_NAME = "_events_state.json"
KEEP_MS = DAY
MAX_HORIZON_MIN = 10_080
DEFAULTS = {"scan_minute_offset": 7, "entry_max_delay_seconds": 120, "notional_usd": 15.0, "max_concurrent": 3,
            "poll_seconds": 5, "live_requirements": {"min_closed": 30, "max_cost_ratio": 1.5}}
MAX_METRICS = 20


def _numeric_metrics(m: dict | None) -> dict[str, float]:
    """Finite numbers only (no addresses or text), at most MAX_METRICS keys."""
    out = {}
    for k, v in (m or {}).items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(float(v)):
            continue
        if isinstance(k, str) and len(k) <= 40:
            out[k] = float(v)
        if len(out) >= MAX_METRICS:
            break
    return out


def model_costs(data_dir: Path, symbols: set[str], now_ms: int) -> dict[str, float]:
    """The forward ledger's round-trip cost model (taker fee + volume-tier slippage, gate.yaml) at now."""
    import duckdb

    from ..data.query import range_sql
    from ..discovery.ledger import load_costs, round_trip_cost_bps

    if not symbols:
        return {}
    fee, tiers, default = load_costs()
    src = range_sql(data_dir, "market_ctx", now_ms - 2 * HOUR, now_ms, "hyperliquid")
    vols: dict[str, float] = {}
    if src is not None:
        syms = ", ".join("'" + s.replace("'", "''") + "'" for s in sorted(symbols))
        con = duckdb.connect()
        try:
            for sym, v in con.execute(f"select symbol, arg_max(day_volume_usd, ts) from {src} t "
                                      f"where symbol in ({syms}) group by 1").fetchall():
                vols[sym] = v
        finally:
            con.close()
    return {s: float(round_trip_cost_bps(vols.get(s), fee, tiers, default)) for s in symbols}


def config(settings: Settings) -> dict:
    return {**DEFAULTS, **(settings.get("events", {}) or {})}


def event_bots(settings: Settings, mode: str = "paper") -> dict[str, dict]:
    """Valid bots of the given mode: {name: {scanner, horizon_min, side, mode}}."""
    out = {}
    for name, b in ((config(settings).get("bots") or {}).items()):
        b = b or {}
        try:
            h = int(b.get("horizon_min"))
        except (TypeError, ValueError):
            continue
        if (b.get("mode", "paper") == mode and isinstance(b.get("scanner"), str) and b.get("side") in ("follow", "fade")
                and 1 <= h <= MAX_HORIZON_MIN):
            out[str(name)] = {"scanner": b["scanner"], "horizon_min": h, "side": b["side"], "mode": mode}
    return out


# ---- worker side ---------------------------------------------------------------------------------------------
def _signal_dir() -> Path:
    from .signals import SIGNAL_DIR
    return SIGNAL_DIR


def _load(p: Path, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, UnicodeDecodeError):
        return default


def detect_once(settings: Settings, now_ms: int | None = None, out_dir: Path | None = None, scan=None,
                costs=None) -> list[dict]:
    """Run the scanners the bots use once; append new events to _events.json. Returns the new events."""
    from ..discovery.ledger import discovery_config
    from .signals import _write_json

    now = int(now_ms or time.time() * 1000)
    out_dir = out_dir or _signal_dir()
    bots = event_bots(settings)
    if not bots:
        return []
    if scan is None:
        from ..scanners.runner import run_scanners
        scan = lambda names: run_scanners(only=names)[0]          # noqa: E731
    found = scan(sorted({b["scanner"] for b in bots.values()}))
    ref = discovery_config(settings)["refractory_hours"]
    state = _load(out_dir / STATE_NAME, {})
    old = [e for e in _load(out_dir / EVENTS_NAME, {}).get("events", []) if now - int(e.get("ts", 0)) < KEEP_MS]
    new = []
    for c in found:
        if int(c.direction) == 0:
            continue
        ts = int(round(float(c.ts) * 1000))
        key = f"{c.scanner}|{c.symbol}|{int(c.direction)}"
        hours = float(ref.get(c.scanner, ref.get("default", 6)))
        if key in state and ts - int(state[key]) < hours * HOUR:
            continue                          # same rule as the ledger: one event per refractory window
        state[key] = ts
        for name, b in bots.items():
            if b["scanner"] != c.scanner:
                continue
            d = int(c.direction) * (1 if b["side"] == "follow" else -1)
            new.append({"id": f"{name}:{c.symbol}:{ts}", "bot": name, "scanner": c.scanner, "symbol": c.symbol,
                        "direction": d, "horizon_min": b["horizon_min"], "ts": ts, "score": float(c.score),
                        "metrics": _numeric_metrics(c.metrics)})
    if new:                                   # the ledger's cost model for each event (compared with paper fills)
        try:
            cm = (costs or (lambda syms: model_costs(settings.data_dir, syms, now)))({e["symbol"] for e in new})
        except Exception as e:
            log.warning("event cost model unavailable: %s", e)
            cm = {}
        for e in new:
            if e["symbol"] in cm:
                e["cost_model_bps"] = cm[e["symbol"]]
    _write_json(out_dir / STATE_NAME, {k: v for k, v in state.items() if now - int(v) < 30 * DAY})
    _write_json(out_dir / EVENTS_NAME, {"updated": now, "events": old + new})
    return new


def next_run_ms(now_ms: int, offset_min: int, second: int = 20) -> int:
    """Next time whose minute is offset (mod 15), at `second` seconds past the minute."""
    base = now_ms // (15 * MIN) * (15 * MIN) + (offset_min % 15) * MIN + second * 1000
    return base if base > now_ms else base + 15 * MIN


def run_event_loop(settings: Settings) -> None:
    cfg = config(settings)
    while True:
        nxt = next_run_ms(int(time.time() * 1000), int(cfg["scan_minute_offset"]))
        time.sleep(max(1.0, (nxt - int(time.time() * 1000)) / 1000))
        try:
            new = detect_once(settings)
            if new:
                log.info("events: %d new (%s)", len(new), ", ".join(e["id"] for e in new)[:300])
        except Exception:
            log.exception("event detection failed")


def start_event_thread(settings: Settings) -> threading.Thread | None:
    if not (config(settings).get("bots") or {}):
        return None
    t = threading.Thread(target=run_event_loop, args=(settings,), name="events", daemon=True)
    t.start()
    return t


# ---- ops side (numbers only) ---------------------------------------------------------------------------------
def read_events(now_ms: int | None = None, sig_dir: Path | None = None) -> list[dict]:
    """Validated events of the last day from _events.json (malformed entries are dropped)."""
    now = int(now_ms or time.time() * 1000)
    d = _load((sig_dir or _signal_dir()) / EVENTS_NAME, {})
    out = []
    for e in d.get("events", []) if isinstance(d, dict) else []:
        try:
            ev = {"id": str(e["id"]), "bot": str(e["bot"]), "symbol": str(e["symbol"]), "direction": int(e["direction"]),
                  "horizon_min": int(e["horizon_min"]), "ts": int(e["ts"])}
        except (KeyError, TypeError, ValueError):
            continue
        if (ev["direction"] in (1, -1) and 1 <= len(ev["symbol"]) <= 20 and 1 <= ev["horizon_min"] <= MAX_HORIZON_MIN
                and 0 <= now - ev["ts"] < KEEP_MS and len(ev["id"]) <= 120):
            ev["metrics"] = _numeric_metrics(e.get("metrics") if isinstance(e.get("metrics"), dict) else None)
            try:
                cm = float(e.get("cost_model_bps"))
                ev["cost_model_bps"] = cm if math.isfinite(cm) and 0 <= cm <= 1000 else None
            except (TypeError, ValueError):
                ev["cost_model_bps"] = None
            out.append(ev)
    return out


SCHEMA = """
create table if not exists trades (id text primary key, bot text, symbol text, direction integer, horizon_min integer,
    event_ts integer, status text, note text, notional real, qty real, entry_ts integer, entry_px real,
    entry_mid real, exit_due integer, exit_ts integer, exit_px real, exit_mid real, fees real, pnl_usd real,
    metrics_json text, cost_model_bps real);
"""
ADDED_COLUMNS = {"metrics_json": "text", "cost_model_bps": "real"}       # 2026-12-12 review: conditions and costs


class EventPaper:
    def __init__(self, settings: Settings, events: asyncio.Queue | None, book, kill, db_path: Path | None = None):
        from .protected import RUNTIME_DIR

        self.s = settings
        self.events = events
        self.book = book                      # async (symbol) -> (bids, asks)
        self.kill = kill
        p = settings.get("paper", {}) or {}
        self.fee_rate = float(p.get("fee_bps", 4.5)) / 1e4
        self.capital = float(p.get("capital_usd", 1000))   # virtual starting balance per bot (reports only)
        path = db_path or (RUNTIME_DIR / "event_paper.sqlite")
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        have = {r[1] for r in self.db.execute("pragma table_info(trades)")}
        for col, typ in ADDED_COLUMNS.items():
            if col not in have:
                self.db.execute(f"alter table trades add column {col} {typ}")
        self.db.commit()

    async def emit(self, kind: str, text: str) -> None:
        log.info("[%s] %s", kind, text)
        if self.events is not None:
            await self.events.put({"kind": kind, "text": text})

    def _skip(self, e: dict, why: str) -> None:
        self.db.execute("insert or ignore into trades (id, bot, symbol, direction, horizon_min, event_ts, status, note, "
                        "metrics_json, cost_model_bps) values (?,?,?,?,?,?, 'skipped', ?,?,?)",
                        (e["id"], e["bot"], e["symbol"], e["direction"], e["horizon_min"], e["ts"], why,
                         json.dumps(e.get("metrics") or {}), e.get("cost_model_bps")))

    async def step(self, now_ms: int | None = None, sig_dir: Path | None = None) -> None:
        from .paper import simulate_taker_fill

        now = int(now_ms or time.time() * 1000)
        cfg = config(self.s)
        bots = event_bots(self.s)
        seen = {r[0] for r in self.db.execute("select id from trades where event_ts >= ?", (now - 2 * KEEP_MS,))}
        for e in read_events(now, sig_dir):
            if e["id"] in seen or e["bot"] not in bots:
                continue
            if now - e["ts"] > float(cfg["entry_max_delay_seconds"]) * 1000:
                self._skip(e, "late")
            elif self.kill.engaged:
                self._skip(e, "kill switch")
            elif self.db.execute("select count(*) from trades where bot = ? and status = 'open'",
                                 (e["bot"],)).fetchone()[0] >= int(cfg["max_concurrent"]):
                self._skip(e, "max concurrent")
            else:
                bids, asks = await self.book(e["symbol"])
                if not bids or not asks:
                    self._skip(e, "no book")
                else:
                    mid = (bids[0][0] + asks[0][0]) / 2
                    qty = e["direction"] * float(cfg["notional_usd"]) / mid
                    f = simulate_taker_fill(qty, bids, asks)
                    self.db.execute(
                        "insert into trades (id, bot, symbol, direction, horizon_min, event_ts, status, notional, qty, "
                        "entry_ts, entry_px, entry_mid, exit_due, fees, metrics_json, cost_model_bps) "
                        "values (?,?,?,?,?,?, 'open', ?,?,?,?,?,?,?,?,?)",
                        (e["id"], e["bot"], e["symbol"], e["direction"], e["horizon_min"], e["ts"],
                         abs(qty) * f.px, qty, now, f.px, f.mid, now + e["horizon_min"] * MIN,
                         abs(qty) * f.px * self.fee_rate, json.dumps(e.get("metrics") or {}),
                         e.get("cost_model_bps")))
            self.db.commit()
        due = self.db.execute("select * from trades where status = 'open' and (exit_due <= ? or ?)",
                              (now, int(self.kill.engaged))).fetchall()
        for t in due:
            bids, asks = await self.book(t["symbol"])
            f = simulate_taker_fill(-t["qty"], bids, asks) if bids and asks else None
            if f is None:
                continue                      # retry next step
            fees = t["fees"] + abs(t["qty"]) * f.px * self.fee_rate
            pnl = t["qty"] * (f.px - t["entry_px"]) - fees
            self.db.execute("update trades set status = 'closed', exit_ts = ?, exit_px = ?, exit_mid = ?, fees = ?, "
                            "pnl_usd = ?, note = ? where id = ?",
                            (now, f.px, f.mid, fees, pnl, "kill switch" if self.kill.engaged and now < t["exit_due"]
                             else None, t["id"]))
            self.db.commit()
            from .report_text import trade_report

            total = self.db.execute("select coalesce(sum(pnl_usd), 0) from trades where bot = ? and status = 'closed'",
                                    (t["bot"],)).fetchone()[0]
            side = "ロング" if t["qty"] > 0 else "ショート"
            await self.emit("paper", trade_report(
                "paper", f"イベントbot `{t['bot']}`：{t['symbol']} を{t['horizon_min']}分{side} → 決済",
                pnl, f"{1e4 * pnl / t['notional']:+.1f} bps、建玉 ${t['notional']:,.0f}、手数料・スリッページ込み",
                self.capital + total, start=self.capital,
                extra=[f"スリッページ: 入り {_slip(t['qty'], t['entry_px'], t['entry_mid']):+.1f} / "
                       f"出 {_slip(-t['qty'], f.px, f.mid):+.1f} bps"
                       + ("（キルスイッチで早めに決済）" if self.kill.engaged and now < t["exit_due"] else "")]))

    def summary(self, leads: dict | None = None) -> dict:
        """Per bot: counts, paper outcome (NOT evidence of an edge: the forward ledger decides that), realized
        round-trip cost vs the ledger's cost model, the ledger status of the bot's scanner x horizon x side, and
        whether the pre-registered live requirements are met (wiki/methods/event_runtime.md)."""
        req = config(self.s)["live_requirements"]
        bots_cfg = config(self.s).get("bots") or {}
        promoted = {(h.get("key"), h.get("side")) for h in ((leads if leads is not None else _leads()).get("promoted")
                                                             or [])}
        out = {}
        for b in {r[0] for r in self.db.execute("select distinct bot from trades")} | set(event_bots(self.s)):
            rows = self.db.execute("select * from trades where bot = ?", (b,)).fetchall()
            closed = [r for r in rows if r["status"] == "closed"]
            net = [1e4 * r["pnl_usd"] / r["notional"] for r in closed]
            skipped: dict[str, int] = {}
            for r in rows:
                if r["status"] == "skipped":
                    skipped[r["note"]] = skipped.get(r["note"], 0) + 1
            out[b] = {"events": len(rows), "open": sum(r["status"] == "open" for r in rows), "closed": len(closed),
                      "skipped": skipped, "pnl_usd": round(sum(r["pnl_usd"] for r in closed), 4),
                      "mean_net_bps": round(sum(net) / len(net), 2) if net else None,
                      "hit_rate": round(sum(x > 0 for x in net) / len(net), 3) if net else None,
                      "entry_slip_bps": _mean([_slip(r["qty"], r["entry_px"], r["entry_mid"]) for r in closed]),
                      "exit_slip_bps": _mean([_slip(-r["qty"], r["exit_px"], r["exit_mid"]) for r in closed]),
                      "entry_delay_s": _mean([(r["entry_ts"] - r["event_ts"]) / 1000 for r in rows if r["entry_ts"]])}
            cost = [round_trip_bps(r) for r in closed]
            model = [r["cost_model_bps"] for r in closed if r["cost_model_bps"] is not None]
            med_c, med_m = _median(cost), _median(model)
            ratio = round(med_c / med_m, 2) if med_c is not None and med_m else None
            bc = bots_cfg.get(b) or {}
            key = f"{bc.get('scanner')}@{bc.get('horizon_min')}m"
            is_promoted = (key, bc.get("side")) in promoted
            why = []
            if not is_promoted:
                why.append(f"{key} {bc.get('side')} not promoted by the forward ledger")
            if len(closed) < int(req["min_closed"]):
                why.append(f"{len(closed)} closed < {req['min_closed']}")
            elif ratio is None or ratio > float(req["max_cost_ratio"]):
                why.append(f"cost ratio {ratio} > {req['max_cost_ratio']}")
            out[b].update({"cost_bps_median": med_c, "cost_model_bps_median": med_m, "cost_ratio": ratio,
                           "ledger": "promoted" if is_promoted else "not promoted", "live_ready": not why,
                           "live_ready_why": why})
        return out

    def write_summary(self) -> None:
        p = PROJECT_ROOT / "state" / "event_paper_summary.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"updated": time.time(), "bots": self.summary()}, indent=1), encoding="utf-8")

    async def run(self) -> None:
        poll = float(config(self.s)["poll_seconds"])
        last_summary = 0.0
        while True:
            if event_bots(self.s):
                await self.step()
                if time.time() - last_summary > 300:
                    self.write_summary()
                    last_summary = time.time()
            await asyncio.sleep(poll)


def _slip(qty: float, px: float | None, mid: float | None) -> float:
    if not px or not mid:
        return float("nan")
    return (px / mid - 1) * 1e4 * (1 if qty > 0 else -1)


def round_trip_bps(r) -> float:
    """Realized round-trip cost of a closed paper trade: fees + entry and exit slippage vs mid, in bps of notional."""
    return 1e4 * r["fees"] / r["notional"] + _slip(r["qty"], r["entry_px"], r["entry_mid"]) \
        + _slip(-r["qty"], r["exit_px"], r["exit_mid"])


def _median(xs: list[float]) -> float | None:
    xs = sorted(x for x in xs if x is not None and math.isfinite(x))
    if not xs:
        return None
    n = len(xs)
    return round(xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2, 2)


def _leads() -> dict:
    from ..discovery.ledger import LEADS_DIR
    return _load(LEADS_DIR / "leads.json", {})


def _mean(xs: list[float]) -> float | None:
    xs = [x for x in xs if x is not None and math.isfinite(x)]
    return round(sum(xs) / len(xs), 2) if xs else None
