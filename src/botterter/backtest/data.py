"""MarketData: wide (time x symbol) panels for strategies, aligned without look-ahead.

Conventions
- Index = bar OPEN time (UTC DatetimeIndex). A bar's information is available at open + tf.
- Anything sampled at points in time (funding settlements, ctx snapshots) is aligned "as of bar close":
  value at row t = latest observation with timestamp <= close of bar t.
"""
from __future__ import annotations

from functools import cached_property

import duckdb
import numpy as np
import pandas as pd

from ..adapters.base import TF_MS
from ..data.query import connect

EXEC_VENUE = "hyperliquid"


def _to_index(ts_ms) -> pd.DatetimeIndex:
    # pandas 3 defaults to microsecond resolution; force ns so .asi8 / arithmetic behave as most code expects
    return pd.to_datetime(np.asarray(ts_ms, dtype="int64"), unit="ms", utc=True).as_unit("ns")


class MarketData:
    def __init__(self, timeframe: str, start_ms: int, end_ms: int, symbols: list[str] | None = None,
                 con: duckdb.DuckDBPyConnection | None = None, frames: dict | None = None,
                 venue: str = EXEC_VENUE):
        """venue: whose prices/funding/ctx back `close`, `bars()`, `funding_*()` and `ctx()` by default.
        The gate's long-history check uses venue="binanceusdm" (years of 1h history) with HL costs."""
        self.venue = venue
        self.timeframe = timeframe
        self.tf_ms = TF_MS[timeframe]
        self.start_ms = (start_ms // self.tf_ms) * self.tf_ms
        self.end_ms = (end_ms // self.tf_ms) * self.tf_ms
        self._con = con
        self._frames: dict = frames if frames is not None else {}
        self._symbols = symbols

    # ---- plumbing -------------------------------------------------------------
    @property
    def con(self) -> duckdb.DuckDBPyConnection:
        if self._con is None:
            self._con = connect()
        return self._con

    @cached_property
    def index(self) -> pd.DatetimeIndex:
        return _to_index(np.arange(self.start_ms, self.end_ms + 1, self.tf_ms))

    @property
    def close_times(self) -> pd.DatetimeIndex:
        return self.index + pd.Timedelta(milliseconds=self.tf_ms)

    @property
    def symbols(self) -> list[str]:
        return list(self.close.columns)

    def _sym_filter(self) -> str:
        if not self._symbols:
            return ""
        quoted = ", ".join("'" + s.replace("'", "''") + "'" for s in self._symbols)
        return f" and symbol in ({quoted})"

    def _cached(self, key, loader):
        if key not in self._frames:
            self._frames[key] = loader()
        return self._frames[key]

    # ---- bars -----------------------------------------------------------------
    def bars(self, exchange: str | None = None) -> dict[str, pd.DataFrame]:
        """open/high/low/close/volume panels. Missing bars: close forward-filled (only after the
        symbol's first bar), volume 0. Before listing everything is NaN."""
        exchange = exchange or self.venue

        def load():
            table = "candles" if self.timeframe == "1m" else f"candles_{self.timeframe}"
            df = self.con.execute(
                f"select ts, symbol, open, high, low, close, volume from {table} "
                f"where exchange = ? and ts between ? and ?{self._sym_filter()}",
                [exchange, self.start_ms, self.end_ms]).df()
            out = {}
            for f in ("open", "high", "low", "close", "volume"):
                w = df.pivot_table(index="ts", columns="symbol", values=f, aggfunc="last")
                w.index = _to_index(w.index)
                out[f] = w.reindex(self.index)
            listed = out["close"].ffill().notna()
            out["close"] = out["close"].ffill().where(listed)
            for f in ("open", "high", "low"):
                out[f] = out[f].fillna(out["close"]).where(listed)
            out["volume"] = out["volume"].fillna(0.0).where(listed)
            return out
        return self._cached(("bars", exchange), load)

    @property
    def close(self) -> pd.DataFrame:
        return self.bars(self.venue)["close"]

    def ref_close(self, exchange: str) -> pd.DataFrame:
        return self.bars(exchange)["close"].reindex(columns=self.close.columns)

    # ---- point-in-time series aligned as of bar close -----------------------
    def _asof(self, df: pd.DataFrame, value: str) -> pd.DataFrame:
        if df.empty:
            return pd.DataFrame(np.nan, index=self.index, columns=self.close.columns)
        w = df.pivot_table(index="ts", columns="symbol", values=value, aggfunc="last")
        w.index = _to_index(w.index)
        closes = self.close_times
        w = w.reindex(w.index.union(closes)).ffill().reindex(closes)
        w.index = self.index
        return w.reindex(columns=self.close.columns)

    def funding_rate_hourly(self, exchange: str | None = None) -> pd.DataFrame:
        """Latest settled funding rate as of each bar close, normalised to a per-hour rate
        (so HL 1h and CEX 8h funding are comparable). Annualise with * 24 * 365."""
        exchange = exchange or self.venue

        def load():
            df = self.con.execute(
                f"select ts, symbol, rate / coalesce(nullif(interval_h, 0), 8) as r from funding "
                f"where exchange = ? and ts between ? and ?{self._sym_filter()}",
                [exchange, self.start_ms - 7 * 86_400_000, self.end_ms + self.tf_ms]).df()
            return self._asof(df, "r")
        return self._cached(("funding_h", exchange), load)

    def funding_paid(self, exchange: str | None = None) -> pd.DataFrame:
        """Sum of funding rates SETTLED during each bar (positive = longs pay). Used for costs.
        A settlement at time S is charged to the bar whose (open, close] contains S."""
        exchange = exchange or self.venue

        def load():
            df = self.con.execute(
                f"select ts, symbol, rate from funding where exchange = ? and ts between ? and ?{self._sym_filter()}",
                [exchange, self.start_ms, self.end_ms + self.tf_ms]).df()
            if df.empty:
                return pd.DataFrame(0.0, index=self.index, columns=self.close.columns)
            s = (df["ts"] // 1000) * 1000  # settlements are stamped a few ms after the hour
            df["bar"] = ((s - 1) // self.tf_ms) * self.tf_ms
            w = df.pivot_table(index="bar", columns="symbol", values="rate", aggfunc="sum")
            w.index = _to_index(w.index)
            return w.reindex(index=self.index, columns=self.close.columns).fillna(0.0)
        return self._cached(("funding_paid", exchange), load)

    def ctx(self, field: str, exchange: str | None = None) -> pd.DataFrame:
        """market_ctx snapshot field (mark, open_interest_usd, premium, ...) as of bar close."""
        allowed = {"mark", "index", "mid", "funding_rate", "open_interest", "open_interest_usd", "premium",
                   "day_volume_usd"}
        if field not in allowed:
            raise ValueError(f"field must be one of {sorted(allowed)}")
        exchange = exchange or self.venue

        def load():
            df = self.con.execute(
                f'select ts, symbol, "{field}" as v from market_ctx '
                f"where exchange = ? and ts between ? and ?{self._sym_filter()}",
                [exchange, self.start_ms - 86_400_000, self.end_ms + self.tf_ms]).df()
            return self._asof(df, "v")
        return self._cached(("ctx", field, exchange), load)

    # ---- helpers for validation ---------------------------------------------
    def truncated(self, end_ts: pd.Timestamp) -> MarketData:
        """Copy that only contains data up to bar `end_ts` (for causality checks)."""
        end_ms = int(end_ts.value // 1_000_000)
        md = MarketData(self.timeframe, self.start_ms, end_ms, self._symbols, self._con, venue=self.venue)
        n = len(md.index)
        for key, val in self._frames.items():
            if isinstance(val, dict):
                md._frames[key] = {k: v.iloc[:n] for k, v in val.items()}
            else:
                md._frames[key] = val.iloc[:n]
        return md

    def bars_per_year(self) -> float:
        return 365 * 86_400_000 / self.tf_ms

    def daily_notional_usd(self) -> pd.Series:
        """Median daily notional volume per symbol over the window (liquidity tier for costs)."""
        b = self.bars(self.venue)
        usd = (b["volume"] * b["close"]).resample("1D").sum(min_count=1)
        return usd.median()
