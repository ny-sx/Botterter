"""EqMarketData: daily US equity panels for equity strategies and hypotheses (stage 2).

Row t of every frame is trading day t (index = that date at 00:00 UTC, a label only) and holds what is known at the
CLOSE of day t (16:00 ET). Prices are backward-adjusted (splits and dividends: returns are total returns) except
`raw_close`. Use only rows <= t for a decision at t: the gate re-runs strategies on truncated data to check it.

Fields: open high low close (adjusted), raw_close, volume (shares), dollar_volume (USD traded).
Helpers: returns(), dollar_volume_median(n), tradable(min_usd), fx() (USD/JPY known at the close), market().
Fundamentals (SEC EDGAR, point in time, equity/fundamentals.py): fund(field) for every name in fund_fields() (TTM,
quarter, yoy, SUE, balance sheet), market_cap(), earnings() (1 on each earnings-release reaction day),
days_since_earnings(). A value appears from the first close at or after the filing's acceptance time. ETFs and
foreign issuers have none (NaN).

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
from . import fundamentals as fundm
from . import klines, refdata

FIELDS = ("open", "high", "low", "close", "raw_close", "volume", "dollar_volume")
BARS_PER_YEAR = 252.0


def _cutoff() -> int | None:
    cuts = [c for c in (bulk_cutoff_ms(), research_cutoff_ms()) if c is not None]
    return min(cuts) if cuts else None


class EqMarketData:
    timeframe = "1d"

    def __init__(self, panel: dict[str, pd.DataFrame], usdjpy: pd.Series | None = None,
                 pit: pd.DataFrame | None = None, filings: pd.DataFrame | None = None):
        missing = set(FIELDS) - set(panel)
        if missing:
            raise ValueError(f"panel lacks {sorted(missing)}")
        self._p = panel
        self._fx = usdjpy
        self._pit = pit
        self._filings = filings
        self._fcache: dict[str, pd.DataFrame] = {}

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
        pit, fl = fundm.load(data_dir, int(min(ends)) if ends else None)
        return cls(panel, fx, pit, fl)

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

    # ------------------------------------------------------------------------------------------------ fundamentals
    @staticmethod
    def fund_fields() -> list[str]:
        return fundm.pit_fields()

    def fund(self, field: str, max_age_days: float = 400) -> pd.DataFrame:
        """Point-in-time fundamental `field` (see fund_fields()) as known at each close; NaN if unknown or stale."""
        if field not in fundm.pit_fields():
            raise KeyError(f"unknown fundamental {field!r}; one of {fundm.pit_fields()}")
        key = f"{field}:{max_age_days}"
        if key not in self._fcache:
            self._fcache[key] = fundm.align(self._pit, field, self.index, self.symbols, max_age_days)
        return self._fcache[key].copy()

    def market_cap(self) -> pd.DataFrame:
        """shares outstanding (latest filing) x unadjusted close, USD."""
        return self.fund("shares") * self._p["raw_close"]

    def earnings(self) -> pd.DataFrame:
        """1.0 on the reaction day of each earnings release (first close at or after the 8-K 2.02 acceptance)."""
        if "_earn" not in self._fcache:
            self._fcache["_earn"] = fundm.earnings_frame(self._filings, self.index, self.symbols)
        return self._fcache["_earn"].copy()

    def days_since_earnings(self) -> pd.DataFrame:
        """Trading days since the last earnings reaction day (0 on it; NaN before the first one)."""
        e = self.earnings()
        n = pd.DataFrame(np.arange(len(e), dtype=float)[:, None].repeat(e.shape[1], 1), index=e.index,
                         columns=e.columns)
        last = n.where(e > 0).ffill()
        return n - last

    def _fund_kw(self, end=None) -> dict:
        if end is None:
            return {"pit": self._pit, "filings": self._filings}
        cut = int(fundm.close_ms(pd.DatetimeIndex([pd.Timestamp(end)]))[0])
        return {"pit": None if self._pit is None else self._pit[self._pit["ts"] <= cut],
                "filings": None if self._filings is None else self._filings[self._filings["ts"] <= cut]}

    def truncated(self, ts) -> "EqMarketData":
        ts = pd.Timestamp(ts)
        fx = None if self._fx is None else self._fx[self._fx.index <= ts]
        return EqMarketData({k: v.loc[:ts] for k, v in self._p.items()}, fx, **self._fund_kw(ts))

    def window(self, start=None, end=None) -> "EqMarketData":
        return EqMarketData({k: v.loc[start:end] for k, v in self._p.items()},
                            None if self._fx is None else self._fx.loc[:end], **self._fund_kw(end))
