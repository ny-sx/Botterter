"""FX history for the gate and research (stage 2, 2026-12-18): Dukascopy candles turned into the bars the engine
would have passed to a strategy.

- Source: `fx_duka` (fx/dukascopy.py). H1 since 2015 serves H1 / H4 / D1; M1 since 2024 (10 instruments) serves
  M1 (2026-12-20, the GOLD EA lane's research) / M5 / M15 / M30. XM symbols map to Dukascopy instruments by `dukascopy.xm_map` (identical names need no entry).
- Bars are cut on the trade server's clock (config/fx.yaml server_time), like MT5's: H4 starts at 00, 04, ..
  server time, D1 at the server's midnight (17:00 New York). Index = bar open in UTC ms, as in the engine.
- Prices are Dukascopy's BID candles (MT5 bars are bid bars too); `spread` = ask close - bid close of the bar's last
  source candle. Dukascopy is an ECN feed: its spreads are tighter than XM's, so costs are floored (fx/backtest.py).
  `volume` = Dukascopy's volume summed over the bar: its own scale, not XM's tick count (relative use only).
- A bucket the data ends inside (the newest, unfinished bar) is dropped: every bar here is a closed bar.
- Where Dukascopy has no candles for a symbol (or covers over a year less than XM's H1), XM's own bars stand in (fx/xm_history.py, design review C, human
  decision 2026-12-19): H1 / H4 from XM H1 (~2021-12+), D1 from XM D1 (~2007+), spread = the bar's spread in points
  x point, volume = tick volume. `sources` records which symbol x timeframe came from where (gate report).
- The view is cut like the Binance bulk data: research sessions see it up to `bulk.confirm_days` before now; the FX
  gate reads all of it (respect_cutoff=False) and keeps the newest year as its holdout.
"""
from __future__ import annotations

import logging
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from .servertime import server_to_utc_ms, utc_to_server_ms
from .settings import TIMEFRAMES_S
from .strategy import FxBars

log = logging.getLogger(__name__)
SOURCE = {"M1": "M1", "M5": "M1", "M15": "M1", "M30": "M1", "H1": "H1", "H4": "H1", "D1": "H1"}
BAR_COLS = ["ts", "open", "high", "low", "close", "spread_price", "volume"]


def _span(d: pd.DataFrame) -> int:
    """Milliseconds from the first to the last candle (ts sorted)."""
    return int(d["ts"].iloc[-1]) - int(d["ts"].iloc[0])


class FxHistory:
    def __init__(self, cfg: dict, con: duckdb.DuckDBPyConnection, data_dir=None, end_ms: int | None = None):
        self.cfg, self.con = cfg, con
        self.rule = cfg["server_time"]
        self.xm_map = dict(cfg["dukascopy"].get("xm_map") or {})
        self.data_dir = data_dir                 # XM fallback (fx_xm_hist) only when given
        self.end_ms = end_ms                     # the research cut applied to the XM fallback
        self.xm_bridge = str(cfg["dukascopy"].get("xm_bridge") or "xm_std_demo")
        self.sources: dict[tuple[str, str], str] = {}
        self._raw: dict[tuple[str, str], pd.DataFrame] = {}
        self._bars: dict[tuple[str, str], pd.DataFrame] = {}
        self._point: dict[str, float] | None = None

    @classmethod
    def load(cls, cfg: dict | None = None, data_dir=None, respect_cutoff: bool = True) -> "FxHistory":
        from ..config import load_settings
        from ..data.query import bulk_cutoff_ms, connect
        from .settings import load_fx_settings

        return cls(cfg or load_fx_settings(), connect(data_dir, respect_cutoff=respect_cutoff),
                   data_dir=data_dir or load_settings().data_dir,
                   end_ms=bulk_cutoff_ms() if respect_cutoff else None)

    def instrument(self, sym: str) -> str:
        return self.xm_map.get(sym, sym)

    def raw(self, sym: str, src: str) -> pd.DataFrame:
        """Dukascopy candles of one symbol: ts (UTC ms, candle open), bid_open .. bid_close, ask_close, volume."""
        key = (sym, src)
        if key not in self._raw:
            try:
                d = self.con.execute(
                    "select ts, bid_open, bid_high, bid_low, bid_close, ask_close, volume from fx_duka "
                    "where tf = ? and symbol = ? order by ts", [src, self.instrument(sym)]).df()
            except duckdb.CatalogException:          # no fx_duka view: no Dukascopy data on this machine
                d = pd.DataFrame(columns=["ts", "bid_open", "bid_high", "bid_low", "bid_close", "ask_close", "volume"])
            d = d.drop_duplicates("ts", keep="last").reset_index(drop=True)
            self.sources[key] = "dukascopy"
            if src == "H1":                     # XM's bars when Dukascopy has none or a year less (a stalled download)
                x = self._xm(sym, "H1", record=False)
                # auto-fix 2026-12-20: compare the covered spans, not only the starts. A Dukascopy fragment that
                # starts before XM but ends early (EURUSD: 2015-01-01 .. 2015-02-26, 984 H1 bars) kept the
                # history at 2 months (41 D1 bars) while XM had H1 since 2021-12 and D1 since 2006.
                if len(x) and (d.empty or _span(x) > _span(d) + 365 * 86_400_000):
                    d = x
                    self.sources[key] = self._xm_source(sym)
            self._raw[key] = d
        return self._raw[key]

    def _xm_source(self, sym: str) -> str:
        from . import xm_history

        return f"xm:{self.xm_bridge}:{self.xm_symbol(sym)}"

    def xm_symbol(self, sym: str) -> str:
        """XM's own name of `sym`: a strategy's XM canonical name (a key of xm_map, e.g. GOLD) is XM's name itself; a
        Dukascopy name (the sweep's, e.g. XAUUSD) maps through xm_history.XM_FOR_DUKA. (2026-12-20: this used to
        return xm_map's Dukascopy name for an XM name, harmless while xm_map was empty, wrong once GOLD: XAUUSD was
        added.)"""
        from . import xm_history

        return sym if sym in self.xm_map else xm_history.xm_name(sym)

    def _xm(self, sym: str, tf: str, record: bool = True) -> pd.DataFrame:
        """XM's bars of `sym` in the raw-candle columns (bid OHLC, ask_close = close + spread x point)."""
        empty = pd.DataFrame(columns=["ts", "bid_open", "bid_high", "bid_low", "bid_close", "ask_close", "volume"])
        if self.data_dir is None:
            return empty
        from . import xm_history

        name = self.xm_symbol(sym)
        x = xm_history.load(self.data_dir, self.xm_bridge, tf, name, self.end_ms)
        if x.empty:
            return empty
        if self._point is None:
            self._point = self._xm_points()
        pt = self._point.get(name, 0.0)
        if record:
            self.sources[(sym, tf)] = f"xm:{self.xm_bridge}:{name}"
        return pd.DataFrame({"ts": x["ts"].astype("int64"), "bid_open": x["open"], "bid_high": x["high"],
                             "bid_low": x["low"], "bid_close": x["close"],
                             "ask_close": x["close"] + x["spread"].astype(float) * pt,
                             "volume": x["tick_volume"].astype(float)})

    def _xm_points(self) -> dict[str, float]:
        """XM's point (price of one spread point) per symbol of the bridge, read from fx_symbols WITHOUT the research
        cut. auto-fix 2026-12-20: through the cut view fx_symbols (collected since 2026-12-18) stays empty in research
        sessions until ~2027-02, so every XM bar had spread 0 there (AUDNZD, USDTRY, GOLD ... H1 / D1: 100 %) and the
        sweep fell back to the asset-class floors. The point is the instrument's spec, not market data: no look-ahead."""
        from ..data.query import dataset_glob, has_files

        data_dir = Path(self.data_dir)
        if not has_files(data_dir, "fx_symbols"):
            return {}
        try:
            d = self.con.execute(
                "select symbol, point from read_parquet(?, hive_partitioning=true, union_by_name=true) "
                "where exchange = ? and point > 0 qualify row_number() over (partition by symbol order by ts desc) = 1",
                [dataset_glob(data_dir, "fx_symbols"), self.xm_bridge]).df()
        except duckdb.Error as e:
            log.warning("fx_symbols unreadable, XM spreads set to 0: %s", e)
            return {}
        return {str(r.symbol): float(r.point) for r in d.itertuples()}

    def symbol_bars(self, sym: str, tf: str) -> pd.DataFrame:
        """Closed bars of one symbol in timeframe tf: ts, open, high, low, close, spread_price, volume."""
        key = (sym, tf)
        if key in self._bars:
            return self._bars[key]
        src = SOURCE[tf]
        d = self.raw(sym, src)
        if tf == "D1" and self.sources.get((sym, src), "dukascopy") != "dukascopy":
            d, src = self._xm(sym, "D1"), "D1"           # XM's own D1 bars: ~14 years more than its H1
        if d.empty:
            out = pd.DataFrame(columns=BAR_COLS)
        elif tf == src:
            out = pd.DataFrame({"ts": d["ts"].astype("int64"), "open": d["bid_open"], "high": d["bid_high"],
                                "low": d["bid_low"], "close": d["bid_close"],
                                "spread_price": d["ask_close"] - d["bid_close"], "volume": d["volume"].astype(float)})
        else:
            step = TIMEFRAMES_S[tf] * 1000
            src_step = TIMEFRAMES_S[src] * 1000
            srv = utc_to_server_ms(d["ts"].to_numpy(dtype="int64"), self.rule)
            g = d.assign(b=srv // step * step).groupby("b", sort=True)
            agg = pd.DataFrame({"open": g["bid_open"].first(), "high": g["bid_high"].max(), "low": g["bid_low"].min(),
                                "close": g["bid_close"].last(), "ask": g["ask_close"].last(),
                                "volume": g["volume"].sum()})
            data_end = int(srv[-1]) + src_step                 # the end of the newest source candle (server clock)
            agg = agg[agg.index.to_numpy() + step <= data_end]   # the bucket the data ends inside is not closed
            out = pd.DataFrame({"ts": server_to_utc_ms(agg.index.to_numpy(dtype="int64"), self.rule),
                                "open": agg["open"].to_numpy(), "high": agg["high"].to_numpy(),
                                "low": agg["low"].to_numpy(), "close": agg["close"].to_numpy(),
                                "spread_price": (agg["ask"] - agg["close"]).to_numpy(),
                                "volume": agg["volume"].to_numpy(dtype=float)})
        out = out.reset_index(drop=True)
        self._bars[key] = out
        return out

    def bars(self, tf: str, symbols: list[str], extra: dict | None = None) -> FxBars:
        """FxBars of the symbols in tf, plus the other timeframes in `extra` (tf -> anything, e.g. the strategy's
        EXTRA_TIMEFRAMES): the whole history, which the gate cuts as the engine would (FxBars.asof)."""
        rows = {s: self.symbol_bars(s, tf) for s in symbols}
        ex = {t: FxBars.from_rows(t, {s: self.symbol_bars(s, t) for s in symbols}) for t in (extra or {})}
        return FxBars.from_rows(tf, rows, ex)

    def missing(self, symbols: list[str], tf: str) -> list[str]:
        return [s for s in symbols if self.symbol_bars(s, tf).empty]

    # ------------------------------------------------------------------ point-in-time XM data, when collected
    def latest_specs(self, bridge: str | None = None) -> pd.DataFrame:
        """The newest fx_symbols row per symbol (swaps, point, currencies); empty when XM was never collected.
        auto-fix 2026-12-20: read WITHOUT the research cut, like _xm_points: through the cut view fx_symbols
        (collected since 2026-12-18) was empty in research sessions, so `fx backtest --dry-run` charged no swaps at
        all ("fx_symbols missing"). Specs and swaps are not market data (the rules keep them visible); the price
        columns stay NULL when this history is cut."""
        from ..data.query import PRICE_COLUMNS_HIDDEN, dataset_glob, has_files

        src, params = "fx_symbols", []
        if self.data_dir is not None and has_files(Path(self.data_dir), "fx_symbols"):
            src = "read_parquet(?, hive_partitioning=true, union_by_name=true)"
            params = [dataset_glob(Path(self.data_dir), "fx_symbols")]
        try:
            d = self.con.execute(
                "select * exclude (rn) from (select *, row_number() over (partition by symbol order by ts desc) rn "
                f"from {src}" + (" where exchange = ?" if bridge else "") + ") where rn = 1",
                params + ([bridge] if bridge else [])).df()
        except duckdb.Error:
            return pd.DataFrame()
        if self.end_ms is not None:
            for c in PRICE_COLUMNS_HIDDEN["fx_symbols"]:
                if c in d.columns:
                    d[c] = np.nan
        return d.set_index("symbol") if len(d) else pd.DataFrame()

    def xm_spread_frac(self, symbols: list[str], bridge: str | None = None) -> dict[str, float]:
        """Median (ask - bid) / mid of XM's recorded quotes per symbol: the measured cost floor (fx_quotes)."""
        if not symbols:
            return {}
        try:
            q = ("select symbol, median((ask - bid) / ((ask + bid) / 2)) m, count(*) n from fx_quotes "
                 "where ask > bid and bid > 0 and list_contains(?, symbol)"
                 + (" and exchange = ?" if bridge else "") + " group by symbol")
            d = self.con.execute(q, [list(symbols)] + ([bridge] if bridge else [])).df()
        except duckdb.Error:
            return {}
        return {r.symbol: float(r.m) for r in d.itertuples() if r.n >= 1000 and np.isfinite(r.m)}

    def calendar(self) -> pd.DataFrame | None:
        try:
            return self.con.execute("select * from fx_calendar order by ts").df()
        except duckdb.Error:
            return None
