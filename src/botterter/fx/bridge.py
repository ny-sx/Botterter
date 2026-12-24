"""Local HTTP bridge to ONE MetaTrader 5 terminal: the only module of botterter that imports MetaTrader5.

Why a bridge (wiki/markets/mt5.md): the MetaTrader5 package talks to a terminal that runs and is logged in on the
same machine, one terminal per process, and the terminal is a desktop application of the user's session. Every other
process (collector, later the runtime) talks to the bridge over 127.0.0.1, the way the equity domain talks to OpenD.
The bridge stays thin: it translates requests, it holds no strategy logic and no money limits.

Endpoints (JSON; times are the SERVER clock, converted to UTC by the caller through fx/servertime.py):
  GET  /health     terminal connection, algo-trading switch, account type (demo / real), currency, leverage
  GET  /account    balance, equity, margin, margin level, stop-out levels (no holder name)
  GET  /symbols    every symbol the terminal knows (static fields)
  POST /quotes     {"symbols": [...]}: latest tick per symbol (selects it into Market Watch on first use)
  GET  /rates      ?symbol=&tf=M1&from=<server s>&to=<server s>: bars, the forming one included
  POST /specs      {"symbols": [...]}: contract specs, swaps, and margin / notional of 1 lot in the account currency
  GET  /positions  open positions (ticket, magic, comment, ...)
  POST /deals      {"from": <server s>, "to": <server s>[, "magic_min": n, "magic_max": n]}: the account's deals in
                   that window (read only; the GOLD lane's forward evaluation reads its host EA's fills with it)
  POST /order      market order with server-side SL / TP, or {"close_ticket": n[, "volume": part]}: DEMO accounts
                   only (stages 1-3)

Safety: binds 127.0.0.1 only; POST needs `Content-Type: application/json` and the Host header must name the loopback
(a web page in a browser can do neither without a CORS preflight, which the bridge never answers); orders are refused
unless the logged-in account is a DEMO account (there is no switch for real money in this code), need a magic
number > 0 and a comment starting with the configured prefix, and a close must name a position with the same magic.
"""
from __future__ import annotations

import json
import logging
import math
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from ..child import fast_cores

log = logging.getLogger(__name__)

SYMBOL_FIELDS = ("name", "path", "description", "currency_base", "currency_profit", "currency_margin", "digits",
                 "point", "trade_contract_size", "volume_min", "volume_max", "volume_step", "trade_calc_mode",
                 "trade_mode", "swap_mode", "swap_long", "swap_short", "swap_rollover3days", "trade_stops_level",
                 "trade_freeze_level", "filling_mode", "spread", "spread_float")
ACCOUNT_FIELDS = ("balance", "credit", "profit", "equity", "margin", "margin_free", "margin_level", "margin_so_call",
                  "margin_so_so", "margin_so_mode", "leverage", "currency", "trade_mode", "margin_mode",
                  "limit_orders", "company", "server", "trade_allowed", "trade_expert")
POSITION_FIELDS = ("ticket", "symbol", "type", "volume", "price_open", "sl", "tp", "price_current", "profit", "swap",
                   "magic", "comment", "time_msc")
DEAL_FIELDS = ("ticket", "order", "position_id", "time", "time_msc", "type", "entry", "reason", "symbol", "volume",
               "price", "commission", "swap", "fee", "profit", "magic", "comment")
MAX_DEAL_WINDOW_S = 40 * 86400
# MetaTrader5 constants (the package's values; read from the module when it has them)
_CONST = {"ACCOUNT_TRADE_MODE_DEMO": 0, "ORDER_TYPE_BUY": 0, "ORDER_TYPE_SELL": 1, "TRADE_ACTION_DEAL": 1,
          "ORDER_TIME_GTC": 0, "ORDER_FILLING_FOK": 0, "ORDER_FILLING_IOC": 1, "ORDER_FILLING_RETURN": 2,
          "TRADE_RETCODE_INVALID_FILL": 10030, "POSITION_TYPE_BUY": 0}
_SYMBOL_FILLING_FOK, _SYMBOL_FILLING_IOC = 1, 2      # bit flags of symbol_info().filling_mode
COMMENT_MAX = 31                                     # MT5 truncates longer order comments
MAX_BODY = 1_000_000                                 # bytes of a request body (a /quotes chunk is ~5 kB)


class BridgeError(RuntimeError):
    """The terminal is unavailable (HTTP 503): callers stop their round and retry later."""


class CallFailed(BridgeError):
    """One call failed while the terminal is up (unknown symbol, no history, ...; HTTP 502): callers skip it."""


class OrderRefused(RuntimeError):
    """A safety rule refused the order (HTTP 403)."""


def _sdk():
    try:
        import MetaTrader5 as mt5
    except ImportError as e:  # pragma: no cover - depends on the environment
        raise BridgeError("MetaTrader5 is not installed: .venv\\Scripts\\python.exe -m pip install MetaTrader5") from e
    return mt5


def _d(obj) -> dict:
    return obj._asdict() if obj is not None else {}


def _pick(obj, fields) -> dict:
    d = _d(obj)
    return {k: d.get(k) for k in fields}


class MT5Terminal:
    """What the bridge does with its terminal. Tests pass a fake module with the same functions."""

    def __init__(self, terminal_path: str, mt5=None, portable: bool = True, comment_prefix: str = "botterter"):
        self.mt5 = mt5 or _sdk()
        self.path = terminal_path
        self.portable = portable
        self.prefix = comment_prefix
        self._selected: set[str] = set()
        self._up = False

    def c(self, name: str) -> int:
        return getattr(self.mt5, name, _CONST[name])

    def _err(self, what: str) -> CallFailed:
        return CallFailed(f"{what}: {self.mt5.last_error()}")

    def ensure(self) -> None:
        """(Re)connect when the terminal went away (restart, logout, the PC woke up)."""
        if self._up and self.mt5.terminal_info() is not None:
            return
        self._up = False
        self._selected.clear()
        with fast_cores():                  # initialize starts the terminal when it does not run
            ok = self.mt5.initialize(path=self.path, portable=self.portable, timeout=60_000)
        if not ok:
            raise BridgeError(f"initialize({self.path}): {self.mt5.last_error()}")
        self._up = True

    def _select(self, name: str) -> None:
        if name not in self._selected:
            if not self.mt5.symbol_select(name, True):
                raise self._err(f"symbol_select({name})")
            self._selected.add(name)

    # --- read-only
    def health(self) -> dict:
        self.ensure()
        t, a = _d(self.mt5.terminal_info()), _d(self.mt5.account_info())
        return {"connected": bool(t.get("connected")), "trade_allowed": bool(t.get("trade_allowed")),
                "build": t.get("build"), "ping_last_us": t.get("ping_last"), "company": a.get("company"),
                "server": a.get("server"), "login_tail": str(a.get("login", ""))[-4:],
                "demo": a.get("trade_mode") == self.c("ACCOUNT_TRADE_MODE_DEMO"), "trade_mode": a.get("trade_mode"),
                "currency": a.get("currency"), "leverage": a.get("leverage"), "margin_mode": a.get("margin_mode")}

    def account(self) -> dict:
        self.ensure()
        a = self.mt5.account_info()
        if a is None:
            raise self._err("account_info")
        return _pick(a, ACCOUNT_FIELDS)

    def symbols(self) -> list[dict]:
        self.ensure()
        out = self.mt5.symbols_get()
        if out is None:
            raise self._err("symbols_get")
        return [_pick(s, SYMBOL_FIELDS) for s in out]

    def quotes(self, names: list[str]) -> list[dict]:
        self.ensure()
        out = []
        for n in names:
            try:
                self._select(n)
            except BridgeError as e:
                log.warning("%s", e)
                continue
            t = self.mt5.symbol_info_tick(n)
            if t is not None:
                out.append({"symbol": n, "bid": t.bid, "ask": t.ask, "time_msc": t.time_msc})
        return out

    def rates(self, symbol: str, tf: str, from_s: int, to_s: int) -> list[dict]:
        self.ensure()
        self._select(symbol)
        tfc = getattr(self.mt5, f"TIMEFRAME_{tf}", None)
        if tfc is None:
            raise ValueError(f"unknown timeframe {tf}")
        r = self.mt5.copy_rates_range(symbol, tfc, int(from_s), int(to_s))
        if r is None:
            code = self.mt5.last_error()
            if code and code[0] == 1:          # RES_S_OK: no bars in the range
                return []
            raise CallFailed(f"copy_rates_range({symbol}, {tf}): {code}")
        names = r.dtype.names
        return [dict(zip(names, row)) for row in r.tolist()]

    def specs(self, names: list[str]) -> list[dict]:
        self.ensure()
        buy = self.c("ORDER_TYPE_BUY")
        out = []
        for n in names:
            try:
                self._select(n)
            except BridgeError as e:
                log.warning("%s", e)
                continue
            info = self.mt5.symbol_info(n)
            if info is None:
                continue
            d = _pick(info, SYMBOL_FIELDS)
            t = self.mt5.symbol_info_tick(n)
            px = float(t.ask) if t is not None and t.ask else float(getattr(info, "ask", 0) or 0)
            d["price"] = px or None
            d["margin_1lot"] = d["notional_1lot"] = None
            if px > 0:
                m = self.mt5.order_calc_margin(buy, n, 1.0, px)
                # notional in the account currency, from the profit of a 1 bp move (MT5 converts every currency)
                p = self.mt5.order_calc_profit(buy, n, 1.0, px, px * (1 + 1e-4))
                d["margin_1lot"] = float(m) if m else None
                d["notional_1lot"] = float(p) / 1e-4 if p else None
            out.append(d)
        return out

    def positions(self) -> list[dict]:
        self.ensure()
        ps = self.mt5.positions_get()
        if ps is None:
            raise self._err("positions_get")
        return [_pick(p, POSITION_FIELDS) for p in ps]

    def deals(self, from_s: int, to_s: int, magic_min: int | None = None, magic_max: int | None = None) -> list[dict]:
        """Deals in [from, to] (server seconds), optionally only magic numbers in [magic_min, magic_max]. Read only."""
        if not 0 <= to_s - from_s <= MAX_DEAL_WINDOW_S:
            raise ValueError(f"deals: the window must be 0 .. {MAX_DEAL_WINDOW_S // 86400} days")
        self.ensure()
        ds = self.mt5.history_deals_get(int(from_s), int(to_s))
        if ds is None:
            raise self._err("history_deals_get")
        out = [_pick(d, DEAL_FIELDS) for d in ds]
        if magic_min is not None:
            out = [d for d in out if int(d.get("magic") or 0) >= int(magic_min)]
        if magic_max is not None:
            out = [d for d in out if int(d.get("magic") or 0) <= int(magic_max)]
        return out

    # --- orders (demo only)
    def order(self, body: dict) -> dict:
        self.ensure()
        a = self.mt5.account_info()
        if a is None:
            raise self._err("account_info")
        if a.trade_mode != self.c("ACCOUNT_TRADE_MODE_DEMO"):
            raise OrderRefused("orders are allowed on DEMO accounts only (stages 1-3); this terminal is not on a demo "
                               "account")
        magic = int(body["magic"])
        comment = str(body.get("comment", ""))
        if magic <= 0:
            raise OrderRefused("magic must be > 0 (it identifies the app's positions)")
        if not comment.startswith(self.prefix):
            raise OrderRefused(f"comment must start with {self.prefix!r}")
        req = {"action": self.c("TRADE_ACTION_DEAL"), "magic": magic, "comment": comment[:COMMENT_MAX],
               "deviation": int(body.get("deviation", 20)), "type_time": self.c("ORDER_TIME_GTC")}
        close = body.get("close_ticket")
        if close:
            ps = self.mt5.positions_get(ticket=int(close))
            if not ps:
                raise OrderRefused(f"position {close} does not exist")
            pos = ps[0]
            if int(pos.magic) != magic:
                raise OrderRefused(f"position {close} belongs to magic {pos.magic}, not {magic}")
            symbol, volume = pos.symbol, float(pos.volume)
            if body.get("volume"):                      # partial close
                volume = min(volume, float(body["volume"]))
            buy = pos.type != self.c("POSITION_TYPE_BUY")
            req["position"] = int(close)
        else:
            symbol, volume = str(body["symbol"]), float(body["volume"])
            side = str(body["side"]).lower()
            if side not in ("buy", "sell"):
                raise ValueError("side must be buy or sell")
            buy = side == "buy"
            for k in ("sl", "tp"):
                if body.get(k):
                    req[k] = float(body[k])
        if not (volume > 0 and math.isfinite(volume)):
            raise ValueError("volume must be > 0")
        self._select(symbol)
        info, tick = self.mt5.symbol_info(symbol), self.mt5.symbol_info_tick(symbol)
        if info is None or tick is None:
            raise self._err(f"no quote for {symbol}")
        req.update(symbol=symbol, volume=volume, price=float(tick.ask if buy else tick.bid),
                   type=self.c("ORDER_TYPE_BUY" if buy else "ORDER_TYPE_SELL"))
        flags = int(getattr(info, "filling_mode", 0) or 0)
        fills = ([self.c("ORDER_FILLING_FOK")] if flags & _SYMBOL_FILLING_FOK else []) + \
                ([self.c("ORDER_FILLING_IOC")] if flags & _SYMBOL_FILLING_IOC else []) + [self.c("ORDER_FILLING_RETURN")]
        res = None
        for f in fills:                       # the broker names the filling it accepts only by rejecting the others
            req["type_filling"] = f
            res = self.mt5.order_send(req)
            if res is None:
                raise self._err("order_send")
            if res.retcode != self.c("TRADE_RETCODE_INVALID_FILL"):
                break
        return {"request": req, "quote": {"bid": tick.bid, "ask": tick.ask, "time_msc": tick.time_msc},
                "result": _d(res)}


def _jsonable(o):
    if hasattr(o, "item"):           # numpy scalars
        return o.item()
    if hasattr(o, "_asdict"):
        return o._asdict()
    raise TypeError(f"not JSON serializable: {type(o)}")


def make_server(term: MT5Terminal, port: int) -> HTTPServer:
    """A single-threaded server: requests to the terminal never overlap."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):     # noqa: N802 - stdlib name
            log.debug("bridge %s", fmt % args)

        def _send(self, code: int, obj) -> None:
            body = json.dumps(obj, default=_jsonable).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _host_ok(self) -> bool:
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
            return host in ("127.0.0.1", "localhost", "::1")

        def do_GET(self):                       # noqa: N802
            self._route("GET")

        def do_POST(self):                      # noqa: N802
            self._route("POST")

        def _route(self, method: str) -> None:
            raw = b""
            if method == "POST":
                # read the body before any answer: a refused request with its body unread makes Windows reset the
                # connection, and the client sees an abort instead of the refusal
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    n = -1
                if not 0 <= n <= MAX_BODY:
                    self.close_connection = True
                    return self._send(413, {"error": f"Content-Length must be 0 .. {MAX_BODY}"})
                raw = self.rfile.read(n)
            if not self._host_ok():
                return self._send(403, {"error": "loopback Host header required"})
            u = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            try:
                body = {}
                if method == "POST":
                    if (self.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
                        return self._send(415, {"error": "Content-Type: application/json required"})
                    body = json.loads(raw or b"{}")
                route = (method, u.path)
                if route == ("GET", "/health"):
                    out = term.health()
                elif route == ("GET", "/account"):
                    out = term.account()
                elif route == ("GET", "/symbols"):
                    out = term.symbols()
                elif route == ("POST", "/quotes"):
                    out = term.quotes(list(body["symbols"]))
                elif route == ("GET", "/rates"):
                    out = term.rates(q["symbol"], q["tf"], int(q["from"]), int(q["to"]))
                elif route == ("POST", "/specs"):
                    out = term.specs(list(body["symbols"]))
                elif route == ("GET", "/positions"):
                    out = term.positions()
                elif route == ("POST", "/deals"):
                    out = term.deals(int(body["from"]), int(body["to"]), body.get("magic_min"), body.get("magic_max"))
                elif route == ("POST", "/order"):
                    out = term.order(body)
                    log.info("order %s -> %s", out["request"], out["result"])
                else:
                    return self._send(404, {"error": f"unknown endpoint {method} {u.path}"})
                self._send(200, out)
            except OrderRefused as e:
                log.warning("order refused: %s", e)
                self._send(403, {"error": str(e)})
            except CallFailed as e:
                self._send(502, {"error": str(e)})
            except BridgeError as e:
                log.warning("%s", e)
                self._send(503, {"error": str(e)})
            except (KeyError, ValueError, TypeError) as e:
                self._send(400, {"error": f"bad request: {e!r}"})
            except Exception as e:  # noqa: BLE001 - the bridge must keep serving
                log.exception("bridge request failed")
                self._send(500, {"error": repr(e)})

    return HTTPServer(("127.0.0.1", int(port)), Handler)


def run_bridge(name: str, cfg: dict, mt5=None) -> None:  # pragma: no cover - needs a terminal
    b = cfg["bridges"][name]
    term = MT5Terminal(b["terminal"], mt5=mt5, portable=bool(b.get("portable", True)),
                       comment_prefix=str(cfg.get("comment_prefix", "botterter")))
    try:
        term.ensure()
        h = term.health()
        log.info("bridge %s: terminal %s, %s account ...%s on %s (%s, leverage 1:%s), algo trading %s", name,
                 b["terminal"], "DEMO" if h["demo"] else "REAL", h["login_tail"], h["server"], h["currency"],
                 h["leverage"], "on" if h["trade_allowed"] else "OFF")
    except BridgeError as e:
        log.error("bridge %s: %s (serving anyway; every request retries the connection)", name, e)
    srv = make_server(term, b["port"])
    log.info("bridge %s listening on 127.0.0.1:%s", name, b["port"])
    try:
        srv.serve_forever()
    finally:
        srv.server_close()
        try:
            term.mt5.shutdown()
        except Exception:  # noqa: BLE001
            pass
