"""Hypothesis screening on years of Binance 1m history: explore freely, confirm once on data nobody has seen.

A hypothesis is a small file `hypotheses/<name>.py` (template: hypotheses/_template.py) whose `events(bars)` marks
the 1m bars at whose close it would act, with a direction. The engine measures what followed, after costs:

- explore  (`botterter screen <file>`): the window that ends `bulk.confirm_days` before now. All horizons, both
            sides, per year and per coin. Run as often as you like; every run is logged with the file's hash.
            Since 2026-12-12 the window end is fixed by the version's first exploration, so an unchanged file
            re-explores to the same numbers (a new version gets the then-current window).
- confirm  (`botterter screen <file> --confirm`): ONE (horizon, side) pre-registered in the file's CONFIRM, tested
            once per file version on the newest `confirm_days` (never shown by explore or to research sessions).
            Since 2026-12-15 (human decision, `discovery.confirm_mode: fixed`): pass = e >= `discovery.confirm_e`
            (20), the same for every attempt (tier "fixed"; a false hypothesis passes with probability <= 1/20);
            the gate, paper and the loss-capped pilot are the later filters. Before (confirm_mode elond):
            online FDR control across all confirmations ever made (e-LOND, valid under any dependence):
            attempt i passes if e >= 1 / (alpha * gamma_i * (discoveries so far + 1)), gamma_i = elond_gamma(i).
            Each attempt raises the bar for later ones, so confirm only what explored strongly. A research
            session sees only the verdict of its confirmations (the table stays in the ledger for humans).
            Pilot lane (decided 2026-12-09): an attempt that misses the e-LOND bar but reaches the fixed
            `discovery.pilot_confirm_e` (10) is recorded as tier "pilot": it may become a strategy for the gate,
            paper and a small loss-capped live pilot, never full size on this evidence alone. A fixed e-value bar
            b keeps each attempt's false-pass chance <= 1/b (Markov; ~1-2 % in simulations), so the number of
            false pilot-lane passes is at most attempts / b in expectation - reported in the funnel.

Markout of an event at bar t (decision at the bar's close): entry = close of bar t+1 (one-bar delay; or, with
ENTRY = "hourly", the close of the first HH:11 bar at least HOURLY_DATA_LAG_MIN after the decision, the way the
hourly signal worker and the 15-minute announcement refresh would act on it), exit = close of the bar h minutes after
the entry bar, minus BTC's move over the same minutes (hedged; raw for BTC). Cost: Hyperliquid round-trip taker cost
for the coin's current HL liquidity tier (we trade on HL).
Funding (since 2026-12-09, horizons > 1 day only, so results of shorter horizons are unchanged): the long side pays
the coin's last settled Binance rate per hour and receives BTC's (the hedge leg is short BTC), accrued per minute
over the holding period; included in `gross` (NaN rates, e.g. UNIVERSE "all" coins without funding data, count as 0).
Predicted SD per event (for the e-values): 1m hedged vol x sqrt(h) up to 1 day; beyond, the SD of the last 30
daily hedged changes ending at the decision x sqrt(h / 1 day) x 1.25 (since 2026-12-09; see _daily_sd).
Statistics: events whose decision falls in one block of ceil(h / 1 day) UTC days form a batch (one UTC day for
h <= 1 day; longer blocks keep the overlap of multi-day holding periods between batches small); anytime-valid
e-values on batch means standardised by volatility measured before each event (discovery/estats.py), plus a
batch-clustered t-statistic (t_day) for reading.

Mechanism memo (since 2026-12-09): a confirmation needs MECHANISM = {counterparty, why_they_lose,
why_not_arbitraged, cost_budget_bps, kill_rule} in the hypothesis file, pre-registered with CONFIRM.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType

import duckdb
import numpy as np
import pandas as pd

from ..backtest.gate import FAMILIES
from ..config import PROJECT_ROOT, load_settings
from ..data.bulk import month_file, months_between
from ..data.query import research_cutoff_ms
from . import estats
from .ledger import load_costs, round_trip_cost_bps

log = logging.getLogger(__name__)

MIN = 60_000
HOUR = 3_600_000
DAY = 86_400_000
MAX_EVENT_HORIZON = 7 * 1440        # minutes (same cap as cross hypotheses)
ENTRY_MODES = ("next_bar", "hourly")
HOURLY_MINUTE = 11                  # the signal worker writes signals at HH:11
HOURLY_DATA_LAG_MIN = 15            # announcements are refreshed by the 15-minute scan
LONG_SIGMA_DAYS = 30               # horizons > 1 day: predicted SD from this many daily hedged returns ...
LONG_SIGMA_MULT = 1.25             # ... times this safety factor (events come at volatile moments)
METRIC_COLS = ("oi", "oi_usd", "taker_buy_sell_ratio", "top_ls_positions", "ls_accounts", "top_ls_accounts")
MECHANISM_KEYS = ("counterparty", "why_they_lose", "why_not_arbitraged", "cost_budget_bps", "kill_rule")
HYP_DB = PROJECT_ROOT / "state" / "hypotheses.sqlite"

SCHEMA = """
create table if not exists screens (
    id integer primary key autoincrement, ts real, name text, version text, mode text, family text,
    window_start integer, window_end integer, n_events integer, result_json text, report text);
create table if not exists confirmations (
    seq integer primary key, ts real, name text, version text, horizon integer, side text,
    e_value real, threshold real, passed integer, n_events integer, mean_net_bps real);
create unique index if not exists ux_confirm on confirmations (name, version);
"""


# ---------------------------------------------------------------------------------------------------- loading
@dataclass
class Hypothesis:
    module: ModuleType
    path: Path
    version: str

    @property
    def name(self) -> str:
        return self.module.NAME


def load_hypothesis(path: Path, root: Path = PROJECT_ROOT) -> Hypothesis:
    path = Path(path).resolve()
    hyp_dir = (root / "hypotheses").resolve()
    if path.parent != hyp_dir or path.suffix != ".py" or path.name.startswith("_"):
        raise PermissionError(f"hypotheses must be files in {hyp_dir} (not templates): {path}")
    blob = path.read_bytes()
    mod = ModuleType(f"hypothesis_{path.stem}")
    mod.__file__ = str(path)
    exec(compile(blob, str(path), "exec"), mod.__dict__)
    kind = getattr(mod, "KIND", "event")
    if kind not in ("event", "cross"):
        raise ValueError("KIND must be 'event' or 'cross'")
    for attr in ("NAME", "FAMILY", "HORIZONS", "events" if kind == "event" else "scores"):
        if not hasattr(mod, attr):
            raise ValueError(f"{path.name}: missing {attr}")
    if mod.NAME != path.stem:
        raise ValueError(f"NAME must equal the file name ({path.stem})")
    if mod.FAMILY not in FAMILIES:
        raise ValueError(f"FAMILY must be one of {sorted(FAMILIES)}")
    if not mod.__doc__ or len(mod.__doc__.strip()) < 40:
        raise ValueError("the module docstring must state the hypothesis and who is on the other side")
    if kind == "cross":
        from .cross import validate

        validate(mod)
        return Hypothesis(mod, path, hashlib.sha256(blob).hexdigest()[:16])
    hz = [int(h) for h in mod.HORIZONS]
    if not hz or min(hz) < 1 or max(hz) > MAX_EVENT_HORIZON or len(hz) > 6:
        raise ValueError(f"HORIZONS: 1..6 values between 1 and {MAX_EVENT_HORIZON} minutes (7 days)")
    if getattr(mod, "ENTRY", "next_bar") not in ENTRY_MODES:
        raise ValueError(f"ENTRY must be one of {ENTRY_MODES}")
    if getattr(mod, "MECHANISM", None) is not None and not isinstance(mod.MECHANISM, dict):
        raise ValueError("MECHANISM must be a dict with keys " + ", ".join(MECHANISM_KEYS))
    return Hypothesis(mod, path, hashlib.sha256(blob).hexdigest()[:16])


def mechanism_problems(mod: ModuleType, strict: bool = False) -> list[str]:
    """What is missing from the module's MECHANISM memo (the five questions every hypothesis must answer before its
    confirmation: who loses, why, why it is not arbitraged away, what harvesting it costs, when to stop).
    strict: raise ValueError instead of returning the list."""
    m = getattr(mod, "MECHANISM", None)
    if not isinstance(m, dict):
        out = ["no MECHANISM memo (dict with keys " + ", ".join(MECHANISM_KEYS) + ")"]
    else:
        out = [f"MECHANISM['{k}'] is missing or empty" for k in MECHANISM_KEYS
               if not str(m.get(k, "") if m.get(k) is not None else "").strip()]
    if out and strict:
        raise ValueError("; ".join(out))
    return out


REGIME_KEYS = ("since", "cause", "earlier_years", "post_hoc")


def regime_problems(mod: ModuleType) -> list[str]:
    """Optional REGIME = {since: 'YYYY-MM-DD', cause, earlier_years, post_hoc}: a mechanism that exists only since a
    dated structural change (human decision 2026-12-09). Then only the years since `since` must all be positive."""
    r = getattr(mod, "REGIME", None)
    if r is None:
        return []
    if not isinstance(r, dict):
        return ["REGIME must be a dict with keys " + ", ".join(REGIME_KEYS)]
    out = [f"REGIME['{k}'] is missing or empty" for k in REGIME_KEYS if not str(r.get(k) or "").strip()]
    try:
        pd.Timestamp(str(r.get("since")))
    except Exception:
        out.append("REGIME['since'] must be a date (YYYY-MM-DD)")
    return out


def registration_problems(mod: ModuleType) -> list[str]:
    """What a hypothesis file must state before its first exploration (2026-12-09): one (horizon, side) in CONFIRM,
    the MECHANISM memo, and a well-formed REGIME if it claims one."""
    out = []
    spec = getattr(mod, "CONFIRM", None)
    hz = {int(h) for h in getattr(mod, "HORIZONS", [])}
    if not isinstance(spec, dict) or int(spec.get("horizon", -1)) not in hz \
            or spec.get("side") not in ("follow", "fade"):
        out.append("CONFIRM = {'horizon': <one of HORIZONS>, 'side': 'follow'|'fade'} is missing")
    return out + mechanism_problems(mod) + regime_problems(mod)


def entry_ms(decision_close_ms: int, mode: str = "next_bar") -> int:
    """Open time of the bar whose CLOSE is the entry price, for a decision known at `decision_close_ms`.
    next_bar: the bar right after the decision bar. hourly: the first HH:11 bar opening at least
    HOURLY_DATA_LAG_MIN after the decision (the signal worker runs at HH:11 on data refreshed every 15 minutes)."""
    t = int(decision_close_ms)
    if mode == "next_bar":
        return t
    target = t + HOURLY_DATA_LAG_MIN * MIN
    slot = target - target % HOUR + HOURLY_MINUTE * MIN
    return slot if slot >= target else slot + HOUR


def _files(data_dir: Path, dataset: str, coin: str, start_ms: int, end_ms: int) -> list[str]:
    d0 = datetime.fromtimestamp(max(start_ms, 0) / 1000, tz=timezone.utc).date()   # Windows rejects < 0
    d1 = datetime.fromtimestamp(end_ms / 1000, tz=timezone.utc).date()
    return [month_file(data_dir, dataset, m, coin).as_posix() for m in months_between(d0, d1)
            if month_file(data_dir, dataset, m, coin).exists()]


def _read(con, files: list[str], cols: str, start_ms: int, end_ms: int) -> pd.DataFrame:
    if not files:
        return pd.DataFrame()
    flist = ", ".join(f"'{f}'" for f in files)
    return con.execute(f"select {cols} from read_parquet([{flist}]) where ts between {int(start_ms)} and "
                       f"{int(end_ms)} order by ts").df()


def coin_frame(data_dir: Path, coin: str, start_ms: int, end_ms: int, con=None) -> pd.DataFrame:
    """One coin's 1m bars on a complete minute grid (index = bar open time, UTC), with
    - oi (base units), oi_usd, taker_buy_sell_ratio, top_ls_positions, and (since 2026-12-11) ls_accounts (all
      accounts' long/short account ratio: the retail crowd) and top_ls_accounts (top traders' account ratio):
      5m metrics from 2024-12 (NaN before), the last one stamped at or before the bar's open
      (so known at its close with >= 1 minute to spare), forward-filled;
    - premium: the premium-index bar of the same minute (closes with the price bar);
    - funding_rate_h: the last settled Binance funding rate per hour (settlement minute's bar onward);
    - listed_days: days since the coin's Binance USD-M listing (data/listings.parquet; NaN if unknown);
    - ann_kind, ann_source, ann_effective_ms: an exchange announcement naming the coin, on the minute it was
      published (data/announcements.py; None / NaN on other bars);
    - kimchi, kimchi_mkt (since 2026-12-12): the coin's Korean premium relative to BTC's and the market-wide
      Korean premium (ln units; data/upbit.py), hourly, the latest value known at the bar's open; NaN for coins
      Upbit does not list in KRW and before 2023-12; (since 2026-12-17) up_value_usd, korea_share,
      korea_share_24h: the coin's Upbit KRW traded value (USD-equivalent, per hour) and its share of Upbit + Binance
      USD-M traded value, hourly and over 24 h (where Korean retail trades, by volume), on the same timing;
    - btc_close, btc_funding_rate_h: BTC's close and funding rate per hour in the same minute.
    Rows of a decision at bar t may use only columns at rows <= t."""
    own = con is None
    con = con or duckdb.connect()
    try:
        k = _read(con, _files(data_dir, "bn_klines", coin, start_ms, end_ms),
                  "ts, open, high, low, close, volume, quote_volume, trades, taker_buy_quote_volume", start_ms, end_ms)
        if k.empty:
            return k
        grid = pd.DataFrame({"ts": np.arange(int(k["ts"].iloc[0]), int(k["ts"].iloc[-1]) + MIN, MIN, dtype=np.int64)})
        f = grid.merge(k, on="ts", how="left")
        m = _read(con, _files(data_dir, "bn_metrics", coin, start_ms - DAY, end_ms),
                  f"ts, {', '.join(METRIC_COLS)}", start_ms - DAY, end_ms)
        if not m.empty:
            f = pd.merge_asof(f, m.sort_values("ts"), on="ts", direction="backward", tolerance=2 * 3_600_000)
        else:
            f[list(METRIC_COLS)] = np.nan
        p = _read(con, _files(data_dir, "bn_premium", coin, start_ms, end_ms), "ts, close as premium",
                  start_ms, end_ms)
        f = f.merge(p, on="ts", how="left") if not p.empty else f.assign(premium=np.nan)
        f = _merge_funding(con, data_dir, coin, f, start_ms, end_ms, "funding_rate_h")
        from ..data.listings import onboard_ms

        ob = onboard_ms(data_dir).get(coin)
        f["listed_days"] = (f["ts"] - ob) / DAY if ob else np.nan
        _announcements(data_dir, coin, f)
        _merge_kimchi(con, data_dir, coin, f, start_ms, end_ms)
        if coin == "BTC":
            f["btc_close"] = f["close"]
            f["btc_funding_rate_h"] = f["funding_rate_h"]
        else:
            b = _read(con, _files(data_dir, "bn_klines", "BTC", start_ms, end_ms), "ts, close as btc_close",
                      start_ms, end_ms)
            f = f.merge(b, on="ts", how="left") if not b.empty else f.assign(btc_close=np.nan)
            f = _merge_funding(con, data_dir, "BTC", f, start_ms, end_ms, "btc_funding_rate_h")
        f.index = pd.to_datetime(f["ts"], unit="ms", utc=True)
        return f
    finally:
        if own:
            con.close()


from ..data.upbit import UPBIT_COLS as KIMCHI_COLS   # noqa: E402  kimchi, kimchi_mkt + (2026-12-17) Upbit volume


def _merge_kimchi(con, data_dir: Path, coin: str, f: pd.DataFrame, start_ms: int, end_ms: int) -> None:
    """kimchi / kimchi_mkt (since 2026-12-12) and up_value_usd / korea_share / korea_share_24h (since 2026-12-17;
    data/upbit.py): the latest hourly value known at the bar's open (stale after 3 hours -> NaN); NaN for coins
    without a validated Upbit KRW market."""
    from ..data.upbit import kimchi_frame

    for c in KIMCHI_COLS:
        f[c] = np.nan
    try:
        k = kimchi_frame(data_dir, coin, start_ms, end_ms, con)
    except Exception as e:          # optional data: never block a screen
        log.warning("kimchi for %s unavailable: %s", coin, e)
        return
    if k.empty or f.empty:
        return
    k = k.sort_values("ts_avail")
    got = pd.merge_asof(f[["ts"]], k, left_on="ts", right_on="ts_avail", direction="backward", tolerance=3 * HOUR)
    for c in KIMCHI_COLS:
        f[c] = got[c].to_numpy()


def _merge_funding(con, data_dir: Path, coin: str, f: pd.DataFrame, start_ms: int, end_ms: int,
                   col: str) -> pd.DataFrame:
    """Add `col` = the coin's last settled Binance funding rate per hour (a settlement at ts is known at the close
    of its bar), NaN without data."""
    fr = _read(con, _files(data_dir, "bn_funding", coin, start_ms - 2 * DAY, end_ms),
               f"ts, rate / coalesce(nullif(interval_h, 0), 8) as {col}", start_ms - 2 * DAY, end_ms)
    if fr.empty:
        return f.assign(**{col: np.nan})
    fr = fr.assign(ts=(fr["ts"] // MIN) * MIN).sort_values("ts").drop_duplicates("ts", keep="last")
    return pd.merge_asof(f, fr, on="ts", direction="backward", tolerance=10 * DAY)


def _announcements(data_dir: Path, coin: str, f: pd.DataFrame) -> None:
    """ann_kind / ann_effective_ms / ann_source on the bar whose minute contains the publication time (known at
    that bar's close); None / NaN elsewhere. Several notices in one minute: kinds joined with ','."""
    from ..data.announcements import for_coin

    f["ann_kind"] = None
    f["ann_effective_ms"] = np.nan
    f["ann_source"] = None
    a = for_coin(data_dir, coin)
    if a.empty or f.empty:
        return
    a = a.assign(bar=(a["ts"] // MIN) * MIN)
    a = a[(a["bar"] >= f["ts"].iloc[0]) & (a["bar"] <= f["ts"].iloc[-1])]
    if a.empty:
        return
    g = a.groupby("bar").agg(kind=("kind", lambda s: ",".join(sorted(set(s)))),
                             eff=("effective_ms", "max"), src=("source", lambda s: ",".join(sorted(set(s)))))
    pos = ((g.index.to_numpy() - int(f["ts"].iloc[0])) // MIN).astype(int)
    f.iloc[pos, f.columns.get_loc("ann_kind")] = g["kind"].to_numpy()
    f.iloc[pos, f.columns.get_loc("ann_effective_ms")] = g["eff"].to_numpy()
    f.iloc[pos, f.columns.get_loc("ann_source")] = g["src"].to_numpy()


def bulk_coins(data_dir: Path, universe: str = "hl") -> list[str]:
    """Coins with Binance 1m bulk history. "hl": the coins we can trade on Hyperliquid (default; cross panels and
    the factor sweep always use these). "all": also the extended universe (every Binance USDT perpetual incl.
    delisted ones, klines only; data/bulk_extra.json) for event studies that need more events."""
    from ..data.bulk import extra_coins

    d = data_dir / "bn_klines"
    coins = sorted({p.stem for p in d.glob("month=*/*.parquet")}) if d.exists() else []
    if universe == "all":
        return coins
    extra = set(extra_coins(data_dir))
    return [c for c in coins if c not in extra]


def bulk_first_ms(data_dir: Path) -> int:
    months = sorted(p.name.split("=", 1)[1] for p in (data_dir / "bn_klines").glob("month=*"))
    if not months:
        return 0
    return int(datetime.strptime(months[0] + "-01", "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)


# ---------------------------------------------------------------------------------------------------- events
def clean_events(ev: pd.DataFrame | pd.Series, bars: pd.DataFrame, refractory_min: int) -> pd.DataFrame:
    """Validate events() output and keep one event per direction within the refractory window."""
    if isinstance(ev, pd.Series):
        ev = ev.to_frame("direction")
    if ev is None or len(ev) == 0:
        return pd.DataFrame(columns=["direction"], index=pd.DatetimeIndex([], tz="UTC"))
    if "direction" not in ev.columns:
        raise ValueError("events() must return a 'direction' column (+1 / -1)")
    ev = ev[["direction"]].copy()
    ev["direction"] = np.sign(pd.to_numeric(ev["direction"], errors="coerce")).fillna(0).astype(int)
    ev = ev[ev["direction"] != 0]
    if not ev.index.isin(bars.index).all():
        raise ValueError("events() must be indexed by bar open times of the input")
    ev = ev[~ev.index.duplicated(keep="first")].sort_index()
    keep, last = [], {}
    gap = pd.Timedelta(minutes=int(refractory_min))
    for t, d in zip(ev.index, ev["direction"]):
        if d in last and t - last[d] < gap:
            continue
        last[d] = t
        keep.append(t)
    return ev.loc[keep]


def causality_violations(hyp: Hypothesis, bars: pd.DataFrame, n_events: int = 6, n_random: int = 2,
                         seed: int = 0) -> list[str]:
    """events() on data truncated at a cut must give exactly the events up to the cut that the full data gives.
    Cuts are placed AT sampled events (an event that needs later bars disappears when they are removed, so sparse
    look-ahead is caught too) and at a few random bars (events that appear only without the future)."""
    if len(bars) < 1000:
        return []
    full = clean_events(hyp.module.events(bars.copy()), bars, 0)
    rng = np.random.default_rng(seed)
    lo = len(bars) // 4
    eligible = full.index[bars.index.get_indexer(full.index) >= lo]
    cuts = list(rng.choice(eligible, size=min(n_events, len(eligible)), replace=False)) if len(eligible) else []
    cuts += [bars.index[i] for i in rng.integers(lo, len(bars) - 1, n_random)]
    out = []
    for t_cut in sorted(set(cuts)):
        k = int(bars.index.get_loc(t_cut))
        part = clean_events(hyp.module.events(bars.iloc[: k + 1].copy()), bars.iloc[: k + 1], 0)
        a = full[full.index <= t_cut]
        if not a.index.equals(part.index) or not (a["direction"].to_numpy() == part["direction"].to_numpy()).all():
            out.append(f"events up to {t_cut} change when later data is removed (look-ahead)")
            break
    return out


MARKOUT_COLS = ["ts", "coin", "horizon", "gross", "sigma", "funding", "exit_ts", "direction"]


def markouts(bars: pd.DataFrame, ev: pd.DataFrame, horizons: list[int], coin: str,
             entry: str = "next_bar") -> pd.DataFrame:
    """Per event and horizon: gross follow markout (bps, BTC-hedged, funding included for horizons > 1 day),
    predicted sigma (bps), decision ts, funding part of gross (bps, follow side; 0 for horizons <= 1 day) and the
    exit bar's open time. bars must be on a complete minute grid (coin_frame / hl_frames)."""
    if ev.empty:
        return pd.DataFrame(columns=MARKOUT_COLS)
    lc = np.log(bars["close"].to_numpy(dtype=float))
    lb = np.log(bars["btc_close"].to_numpy(dtype=float)) if coin != "BTC" else np.zeros(len(bars))
    r = np.diff(lc, prepend=np.nan) - np.diff(lb, prepend=np.nan)
    rs = pd.Series(r, index=bars.index)
    s1m = np.fmax(rs.rolling(1440, min_periods=720).std().to_numpy(), rs.rolling(60, min_periods=30).std().to_numpy())
    ts = bars["ts"].to_numpy(dtype=np.int64)
    pos = bars.index.get_indexer(ev.index)
    sd_day = _daily_sd(lc - lb, pos)
    if entry == "next_bar":
        e0 = pos + 1
    else:
        want = np.array([entry_ms(int(t) + MIN, entry) for t in ts[pos]], dtype=np.int64)
        e0 = np.searchsorted(ts, want)              # complete grid: the bar opening at `want` (or n if beyond)
    # funding paid by the hedged long per minute held (rates are per hour): coin's minus BTC's
    fc = bars["funding_rate_h"].to_numpy(dtype=float) if "funding_rate_h" in bars else np.zeros(len(bars))
    fb = (bars["btc_funding_rate_h"].to_numpy(dtype=float) if "btc_funding_rate_h" in bars and coin != "BTC"
          else np.zeros(len(bars)))
    cum = np.concatenate([[0.0], np.cumsum((np.nan_to_num(fc) - np.nan_to_num(fb)) / 60.0)])
    out = []
    n = len(bars)
    for h in horizons:
        i0, i1 = e0, e0 + h
        ok = i1 < n
        a, b = i0[ok], i1[ok]
        hedged = (lc[b] - lc[a]) - (lb[b] - lb[a])
        d = ev["direction"].to_numpy()[ok]
        fund = -(cum[b + 1] - cum[a + 1]) * 1e4 * d if h > 1440 else np.zeros(len(a))   # minutes a+1 .. b held
        sig = s1m[pos[ok]] * 1e4 * math.sqrt(h)
        if h > 1440:     # 1m vol x sqrt(h) overstates multi-day SD (~10x at a pump minute): use daily returns
            sd = sd_day[ok] * 1e4 * math.sqrt(h / 1440) * LONG_SIGMA_MULT
            sig = np.where(np.isfinite(sd) & (sd > 0), sd, sig)
        out.append(pd.DataFrame({"ts": ts[pos[ok]], "coin": coin, "horizon": h,
                                 "gross": d * hedged * 1e4 + fund, "sigma": sig,
                                 "funding": fund, "exit_ts": ts[b], "direction": d}))
    m = pd.concat(out, ignore_index=True)
    return m[np.isfinite(m["gross"]) & np.isfinite(m["sigma"]) & (m["sigma"] > 0)]


def _daily_sd(lh: np.ndarray, pos: np.ndarray) -> np.ndarray:
    """SD of the last LONG_SIGMA_DAYS daily changes of the hedged log price, ending at each decision bar (known at
    its close); NaN with fewer than 10 days. Since 2026-12-09, for horizons > 1 day: the 1m vol x sqrt(h) rule
    predicted a 7-day SD of ~30,800 bps for Upbit-listing events whose realised SD was ~2,950, and the e-process
    can only widen a scale, so multi-day event hypotheses could never gather evidence."""
    if not len(pos):
        return np.zeros(0)
    k = pos[:, None] - 1440 * np.arange(LONG_SIGMA_DAYS + 1)[None, :]
    v = np.where(k >= 0, lh[np.clip(k, 0, None)], np.nan)
    d = v[:, :-1] - v[:, 1:]
    n = np.isfinite(d).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        mu = np.nansum(d, axis=1) / np.maximum(n, 1)
        var = np.nansum((d - mu[:, None]) ** 2, axis=1) / np.maximum(n - 1, 1)
    return np.where(n >= 10, np.sqrt(var), np.nan)


CONTROL_MIN_HORIZON = 60          # minutes: the control index is hourly
AGE_EDGES_DAYS = (90, 365)        # control buckets by days since the Binance listing: young / mid / old


def _age_bucket(age_ms):
    a = np.asarray(age_ms, dtype=float)
    return np.where(np.isnan(a), 2, np.where(a < AGE_EDGES_DAYS[0] * DAY, 0,
                                             np.where(a < AGE_EDGES_DAYS[1] * DAY, 1, 2))).astype(int)


def market_index(data_dir: Path, coins: list[str], lo: int, hi: int, con=None) -> pd.DataFrame:
    """Same-time, same-age control (since 2026-12-11): per listing-age bucket (< 90 d, 90-365 d, >= 365 d since the
    Binance listing, at each hour), the cumulative equal-weight mean hourly log return of the screen's coins (BTC
    excluded) minus BTC's: what an average coin of the same age did, BTC-hedged. Index = hour (ms), columns 0/1/2.
    Hourly points = the close of each hour's first 1m bar. Computed inside DuckDB so the extended universe (~550
    coins) stays small in memory. Coins without a listing date count as old."""
    from ..data.listings import onboard_ms

    names = [c for c in coins if c != "BTC" and "'" not in c]
    if not names:
        return pd.DataFrame()
    ob = onboard_ms(data_dir)
    own = con is None
    con = con or duckdb.connect()
    try:
        con.register("_ob", pd.DataFrame({"coin": names + ["BTC"],
                                          "onb": [float(ob.get(c, np.nan)) for c in names] + [np.nan]}))
        glob = (data_dir / "bn_klines" / "month=*" / "*.parquet").as_posix()
        df = con.execute(f"""
            with k as (select regexp_extract(filename, '([^/\\\\]+)\\.parquet$', 1) as coin, ts, ln(close) as lc
                       from read_parquet('{glob}', filename = true, hive_partitioning = false)
                       where ts % {HOUR} = 0 and ts between {int(lo)} and {int(hi)} and close > 0),
            k2 as (select k.*, _ob.onb from k join _ob using (coin)),
            r as (select coin, ts, onb, lc - lag(lc) over (partition by coin order by ts) as r,
                         ts - lag(ts) over (partition by coin order by ts) as gap from k2),
            alt as (select ts, case when onb is null then 2 when ts - onb < {AGE_EDGES_DAYS[0] * DAY} then 0
                                    when ts - onb < {AGE_EDGES_DAYS[1] * DAY} then 1 else 2 end as bucket,
                           avg(r) as mr
                    from r where coin <> 'BTC' and gap = {HOUR} and abs(r) < 1.5 group by 1, 2),
            btc as (select ts, r as rb from r where coin = 'BTC' and gap = {HOUR})
            select alt.ts, alt.bucket, alt.mr - btc.rb as x from alt join btc using (ts) order by 1""").df()
        con.unregister("_ob")
    finally:
        if own:
            con.close()
    if df.empty:
        return pd.DataFrame()
    w = df.pivot_table(index="ts", columns="bucket", values="x", aggfunc="first").sort_index()
    w = w.reindex(columns=[0, 1, 2])
    idx = w.fillna(0.0).cumsum().where(w.notna().cummax())     # NaN before a bucket's first coin
    idx.index = idx.index.astype(np.int64)
    return idx


def control_points(m: pd.DataFrame) -> np.ndarray:
    """Entry and exit bar open times (ms) of every markout row the control applies to."""
    if m.empty:
        return np.zeros(0, dtype=np.int64)
    ok = (m["horizon"] >= CONTROL_MIN_HORIZON).to_numpy()
    ex = m["exit_ts"].to_numpy(dtype=np.int64)[ok]
    en = ex - m["horizon"].to_numpy(dtype=np.int64)[ok] * MIN
    return np.unique(np.concatenate([en, ex]))


def market_points(data_dir: Path, coins: list[str], points_ms, con=None) -> pd.DataFrame:
    """Partial-hour part of the control (2026-12-12): for each minute bar open time t, per age bucket (age at the
    hour), the equal-weight mean of ln close(t) - ln close(hour of t) over the screen's coins (BTC excluded) minus
    BTC's. control(t) = market_index at the hour + this, so entries and exits inside an hour are measured at their
    minute: rounding them down to the hour charged a 1m-entry event with the market move of the minutes BEFORE it
    entered (a fade that fires during a market-wide spike looked like excess). Index t, columns 0/1/2; points on the
    hour are omitted (their partial move is 0)."""
    from ..data.listings import onboard_ms

    pts = np.unique(np.asarray(points_ms, dtype=np.int64))
    pts = pts[pts % HOUR != 0]
    names = [c for c in coins if c != "BTC" and "'" not in c]
    if not names or not len(pts):
        return pd.DataFrame(columns=[0, 1, 2])
    ob = onboard_ms(data_dir)
    own = con is None
    con = con or duckdb.connect()
    try:
        con.register("_ob", pd.DataFrame({"coin": names + ["BTC"],
                                          "onb": [float(ob.get(c, np.nan)) for c in names] + [np.nan]}))
        con.register("_pts", pd.DataFrame({"t": pts, "h": (pts // HOUR) * HOUR}))
        con.register("_need", pd.DataFrame({"ts": np.unique(np.concatenate([pts, (pts // HOUR) * HOUR]))}))
        glob = (data_dir / "bn_klines" / "month=*" / "*.parquet").as_posix()
        lo, hi = int(pts.min()) - HOUR, int(pts.max())
        df = con.execute(f"""
            with k as (select regexp_extract(filename, '([^/\\\\]+)\\.parquet$', 1) as coin, ts, ln(close) as lc
                       from read_parquet('{glob}', filename = true, hive_partitioning = false)
                       where ts between {lo} and {hi} and close > 0 and ts in (select ts from _need)),
            k2 as (select k.* from k join _ob using (coin)),
            x as (select p.t, p.h, b.coin, b.lc - a.lc as r
                  from _pts p join k2 a on a.ts = p.h join k2 b on b.ts = p.t and b.coin = a.coin),
            alt as (select x.t, case when _ob.onb is null then 2 when x.h - _ob.onb < {AGE_EDGES_DAYS[0] * DAY} then 0
                                     when x.h - _ob.onb < {AGE_EDGES_DAYS[1] * DAY} then 1 else 2 end as bucket,
                           avg(x.r) as mr
                    from x join _ob using (coin) where x.coin <> 'BTC' and abs(x.r) < 1.5 group by 1, 2),
            btc as (select t, r as rb from x where coin = 'BTC')
            select alt.t, alt.bucket, alt.mr - btc.rb as x from alt join btc using (t)""").df()
        for v in ("_ob", "_pts", "_need"):
            con.unregister(v)
    finally:
        if own:
            con.close()
    if df.empty:
        return pd.DataFrame(columns=[0, 1, 2])
    w = df.pivot_table(index="t", columns="bucket", values="x", aggfunc="first").reindex(columns=[0, 1, 2])
    w.index = w.index.astype(np.int64)
    return w


def add_control(m: pd.DataFrame, idx: pd.DataFrame, onboard: dict[str, float] | None = None,
                part: pd.DataFrame | None = None) -> pd.DataFrame:
    """Column `ctl`: the move (bps) of the same-age control index (bucket of the coin's age at entry) over each
    event's holding period, signed by the event's direction so that excess = gross - ctl. With `part`
    (market_points) entry and exit are measured at their minute; without it they are rounded down to the hour
    (the 2026-12-11 behaviour). A point inside an hour that `part` lacks gives NaN. NaN below CONTROL_MIN_HORIZON
    or without index data."""
    m = m.copy()
    m["ctl"] = np.nan
    if m.empty or idx is None or len(idx) == 0 or "direction" not in m:
        return m
    onboard = onboard or {}
    ok = (m["horizon"] >= CONTROL_MIN_HORIZON).to_numpy()
    ex = m["exit_ts"].to_numpy(dtype=np.int64)
    en = ex - m["horizon"].to_numpy(dtype=np.int64) * MIN
    bucket = _age_bucket(en - m["coin"].map(onboard).astype(float).to_numpy())

    def level(s: pd.Series, p: pd.Series | None, t: np.ndarray) -> np.ndarray:
        v = s.reindex((t // HOUR) * HOUR).to_numpy()
        if p is not None:
            inside = t % HOUR != 0
            add = p.reindex(t).to_numpy() if len(p) else np.full(len(t), np.nan)
            v = np.where(inside, v + add, v)
        return v

    a = np.full(len(m), np.nan)
    b = np.full(len(m), np.nan)
    for k in (0, 1, 2):
        s = idx[k] if k in idx else pd.Series(dtype=float)
        p = None if part is None else (part[k] if k in part else pd.Series(dtype=float))
        sel = bucket == k
        if sel.any() and len(s):
            a[sel] = level(s, p, en[sel])
            b[sel] = level(s, p, ex[sel])
    mv = (b - a) * 1e4 * m["direction"].to_numpy(dtype=float)
    m.loc[ok, "ctl"] = mv[ok]
    return m


def batch_ms(horizon_min: int) -> int:
    """Batch length for a horizon: one UTC day up to 1 day, ceil(h / 1 day) days beyond."""
    return DAY * max(1, math.ceil(int(horizon_min) / 1440))


# ---------------------------------------------------------------------------------------------------- stats
def summarize(m: pd.DataFrame, cost: dict[str, float], tau: float = 0.5,
              maker_round_trip_bps: float | None = None) -> pd.DataFrame:
    """One row per (horizon, side): events, mean/median net bps, hit rate, day-clustered t, e-value, stability.
    maker_round_trip_bps adds mean_net_maker / t_day_maker: the same with maker fees only (optimistic: every order
    fills at its posted price, no adverse selection)."""
    if m.empty:
        return pd.DataFrame()
    m = m.assign(cost=m["coin"].map(cost).astype(float),
                 year=pd.to_datetime(m["ts"], unit="ms", utc=True).dt.year)
    if "funding" not in m:
        m["funding"] = 0.0
    rows = []
    for h, g in m.groupby("horizon"):
        g = g.assign(day=g["ts"] // batch_ms(int(h)))
        daily = g.groupby("day").agg(gross=("gross", "mean"), cost=("cost", "mean"), n=("gross", "size"),
                                     var=("sigma", lambda s: float((s ** 2).sum())))
        se = np.sqrt(daily["var"]) / daily["n"]
        ev = estats.batch_evidence(daily["gross"].to_numpy(), daily["cost"].to_numpy(), se.to_numpy(), tau=tau)
        for side, sgn in (("follow", 1.0), ("fade", -1.0)):
            net = sgn * g["gross"] - g["cost"]
            dnet = sgn * daily["gross"] - daily["cost"]
            t = estats.naive_t(dnet.to_numpy())
            by_year = (sgn * g["gross"] - g["cost"]).groupby(g["year"]).mean()
            by_coin = (sgn * g["gross"] - g["cost"]).groupby(g["coin"]).agg(["mean", "size"])
            by_coin = by_coin[by_coin["size"] >= 5]
            row = {"horizon": h, "side": side, "events": len(g), "days": len(daily),
                   "coins": int(g["coin"].nunique()), "mean_net": float(net.mean()),
                   "median_net": float(net.median()), "hit": float((net > 0).mean()),
                   "mean_cost": float(g["cost"].mean()), "t_day": t,
                   "e": ev.e_follow if side == "follow" else ev.e_fade,
                   "years_pos": f"{int((by_year > 0).sum())}/{len(by_year)}",
                   "by_year": {str(int(y)): float(v) for y, v in by_year.items()},
                   "coins_pos": float((by_coin["mean"] > 0).mean()) if len(by_coin) else float("nan"),
                   "funding": float(sgn * g["funding"].mean()),
                   "density": float(sgn * g["gross"].mean() / g["cost"].mean()) if g["cost"].mean() > 0
                   else float("nan")}
            if "ctl" in g and g["ctl"].notna().any():
                # excess over the same-time market (gross, before costs): is it the coin, or the whole market?
                x = g.dropna(subset=["ctl"])
                ex = sgn * (x["gross"] - x["ctl"])
                row["excess"] = float(ex.mean())
                row["t_excess"] = estats.naive_t(ex.groupby(x["day"]).mean().to_numpy())
                row["ctl_cover"] = float(len(x) / len(g))
            if maker_round_trip_bps is not None:
                row["mean_net_maker"] = float((sgn * g["gross"]).mean() - maker_round_trip_bps)
                row["t_day_maker"] = estats.naive_t((sgn * daily["gross"] - maker_round_trip_bps).to_numpy())
            rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------------------------------- ledger
def elond_gamma(i: int) -> float:
    """Share of the FDR budget spent on confirmation attempt i (sums to 1 over i = 1, 2, ...): half 1/(i(i+1))
    (cheap first attempts), half the LORD++ default sequence (slow decay, for hundreds of attempts).
    Needed e at alpha 0.10 with no discoveries yet: #1 36, #2 112, #5 496, #10 1.5e3, #20 4.5e3, #100 3.9e4."""
    i = max(int(i), 1)
    lord = 0.07720838 * math.log(max(i, 2)) / (i * math.exp(math.sqrt(math.log(i))))
    return 0.5 / (i * (i + 1)) + 0.5 * lord


class HypothesisLedger:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or HYP_DB)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path, timeout=60)
        self.db.executescript(SCHEMA)
        cols = {r[1] for r in self.db.execute("pragma table_info(confirmations)")}
        if "tier" not in cols:      # 2026-12-09: strict | pilot | fail
            self.db.execute("alter table confirmations add column tier text")
            self.db.execute("update confirmations set tier = case when passed = 1 then 'strict' else 'fail' end")
            self.db.commit()

    def log_screen(self, hyp: Hypothesis, mode: str, start: int, end: int, n: int, result: dict, report: str) -> None:
        self.db.execute("insert into screens (ts, name, version, mode, family, window_start, window_end, n_events, "
                        "result_json, report) values (?,?,?,?,?,?,?,?,?,?)",
                        (time.time(), hyp.name, hyp.version, mode, hyp.module.FAMILY, start, end, n,
                         json.dumps(result, default=str), report))
        self.db.commit()

    def explore_count(self, name: str | None = None) -> int:
        q, a = "select count(*) from screens where mode = 'explore'", ()
        if name:
            q, a = q + " and name = ?", (name,)
        return int(self.db.execute(q, a).fetchone()[0])

    def has_screens(self, name: str) -> bool:
        return self.db.execute("select 1 from screens where name = ? limit 1", (name,)).fetchone() is not None

    def explore_end(self, name: str, version: str) -> int | None:
        """End (ms) of the first exploration of this exact version, or None (2026-12-12: the explore window is fixed
        per version so that re-exploring an unchanged file reproduces its numbers instead of drifting by a day of
        data each day, which let queue eligibility flip without any change to the hypothesis)."""
        r = self.db.execute("select window_end from screens where name = ? and version = ? and mode = 'explore' "
                            "and window_end is not null order by id limit 1", (name, version)).fetchone()
        return int(r[0]) if r else None

    def latest_explore(self, name: str, version: str) -> tuple[float, dict] | None:
        """(ts, result) of the latest full-universe exploration of this exact version, or None."""
        for ts, rj in self.db.execute("select ts, result_json from screens where name = ? and version = ? and "
                                      "mode = 'explore' order by id desc", (name, version)):
            r = json.loads(rj or "{}")
            if not r.get("subset"):
                return float(ts), r
        return None

    def other_versions_explored(self, name: str, version: str) -> int:
        return int(self.db.execute("select count(distinct version) from screens where name = ? and version != ? "
                                   "and mode = 'explore'", (name, version)).fetchone()[0])

    def confirmed_before(self, name: str, version: str) -> bool:
        return self.db.execute("select 1 from confirmations where name = ? and version = ?",
                               (name, version)).fetchone() is not None

    def next_threshold(self, alpha: float, fixed_e: float | None = None) -> tuple[int, float]:
        """(attempt number i, e-value needed) for the next confirmation: the fixed bar when `fixed_e` is given
        (discovery.confirm_mode fixed, since 2026-12-15), else e-LOND."""
        i = int(self.db.execute("select count(*) from confirmations").fetchone()[0]) + 1
        if fixed_e:
            return i, float(fixed_e)
        d = int(self.db.execute("select count(*) from confirmations where passed = 1").fetchone()[0])
        return i, 1.0 / (alpha * elond_gamma(i) * (d + 1))

    def overview(self) -> list[dict]:
        """Per hypothesis: explorations, latest version, the strongest row of its latest exploration, confirmation."""
        out = []
        names = [r[0] for r in self.db.execute("select distinct name from screens order by name")]
        for name in names:
            n = self.explore_count(name)
            last = self.db.execute("select version, family, result_json, ts from screens where name = ? and "
                                   "mode = 'explore' order by id desc limit 1", (name,)).fetchone()
            best = None
            if last:
                rows = (json.loads(last[2]) or {}).get("table") or []
                rows = [r for r in rows if r.get("t_day") is not None and np.isfinite(r["t_day"])]
                best = max(rows, key=lambda r: r["t_day"], default=None)
            conf = self.db.execute("select seq, version, horizon, side, e_value, threshold, passed, tier from "
                                   "confirmations where name = ? order by seq", (name,)).fetchall()
            out.append({"name": name, "explorations": n, "version": last[0] if last else None,
                        "family": last[1] if last else None, "best": best,
                        "confirmations": [dict(zip(("seq", "version", "horizon", "side", "e", "threshold", "passed",
                                                    "tier"),
                                                   c)) for c in conf]})
        return out

    def record_confirmation(self, hyp: Hypothesis, horizon: int, side: str, e: float, alpha: float, n: int,
                            mean_net: float, pilot_e: float = float("inf"),
                            fixed_e: float | None = None) -> tuple[bool, float, int, str]:
        """fixed_e given: pass = e >= fixed_e, tier "fixed" (no pilot lane). Otherwise strict pass = e-LOND
        (`passed` = 1, counts as a discovery) and pilot lane = e >= pilot_e."""
        i, thr = self.next_threshold(alpha, fixed_e)
        ok = bool(np.isfinite(e))
        passed = ok and e >= thr
        if fixed_e:
            tier = "fixed" if passed else "fail"
        else:
            tier = "strict" if passed else ("pilot" if ok and e >= pilot_e else "fail")
        self.db.execute("insert into confirmations (seq, ts, name, version, horizon, side, e_value, threshold, passed, "
                        "n_events, mean_net_bps, tier) values (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (i, time.time(), hyp.name, hyp.version, horizon, side, e, thr, int(passed), n, mean_net, tier))
        self.db.commit()
        return passed, thr, i, tier

    def confirmed(self, include_pilot: bool = False) -> list[dict]:
        cols = ["seq", "ts", "name", "version", "horizon", "side", "e_value", "threshold", "passed", "n_events",
                "mean_net_bps", "tier"]
        where = "tier in ('strict', 'pilot', 'fixed')" if include_pilot else "passed = 1"
        return [dict(zip(cols, r)) for r in self.db.execute(f"select {', '.join(cols)} from confirmations "
                                                            f"where {where} order by seq")]


# ---------------------------------------------------------------------------------------------------- run
@dataclass
class ScreenResult:
    name: str
    version: str
    mode: str
    window: tuple[int, int]
    table: pd.DataFrame
    n_events: int
    coins: int
    violations: list[str] = field(default_factory=list)
    confirm: dict | None = None
    report: Path | None = None
    hidden: bool = False          # confirmation run by a research session: verdict only, table kept for humans


def hl_costs(data_dir: Path, coins: list[str], root: Path = PROJECT_ROOT) -> dict[str, float]:
    """Round-trip HL taker cost per coin from its latest HL 24h volume (worst tier if unknown)."""
    from ..data.query import range_sql, research_cutoff_ms

    fee, tiers, default = load_costs(root)
    vol: dict[str, float] = {}
    # Anchor the 2-day window at the newest visible row: in research sessions the lake ends at the holdout
    # cutoff, and a window ending "now" was empty there, so every coin got the worst tier (fixed 2026-12-08).
    end = int(time.time() * 1000)
    cut = research_cutoff_ms()
    if cut is not None:
        end = min(end, cut)
    src = range_sql(data_dir, "market_ctx", end - 2 * DAY, end, "hyperliquid")
    con = duckdb.connect()
    try:
        if src is not None:
            for sym, v in con.execute(f"select symbol, arg_max(day_volume_usd, ts) from {src} t group by 1").fetchall():
                vol[sym] = float(v) if v is not None else float("nan")
        # market_ctx starts 2026-12-06, so a 45-day holdout hides all of it: fall back to the last 24h of HL
        # 1h bars (backfilled ~200 days), volume x close = USD volume.
        missing = [c for c in coins if not (vol.get(c) == vol.get(c) and vol.get(c) is not None)]
        bars = range_sql(data_dir, "candles_1h", end - DAY, end, "hyperliquid") if missing else None
        if bars is not None:
            for sym, v in con.execute(f"select symbol, sum(volume * close) from {bars} t group by 1").fetchall():
                if sym in missing and v is not None:
                    vol[sym] = float(v)
    finally:
        con.close()
    return {c: round_trip_cost_bps(vol.get(c), fee, tiers, default) for c in coins}


def confirm_fixed_e(root: Path = PROJECT_ROOT) -> float | None:
    """The fixed confirmation bar when discovery.confirm_mode is "fixed" (2026-12-15), else None (e-LOND)."""
    s = load_settings(root)
    if str(s.get("discovery.confirm_mode", "elond")).lower() != "fixed":
        return None
    return float(s.get("discovery.confirm_e", 20) or 20)


VERDICT = {"strict": "PASSED", "pilot": "PASSED (pilot lane only)", "fixed": "PASSED (fixed bar: gate, paper, pilot first)"}


def pilot_confirm_e(root: Path = PROJECT_ROOT) -> float:
    """Fixed e-value bar of the pilot lane (see the module docstring)."""
    return float(load_settings(root).get("discovery.pilot_confirm_e", 10) or 10)


def maker_fee_bps(root: Path = PROJECT_ROOT) -> float:
    """HL maker fee per side (the paper / live execution setting), for the optimistic maker-cost columns."""
    return float(load_settings(root).get("paper.maker_fee_bps", 1.5) or 1.5)


def windows(confirm_days: float, now_ms: int | None = None) -> tuple[tuple[int, int], tuple[int, int]]:
    """(explore window, confirm window) in ms. Explore ends where confirm begins; confirm ends at the last full day."""
    now = int(now_ms or time.time() * 1000)
    end = (now // DAY) * DAY - 1
    cut = end - int(confirm_days * DAY)
    return (0, cut), (cut + 1, end)


def run_screen(path: Path, confirm: bool = False, coins: list[str] | None = None, data_dir: Path | None = None,
               ledger: HypothesisLedger | None = None, now_ms: int | None = None, root: Path = PROJECT_ROOT,
               progress=None) -> ScreenResult:
    s = load_settings(root)
    data_dir = data_dir or s.data_dir
    hyp = load_hypothesis(path, root)
    mod = hyp.module
    led = ledger or HypothesisLedger()
    alpha = float(s.get("discovery.screen_alpha", 0.10))
    (e0, e1), (c0, c1) = windows(float(s.get("bulk.confirm_days", 365)), now_ms)
    horizons = sorted({int(h) for h in mod.HORIZONS})
    refractory = int(getattr(mod, "REFRACTORY_MINUTES", max(horizons)))
    warmup = int(float(getattr(mod, "WARMUP_DAYS", 3)) * DAY)
    prereg = bool(s.get("discovery.require_preregistration", False))
    if not confirm and prereg and not led.has_screens(hyp.name):
        # 2026-12-09: a NEW hypothesis states its one (horizon, side) and its mechanism before any result exists
        problems = registration_problems(mod)
        if problems:
            raise ValueError("new hypothesis files must pre-register CONFIRM and MECHANISM before the first "
                             "explore: " + "; ".join(problems))
    if confirm:
        spec = getattr(mod, "CONFIRM", None) or {}
        if int(spec.get("horizon", -1)) not in horizons or spec.get("side") not in ("follow", "fade"):
            raise ValueError("--confirm needs CONFIRM = {'horizon': <one of HORIZONS>, 'side': 'follow'|'fade'}")
        if getattr(mod, "KIND", "event") == "event" or prereg:
            problems = mechanism_problems(mod)
            if problems:
                raise ValueError("--confirm needs the mechanism memo, pre-registered with CONFIRM: " + "; ".join(problems))
        if led.confirmed_before(hyp.name, hyp.version):
            raise PermissionError(f"{hyp.name} (version {hyp.version}) was already confirmed once; change the "
                                  "hypothesis (a new version) to test again")
        if s.get("discovery.queue.enforce", False):
            from .queue import assess, gated_hypotheses

            item = assess(hyp, led, s, gated_hypotheses(root))
            if not item.eligible:
                raise PermissionError(f"{hyp.name} is not eligible for confirmation (no attempt was spent): "
                                      + "; ".join(item.reasons) + ". See `botterter screen --queue`.")
        horizons = [int(spec["horizon"])]
        lo, hi = c0, c1
    else:
        fixed = led.explore_end(hyp.name, hyp.version)
        lo, hi = max(e0, bulk_first_ms(data_dir)), (min(fixed, e1) if fixed is not None else e1)
    uni = getattr(mod, "UNIVERSE", "hl")
    if uni not in ("hl", "all"):
        raise ValueError("UNIVERSE must be 'hl' (coins tradable on Hyperliquid, default) or 'all' (every Binance "
                         "USDT perpetual incl. delisted; event hypotheses only)")
    if uni == "all" and getattr(mod, "KIND", "event") == "cross":
        raise ValueError("UNIVERSE = 'all' is for event hypotheses only (cross panels stay on the HL coins)")
    universe = bulk_coins(data_dir, uni)
    todo = [c for c in (coins or universe) if c in universe]
    cost = hl_costs(data_dir, todo, root)
    if getattr(mod, "KIND", "event") == "cross":
        return _run_cross(hyp, led, confirm, horizons, lo, hi, warmup, todo, cost, alpha, data_dir, root, progress,
                          subset=coins is not None)
    parts, violations = [], []
    con = duckdb.connect()
    try:
        for i, coin in enumerate(todo):
            bars = coin_frame(data_dir, coin, max(0, lo - warmup), hi, con)
            if bars.empty or len(bars) < 100:
                continue
            if i == 0 or coin == "BTC":
                violations += [f"{coin}: {v}" for v in causality_violations(hyp, bars.iloc[-200_000:])]
                if violations:
                    break
            ev = clean_events(mod.events(bars.copy()), bars, refractory)
            ev = ev[(ev.index >= pd.Timestamp(lo, unit="ms", tz="UTC"))]
            parts.append(markouts(bars, ev, horizons, coin, getattr(mod, "ENTRY", "next_bar")))
            if progress:
                progress(i + 1, len(todo))
    finally:
        con.close()
    m = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=MARKOUT_COLS)
    m = m[m["exit_ts"] + MIN <= hi + 1] if len(m) else m                   # exit bar closes inside the window
    res = ScreenResult(hyp.name, hyp.version, "confirm" if confirm else "explore", (lo, hi), pd.DataFrame(),
                       int(m["ts"].nunique()) if len(m) else 0, int(m["coin"].nunique()) if len(m) else 0, violations)
    if violations:
        led.log_screen(hyp, "refused", lo, hi, 0, {"violations": violations}, "")
        return res
    if len(m) and (m["horizon"] >= CONTROL_MIN_HORIZON).any():
        try:
            from ..data.listings import onboard_ms

            m = add_control(m, market_index(data_dir, universe, max(0, lo - DAY), hi), onboard_ms(data_dir),
                            market_points(data_dir, universe, control_points(m)))
        except Exception as e:      # a reading aid: never block a screen
            log.warning("same-time control failed: %s", e)
    res.table = summarize(m, cost, tau=0.3 if confirm else 0.5, maker_round_trip_bps=2 * maker_fee_bps(root))
    res.hidden = bool(confirm and research_cutoff_ms() is not None)
    if confirm:
        side = mod.CONFIRM["side"]
        row = res.table[res.table["side"] == side]
        e = float(row["e"].iloc[0]) if len(row) else 1.0
        mean_net = float(row["mean_net"].iloc[0]) if len(row) else float("nan")
        pe = pilot_confirm_e(root)
        passed, thr, seq, tier = led.record_confirmation(hyp, horizons[0], side, e, alpha, res.n_events, mean_net, pe,
                                                           confirm_fixed_e(root))
        res.confirm = {"seq": seq, "horizon": horizons[0], "side": side, "e_value": e, "threshold": thr,
                       "passed": passed, "mean_net_bps": mean_net, "tier": tier, "pilot_threshold": pe}
    res.report = write_report(res, hyp, led, alpha, root)
    led.log_screen(hyp, res.mode, lo, hi, res.n_events,
                   {"table": res.table.to_dict("records"), "confirm": res.confirm, "subset": coins is not None},
                   str(res.report))
    return res


def _run_cross(hyp: Hypothesis, led: HypothesisLedger, confirm: bool, horizons: list[int], lo: int, hi: int,
               warmup: int, coins: list[str], cost: dict[str, float], alpha: float, data_dir: Path, root: Path,
               progress, subset: bool = False) -> ScreenResult:
    from . import cross

    mod = hyp.module
    bar = int(getattr(mod, "BAR_MINUTES", 60))
    panel, first, nmin, funding_paid = cross.build_panel(data_dir, coins, bar, max(0, lo - warmup), hi, progress)
    res = ScreenResult(hyp.name, hyp.version, "confirm" if confirm else "explore", (lo, hi), pd.DataFrame(), 0,
                       int(panel["close"].notna().any().sum()))
    res.violations = cross.causality_violations(mod, panel)
    if res.violations:
        led.log_screen(hyp, "refused", lo, hi, 0, {"violations": res.violations, "kind": "cross"}, "")
        return res
    p = cross.periods(mod, panel, first, nmin, horizons, lo, hi, cost, funding_paid, maker_fee_bps(root))
    res.table = cross.summarize(p, tau=0.3 if confirm else 0.5)
    res.n_events = int(p.loc[p["active"], "ts"].nunique()) if len(p) else 0
    res.hidden = bool(confirm and research_cutoff_ms() is not None)
    if confirm:
        side = mod.CONFIRM["side"]
        row = res.table[res.table["side"] == side] if len(res.table) else res.table
        e = float(row["e"].iloc[0]) if len(row) else 1.0
        mean_net = float(row["mean_net"].iloc[0]) if len(row) else float("nan")
        pe = pilot_confirm_e(root)
        passed, thr, seq, tier = led.record_confirmation(hyp, horizons[0], side, e, alpha, res.n_events, mean_net, pe,
                                                           confirm_fixed_e(root))
        res.confirm = {"seq": seq, "horizon": horizons[0], "side": side, "e_value": e, "threshold": thr,
                       "passed": passed, "mean_net_bps": mean_net, "tier": tier, "pilot_threshold": pe}
    res.report = write_report(res, hyp, led, alpha, root)
    led.log_screen(hyp, res.mode, lo, hi, res.n_events,
                   {"kind": "cross", "table": res.table.to_dict("records"), "confirm": res.confirm, "subset": subset},
                   str(res.report))
    return res


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")


def write_report(res: ScreenResult, hyp: Hypothesis, led: HypothesisLedger, alpha: float,
                 root: Path = PROJECT_ROOT) -> Path:
    out_dir = root / "reports" / "screens"
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"{res.name}_{res.mode}_{time.strftime('%Y%m%d-%H%M%S')}.md"
    lines = [f"# Screen `{res.name}` — {res.mode}", "",
             f"- version `{res.version}`, family `{hyp.module.FAMILY}`",
             f"- window {_day(res.window[0])} .. {_day(res.window[1])}, {res.n_events} events on {res.coins} coins",
             f"- explorations of this hypothesis so far: {led.explore_count(res.name) + (res.mode == 'explore')}; "
             f"of all hypotheses: {led.explore_count() + (res.mode == 'explore')}",
             f"- entry `{getattr(hyp.module, 'ENTRY', 'next_bar')}`; universe `{getattr(hyp.module, 'UNIVERSE', 'hl')}`",
             "- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid "
             "evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = "
             "batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)", ""]
    if getattr(hyp.module, "KIND", "event") == "event":
        mech = getattr(hyp.module, "MECHANISM", None)
        if isinstance(mech, dict):
            lines += ["## Mechanism memo", ""] + [f"- **{k}**: {mech.get(k, '')}" for k in MECHANISM_KEYS] + [""]
        problems = mechanism_problems(hyp.module)
        if problems:
            lines += ["**Warning**: " + "; ".join(problems) + ". A confirmation will be refused until the memo is "
                      "complete.", ""]
    if res.confirm:
        c = res.confirm
        verdict = VERDICT.get(c.get("tier"), "FAILED")
        fixed = confirm_fixed_e(root)
        rule = (f"fixed bar, independent of other attempts" if fixed else
                f"e-LOND, alpha {alpha:.0%}; pilot lane needs {c.get('pilot_threshold', 10):.3g}")
        lines += [f"## Confirmation #{c['seq']}: {verdict}", "",
                  f"`{res.name}` {c['side']} @ {c['horizon']}m: e = {c['e_value']:.3g} vs required "
                  f"{c['threshold']:.3g} ({rule}); mean net {c['mean_net_bps']:+.1f} bps.", ""]
        if c.get("tier") == "fixed":
            lines += ["Fixed-bar pass: may become a strategy for the gate, paper and a small loss-capped live pilot; "
                      "full size only after the paper floors.", ""]
        if c.get("tier") == "pilot":
            lines += ["Pilot lane: may become a strategy for the gate, paper and a small loss-capped live pilot; not "
                      "full size on this evidence alone.", ""]
    if res.hidden:
        lines += ["(Run from a research session: the confirm-window table is kept in state/hypotheses.sqlite for "
                  "humans only, so the hidden year stays hidden.)"]
    elif not res.table.empty and getattr(hyp.module, "KIND", "event") == "cross":
        from .cross import report_lines

        lines += report_lines(res.table)
    elif not res.table.empty:
        t = res.table.copy()
        mk = "mean_net_maker" in t.columns
        fu = "funding" in t.columns and bool((t["horizon"] > 1440).any())
        dn = "density" in t.columns
        xc = "excess" in t.columns
        lines += ["| horizon | side | events | batches | coins | net bps mean / median | hit | cost |"
                  + (" funding |" if fu else "") + (" density |" if dn else "") + " t_day | e | "
                  "years + | coins + |" + (" excess vs market (t) |" if xc else "") + (" maker net (t) |" if mk else ""),
                  "|---|---|---|---|---|---|---|---|---|---|---|---|" + ("---|" if fu else "") + ("---|" if dn else "")
                  + ("---|" if xc else "") + ("---|" if mk else "")]
        for r in t.itertuples():
            ex = getattr(r, "excess", float("nan")) if xc else float("nan")
            lines.append(f"| {r.horizon}m | {r.side} | {r.events} | {r.days} | {r.coins} | {r.mean_net:+.1f} / "
                         f"{r.median_net:+.1f} | {r.hit:.0%} | {r.mean_cost:.1f} |"
                         + (f" {r.funding:+.1f} |" if fu else "") + (f" {r.density:+.2f} |" if dn else "")
                         + f" {r.t_day:+.2f} | {r.e:.3g} | {r.years_pos} | {r.coins_pos:.0%} |"
                         + ((f" {ex:+.1f} ({r.t_excess:+.2f}) |" if np.isfinite(ex) else " – |") if xc else "")
                         + (f" {r.mean_net_maker:+.1f} ({r.t_day_maker:+.2f}) |" if mk else ""))
        if xc:
            lines += ["", "excess vs market = gross follow/fade move minus what the average coin of the same universe "
                          "AND the same listing age (< 90 d / 90-365 d / >= 365 d) did over the same hours (equal "
                          "weight, BTC-hedged; horizons >= 1 h; before costs; t on the same batches as t_day). A big "
                          "net with a small excess t is the market or the age group moving (alt bleed of young coins, "
                          "alt season), not the event."]
        if mk:
            lines += ["", "maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill "
                          "at their posted prices). An edge that exists only in this column needs passive execution "
                          "and must survive the gate and paper with realistic maker fills."]
    i, thr = led.next_threshold(alpha, confirm_fixed_e(root))
    lines += ["", f"Next confirmation (#{i}) would need e >= {thr:.3g}."]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p
