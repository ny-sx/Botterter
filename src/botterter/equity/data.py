"""EqMarketData: daily US equity panels for equity strategies and hypotheses (stage 2).

Row t of every frame is trading day t (index = that date at 00:00 UTC, a label only) and holds what is known at the
CLOSE of day t (16:00 ET). Prices are backward-adjusted (splits and dividends: returns are total returns) except
`raw_close`. Use only rows <= t for a decision at t: the gate re-runs strategies on truncated data to check it.

Fields: open high low close (adjusted), raw_close, volume (shares), dollar_volume (USD traded).
Helpers: returns(), dollar_volume_median(n), tradable(min_usd), fx() (USD/JPY known at the close), market().

Research cutoff: load() hides rows newer than BOTTERTER_BULK_CUTOFF_MS / BOTTERTER_RESEARCH_CUTOFF_MS (set for
research sessions; the newest year is kept for confirmations and the gate holdout), unless respect_cutoff=False.

Survivorship: the symbols are today's selected universe (data/eq_selected.json: the most traded names now). The
past is seen through today's survivors, which flatters anything that buys past winners or large caps.
"""
from __future__ import annotations

from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from ..data.query import bulk_cutoff_ms, research_cutoff_ms
from . import klines, refdata

FIELDS = ("open", "high", "low", "close", "raw_close", "volume", "dollar_volume")
BARS_PER_YEAR = 252.0


def _cutoff() -> int | None:
    cuts = [c for c in (bulk_cutoff_ms(), research_cutoff_ms()) if c is not None]
    return min(cuts) if cuts else None


class EqMarketData:
    timeframe = "1d"

    def __init__(self, panel: dict[str, pd.DataFrame], usdjpy: pd.Series | None = None):
        missing = set(FIELDS) - set(panel)
        if missing:
            raise ValueError(f"panel lacks {sorted(missing)}")
        self._p = panel
        self._fx = usdjpy

    # ------------------------------------------------------------------------------------------------ loading
    @classmethod
    def load(cls, data_dir: Path | None = None, start: str = "2015-01-01", end_ms: int | None = None,
             respect_cutoff: bool = True, symbols: list[str] | None = None, market: str = "US") -> "EqMarketData":
        from ..config import load_settings

        data_dir = data_dir or load_settings().data_dir
        files = sorted((data_dir / klines.DATASET / "ktype=1d").glob("year=*/*.parquet"))
        if not files:
            raise FileNotFoundError(f"no daily eq_klines under {data_dir} (run botterter eq update)")
        cut = _cutoff() if respect_cutoff else None
        ends = [c for c in (cut, end_ms) if c is not None]
        where = [f"market = '{market}'", f"date >= '{start}'"]
        if ends:
            where.append(f"ts_close <= {int(min(ends))}")
        if symbols:
            where.append("symbol in (" + ", ".join(f"'{s}'" for s in symbols) + ")")
        flist = ", ".join(f"'{p.as_posix()}'" for p in files)
        df = duckdb.connect().execute(
            f"select date, symbol, open, high, low, close, volume, turnover, adj_factor "
            f"from read_parquet([{flist}], union_by_name=true) where {' and '.join(where)}").df()
        if df.empty:
            raise ValueError("no daily bars in the requested window")
        f = df["adj_factor"].where(df["adj_factor"] > 0)
        f = f.fillna(df.groupby("symbol")["adj_factor"].transform(lambda s: s.ffill().bfill())).fillna(1.0)
        df = df.assign(raw_close=df["close"], dollar_volume=df["turnover"],
                       open=df["open"] * f, high=df["high"] * f, low=df["low"] * f, close=df["close"] * f)
        df["t"] = pd.to_datetime(df["date"], utc=True)
        panel = {c: df.pivot_table(index="t", columns="symbol", values=c, aggfunc="last").sort_index()
                 for c in FIELDS}
        idx = panel["close"].index
        cols = sorted(panel["close"].columns)
        panel = {k: v.reindex(index=idx, columns=cols) for k, v in panel.items()}
        fx = None
        p = data_dir / refdata.FX_FILE
        if p.exists():
            x = pd.read_parquet(p)
            fx = pd.Series(x["rate"].to_numpy(), index=pd.to_datetime(x["ts"], unit="ms", utc=True)).sort_index()
        return cls(panel, fx)

    # ------------------------------------------------------------------------------------------------ access
    @property
    def index(self) -> pd.DatetimeIndex:
        return self._p["close"].index

    @property
    def symbols(self) -> list[str]:
        return list(self._p["close"].columns)

    def __getattr__(self, name):
        p = self.__dict__.get("_p")
        if p is not None and name in p:
            return p[name]
        raise AttributeError(name)

    def bars_per_year(self) -> float:
        return BARS_PER_YEAR

    def returns(self) -> pd.DataFrame:
        return self._p["close"].pct_change(fill_method=None)

    def dollar_volume_median(self, n: int = 20) -> pd.DataFrame:
        return self._p["dollar_volume"].rolling(n, min_periods=max(5, n // 2)).median()

    def tradable(self, min_usd: float, n: int = 20) -> pd.DataFrame:
        return (self.dollar_volume_median(n) >= float(min_usd)) & self._p["close"].notna()

    def market(self, symbol: str = "US.SPY") -> pd.Series:
        return self._p["close"][symbol]

    def fx(self) -> pd.Series:
        """USD/JPY known at the close of each day: the Fed noon rate of an EARLIER US business day."""
        if self._fx is None or self._fx.empty:
            return pd.Series(np.nan, index=self.index)
        s = self._fx.copy()
        s.index = s.index + pd.Timedelta(days=1)          # day D's noon rate is used from day D+1 on
        return s.reindex(self.index.union(s.index)).ffill().reindex(self.index)

    def truncated(self, ts) -> "EqMarketData":
        ts = pd.Timestamp(ts)
        fx = None if self._fx is None else self._fx[self._fx.index <= ts]
        return EqMarketData({k: v.loc[:ts] for k, v in self._p.items()}, fx)

    def window(self, start=None, end=None) -> "EqMarketData":
        return EqMarketData({k: v.loc[start:end] for k, v in self._p.items()},
                            None if self._fx is None else self._fx.loc[:end])
