"""Equity feature library (human request 2026-12-15: search edges across technical, extended-session, fundamental,
ETF and cross-stock data at a scale a human cannot).

Every feature is a days x symbols frame whose row t uses only what is known at the close of day t (or, for features
with `points`, at the information cut of those execution points: they are evaluated / used only there). They are
the raw material of the factor sweep (equity/sweep.py, `botterter eq factors`) and of ML strategies (equity/ml.py).
A strategy may call build(md, [names]) itself.

Categories: tech (price / volume), session (pre / post / overnight, ~2019+), fund (SEC fundamentals, ~180 names),
cross (sector ETF and correlated-peer relations, recomputed monthly from trailing returns), event (earnings days),
text (2026-12-19: guidance read from the earnings press release by an LLM, md.guidance(); NaN where not read yet).
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

SECTOR_ETFS = ("US.XLK", "US.XLF", "US.XLE", "US.XLV", "US.XLI", "US.XLP", "US.XLU", "US.XLY", "US.XLC", "US.SMH",
               "US.XBI", "US.KRE", "US.IWM", "US.QQQ")
BENCH = "US.SPY"
# ETFs of the selected universe (2026-12-15) and common ones: excluded from stock cross-sections and peer groups
ETFS = frozenset({"US.SPY", "US.SPYM", "US.QQQ", "US.QQQM", "US.IWM", "US.SMH", "US.EWJ", "US.TLT", "US.GLD", "US.SLV",
                  "US.EEM", "US.FXI", "US.HYG", "US.LQD", "US.IBIT", "US.KRE", "US.XBI", "US.SOXL", "US.SOXS",
                  "US.TQQQ", "US.SQQQ", "US.XLC", "US.XLE", "US.XLF", "US.XLI", "US.XLK", "US.XLP", "US.XLU", "US.XLV",
                  "US.XLY", "US.ARKK", "US.UVXY", "US.VXX", "US.USO", "US.TNA", "US.TZA", "US.SPXL", "US.SPXS",
                  "US.UPRO", "US.LABU", "US.SH", "US.SDS", "US.DIA", "US.VOO", "US.IVV", "US.VTI", "US.GDX",
                  "US.ETHA", "US.BITO", "US.TSLL", "US.NVDL", "US.MSTU", "US.CONL"})
PEERS = 10
CORR_DAYS = 126


class Ctx:
    """Shared intermediate frames of one md (computed once)."""

    def __init__(self, md):
        self.md = md
        self._c: dict = {}

    def get(self, key, fn):
        if key not in self._c:
            self._c[key] = fn()
        return self._c[key]

    @property
    def close(self) -> pd.DataFrame:
        return self.md.close

    def ret(self, n: int = 1) -> pd.DataFrame:
        return self.get(("ret", n), lambda: self.md.close / self.md.close.shift(n) - 1)

    def lr(self) -> pd.DataFrame:
        return self.get("lr", lambda: np.log(self.md.close).diff())

    def bench(self) -> pd.Series:
        return self.lr()[BENCH] if BENCH in self.md.symbols else self.lr().mean(axis=1)

    def beta(self, n: int) -> pd.DataFrame:
        def f():
            r, m = self.lr(), self.bench()
            cov = r.mul(m, axis=0).rolling(n, min_periods=n // 2).mean() - \
                r.rolling(n, min_periods=n // 2).mean().mul(m.rolling(n, min_periods=n // 2).mean(), axis=0)
            return cov.div(m.rolling(n, min_periods=n // 2).var(ddof=0), axis=0)
        return self.get(("beta", n), f)

    def fund(self, field: str) -> pd.DataFrame:
        return self.get(("fund", field), lambda: self.md.fund(field))

    def mcap(self) -> pd.DataFrame:
        return self.get("mcap", lambda: self.md.market_cap().where(lambda x: x > 0))

    def month_ends(self) -> list[int]:
        idx = self.md.index
        return self.get("month_ends", lambda: [i for i in range(len(idx) - 1) if idx[i].month != idx[i + 1].month])

    def _monthly_map(self, key, pick: Callable[[np.ndarray, list[str], int], dict]) -> dict:
        """{row position from which it applies: assignment} recomputed at each month end from trailing returns."""
        def f():
            lr = self.lr()
            out = {}
            for i in self.month_ends():
                if i + 1 < CORR_DAYS // 2:
                    continue
                win = lr.iloc[max(0, i + 1 - CORR_DAYS): i + 1]
                cols = [c for c in win.columns if win[c].notna().sum() >= CORR_DAYS // 2]
                if len(cols) < 3:
                    continue
                x = win[cols].fillna(0.0).to_numpy()
                c = np.corrcoef(x.T)
                out[i + 1] = pick(c, cols, i)
            return out
        return self.get(key, f)

    def peers(self) -> dict:
        """row -> {stock: [its PEERS most correlated stocks]} (stocks only, trailing CORR_DAYS)."""
        etfs = ETFS

        def pick(c, cols, i):
            st = [k for k, s in enumerate(cols) if s not in etfs]
            out = {}
            for k in st:
                order = [j for j in np.argsort(-c[k]) if j != k and j in st][:PEERS]
                out[cols[k]] = [cols[j] for j in order]
            return out
        return self._monthly_map("peers", pick)

    def sector(self) -> dict:
        """row -> {stock: the sector ETF its returns correlate with most (trailing CORR_DAYS)}."""
        def pick(c, cols, i):
            ets = [k for k, s in enumerate(cols) if s in SECTOR_ETFS]
            if not ets:
                return {}
            return {cols[k]: cols[ets[int(np.argmax([c[k, j] for j in ets]))]] for k in range(len(cols))
                    if cols[k] not in SECTOR_ETFS}
        return self._monthly_map("sector", pick)

    def _expand(self, mapping: dict, fn: Callable[[str, object], pd.Series]) -> pd.DataFrame:
        """Apply a monthly assignment row by row: fn(stock, assigned) -> series over the whole index."""
        idx, cols = self.md.index, self.md.symbols
        out = pd.DataFrame(np.nan, index=idx, columns=cols)
        starts = sorted(mapping)
        for a, b in zip(starts, starts[1:] + [len(idx)]):
            for s, v in mapping[a].items():
                if s in out.columns:
                    out.iloc[a:b, out.columns.get_loc(s)] = fn(s, v).iloc[a:b].to_numpy()
        return out

    def peer_mean(self, frame: pd.DataFrame, key: str) -> pd.DataFrame:
        return self.get(("peer_mean", key), lambda: self._expand(
            self.peers(), lambda s, ps: frame[[p for p in ps if p in frame.columns]].mean(axis=1)))

    def sector_of(self, frame: pd.DataFrame, key: str) -> pd.DataFrame:
        return self.get(("sector_of", key), lambda: self._expand(self.sector(), lambda s, e: frame[e]))


def _rsi(c: pd.DataFrame, n: int = 14) -> pd.DataFrame:
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def _ratio(a, b):
    return a / b.where(b.abs() > 0)


def _streak(r: pd.DataFrame) -> pd.DataFrame:
    """Signed length of the current run of up (+) or down (-) days, 0 on a flat or missing day."""
    sgn = np.sign(r).fillna(0.0)
    out = np.zeros(sgn.shape)
    a = sgn.to_numpy()
    for i in range(len(a)):
        prev = out[i - 1] if i else np.zeros(a.shape[1])
        out[i] = np.where(a[i] == 0, 0.0, np.where(np.sign(prev) == a[i], prev + a[i], a[i]))
    return pd.DataFrame(out, index=r.index, columns=r.columns).where(r.notna())


def _vol21(x: "Ctx") -> pd.DataFrame:
    return x.get("vol21", lambda: x.ret(1).rolling(21, min_periods=15).std())


def _sess(x: Ctx, name: str) -> pd.DataFrame:
    return x.get(("sess", name), lambda: x.md.session_move(name))


# name -> (category, description, fn(ctx), points or None = every execution point)
FEATURES: dict[str, tuple[str, str, Callable[[Ctx], pd.DataFrame], tuple | None]] = {
    # ---- tech
    "ret_1": ("tech", "1-day return", lambda x: x.ret(1), None),
    "ret_5": ("tech", "5-day return", lambda x: x.ret(5), None),
    "ret_21": ("tech", "21-day return", lambda x: x.ret(21), None),
    "ret_63": ("tech", "63-day return", lambda x: x.ret(63), None),
    "ret_252": ("tech", "252-day return", lambda x: x.ret(252), None),
    "mom_12_1": ("tech", "return from 252 to 21 days ago", lambda x: x.close.shift(21) / x.close.shift(252) - 1, None),
    "vol_21": ("tech", "21-day volatility of daily log returns", lambda x: x.lr().rolling(21, min_periods=15).std(), None),
    "vol_63": ("tech", "63-day volatility", lambda x: x.lr().rolling(63, min_periods=40).std(), None),
    "vol_ratio_5_63": ("tech", "5-day over 63-day volatility",
                       lambda x: _ratio(x.lr().rolling(5).std(), x.lr().rolling(63, min_periods=40).std()), None),
    "beta_63": ("tech", "63-day beta to SPY", lambda x: x.beta(63), None),
    "beta_252": ("tech", "252-day beta to SPY", lambda x: x.beta(252), None),
    "idio_vol_63": ("tech", "63-day volatility of the return minus beta x SPY",
                    lambda x: (x.lr() - x.beta(63).mul(x.bench(), axis=0)).rolling(63, min_periods=40).std(), None),
    "max_ret_21": ("tech", "largest daily return in 21 days (lottery)", lambda x: x.ret(1).rolling(21, min_periods=15).max(), None),
    "min_ret_21": ("tech", "smallest daily return in 21 days", lambda x: x.ret(1).rolling(21, min_periods=15).min(), None),
    "skew_63": ("tech", "63-day skewness of daily returns", lambda x: x.lr().rolling(63, min_periods=40).skew(), None),
    "range_21": ("tech", "21-day mean (high - low) / close",
                 lambda x: ((x.md.high - x.md.low) / x.close).rolling(21, min_periods=15).mean(), None),
    "dist_ma20": ("tech", "close / 20-day mean - 1", lambda x: x.close / x.close.rolling(20).mean() - 1, None),
    "dist_ma50": ("tech", "close / 50-day mean - 1", lambda x: x.close / x.close.rolling(50, min_periods=35).mean() - 1, None),
    "dist_ma200": ("tech", "close / 200-day mean - 1", lambda x: x.close / x.close.rolling(200, min_periods=150).mean() - 1, None),
    "near_high_252": ("tech", "close / 252-day high", lambda x: x.close / x.close.rolling(252, min_periods=150).max(), None),
    "rsi_14": ("tech", "14-day RSI", lambda x: _rsi(x.close), None),
    "close_loc": ("tech", "(close - low) / (high - low) of the day",
                  lambda x: _ratio(x.close - x.md.low, x.md.high - x.md.low), None),
    "up_share_21": ("tech", "share of up days in 21", lambda x: (x.ret(1) > 0).astype(float).where(x.ret(1).notna()).rolling(21, min_periods=15).mean(), None),
    "gap_1": ("tech", "open / previous close - 1 (overnight incl. pre-market)", lambda x: x.md.open / x.close.shift(1) - 1, None),
    "intraday_1": ("tech", "close / open - 1", lambda x: x.close / x.md.open - 1, None),
    "overnight_sum_21": ("tech", "sum of 21 overnight (close-to-open) log returns",
                         lambda x: np.log(x.md.open / x.close.shift(1)).rolling(21, min_periods=15).sum(), None),
    "intraday_sum_21": ("tech", "sum of 21 intraday (open-to-close) log returns",
                        lambda x: np.log(x.close / x.md.open).rolling(21, min_periods=15).sum(), None),
    "log_dv": ("tech", "log 20-day median dollar volume (size / liquidity)", lambda x: np.log(x.md.dollar_volume_median(20)), None),
    "dv_shock": ("tech", "dollar volume / its 63-day median",
                 lambda x: _ratio(x.md.dollar_volume, x.md.dollar_volume.rolling(63, min_periods=40).median()), None),
    "dv_trend": ("tech", "5-day / 63-day median dollar volume",
                 lambda x: _ratio(x.md.dollar_volume.rolling(5).median(), x.md.dollar_volume.rolling(63, min_periods=40).median()), None),
    "amihud_21": ("tech", "21-day mean |return| / dollar volume (illiquidity), x1e9",
                  lambda x: (x.ret(1).abs() / x.md.dollar_volume.where(x.md.dollar_volume > 0)).rolling(21, min_periods=15).mean() * 1e9, None),
    # ---- short-term (1-5 days): reversal, streaks, shocks, gaps (human request 2026-12-15: short-lived edges)
    "ret_2": ("tech", "2-day return", lambda x: x.ret(2), None),
    "ret_3": ("tech", "3-day return", lambda x: x.ret(3), None),
    "rsi_2": ("tech", "2-day RSI (short-term overbought / oversold)", lambda x: _rsi(x.close, 2), None),
    "streak": ("tech", "signed run of consecutive up / down days", lambda x: _streak(x.ret(1)), None),
    "ret_1_z": ("tech", "1-day return / 21-day volatility", lambda x: x.ret(1) / _vol21(x).where(_vol21(x) > 0), None),
    "ret_3_z": ("tech", "3-day return / (21-day volatility x sqrt 3)",
                lambda x: x.ret(3) / (_vol21(x) * np.sqrt(3)).where(_vol21(x) > 0), None),
    "idio_ret_1": ("tech", "1-day log return minus beta x SPY (stock-specific move)",
                   lambda x: x.lr() - x.beta(63).mul(x.bench(), axis=0), None),
    "idio_ret_5": ("tech", "5-day sum of stock-specific moves",
                   lambda x: (x.lr() - x.beta(63).mul(x.bench(), axis=0)).rolling(5, min_periods=4).sum(), None),
    "vol_move_1": ("tech", "1-day return x log(volume shock) when volume is above normal (moves with volume)",
                   lambda x: x.ret(1) * np.log(_ratio(x.md.dollar_volume, x.md.dollar_volume.rolling(63, min_periods=40)
                                                      .median())).clip(lower=0), None),
    "gap_fill": ("tech", "intraday move / opening gap, gaps above 0.5 % (negative = the gap was filled)",
                 lambda x: (x.close / x.md.open - 1).div((x.md.open / x.close.shift(1) - 1)
                                                         .where((x.md.open / x.close.shift(1) - 1).abs() > 0.005))
                 .clip(-3, 3), None),
    "range_shock": ("tech", "today's (high - low) / close over its 21-day mean",
                    lambda x: _ratio((x.md.high - x.md.low) / x.close,
                                     ((x.md.high - x.md.low) / x.close).rolling(21, min_periods=15).mean()), None),
    "close_loc_5": ("tech", "close within the 5-day high-low range (0 = at the low, 1 = at the high)",
                    lambda x: _ratio(x.close - x.md.low.rolling(5, min_periods=4).min(),
                                     x.md.high.rolling(5, min_periods=4).max() - x.md.low.rolling(5, min_periods=4).min()),
                    None),
    "pre_ret_z": ("session", "pre-market move of t / 21-day volatility", lambda x: _sess(x, "pre_ret") / _vol21(x).where(_vol21(x) > 0), None),
    "post_ret_z": ("session", "after-hours move of t-1 / 21-day volatility",
                   lambda x: _sess(x, "post_ret") / _vol21(x).where(_vol21(x) > 0), None),
    # ---- extended sessions (~2019+)
    "pre_ret": ("session", "pre-market move of t (last pre trade / previous close - 1)", lambda x: _sess(x, "pre_ret"), None),
    "pre_to_open": ("session", "open / last pre-market trade - 1", lambda x: _sess(x, "pre_to_open"), None),
    "post_ret": ("session", "after-hours move of t-1 (last post trade / close - 1)", lambda x: _sess(x, "post_ret"), None),
    "overnight_ret": ("session", "overnight session move (00-04 h ET) / previous close - 1", lambda x: _sess(x, "overnight_ret"), None),
    "pre_vol_share": ("session", "pre-market shares / regular shares", lambda x: _sess(x, "pre_vol_share"), None),
    "post_vol_share": ("session", "after-hours shares of t-1 / regular shares", lambda x: _sess(x, "post_vol_share"), None),
    "post_ret_5": ("session", "5-day mean after-hours move", lambda x: _sess(x, "post_ret").rolling(5, min_periods=3).mean(), None),
    "pre_ret_5": ("session", "5-day mean pre-market move", lambda x: _sess(x, "pre_ret").rolling(5, min_periods=3).mean(), None),
    "post_vs_day": ("session", "after-hours move of t-1 minus the regular move of t-1 (evening disagreement)",
                    lambda x: _sess(x, "post_ret") - (x.close / x.md.open - 1).shift(1), None),
    "ext_vol_shock": ("session", "(pre + post volume share) / its 63-day median",
                      lambda x: _ratio(_sess(x, "pre_vol_share") + _sess(x, "post_vol_share"),
                                       (_sess(x, "pre_vol_share") + _sess(x, "post_vol_share")).rolling(63, min_periods=20).median()), None),
    # ---- fundamentals (SEC, point in time)
    "ep": ("fund", "earnings yield: TTM net income / market cap", lambda x: x.fund("net_income") / x.mcap(), None),
    "bm": ("fund", "book-to-market", lambda x: x.fund("equity") / x.mcap(), None),
    "sp": ("fund", "sales yield", lambda x: x.fund("revenue") / x.mcap(), None),
    "cfp": ("fund", "operating cash flow yield", lambda x: x.fund("ocf") / x.mcap(), None),
    "fcf_yield": ("fund", "(OCF - capex) / market cap", lambda x: (x.fund("ocf") - x.fund("capex").abs()) / x.mcap(), None),
    "roa": ("fund", "TTM net income / assets", lambda x: _ratio(x.fund("net_income"), x.fund("assets")), None),
    "roe": ("fund", "TTM net income / equity", lambda x: _ratio(x.fund("net_income"), x.fund("equity").where(lambda e: e > 0)), None),
    "gp_assets": ("fund", "gross profit / assets (profitability)", lambda x: _ratio(x.fund("gross_profit"), x.fund("assets")), None),
    "accruals": ("fund", "(net income - OCF) / assets", lambda x: _ratio(x.fund("net_income") - x.fund("ocf"), x.fund("assets")), None),
    "rev_growth": ("fund", "TTM revenue / a year earlier - 1", lambda x: _ratio(x.fund("revenue"), x.fund("revenue_prev")) - 1, None),
    "ni_growth": ("fund", "TTM net income change / assets",
                  lambda x: _ratio(x.fund("net_income") - x.fund("net_income_prev"), x.fund("assets")), None),
    "sue_eps": ("fund", "standardized EPS surprise of the latest quarter (seasonal random walk)", lambda x: x.fund("eps_diluted_sue"), None),
    "sue_rev": ("fund", "standardized revenue surprise of the latest quarter", lambda x: x.fund("revenue_sue"), None),
    "payout": ("fund", "(dividends + buybacks) / market cap", lambda x: (x.fund("dividends").abs().fillna(0) + x.fund("buybacks").abs().fillna(0)).where(x.mcap().notna()) / x.mcap(), None),
    "share_change": ("fund", "shares / a year earlier - 1 (issuance)", lambda x: _ratio(x.fund("shares"), x.fund("shares_prev")) - 1, None),
    "asset_growth": ("fund", "assets / a year earlier - 1", lambda x: _ratio(x.fund("assets"), x.fund("assets_prev")) - 1, None),
    "leverage": ("fund", "liabilities / assets", lambda x: _ratio(x.fund("liabilities"), x.fund("assets")), None),
    "rnd_intensity": ("fund", "R&D / revenue", lambda x: _ratio(x.fund("rnd"), x.fund("revenue")), None),
    "log_mcap": ("fund", "log market cap", lambda x: np.log(x.mcap()), None),
    # ---- events
    "days_since_earn": ("event", "trading days since the last earnings reaction day", lambda x: x.md.days_since_earnings(), None),
    "earn_react": ("event", "return of the last earnings reaction day (held until the next release)",
                   lambda x: x.ret(1).where(x.md.earnings() > 0).ffill(limit=63), None),
    "earn_react_excess": ("event", "earnings-day return minus SPY's, held until the next release",
                          lambda x: x.ret(1).sub(x.ret(1)[BENCH] if BENCH in x.md.symbols else 0, axis=0)
                          .where(x.md.earnings() > 0).ffill(limit=63), None),
    "pending_earn_post": ("event", "earnings released after the close of t, before 17:00 ET",
                          lambda x: x.md.for_execution("post").pending_earnings(), ("post",)),
    "pending_earn_pre": ("event", "earnings released after the close of t, before 06:30 ET of t+1",
                         lambda x: x.md.for_execution("pre").pending_earnings(), ("pre", "open")),
    # ---- text: guidance in the earnings press release, read by an LLM (equity/guidance.py, design review A)
    "guid_dir_63": ("text", "guidance direction of the last earnings release (EPS + revenue: +1 raised, -1 lowered / "
                    "withdrawn, 0 kept / initiated), held 63 trading days", lambda x: x.md.guidance("dir", 63), None),
    "guid_eps_dir_63": ("text", "EPS guidance direction of the last release, held 63 days",
                        lambda x: x.md.guidance("eps_dir", 63), None),
    "guid_rev_dir_63": ("text", "revenue guidance direction of the last release, held 63 days",
                        lambda x: x.md.guidance("rev_dir", 63), None),
    "guid_eps_chg_63": ("text", "EPS guidance midpoint change % (old and new both stated), held 63 days",
                        lambda x: x.md.guidance("eps_chg", 63), None),
    "guid_rev_chg_63": ("text", "revenue guidance midpoint change % (level units only), held 63 days",
                        lambda x: x.md.guidance("rev_chg", 63), None),
    "pending_guid_post": ("text", "guidance direction of a release after the close of t, before 17:00 ET",
                          lambda x: x.md.for_execution("post").pending_guidance("dir"), ("post",)),
    "pending_guid_pre": ("text", "guidance direction of a release after the close of t, before 06:30 ET of t+1",
                         lambda x: x.md.for_execution("pre").pending_guidance("dir"), ("pre", "open")),
    # ---- cross: sector ETF and correlated peers (monthly assignment from trailing 126-day returns)
    "sector_resid_1": ("cross", "1-day return minus its sector ETF's", lambda x: x.ret(1) - x.sector_of(x.ret(1), "r1"), None),
    "sector_resid_5": ("cross", "5-day return minus its sector ETF's", lambda x: x.ret(5) - x.sector_of(x.ret(5), "r5"), None),
    "sector_mom_21": ("cross", "its sector ETF's 21-day return", lambda x: x.sector_of(x.ret(21), "r21"), None),
    "sector_ret_1": ("cross", "its sector ETF's 1-day return (lead-lag)", lambda x: x.sector_of(x.ret(1), "r1"), None),
    "peer_resid_1": ("cross", "1-day return minus its 10 most correlated stocks' mean", lambda x: x.ret(1) - x.peer_mean(x.ret(1), "r1"), None),
    "peer_resid_5": ("cross", "5-day return minus its peers' mean", lambda x: x.ret(5) - x.peer_mean(x.ret(5), "r5"), None),
    "peer_ret_1": ("cross", "its peers' mean 1-day return (lead-lag)", lambda x: x.peer_mean(x.ret(1), "r1"), None),
    "peer_mom_21": ("cross", "its peers' mean 21-day return", lambda x: x.peer_mean(x.ret(21), "r21"), None),
    "peer_pre_ret": ("session", "its peers' mean pre-market move", lambda x: x.peer_mean(_sess(x, "pre_ret"), "pre"), None),
    "corr_spy_change": ("cross", "21-day minus 126-day correlation with SPY",
                        lambda x: x.lr().rolling(21, min_periods=15).corr(x.bench()) - x.lr().rolling(126, min_periods=80).corr(x.bench()), None),
}


def names(category: str | None = None) -> list[str]:
    return [k for k, v in FEATURES.items() if category is None or v[0] == category]


def valid_at(name: str, point: str) -> bool:
    pts = FEATURES[name][3]
    return pts is None or point in pts


def build(md, which: list[str] | None = None, ctx: Ctx | None = None, errors: dict | None = None
          ) -> dict[str, pd.DataFrame]:
    """{name: frame} for `which` (default: all). A feature that cannot be computed on md (no data) is skipped and
    its error recorded in `errors`."""
    import warnings

    ctx = ctx or Ctx(md)
    out = {}
    for n in which or list(FEATURES):
        try:
            with np.errstate(all="ignore"), warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                f = FEATURES[n][2](ctx)
            out[n] = f.reindex(index=md.index, columns=md.symbols).astype("float64").replace([np.inf, -np.inf], np.nan)
        except Exception as e:  # noqa: BLE001 - e.g. no extended-session data
            if errors is not None:
                errors[n] = f"{type(e).__name__}: {e}"
    return out
