"""Stage 1 collector of the MT5 domain: quotes, bars and symbol specs of every bridge -> the Parquet lake.

`botterter fx collect` runs `Collector.run_forever()` in the user session (scheduled task, scripts/install_fx_tasks.ps1)
next to the bridges. Datasets (data/<dataset>/exchange=<bridge>/date=<UTC date>/, schemas in data/schemas.py):
- fx_quotes   bid / ask of every selected symbol every `quotes.interval_s` (classes in `quotes.slow_classes` every
              `slow_interval_s`), a row only when the tick changed: the broker's real spread by hour, the cost truth.
- fx_bars     closed bars of `bars.timeframes`, incrementally every `bars.refresh_minutes` (history: `fx backfill`).
- fx_symbols  contract specs, swaps and margin per lot every `specs.refresh_hours` (point in time: XM changes swaps).

The server clock is converted to UTC with config `server_time`; the collector also measures the live offset from the
freshest tick and records a mismatch in its status file (state/fx/collect_status.json, `botterter fx status`).
"""
from __future__ import annotations

import json
import logging
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from ..data.store import write_rows
from ..fsutil import replace_atomic
from .client import FxBridge, FxBridgeError
from .servertime import fmt_offset, measured_offset_s, offset_s, server_to_utc_ms, utc_to_server_s
from .settings import TIMEFRAMES_S
from .symbols import asset_class, canonical, is_selected, symbol_map

log = logging.getLogger(__name__)

BACKFILL_CHUNK_DAYS = {"M1": 7, "M5": 30, "M15": 60, "M30": 120, "H1": 365, "H4": 1000, "D1": 7300}
FIRST_INCREMENT_DAYS = 2            # without a backfill the collector starts this far back


def _load_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, default=str), encoding="utf-8")
    replace_atomic(tmp, p)


def fx_market_open(utc_ms: int) -> bool:
    """Inside the FX week with a margin at both ends (Mon 01:00 - Fri 20:00 UTC): every FX pair ticks constantly."""
    t = datetime.fromtimestamp(utc_ms / 1000, tz=timezone.utc)
    wd, h = t.weekday(), t.hour
    return (wd == 0 and h >= 1) or wd in (1, 2, 3) or (wd == 4 and h < 20)


class Collector:
    def __init__(self, cfg: dict, data_dir: Path, state_dir: Path, bridges: dict[str, FxBridge] | None = None,
                 now_ms=None):
        self.cfg = cfg
        self.rule = cfg["server_time"]
        self.data_dir = data_dir
        self.state_dir = state_dir
        self.bridges = bridges or {n: FxBridge.from_cfg(cfg, n) for n, b in cfg["bridges"].items()
                                   if b.get("collect", True)}           # the lab's account trades only
        self.now_ms = now_ms or (lambda: int(time.time() * 1000))
        self.uni: dict[str, dict[str, dict]] = {}          # bridge -> mt5 symbol -> {"symbol", "class"}
        self.last_tick: dict[tuple[str, str], int] = {}
        self.buf: dict[tuple[str, str], list[dict]] = defaultdict(list)
        self.state = _load_json(state_dir / "collect_state.json")
        self.state.setdefault("bars", {})
        self.state.setdefault("specs", {})
        self.status: dict[str, dict] = {n: {} for n in self.bridges}
        self.status_extra: dict = {}
        self.written: dict[str, int] = defaultdict(int)
        self._last_flush = time.monotonic()

    # --- plumbing
    def _add(self, dataset: str, bridge: str, rows: list[dict]) -> None:
        if rows:
            self.buf[(dataset, bridge)].extend(rows)

    def flush(self, force: bool = True) -> int:
        if not force and time.monotonic() - self._last_flush < float(self.cfg["quotes"]["flush_s"]):
            return 0
        n = 0
        buf, self.buf = self.buf, defaultdict(list)
        for (ds, br), rows in buf.items():
            try:
                k = write_rows(self.data_dir, ds, br, rows)
                self.written[f"{ds}/{br}"] += k
                n += k
            except Exception:  # noqa: BLE001 - keep the rows for the next flush
                log.exception("writing %d %s rows of %s failed", len(rows), ds, br)
                self.buf[(ds, br)].extend(rows)
        self._last_flush = time.monotonic()
        _write_json(self.state_dir / "collect_state.json", self.state)
        return n

    def write_status(self) -> None:
        _write_json(self.state_dir / "collect_status.json",
                    {"ts": self.now_ms(), "bridges": self.status, "rows_written": dict(self.written),
                     **self.status_extra})

    # --- specs and the symbol universe of a bridge
    def refresh_specs(self, name: str) -> int:
        br = self.bridges[name]
        sc = self.cfg["symbols"]
        acct = br.account()
        chosen = list(symbol_map([s for s in br.symbols() if is_selected(s["name"], sc["include"], sc["exclude"])],
                                 sc["suffixes"]).values())
        specs = br.specs(chosen)
        now = self.now_ms()
        uni, rows = {}, []
        for sp in specs:
            sym = canonical(sp["name"], sc["suffixes"])
            cls = asset_class(sym, sp.get("path") or "", sp.get("trade_calc_mode"), sp.get("currency_base") or "",
                              sc["class_overrides"])
            uni[sp["name"]] = {"symbol": sym, "class": cls}
            m, n = sp.get("margin_1lot"), sp.get("notional_1lot")
            rows.append({
                "ts": now, "symbol": sym, "mt5_symbol": sp["name"], "asset_class": cls, "path": sp.get("path"),
                "description": sp.get("description"), "currency_base": sp.get("currency_base"),
                "currency_profit": sp.get("currency_profit"), "currency_margin": sp.get("currency_margin"),
                "calc_mode": sp.get("trade_calc_mode"), "trade_mode": sp.get("trade_mode"), "digits": sp.get("digits"),
                "point": sp.get("point"), "contract_size": sp.get("trade_contract_size"),
                "volume_min": sp.get("volume_min"), "volume_max": sp.get("volume_max"),
                "volume_step": sp.get("volume_step"), "swap_mode": sp.get("swap_mode"),
                "swap_long": sp.get("swap_long"), "swap_short": sp.get("swap_short"),
                "swap_3day": sp.get("swap_rollover3days"), "stops_level": sp.get("trade_stops_level"),
                "filling_mode": sp.get("filling_mode"), "spread_points": sp.get("spread"),
                "spread_float": sp.get("spread_float"), "price": sp.get("price"), "margin_1lot": m,
                "notional_1lot": n, "leverage": (n / m) if m and n else None,
                "account_currency": acct.get("currency"), "account_leverage": acct.get("leverage")})
        self.uni[name] = uni
        self._add("fx_symbols", name, rows)
        self.state["specs"][name] = now
        self.status[name].update(symbols=len(uni), specs_ms=now, currency=acct.get("currency"),
                                 account_leverage=acct.get("leverage"))
        log.info("%s: %d symbols (%s)", name, len(uni), ", ".join(
            f"{c} {sum(1 for u in uni.values() if u['class'] == c)}" for c in sorted({u["class"] for u in uni.values()})))
        return len(rows)

    def _universe(self, name: str) -> dict[str, dict]:
        if name not in self.uni:
            self.refresh_specs(name)
        return self.uni[name]

    # --- quotes
    def poll_quotes(self, name: str, slow: bool = False) -> int:
        uni = self._universe(name)
        slow_cls = set(self.cfg["quotes"]["slow_classes"])
        names = [n for n, u in uni.items() if (u["class"] in slow_cls) == slow]
        if not names:
            return 0
        qs = self.bridges[name].quotes(names)
        now = self.now_ms()
        fresh = [q for q in qs if q.get("time_msc") and q["bid"] > 0 and q["ask"] > 0
                 and self.last_tick.get((name, q["symbol"])) != q["time_msc"]]
        if not slow and qs:
            self._check_offset(name, max(int(q["time_msc"]) for q in qs if q.get("time_msc")), now)
        if not fresh:
            return 0
        ts = server_to_utc_ms(np.array([q["time_msc"] for q in fresh], dtype="int64"), self.rule)
        rows = []
        for q, t in zip(fresh, ts.tolist()):
            self.last_tick[(name, q["symbol"])] = q["time_msc"]
            rows.append({"ts": t, "symbol": uni[q["symbol"]]["symbol"], "bid": q["bid"], "ask": q["ask"]})
        self._add("fx_quotes", name, rows)
        self.status[name]["quotes_ms"] = now
        return len(rows)

    def _check_offset(self, name: str, newest_server_ms: int, now: int) -> None:
        """A rule that disagrees with the live clock shifts every stored time: flag it (fx status, fx check)."""
        meas, rule = measured_offset_s(newest_server_ms, now), offset_s(self.rule, now)
        bad = meas > rule or (fx_market_open(now) and meas < rule)
        st = self.status[name]
        st.update(offset_measured=fmt_offset(meas), offset_rule=fmt_offset(rule), offset_ok=not bad)
        if bad and not st.get("_offset_warned"):
            log.warning("%s: the newest tick implies %s but server_time %s gives %s: fix config/fx.yaml server_time",
                        name, fmt_offset(meas), self.rule, fmt_offset(rule))
            st["_offset_warned"] = True

    # --- bars
    def _bar_rows(self, bars: list[dict], symbol: str, tf: str, now_ms: int) -> list[dict]:
        if not bars:
            return []
        tf_ms = TIMEFRAMES_S[tf] * 1000
        ts = server_to_utc_ms(np.array([int(b["time"]) * 1000 for b in bars], dtype="int64"), self.rule)
        rows = []
        for b, t in zip(bars, ts.tolist()):
            if t + tf_ms > now_ms:          # still forming
                continue
            rows.append({"ts": t, "symbol": symbol, "tf": tf, "open": b["open"], "high": b["high"], "low": b["low"],
                         "close": b["close"], "tick_volume": int(b.get("tick_volume") or 0),
                         "spread": int(b.get("spread") or 0), "real_volume": int(b.get("real_volume") or 0)})
        return rows

    def fetch_bars(self, name: str, mt5_symbol: str, tf: str, start_ms: int, end_ms: int) -> int:
        uni = self._universe(name)
        now = self.now_ms()
        bars = self.bridges[name].rates(mt5_symbol, tf, utc_to_server_s(start_ms, self.rule),
                                        utc_to_server_s(end_ms, self.rule))
        rows = self._bar_rows(bars, uni[mt5_symbol]["symbol"], tf, now)
        if rows:
            key = f"{name}|{mt5_symbol}|{tf}"
            self.state["bars"][key] = max(self.state["bars"].get(key, 0), max(r["ts"] for r in rows))
            self._add("fx_bars", name, rows)
        return len(rows)

    def poll_bars(self, name: str) -> int:
        uni = self._universe(name)
        now = self.now_ms()
        n = 0
        for tf in self.cfg["bars"]["timeframes"]:
            tf_ms = TIMEFRAMES_S[tf] * 1000
            for mt5_symbol in uni:
                last = self.state["bars"].get(f"{name}|{mt5_symbol}|{tf}")
                start = (last - int(self.cfg["bars"]["overlap_bars"]) * tf_ms) if last else \
                    now - FIRST_INCREMENT_DAYS * 86_400_000
                try:
                    n += self.fetch_bars(name, mt5_symbol, tf, start, now)
                except FxBridgeError as e:
                    if e.status in (None, 503):     # the bridge or its terminal is gone: stop this round
                        raise
                    log.warning("%s", e)
        self.status[name]["bars_ms"] = now
        return n

    def backfill(self, name: str, tfs: list[str], days: dict[str, float] | float | None = None,
                 symbols: list[str] | None = None) -> dict[str, int]:
        """History from the terminal (re-runnable: the views and `compact` drop duplicates). The terminal downloads
        history on demand, so a first run may return less than asked: run it again later."""
        uni = self._universe(name)
        now = self.now_ms()
        todo = [s for s in uni if symbols is None or s in symbols or uni[s]["symbol"] in symbols]
        out: dict[str, int] = defaultdict(int)
        for tf in tfs:
            d = days if isinstance(days, (int, float)) else (days or self.cfg["bars"]["backfill_days"]).get(tf, 30)
            step = BACKFILL_CHUNK_DAYS.get(tf, 30) * 86_400_000
            for s in todo:
                t = now - int(float(d) * 86_400_000)
                while t < now:
                    try:
                        out[tf] += self.fetch_bars(name, s, tf, t, min(t + step, now))
                    except FxBridgeError as e:
                        if e.status in (None, 503):
                            raise
                        log.warning("%s", e)
                    t += step
                if sum(len(v) for v in self.buf.values()) > 500_000:
                    self.flush()
        self.flush()
        return dict(out)

    # --- the loop
    def run_forever(self, stop=lambda: False) -> None:  # pragma: no cover - wall-clock loop
        q = self.cfg["quotes"]
        fast_s, slow_s = float(q["interval_s"]), float(q["slow_interval_s"])
        bars_s = float(self.cfg["bars"]["refresh_minutes"]) * 60
        specs_ms = float(self.cfg["specs"]["refresh_hours"]) * 3_600_000
        due = {n: {"fast": 0.0, "slow": 0.0, "bars": 0.0} for n in self.bridges}
        cal_due = 0.0
        try:
            while not stop():
                if time.monotonic() >= cal_due:          # the terminal's calendar export -> fx_calendar (fx/calendar.py)
                    cal_due = time.monotonic() + 600
                    try:
                        from .calendar import ingest
                        self.status_extra["calendar_rows"] = ingest(self.cfg, self.data_dir, list(self.bridges))
                        self.status_extra["calendar_ms"] = self.now_ms()
                    except Exception as e:  # noqa: BLE001 - a bad export must not stop the collector
                        log.warning("calendar ingest failed: %r", e)
                for name in self.bridges:
                    mono, d = time.monotonic(), due[name]
                    try:
                        if name not in self.uni or self.now_ms() - self.state["specs"].get(name, 0) >= specs_ms:
                            self.refresh_specs(name)
                        if mono >= d["fast"]:
                            self.poll_quotes(name, slow=False)
                            d["fast"] = mono + fast_s
                        if mono >= d["slow"]:
                            self.poll_quotes(name, slow=True)
                            d["slow"] = mono + slow_s
                        if mono >= d["bars"]:
                            self.poll_bars(name)
                            d["bars"] = mono + bars_s
                        self.status[name].update(ok=True, error=None)
                    except FxBridgeError as e:
                        if self.status[name].get("error") != str(e):
                            log.warning("%s", e)
                        self.status[name].update(ok=False, error=str(e), error_ms=self.now_ms())
                        d["fast"] = d["slow"] = d["bars"] = time.monotonic() + 30   # retry the bridge in 30 s
                    except Exception as e:  # noqa: BLE001 - unexpected data must not stop the other bridges
                        log.exception("%s: collector round failed", name)
                        self.status[name].update(ok=False, error=repr(e), error_ms=self.now_ms())
                        d["fast"] = d["slow"] = d["bars"] = time.monotonic() + 60
                self.flush(force=False)
                self.write_status()
                nxt = min(min(v.values()) for v in due.values())
                time.sleep(min(max(0.2, nxt - time.monotonic()), fast_s))
        finally:
            self.flush()
            self.write_status()
