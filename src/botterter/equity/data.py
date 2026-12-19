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
Guidance (2026-12-19, design review A: earnings press releases read by an LLM, equity/guidance.py): guidance(field)
for every name in guidance_fields() - eps / rev / opm direction (raised +1, lowered or withdrawn -1, maintained or
initiated 0), change % of the midpoint, initiated flag - on the reaction day of the release (held `hold_days`), and
pending_guidance(field) for releases after the close of t known before a post / pre / open trade.

Execution point (equity/sessions.py): md.execution is the strategy's EXECUTION (close / post / pre / open), set by
for_execution(). For post / pre / open, pending_earnings() marks earnings releases accepted after the close of t and
before the point's information cut (known before the trade). Fill prices are the gate's and the screen's business:
strategies never see them.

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
from . import klines, refdata, sessions

FIELDS = ("open", "high", "low", "close", "raw_close", "volume", "dollar_volume")
BARS_PER_YEAR = 252.0


def _cutoff() -> int | None:
    cuts = [c for c in (bulk_cutoff_ms(), research_cutoff_ms()) if c is not None]
    return min(cuts) if cuts else None


class EqMarketData:
    timeframe = "1d"

    def __init__(self, panel: dict[str, pd.DataFrame], usdjpy: pd.Series | None = None,
                 pit: pd.DataFrame | None = None, filings: pd.DataFrame | None = None,
                 ext_fills: dict[str, pd.DataFrame] | None = None, execution: str = "close",
                 ext_daily: dict[str, pd.DataFrame] | None = None, exit: str | None = None):
        missing = set(FIELDS) - set(panel)
        if missing:
            raise ValueError(f"panel lacks {sorted(missing)}")
        self._p = panel
        self._fx = usdjpy
        self._pit = pit
        self._filings = filings
        self._ext = ext_fills or {}
        self._xd = ext_daily or {}
        self.execution = sessions.check_point(execution)
        self.exit = sessions.check_exit(self.execution, exit)
        self._fcache: dict[str, pd.DataFrame] = {}

    def _copy(self, panel, fx, pit, filings, ext, start=None, end=None) -> "EqMarketData":
        xd = {k: v.loc[start:end] for k, v in self._xd.items()}
        return EqMarketData(panel, fx, pit, filings, ext, self.execution, xd, self.exit)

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
        # moomoo's 1d turnover is 0 on most 2015 bars (2015-01-02 .. 10-09, 191 of 209 names; 2016-02-02 too) although
        # volume is there: such a day looked untradable to the gate / screens and got the worst spread tier. Fill it
        # with volume x unadjusted close (2017+ bars: turnover / (volume x close) median 0.9998). Found 2026-12-18.
        tv = df["turnover"]
        dv = tv.where(tv > 0, df["volume"] * df["close"])
        df = df.assign(raw_close=df["close"], dollar_volume=dv,
                       open=df["open"] * f, high=df["high"] * f, low=df["low"] * f, close=df["close"] * f)
        df["t"] = pd.to_datetime(df["date"], utc=True)
        panel = {c: df.pivot_table(index="t", columns="symbol", values=c, aggfunc="last").sort_index()
                 for c in FIELDS}
        idx = panel["close"].index
        cols = sorted(panel["close"].columns)
        panel = {k: v.reindex(index=idx, columns=cols) for k, v in panel.items()}
        from . import adjust

        panel["dividend"] = adjust.dividends(adjust.load(data_dir), idx, cols)
        fx = None
        p = data_dir / refdata.FX_FILE
        if p.exists():
            x = pd.read_parquet(p)
            fx = pd.Series(x["rate"].to_numpy(), index=pd.to_datetime(x["ts"], unit="ms", utc=True)).sort_index()
        pit, fl = fundm.load(data_dir, int(min(ends)) if ends else None)
        from . import guidance as guidm

        fl = guidm.attach(fl, data_dir, int(min(ends)) if ends else None)
        half = set()
        cal = data_dir / refdata.CALENDAR_FILE
        if cal.exists():
            c = pd.read_parquet(cal)
            half = set(c.loc[(c["market"] == market) & (c["kind"] != "WHOLE"), "date"].astype(str))
        ext = sessions.load_ext_fills(data_dir, idx, cols, panel["raw_close"], panel["close"],
                                      int(min(ends)) if ends else None, half)
        xd = sessions.load_ext_daily(data_dir, idx, cols, int(min(ends)) if ends else None)
        return cls(panel, fx, pit, fl, ext, "close", xd)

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

    def dividends(self) -> pd.DataFrame:
        """Cash dividend per share (unadjusted USD, regular + special) on its ex-date row, NaN on other days. Known
        on the ex-date itself (the declaration date is not in the data: do not trade BEFORE an ex-date on it).
        Dividend yield of the event: md.dividends() / md.raw_close.shift(1). Returns (md.close) already include
        dividends: the ex-date drop is added back."""
        return self._p["dividend"]

    def bars_per_year(self) -> float:
        return BARS_PER_YEAR

    def returns(self) -> pd.DataFrame:
        return self._p["close"].pct_change(fill_method=None)

    def dollar_volume_median(self, n: int = 20) -> pd.DataFrame:
        return self._p["dollar_volume"].rolling(n, min_periods=max(5, n // 2)).median()

    def tradable(self, min_usd: float, n: int = 20) -> pd.DataFrame:
        return (self.dollar_volume_median(n) >= float(min_usd)) & self._p["close"].notna()

    def affordable(self, n_names: int, gross: float = 1.0, min_shares: int = 1) -> pd.DataFrame:
        """True where `min_shares` whole shares (unadjusted price of that day) fit into one name's slice of the app's
        allotment at its smallest live size: capital_jpy x pilot_fraction (config/moomoo_risk_limits.yaml, one
        strategy) at that day's USD/JPY, x gross / n_names. The runtime trades whole shares only: a name above this
        price is not bought at all, so a book that needs it backtests better than it can trade. Raising capital_jpy
        widens the set (the strategy's output then changes with it)."""
        from .settings import load_moomoo_limits

        lim = load_moomoo_limits()
        fx = self.fx().bfill().fillna(150.0)
        budget = lim.capital_jpy * lim.rt("pilot_fraction") * float(gross) / max(1, int(n_names)) / fx
        px = self._p["raw_close"]
        return px.mul(max(1, int(min_shares))).le(budget, axis=0) & px.notna()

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

    def pending_earnings(self) -> pd.DataFrame:
        """1.0 on row t when an earnings release was accepted after the close of t and before the information cut of
        md.execution (post: 17:00 ET t; pre / open: 06:30 ET t+1): known before the trade. All 0 for close."""
        return self.pending_filings(items=(fundm.EARNINGS_ITEM,))

    def filings(self, items=None, forms=("8-K",)) -> pd.DataFrame:
        """SEC filings known to this md (cut like every other field): ts (SEC acceptance, UTC ms), symbol, cik, accn,
        form, items (comma-separated 8-K item numbers, e.g. "5.02,9.01"), report_date. `forms` match by prefix
        ("8-K" includes "8-K/A"; None = every form); `items` keeps rows listing any of them.
        For signals prefer filing_events() / pending_filings(), which align ts to trading days causally. If you use
        ts yourself, a filing may act only on the first row whose close (fundamentals.close_ms) is >= ts."""
        f = fundm.select_filings(self._filings, items, forms)
        cols = ["ts", "symbol", "cik", "accn", "form", "items", "report_date"]
        if f is None:
            return pd.DataFrame(columns=cols)
        return f.drop(columns=[c for c in f.columns if str(c).startswith("guid_")]).reset_index(drop=True).copy()

    def filing_events(self, items=None, forms=("8-K",)) -> pd.DataFrame:
        """1.0 on the reaction day of each matching filing (first close at or after its SEC acceptance: one filed
        after the close reacts the next day), else 0. Common 8-K items: 1.01 material agreement, 1.02 its
        termination, 2.01 acquisition / disposal completed, 2.02 earnings, 2.03 new debt, 2.05 restructuring
        costs, 2.06 impairment, 3.01 delisting notice, 3.02 unregistered equity sale, 3.03 shareholder rights
        change, 4.01 auditor change, 4.02 non-reliance (restatement), 5.02 officer / director change, 5.03 bylaws,
        5.07 shareholder vote, 7.01 Reg FD, 8.01 other events, 9.01 exhibits."""
        key = f"_fe:{items}:{forms}"
        if key not in self._fcache:
            self._fcache[key] = fundm.filings_frame(self._filings, self.index, self.symbols, items, forms)
        return self._fcache[key].copy()

    def pending_filings(self, items=None, forms=("8-K",)) -> pd.DataFrame:
        """1.0 on row t when a matching filing was accepted after the close of t and before the information cut of
        md.execution (post: 17:00 ET t; pre / open: 06:30 ET t+1): known before the trade. All 0 for close."""
        key = f"_pend:{self.execution}:{items}:{forms}"
        if key not in self._fcache:
            out = pd.DataFrame(0.0, index=self.index, columns=self.symbols)
            f = self._filings
            if self.execution != "close" and f is not None and not f.empty and len(self.index):
                cm = fundm.close_ms(self.index)
                cut = sessions.cut_ms(self.index, self.execution)
                e = fundm.select_filings(f, items, forms)
                for sym, g in e.groupby("symbol"):
                    if sym not in out.columns:
                        continue
                    ts = np.sort(g["ts"].to_numpy())
                    pos = np.searchsorted(cm, ts, side="left") - 1          # last close before the release
                    ok = (pos >= 0) & (pos < len(cm))
                    pos, ts = pos[ok], ts[ok]
                    pos = pos[ts <= cut[pos]]
                    col = out[sym].to_numpy().copy()
                    col[np.unique(pos)] = 1.0
                    out[sym] = col
            self._fcache[key] = out
        return self._fcache[key].copy()

    @staticmethod
    def guidance_fields() -> list[str]:
        from . import guidance as guidm

        return list(guidm.FIELDS)

    def _guid_rows(self, field: str) -> pd.DataFrame:
        if field not in self.guidance_fields():
            raise KeyError(f"unknown guidance field {field!r}; one of {self.guidance_fields()}")
        col = f"guid_{field}"
        f = self._filings
        if f is None or f.empty or col not in f.columns:
            return pd.DataFrame(columns=["ts", "symbol", "v"])
        g = f.loc[f[col].notna(), ["ts", "symbol", col]].rename(columns={col: "v"})
        return g.sort_values("ts", kind="stable")

    def guidance(self, field: str, hold_days: int = 0) -> pd.DataFrame:
        """Guidance `field` (guidance_fields()) of each earnings release on its reaction day (the first close at or
        after the SEC acceptance), held for `hold_days` more trading days (or until the next release); NaN elsewhere
        and for releases without that guidance. Releases the LLM has not read yet are absent."""
        key = f"_guid:{field}:{hold_days}"
        if key not in self._fcache:
            out = pd.DataFrame(np.nan, index=self.index, columns=self.symbols)
            g = self._guid_rows(field)
            if len(g) and len(self.index):
                cm = fundm.close_ms(self.index)
                for sym, s in g.groupby("symbol"):
                    if sym not in out.columns:
                        continue
                    pos = np.searchsorted(cm, s["ts"].to_numpy(), side="left")
                    ok = pos < len(cm)
                    col = np.full(len(cm), np.nan)
                    col[pos[ok]] = s["v"].to_numpy(dtype=float)[ok]          # the later release of a day wins
                    out[sym] = col
                if hold_days > 0:
                    out = out.ffill(limit=int(hold_days))
            self._fcache[key] = out
        return self._fcache[key].copy()

    def pending_guidance(self, field: str) -> pd.DataFrame:
        """Guidance `field` on row t of a release accepted after the close of t and before the information cut of
        md.execution (post: 17:00 ET t; pre / open: 06:30 ET t+1): known before the trade. All NaN for close."""
        key = f"_pguid:{self.execution}:{field}"
        if key not in self._fcache:
            out = pd.DataFrame(np.nan, index=self.index, columns=self.symbols)
            g = self._guid_rows(field)
            if self.execution != "close" and len(g) and len(self.index):
                cm = fundm.close_ms(self.index)
                cut = sessions.cut_ms(self.index, self.execution)
                for sym, s in g.groupby("symbol"):
                    if sym not in out.columns:
                        continue
                    ts, v = s["ts"].to_numpy(), s["v"].to_numpy(dtype=float)
                    pos = np.searchsorted(cm, ts, side="left") - 1          # last close before the release
                    ok = (pos >= 0) & (pos < len(cm))
                    pos, ts, v = pos[ok], ts[ok], v[ok]
                    keep = ts <= cut[pos]
                    col = np.full(len(cm), np.nan)
                    col[pos[keep]] = v[keep]
                    out[sym] = col
            self._fcache[key] = out
        return self._fcache[key].copy()

    def for_execution(self, point: str, exit: str | None = None) -> "EqMarketData":
        """md at execution `point`; with `exit`, every position is closed at the next `exit` point after its entry
        (session holding: close -> open = overnight only, open -> close = intraday only, ...)."""
        return EqMarketData(self._p, self._fx, self._pit, self._filings, self._ext, point, self._xd, exit)

    def day_prices(self, point: str) -> pd.DataFrame:
        """Price of each stock at `point` ON day d (index = d). pre / post: the extended-session fill prices."""
        if point == "close":
            return self._p["close"]
        if point == "open":
            return self._p["open"]
        px = self._ext.get(point)
        if px is None:
            raise ValueError(f"no {point}-market prices (run botterter eq update: eq_klines ktype=60m_ext)")
        px = px.reindex(index=self.index, columns=self.symbols).ffill(limit=2).where(self._p["close"].notna())
        return px.shift(1) if point == "pre" else px           # pre fill of row t is the pre-market of t+1

    def round_trip(self, entry: str | None = None, exit: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
        """(entry price, exit price) of a position decided at row t, opened at `entry` and closed at the next `exit`
        point after it. For the gate and the screen only; strategies must not use it."""
        entry = entry or self.execution
        exit = exit or self.exit
        sessions.check_exit(entry, exit)
        off = sessions.ENTRY_DAY[entry]
        off_x = off + (0 if sessions.ORDER[exit] > sessions.ORDER[entry] else 1)
        return self.day_prices(entry).shift(-off), self.day_prices(exit).shift(-off_x)

    def session_move(self, name: str) -> pd.DataFrame:
        """Extended-session moves known at the close of each day (adjusted; NaN without all-session data, ~2019+):
        overnight_ret  last overnight trade (00:00-04:00 ET) of t / close of t-1 - 1
        pre_ret        last pre-market trade (04:00-09:30) of t / close of t-1 - 1
        pre_to_open    open of t / last pre-market trade of t - 1
        post_ret       last after-hours trade (16:00-20:00) of t-1 / close of t-1 - 1 (yesterday evening)
        pre_vol_share  pre-market shares of t / regular-session shares of t
        post_vol_share after-hours shares of t-1 / regular shares of t-1"""
        if not self._xd:
            raise ValueError("no extended-session summary (botterter eq update: eq_klines ktype=60m_ext)")
        f = (self._p["close"] / self._p["raw_close"])
        c, o, x = self._p["close"], self._p["open"], self._xd
        if name == "overnight_ret":
            return x["on_last"] * f / c.shift(1) - 1
        if name == "pre_ret":
            return x["pre_last"] * f / c.shift(1) - 1
        if name == "pre_to_open":
            return o / (x["pre_last"] * f) - 1
        if name == "post_ret":
            return (x["post_last"] * f / c - 1).shift(1)
        if name == "pre_vol_share":
            return x["pre_vol"] / x["reg_vol"]
        if name == "post_vol_share":
            return (x["post_vol"] / x["reg_vol"]).shift(1)
        raise KeyError(name)

    def fill_prices(self) -> pd.DataFrame | None:
        """Fill price of each decision row at md.execution (index = decision day t): None for close (the engine
        trades the next close). For the gate and the screen only; strategies must not use it."""
        if self.exit is not None:
            raise ValueError("fill_prices: md has an exit point, use round_trip()")
        if self.execution == "close":
            return None
        if self.execution == "open":
            return self._p["open"].shift(-1)
        px = self._ext.get(self.execution)
        if px is None:
            raise ValueError(f"no {self.execution}-market prices (run botterter eq update: eq_klines ktype=60m_ext)")
        return px.reindex(index=self.index, columns=self.symbols)

    def fill_start(self):
        """First decision day with a fill price at md.execution (pre / post: the all-session history start)."""
        if self.exit is not None:
            e, x = self.round_trip()
            ok = (e.notna() & x.notna()).any(axis=1)
            return ok.idxmax() if ok.any() else None
        px = self.fill_prices()
        if px is None:
            return self.index[0] if len(self.index) else None
        ok = px.notna().any(axis=1)
        return ok.idxmax() if ok.any() else None

    def _fund_kw(self, end=None) -> dict:
        if end is None:
            return {"pit": self._pit, "filings": self._filings}
        cut = int(fundm.close_ms(pd.DatetimeIndex([pd.Timestamp(end)]))[0])
        fcut = cut
        if self.execution != "close":            # filings known before the trade of the last row
            nxt = self.index[self.index > pd.Timestamp(end)]
            day = pd.DatetimeIndex([pd.Timestamp(end)])
            fcut = int(sessions.cut_ms(day.append(nxt[:1]), self.execution)[0])
        return {"pit": None if self._pit is None else self._pit[self._pit["ts"] <= cut],
                "filings": None if self._filings is None else self._filings[self._filings["ts"] <= fcut]}

    def _ext_cut(self, start=None, end=None) -> dict:
        out = {}
        for k, v in self._ext.items():
            x = v.loc[start:end].copy()
            if end is not None and len(x):
                x.iloc[-1] = np.nan                  # the last row's fill lies after the cut
            out[k] = x
        return out

    def truncated(self, ts) -> "EqMarketData":
        ts = pd.Timestamp(ts)
        fx = None if self._fx is None else self._fx[self._fx.index <= ts]
        kw = self._fund_kw(ts)
        return self._copy({k: v.loc[:ts] for k, v in self._p.items()}, fx, kw["pit"], kw["filings"],
                          self._ext_cut(None, ts), None, ts)

    def window(self, start=None, end=None) -> "EqMarketData":
        kw = self._fund_kw(end)
        return self._copy({k: v.loc[start:end] for k, v in self._p.items()},
                          None if self._fx is None else self._fx.loc[:end], kw["pit"], kw["filings"],
                          self._ext_cut(start, end), start, end)
