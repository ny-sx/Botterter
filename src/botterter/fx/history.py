"""FX history for the gate and research (stage 2, 2026-12-18): Dukascopy candles turned into the bars the engine
would have passed to a strategy.

- Source: `fx_duka` (fx/dukascopy.py). H1 since 2015 serves H1 / H4 / D1; M1 since 2024 (10 instruments) serves
  M5 / M15 / M30. XM symbols map to Dukascopy instruments by `dukascopy.xm_map` (identical names need no entry).
- Bars are cut on the trade server's clock (config/fx.yaml server_time), like MT5's: H4 starts at 00, 04, ..
  server time, D1 at the server's midnight (17:00 New York). Index = bar open in UTC ms, as in the engine.
- Prices are Dukascopy's BID candles (MT5 bars are bid bars too); `spread` = ask close - bid close of the bar's last
  source candle. Dukascopy is an ECN feed: its spreads are tighter than XM's, so costs are floored (fx/backtest.py).
  `volume` = Dukascopy's volume summed over the bar: its own scale, not XM's tick count (relative use only).
- A bucket the data ends inside (the newest, unfinished bar) is dropped: every bar here is a closed bar.
- The view is cut like the Binance bulk data: research sessions see it up to `bulk.confirm_days` before now; the FX
  gate reads all of it (respect_cutoff=False) and keeps the newest year as its holdout.
"""
from __future__ import annotations

import logging

import duckdb
import numpy as np
import pandas as pd

from .servertime import server_to_utc_ms, utc_to_server_ms
from .settings import TIMEFRAMES_S
from .strategy import FxBars

log = logging.getLogger(__name__)
SOURCE = {"M5": "M1", "M15": "M1", "M30": "M1", "H1": "H1", "H4": "H1", "D1": "H1"}
BAR_COLS = ["ts", "open", "high", "low", "close", "spread_price", "volume"]


class FxHistory:
    def __init__(self, cfg: dict, con: duckdb.DuckDBPyConnection):
        self.cfg, self.con = cfg, con
        self.rule = cfg["server_time"]
        self.xm_map = dict(cfg["dukascopy"].get("xm_map") or {})
        self._raw: dict[tuple[str, str], pd.DataFrame] = {}
        self._bars: dict[tuple[str, str], pd.DataFrame] = {}

    @classmethod
    def load(cls, cfg: dict | None = None, data_dir=None, respect_cutoff: bool = True) -> "FxHistory":
        from ..data.query import connect
        from .settings import load_fx_settings

        return cls(cfg or load_fx_settings(), connect(data_dir, respect_cutoff=respect_cutoff))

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
            self._raw[key] = d.drop_duplicates("ts", keep="last").reset_index(drop=True)
        return self._raw[key]

    def symbol_bars(self, sym: str, tf: str) -> pd.DataFrame:
        """Closed bars of one symbol in timeframe tf: ts, open, high, low, close, spread_price, volume."""
        key = (sym, tf)
        if key in self._bars:
            return self._bars[key]
        src = SOURCE[tf]
        d = self.raw(sym, src)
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
        """The newest fx_symbols row per symbol (swaps, point, currencies); empty when XM was never collected."""
        try:
            d = self.con.execute(
                "select * exclude (rn) from (select *, row_number() over (partition by symbol order by ts desc) rn "
                "from fx_symbols" + (" where exchange = ?" if bridge else "") + ") where rn = 1",
                [bridge] if bridge else []).df()
        except duckdb.Error:
            return pd.DataFrame()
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
