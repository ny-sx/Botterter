"""MT5 domain (src/botterter/fx, stage 1): server clock, symbols, settings, the bridge over HTTP with a fake
MetaTrader5 module, the collector, Dukascopy decoding and resumable downloads."""
from __future__ import annotations

import io
import json
import lzma
import struct
import threading
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import numpy as np
import pyarrow.parquet as pq
import pytest

from botterter.fx import dukascopy as duka
from botterter.fx.bridge import MT5Terminal, make_server
from botterter.fx.client import FxBridge, FxBridgeError
from botterter.fx.collect import Collector, fx_market_open
from botterter.fx.servertime import (fmt_offset, measured_offset_s, offset_s, server_to_utc_ms, utc_to_server_s)
from botterter.fx.settings import load_fx_settings
from botterter.fx.symbols import asset_class, canonical, is_selected, symbol_map

ROOT = Path(__file__).resolve().parents[1]
H = 3_600_000


def utc(*a) -> int:
    return int(datetime(*a, tzinfo=timezone.utc).timestamp() * 1000)


# ------------------------------------------------------------------ server clock
def test_ny_close_follows_us_dst_and_eet_follows_eu_dst():
    assert offset_s("ny_close", utc(2026, 1, 15, 12)) == 2 * 3600
    assert offset_s("ny_close", utc(2026, 7, 15, 12)) == 3 * 3600
    # 2026-03-20: the US is on DST (since 03-08), the EU not yet (03-29)
    assert offset_s("ny_close", utc(2026, 3, 20, 12)) == 3 * 3600
    assert offset_s("eet", utc(2026, 3, 20, 12)) == 2 * 3600
    assert offset_s("fixed:+2", utc(2026, 7, 15, 12)) == 7200


def test_server_clock_round_trip_scalar_and_array():
    for rule in ("ny_close", "eet", "fixed:+2"):
        for t in (utc(2026, 1, 15, 9, 30), utc(2026, 7, 15, 23, 59), utc(2026, 3, 20, 12)):
            s = utc_to_server_s(t, rule)
            assert server_to_utc_ms(s * 1000, rule) == t
    arr = np.array([utc_to_server_s(utc(2026, 1, 15, 12), "ny_close") * 1000,
                    utc_to_server_s(utc(2026, 7, 15, 12), "ny_close") * 1000])
    assert server_to_utc_ms(arr, "ny_close").tolist() == [utc(2026, 1, 15, 12), utc(2026, 7, 15, 12)]
    with pytest.raises(ValueError):
        offset_s("tokyo", 0)


def test_measured_offset_and_fx_week():
    now = utc(2026, 12, 16, 10)
    assert measured_offset_s(now + 2 * H - 1500, now) == 7200       # a tick 1.5 s old at UTC+2
    assert fmt_offset(7200) == "UTC+2" and fmt_offset(-16200) == "UTC-4:30"
    assert fx_market_open(utc(2026, 12, 16, 10)) and not fx_market_open(utc(2026, 12, 19, 10))   # Wed / Sat


# ------------------------------------------------------------------ symbols / settings
def test_symbol_names_and_classes():
    assert canonical("EURUSD#") == "EURUSD" and canonical("US500Cash") == "US500Cash"
    assert canonical("EURUSDmicro", ["micro"]) == "EURUSD"
    assert asset_class("GOLD", "Metals\\GOLD", 0) == "metal"
    assert asset_class("XAUUSD", "", 0, "XAU") == "metal"
    assert asset_class("AAPL", "Stocks\\US\\AAPL", 32) == "stock"
    assert asset_class("BTCUSD", "Crypto\\BTCUSD", 0) == "crypto"
    assert asset_class("EURUSD", "", 0) == "forex"
    assert asset_class("US500Cash", "Indices\\Cash\\US500Cash", 3) == "index"
    assert asset_class("FOO", "", 2, overrides={"FOO": "energy"}) == "energy"
    assert asset_class("GOLDMAN", "Stocks\\US\\GOLDMAN", 32) == "stock"
    assert is_selected("EURUSD", ["*"], []) and not is_selected("EURUSD", ["*"], ["EUR*"])


def test_symbol_map_prefers_the_tradable_twin():
    # XM KIWAMI (seen 2026-12-18): the Standard EURUSD is listed with trading disabled next to EURUSD#
    syms = [{"name": "EURUSD", "trade_mode": 0}, {"name": "EURUSD#", "trade_mode": 4},
            {"name": "USDJPY#", "trade_mode": 4}, {"name": "USDJPY", "trade_mode": 0},
            {"name": "GBPUSD#", "trade_mode": 3}, {"name": "GBPUSD", "trade_mode": 0},
            {"name": "AUDUSD", "trade_mode": 4}, {"name": "AUDUSD#", "trade_mode": 4},
            {"name": "GOLD"}]
    m = symbol_map(syms)
    assert m == {"EURUSD": "EURUSD#", "USDJPY": "USDJPY#", "GBPUSD": "GBPUSD#", "AUDUSD": "AUDUSD", "GOLD": "GOLD"}


def _cfg_root(tmp_path: Path, extra: str = "") -> Path:
    (tmp_path / "config").mkdir(exist_ok=True)
    (tmp_path / "config" / "fx.yaml").write_text(
        "bridges:\n  b1: {terminal: 'C:/MT5/b1/terminal64.exe', port: 18901}\n"
        "server_time: ny_close\nquotes: {slow_classes: [stock]}\n"
        "dukascopy: {instruments: {EURUSD: 100000, USDJPY: 1000}, m1: [EURUSD]}\n" + extra, encoding="utf-8")
    return tmp_path


def test_settings_validate(tmp_path):
    cfg = load_fx_settings(_cfg_root(tmp_path))
    assert cfg["bars"]["timeframes"] == ["M1", "H1", "D1"] and cfg["symbols"]["include"] == ["*"]
    bad = {
        "server_time: tokyo\n": "server_time",
        "bridges:\n  b1: {terminal: x, port: 18901}\n  b2: {terminal: y, port: 18901}\n": "port",
        "dukascopy: {instruments: {EURUSD: 100000}, m1: [USDJPY]}\n": "m1",
        "quotes: {slow_classes: [shares]}\n": "classes",
    }
    for extra, what in bad.items():
        with pytest.raises(ValueError, match=what):
            load_fx_settings(_cfg_root(tmp_path, extra))


def test_repo_config_loads_and_is_protected():
    from botterter.agent.integrity import protected_files

    cfg = load_fx_settings(ROOT)
    assert cfg["bridges"] and all(n in cfg["dukascopy"]["instruments"] for n in cfg["dukascopy"]["m1"])
    assert {"fx.yaml", "BotterterCalendar.mq5"} <= {p.name for p in protected_files(ROOT)}
    deny = json.loads((ROOT / "agents" / "agent_settings.json").read_text(encoding="utf-8"))["permissions"]["deny"]
    assert {"Write(**/config/fx.yaml)", "Edit(**/config/fx_risk_limits.yaml)", "Write(**/mql5/**)",
            "Write(**/state/fx/**)"} <= set(deny)


# ------------------------------------------------------------------ a fake MetaTrader5 module
class NT:
    def __init__(self, **kw):
        self.__dict__.update(kw)

    def _asdict(self):
        return dict(self.__dict__)


RATE_DTYPE = [("time", "<i8"), ("open", "<f8"), ("high", "<f8"), ("low", "<f8"), ("close", "<f8"),
              ("tick_volume", "<u8"), ("spread", "<i4"), ("real_volume", "<u8")]


class FakeMT5:
    TIMEFRAME_M1, TIMEFRAME_H1, TIMEFRAME_D1 = 1, 16385, 16408

    def __init__(self, now_ms: int):
        self.up = False
        self.can_init = True
        self.mode = 0                    # ACCOUNT_TRADE_MODE_DEMO
        self.reject_fok = True
        self.now_server_ms = utc_to_server_s(now_ms, "ny_close") * 1000
        base = dict(digits=5, point=1e-5, trade_contract_size=100000.0, volume_min=0.01, volume_max=100.0,
                    volume_step=0.01, trade_mode=4, swap_mode=1, swap_long=-12.5, swap_short=3.1, swap_rollover3days=3,
                    trade_stops_level=0, trade_freeze_level=0, filling_mode=3, spread=16, spread_float=True,
                    currency_profit="USD", currency_margin="EUR", description="")
        self.syms = {
            "EURUSD": NT(name="EURUSD", path="Forex\\Majors\\EURUSD", trade_calc_mode=0, currency_base="EUR", **base),
            "GOLD#": NT(name="GOLD#", path="Metals\\GOLD#", trade_calc_mode=2, currency_base="XAU",
                        **{**base, "digits": 2, "point": 0.01, "trade_contract_size": 100.0}),
            "AAPL": NT(name="AAPL", path="Stocks\\US\\AAPL", trade_calc_mode=32, currency_base="USD",
                       **{**base, "digits": 2, "point": 0.01, "trade_contract_size": 1.0}),
        }
        self.px = {"EURUSD": (1.08000, 1.08016), "GOLD#": (2050.10, 2050.40), "AAPL": (190.00, 190.10)}
        self.lev = {"EURUSD": 1000, "GOLD#": 400, "AAPL": 20}
        self.tick_ms = {n: self.now_server_ms - 1000 for n in self.syms}
        self.positions: list[NT] = []
        self.sent: list[dict] = []
        self.selected: set[str] = set()

    def initialize(self, path=None, portable=False, timeout=None):
        self.up = self.can_init
        return self.up

    def shutdown(self):
        self.up = False

    def last_error(self):
        return (1, "Success")

    def terminal_info(self):
        return NT(connected=True, trade_allowed=True, build=4000, ping_last=900) if self.up else None

    def account_info(self):
        return NT(trade_mode=self.mode, login=12345678, currency="JPY", leverage=1000, balance=10000.0, credit=0.0,
                  profit=0.0, equity=10000.0, margin=0.0, margin_free=10000.0, margin_level=0.0, margin_so_call=50.0,
                  margin_so_so=20.0, margin_so_mode=0, margin_mode=2, limit_orders=200, company="XM",
                  server="XMTrading-MT5 3", trade_allowed=True, trade_expert=True, name="SECRET HOLDER")

    def symbols_get(self):
        return list(self.syms.values())

    def symbol_select(self, name, on):
        if name in self.syms:
            self.selected.add(name)
            return True
        return False

    def symbol_info(self, name):
        return self.syms.get(name)

    def symbol_info_tick(self, name):
        if name not in self.syms:
            return None
        b, a = self.px[name]
        return NT(bid=b, ask=a, time_msc=self.tick_ms[name], time=self.tick_ms[name] // 1000)

    def _usd_jpy(self, name):
        return 155.0                                    # every profit currency here is USD; account JPY

    def order_calc_margin(self, typ, name, vol, px):
        return px * self.syms[name].trade_contract_size * vol * self._usd_jpy(name) / self.lev[name]

    def order_calc_profit(self, typ, name, vol, p0, p1):
        return (p1 - p0) * self.syms[name].trade_contract_size * vol * self._usd_jpy(name)

    def copy_rates_range(self, name, tf, frm, to):
        step = {1: 60, 16385: 3600, 16408: 86400}[tf]
        t0 = (self.now_server_ms // 1000 // step) * step          # the forming bar
        times = [t for t in range(t0 - 5 * step, t0 + 1, step) if frm <= t <= to]
        return np.array([(t, 1.0, 1.1, 0.9, 1.05, 10, 16, 0) for t in times], dtype=RATE_DTYPE)

    def positions_get(self, ticket=None):
        return [p for p in self.positions if ticket is None or p.ticket == ticket]

    def order_send(self, req):
        self.sent.append(dict(req))
        if self.reject_fok and req["type_filling"] == 0:
            return NT(retcode=10030, comment="Unsupported filling mode", price=0.0, volume=0.0, order=0, deal=0)
        if "position" in req:
            self.positions = [p for p in self.positions if p.ticket != req["position"]]
        else:
            self.positions.append(NT(ticket=100 + len(self.sent), symbol=req["symbol"], type=req["type"],
                                     volume=req["volume"], price_open=req["price"], sl=req.get("sl", 0.0), tp=0.0,
                                     price_current=req["price"], profit=0.0, swap=0.0, magic=req["magic"],
                                     comment=req["comment"], time_msc=self.now_server_ms))
        return NT(retcode=10009, comment="Request executed", price=req["price"], volume=req["volume"],
                  order=100 + len(self.sent), deal=200 + len(self.sent))


NOW = utc(2026, 12, 16, 10, 0, 30)          # a Wednesday (FX open), winter: server = UTC+2


@pytest.fixture
def bridge():
    fake = FakeMT5(NOW)
    srv = make_server(MT5Terminal("C:/x/terminal64.exe", mt5=fake), 0)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    yield fake, FxBridge("t", srv.server_port, timeout=10)
    srv.shutdown()
    srv.server_close()


def test_bridge_read_endpoints(bridge):
    fake, br = bridge
    h = br.health()
    assert h["demo"] and h["login_tail"] == "5678" and h["leverage"] == 1000 and h["currency"] == "JPY"
    assert "name" not in br.account()                   # the holder's name never leaves the bridge
    assert {s["name"] for s in br.symbols()} == {"EURUSD", "GOLD#", "AAPL"}
    q = br.quotes(["EURUSD", "NOPE"])
    assert [x["symbol"] for x in q] == ["EURUSD"] and q[0]["ask"] == 1.08016
    sp = {s["name"]: s for s in br.specs(["EURUSD", "GOLD#", "AAPL"])}
    assert sp["EURUSD"]["notional_1lot"] / sp["EURUSD"]["margin_1lot"] == pytest.approx(1000)
    assert sp["AAPL"]["notional_1lot"] / sp["AAPL"]["margin_1lot"] == pytest.approx(20)
    bars = br.rates("EURUSD", "H1", 0, 10**12)
    assert len(bars) == 6 and set(bars[0]) >= {"time", "open", "tick_volume", "spread"}
    with pytest.raises(FxBridgeError) as e:
        br.rates("EURUSD", "W9", 0, 1)
    assert e.value.status == 400


def test_bridge_orders_demo_only_with_magic_prefix_and_filling_fallback(bridge):
    fake, br = bridge
    r = br.order(symbol="EURUSD", side="buy", volume=0.01, sl=1.07, magic=7, comment="botterter:t")
    assert r["result"]["retcode"] == 10009 and [s["type_filling"] for s in fake.sent] == [0, 1]   # FOK refused
    ticket = fake.positions[0].ticket
    for bad in ({"magic": 0, "comment": "botterter:t"}, {"magic": 7, "comment": "manual"}):
        with pytest.raises(FxBridgeError) as e:
            br.order(symbol="EURUSD", side="buy", volume=0.01, **bad)
        assert e.value.status == 403
    with pytest.raises(FxBridgeError) as e:                 # someone else's position
        br.order(close_ticket=ticket, magic=8, comment="botterter:t")
    assert e.value.status == 403 and fake.positions
    br.order(close_ticket=ticket, magic=7, comment="botterter:t")
    assert not fake.positions and fake.sent[-1]["position"] == ticket and fake.sent[-1]["type"] == 1
    fake.mode = 2                                           # a REAL account: never
    with pytest.raises(FxBridgeError) as e:
        br.order(symbol="EURUSD", side="buy", volume=0.01, magic=7, comment="botterter:t")
    assert e.value.status == 403 and "DEMO" in str(e.value)


def test_bridge_rejects_browser_style_requests_and_reports_a_dead_terminal(bridge):
    fake, br = bridge
    op = build_opener(ProxyHandler({}))
    url = f"http://127.0.0.1:{br.port}/order"
    body = json.dumps({"symbol": "EURUSD", "side": "buy", "volume": 0.01, "magic": 7, "comment": "botterter:x"})
    with pytest.raises(HTTPError) as e:                     # a cross-site "simple request" (text/plain)
        op.open(Request(url, data=body.encode(), method="POST", headers={"Content-Type": "text/plain"}), timeout=5)
    assert e.value.code == 415
    with pytest.raises(HTTPError) as e:                     # DNS rebinding: a foreign Host header
        op.open(Request(f"http://127.0.0.1:{br.port}/health", headers={"Host": "evil.example"}), timeout=5)
    assert e.value.code == 403
    assert not fake.sent
    fake.up, fake.can_init = False, False
    with pytest.raises(FxBridgeError) as e2:
        br.health()
    assert e2.value.status == 503
    with pytest.raises(FxBridgeError) as e3:
        FxBridge("gone", 1, timeout=2).health()
    assert e3.value.status is None


# ------------------------------------------------------------------ collector
class InProcClient:
    """The client's methods straight on an MT5Terminal (no HTTP)."""

    def __init__(self, fake):
        self.t = MT5Terminal("x", mt5=fake)

    def __getattr__(self, k):
        return getattr(self.t, k)


def test_collector_and_demo_test_use_the_tradable_twin(tmp_path, bridge):
    fake, br = bridge
    g = fake.syms["GOLD#"]
    fake.syms = {"GOLD": NT(**{**g._asdict(), "name": "GOLD", "trade_mode": 0}), **fake.syms}   # disabled, listed first
    fake.px["GOLD"], fake.lev["GOLD"], fake.tick_ms["GOLD"] = fake.px["GOLD#"], 400, fake.tick_ms["GOLD#"]
    cfg = load_fx_settings(_cfg_root(tmp_path))
    col = Collector(cfg, tmp_path / "data", tmp_path / "state", bridges={"b1": InProcClient(fake)}, now_ms=lambda: NOW)
    col.refresh_specs("b1")
    assert sorted(col.uni["b1"]) == ["AAPL", "EURUSD", "GOLD#"]
    from botterter.fx.cli import demo_test
    cfg["bridges"]["b1"]["port"] = br.port
    demo_test(cfg, "b1", "GOLD")
    assert {s["symbol"] for s in fake.sent} == {"GOLD#"}


def test_collector_specs_quotes_bars(tmp_path):
    cfg = load_fx_settings(_cfg_root(tmp_path))
    fake = FakeMT5(NOW)
    col = Collector(cfg, tmp_path / "data", tmp_path / "state", bridges={"b1": InProcClient(fake)}, now_ms=lambda: NOW)
    col.refresh_specs("b1")
    assert {u["symbol"]: u["class"] for u in col.uni["b1"].values()} == {"EURUSD": "forex", "GOLD": "metal",
                                                                         "AAPL": "stock"}
    assert col.poll_quotes("b1") == 2                       # EURUSD, GOLD (AAPL is a slow class)
    assert col.poll_quotes("b1") == 0                       # unchanged ticks are not written again
    assert col.poll_quotes("b1", slow=True) == 1
    assert col.status["b1"]["offset_ok"] and col.status["b1"]["offset_measured"] == "UTC+2"
    q = [r for r in col.buf[("fx_quotes", "b1")] if r["symbol"] == "EURUSD"][0]
    assert q["ts"] == NOW - 1000                             # server clock converted back to UTC
    n = col.poll_bars("b1")
    bars = col.buf[("fx_bars", "b1")]
    assert n == len(bars) and bars and all(r["ts"] + {"M1": 60_000, "H1": H, "D1": 86_400_000}[r["tf"]] <= NOW
                                            for r in bars)  # no forming bar
    h1 = sorted(r["ts"] for r in bars if r["tf"] == "H1" and r["symbol"] == "EURUSD")
    assert h1[-1] == utc(2026, 12, 16, 9) and col.state["bars"]["b1|EURUSD|H1"] == h1[-1]
    col.flush()
    from botterter.data.query import connect

    con = connect(tmp_path / "data", respect_cutoff=False)
    lev = dict(con.execute("select symbol, leverage from fx_symbols").fetchall())
    assert lev["EURUSD"] == pytest.approx(1000) and lev["AAPL"] == pytest.approx(20)
    assert con.execute("select count(*) from fx_quotes where exchange = 'b1'").fetchone()[0] == 3
    assert json.loads((tmp_path / "state" / "collect_state.json").read_text())["bars"]


def test_collector_flags_a_wrong_server_clock(tmp_path):
    cfg = load_fx_settings(_cfg_root(tmp_path, "server_time: fixed:+3\n"))
    col = Collector(cfg, tmp_path / "data", tmp_path / "state", bridges={"b1": InProcClient(FakeMT5(NOW))},
                    now_ms=lambda: NOW)
    col.poll_quotes("b1")
    st = col.status["b1"]
    assert not st["offset_ok"] and st["offset_measured"] == "UTC+2" and st["offset_rule"] == "UTC+3"


# ------------------------------------------------------------------ Dukascopy
def bi5(records: list[tuple]) -> bytes:
    raw = b"".join(struct.pack(">IIIIIf", *r) for r in records)
    return lzma.compress(raw, format=lzma.FORMAT_ALONE)


def test_decode_and_merge_drop_filler_rows():
    start = utc(2024, 1, 2)
    bid = duka.decode(bi5([(0, 110000, 110010, 109990, 110020, 5.0), (3600, 110010, 110010, 110010, 110010, 0.0)]),
                      start, 1e5)
    assert bid["open"].tolist() == [1.1, 1.1001] and bid["low"].iloc[0] == pytest.approx(1.0999)
    assert bid["high"].iloc[0] == pytest.approx(1.1002) and bid["ts"].tolist() == [start, start + H]
    ask = duka.decode(bi5([(0, 110002, 110012, 109992, 110022, 4.0), (3600, 110012, 110012, 110012, 110012, 0.0)]),
                      start, 1e5)
    m = duka.merge_sides(bid, ask)
    assert len(m) == 1 and m["ask_open"].iloc[0] == pytest.approx(1.10002) and list(m.columns) == duka.COLUMNS
    assert duka.decode(None, start, 1e5).empty


class FakeFeed:
    def __init__(self, missing=(), throttle=False):
        self.missing, self.throttle, self.urls = set(missing), throttle, []

    def __call__(self, req, timeout):
        url = req.full_url
        self.urls.append(url)
        if self.throttle:
            raise HTTPError(url, 503, "busy", {}, None)
        if any(m in url for m in self.missing):
            raise HTTPError(url, 404, "missing", {}, None)
        base = 110000 if "BID" in url else 110002
        return io.BytesIO(bi5([(0, base, base + 5, base - 5, base + 9, 1.0), (60, base, base, base, base, 2.0)]))


def test_dukascopy_update_is_resumable(tmp_path):
    cfg = load_fx_settings(_cfg_root(tmp_path))
    feed = FakeFeed(missing=["/2024/00/"])                  # Jan 2024: before the instrument's history
    f = duka.Fetcher(sleep_s=0, retries=0, backoff_s=0, opener=feed)
    res = duka.update(tmp_path / "data", cfg, tf="H1", instruments=["EURUSD"], start="2024-01-01", fetcher=f,
                      today=date(2024, 3, 15))
    assert res["files"] == 2 and res["stopped"] is None        # Jan (empty) and Feb; March is not finished
    jan = duka.file_path(tmp_path / "data", "H1", "EURUSD", date(2024, 1, 1))
    assert pq.read_table(jan).num_rows == 0
    n = len(feed.urls)
    res = duka.update(tmp_path / "data", cfg, tf="H1", instruments=["EURUSD"], start="2024-01-01", fetcher=f,
                      today=date(2024, 3, 15))
    assert res["files"] == 0 and res["skipped"] == 2 and len(feed.urls) == n
    # M1: the current month is written partial and extended on the next day
    m1 = duka.update(tmp_path / "data", cfg, tf="M1", start="2024-03-01", fetcher=f, today=date(2024, 3, 4))
    p = duka.file_path(tmp_path / "data", "M1", "EURUSD", date(2024, 3, 1))
    assert m1["files"] == 1 and pq.read_table(p).num_rows == 6 and p.with_suffix(".partial").exists()
    duka.update(tmp_path / "data", cfg, tf="M1", start="2024-03-01", fetcher=f, today=date(2024, 3, 5))
    assert pq.read_table(p).num_rows == 8
    from botterter.data.query import connect

    con = connect(tmp_path / "data", respect_cutoff=False)
    assert con.execute("select count(*), min(symbol) from fx_duka where tf = 'M1'").fetchone() == (8, "EURUSD")
    with pytest.raises(ValueError, match="scale"):
        duka.update(tmp_path / "data", cfg, tf="H1", instruments=["GBPUSD"], fetcher=f)


def test_dukascopy_throttling_stops_the_run(tmp_path):
    cfg = load_fx_settings(_cfg_root(tmp_path))
    f = duka.Fetcher(sleep_s=0, retries=1, backoff_s=0, opener=FakeFeed(throttle=True))
    res = duka.update(tmp_path / "data", cfg, tf="H1", instruments=["EURUSD"], start="2024-01-01", fetcher=f,
                      today=date(2024, 3, 15))
    assert res["files"] == 0 and "503" in res["stopped"]


def test_duka_fetches_the_head_of_m1_first(tmp_path):
    # 2026-12-20 auto-fix: `fx duka` fetched every instrument's H1 since 2015 before any M1, so XAUUSD M1 (human
    # decision: "downloaded before the others") never came while Dukascopy kept refusing the H1 backlog.
    from botterter.fx.cli import duka_passes

    cfg = load_fx_settings(_cfg_root(tmp_path))
    cfg["dukascopy"]["m1"] = ["USDJPY", "EURUSD"]
    assert duka_passes(cfg, ["H1", "M1"], None) == [
        ("M1", ["USDJPY"]), ("H1", ["USDJPY"]), ("H1", ["EURUSD"]), ("M1", ["EURUSD"])]
    assert duka_passes(cfg, ["H1"], None) == [("H1", ["USDJPY"]), ("H1", ["EURUSD"])]
    assert duka_passes(cfg, ["H1", "M1"], ["EURUSD"]) == [("H1", ["EURUSD"]), ("M1", ["EURUSD"])]
    real = load_fx_settings()
    assert duka_passes(real, ["H1", "M1"], None)[0] == ("M1", ["XAUUSD"])
