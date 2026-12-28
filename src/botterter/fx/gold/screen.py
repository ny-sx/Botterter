"""Machine screen of the GOLD lane (2026-12-23, human request "機械的な総当たり").

Every combination trigger x filters x exit of strategies/gold/screen_spec.yaml is simulated in Python on XM GOLD# M1
bars (fx_gold_m1), never in the tester, and only on the visible data: everything before the gate's holdout start
(history.holdout_start), also when the worker runs it on the operating PC, and before the research cut in a research
session. The newest `check_months` of that data are the screen's own check: the ranking uses only the fit part, the
check columns stand next to it. Over-selection guide: how many combinations beat >= 90 % of random draws of the same
size from the bars that pass the same filters (placebo; direction from the H4 trend for `with` / `against`, both
directions otherwise), next to the number chance alone gives. Output: reports/fx_gold/screen/<day>.md (the leads) and
<day>.csv (every combination); the worker runs it once a day in a child process (cli.screen_step).

A screen line is a lead for a research run, not evidence: M1 bars flatter tight stops and far targets (2026-12-23 exit
study: +45 R in Python, worse in the tester), so a lead still becomes a module, a tester run before the holdout and the
gate, like any idea. The simulation is research/gold_lib.simulate vectorised (entry at the next M1 open after the M5
signal bar, ask / bid with the bar's spread + 0.05 slippage, stop and target on M1 bars, max hold, news, the day's flat
time, data gaps), one position at a time per combination.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import math
import os
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .settings import paths

SPEC = "screen_spec.yaml"
POINT = 0.01                     # GOLD# price point (the spread column is in points)
EXTRA = 0.05                     # slippage per entry in price, like research/gold_lib.simulate
HOURS = (2, 21)                  # the framework's trading hours (server clock), weekdays
SESSIONS = {"asia": (2, 8), "london": (9, 14), "ny": (15, 21)}
FILTERS = {"trend": ("none", "with", "against"), "volume": ("none", "v15", "v20"), "regime": ("none", "hv", "lv"),
           "session": ("none", "asia", "london", "ny")}
TRIGGERS = ("round50", "fractal", "prior_day", "level_rs", "donchian48", "donchian288", "asia_break", "ny_or_break",
            "rsi_revert", "bb_reentry", "impulse_follow", "impulse_fade")
NEW_OVERLAP = 0.3                # a new lead shares < 30 % of its trades with a reference or a better lead
NEAR_ROWS = 10
DEFAULTS = {"check_months": 3, "min_trades": 100, "min_check_trades": 15, "top": 30, "reps": 200, "seed": 1,
            "placebo_bars": 40000}


# ------------------------------------------------------------------ spec
def load_spec(path: Path) -> dict:
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    known = set(DEFAULTS) | {"triggers", "filters", "exits", "reference"}
    unknown = set(raw) - known
    if unknown:
        raise ValueError(f"{path.name}: unknown keys {sorted(unknown)}")
    s = {**DEFAULTS, **{k: raw[k] for k in DEFAULTS if k in raw}}
    trig = list(raw.get("triggers") or [])
    bad = [t for t in trig if t not in TRIGGERS]
    if not trig or bad:
        raise ValueError(f"{path.name}: triggers must be some of {list(TRIGGERS)}" + (f", not {bad}" if bad else ""))
    filt = {}
    for grp, opts in FILTERS.items():
        o = list((raw.get("filters") or {}).get(grp) or ["none"])
        if any(x not in opts for x in o):
            raise ValueError(f"{path.name}: filters.{grp} must be some of {list(opts)}, got {o}")
        filt[grp] = o
    if set((raw.get("filters") or {})) - set(FILTERS):
        raise ValueError(f"{path.name}: filter groups are {list(FILTERS)}")
    exits = []
    for e in raw.get("exits") or []:
        if not (isinstance(e, (list, tuple)) and len(e) == 3 and all(isinstance(v, (int, float)) and v > 0 for v in e)):
            raise ValueError(f"{path.name}: an exit is [stop ATR, target ATR, max hold minutes], got {e!r}")
        exits.append((float(e[0]), float(e[1]), int(e[2])))
    if not exits:
        raise ValueError(f"{path.name}: no exits")
    ref = {}
    for name, r in (raw.get("reference") or {}).items():
        r = dict(r or {})
        if r.get("trigger") not in TRIGGERS:
            raise ValueError(f"{path.name}: reference {name}: unknown trigger {r.get('trigger')!r}")
        e = r.get("exit")
        if not (isinstance(e, (list, tuple)) and len(e) == 3):
            raise ValueError(f"{path.name}: reference {name}: exit [stop, target, hold] needed")
        f = {g: r.get(g, "none") for g in FILTERS}
        if any(f[g] not in FILTERS[g] for g in FILTERS):
            raise ValueError(f"{path.name}: reference {name}: bad filter value")
        ref[name] = {"trigger": r["trigger"], "filters": f, "exit": (float(e[0]), float(e[1]), int(e[2]))}
    s.update(triggers=trig, filters=filt, exits=exits, reference=ref,
             hash=hashlib.sha256(Path(path).read_bytes()).hexdigest()[:12])
    return s


# ------------------------------------------------------------------ data
def visible_end_ms(g: dict, today: date) -> int:
    """The first ms the screen must not see: 3 h before the holdout start's UTC midnight (as the research wrapper
    cuts), earlier when a research session's GOLD cut is earlier."""
    from ...data.query import GOLD_CUTOFF_ENV
    from .history import holdout_start

    hs = holdout_start(g, today)
    end = int(datetime(hs.year, hs.month, hs.day, tzinfo=timezone.utc).timestamp() * 1000) - 3 * 3_600_000
    gc = os.environ.get(GOLD_CUTOFF_ENV)
    return min(end, int(gc)) if gc else end


def db_loader(end_ms: int) -> tuple[pd.DataFrame, np.ndarray]:
    """(M1 bars before end_ms, USD high-impact release times in UTC ms)."""
    from ...data.query import connect

    c = connect()
    d = c.execute("select ts, open, high, low, close, spread, tick_volume from fx_gold_m1 where ts < ? order by ts",
                  [end_ms]).df()
    try:
        cal = c.execute("select distinct ts from fx_calendar where currency = 'USD' and importance >= 3").df().ts.values
    except Exception:  # noqa: BLE001 - no calendar view: no news exits (said in the report)
        cal = np.array([], dtype=np.int64)
    return d, np.asarray(cal, dtype=np.int64)


def prepare(d: pd.DataFrame, rule: str) -> pd.DataFrame:
    from ..servertime import utc_to_server_ms

    d = d.drop_duplicates("ts").sort_values("ts").reset_index(drop=True)
    d["sts"] = utc_to_server_ms(d.ts.values, rule)
    t = pd.to_datetime(d.sts, unit="ms")
    d["hour"] = t.dt.hour.values
    d["minute"] = t.dt.minute.values
    d["dow"] = t.dt.day_of_week.values
    d["day"] = t.dt.normalize().values
    d["spr"] = d.spread.values * POINT
    m = d.hour * 60 + d.minute
    last = m.groupby(d.day).transform("max") + 1           # flat 15 min before that day's own close (early closes)
    d["flat"] = (last < 23 * 60 + 50) & (m >= last - np.where(last >= 22 * 60 + 50, 19, 15))
    return d


def news_mask(d: pd.DataFrame, release_ts: np.ndarray, before: int = 15, after: int = 15) -> np.ndarray:
    m = np.zeros(len(d), bool)
    ts = d.ts.values
    lo = np.searchsorted(ts, release_ts - before * 60000)
    hi = np.searchsorted(ts, release_ts + after * 60000)
    for a, b in zip(lo, hi):
        m[a:b] = True
    return m


def bars(d: pd.DataFrame, minutes: int) -> pd.DataFrame:
    """M1 -> `minutes` bars on the server clock, ATR(14) as a simple mean of the true range (like ctx.Atr)."""
    k = (d.sts.values // (minutes * 60000)) * (minutes * 60000)
    g = d.groupby(k)
    b = pd.DataFrame({"open": g.open.first(), "high": g.high.max(), "low": g.low.min(), "close": g.close.last(),
                      "tv": g.tick_volume.sum()})
    b["last_i"] = pd.Series(d.index.values).groupby(k).max().values
    b["sts"] = b.index.values
    b = b.reset_index(drop=True)
    t = pd.to_datetime(b.sts, unit="ms")
    b["hour"] = t.dt.hour.values
    b["minute"] = t.dt.minute.values
    b["dow"] = t.dt.day_of_week.values
    b["day"] = t.dt.normalize().values
    tr = np.maximum(b.high - b.low, np.maximum(abs(b.high - b.close.shift()), abs(b.low - b.close.shift())))
    b["tr"] = tr
    b["atr"] = tr.rolling(14).mean()
    return b


def htf_map(b: pd.DataFrame, h: pd.DataFrame, col: str) -> np.ndarray:
    """h[col] of the last CLOSED higher-timeframe bar at the close of each bar of b."""
    step_h = int(h.sts.iloc[1] - h.sts.iloc[0]) if len(h) > 1 else 0
    step_b = int(b.sts.iloc[1] - b.sts.iloc[0])
    pos = np.searchsorted(h.sts.values + step_h, b.sts.values + step_b, side="right") - 1
    v = h[col].values[np.clip(pos, 0, None)].astype(float)
    v[pos < 0] = np.nan
    return v


def context(d: pd.DataFrame) -> dict:
    """M5 bars and what the triggers and filters read, all known at the close of each M5 bar."""
    b = bars(d, 5)
    o, h, l, c, a = (b[k].values for k in ("open", "high", "low", "close", "atr"))
    hrs = (b.hour.values >= HOURS[0]) & (b.hour.values <= HOURS[1]) & (b.dow.values < 5)
    h4 = bars(d, 240)
    h4["e50"] = h4.close.ewm(span=50, adjust=False).mean()
    h4up = htf_map(b, h4, "close") > htf_map(b, h4, "e50")
    tv = b.tv.values.astype(float)
    tvr = tv / pd.Series(tv).rolling(288).median().values
    vr = a / b.tr.rolling(288).mean().values
    return dict(b=b, o=o, h=h, l=l, c=c, a=a, hrs=hrs, h4up=h4up, tvr=tvr, vr=vr, d=d)


def _cross_up(c, lvl):
    pc = np.r_[np.nan, c[:-1]]
    return (c > lvl) & (pc <= lvl)


def _cross_dn(c, lvl):
    pc = np.r_[np.nan, c[:-1]]
    return (c < lvl) & (pc >= lvl)


def _day_range(b, in_range, valid_from):
    """High / low of the bars of each server day where in_range, mapped to that day's bars from valid_from on."""
    day = b.day.values
    hi = pd.Series(np.where(in_range, b.high.values, np.nan)).groupby(day).transform("max").values
    lo = pd.Series(np.where(in_range, b.low.values, np.nan)).groupby(day).transform("min").values
    later = valid_from
    return np.where(later, hi, np.nan), np.where(later, lo, np.nan)


def trigger(X: dict, name: str) -> tuple[np.ndarray, np.ndarray]:
    """(long, short) signal masks on the M5 bars, inside the trading hours; long wins where both."""
    b, o, h, l, c, a, hrs = (X[k] for k in ("b", "o", "h", "l", "c", "a", "hrs"))
    with np.errstate(invalid="ignore"):
        if name in ("round50", "fractal", "prior_day", "level_rs"):
            up = np.ceil(o / 50) * 50
            dn = np.floor(o / 50) * 50
            rU = (o < up) & (h >= up) & (c > up + 0.3 * a)
            rD = (o > dn) & (l <= dn) & (c < dn - 0.3 * a)
            d = X["d"]
            h1 = bars(d, 60)
            hh, ll = h1.high.values, h1.low.values
            fr_h = np.r_[False, False, hh[2:-2] > np.maximum.reduce([hh[:-4], hh[1:-3], hh[3:-1], hh[4:]]), False, False]
            fr_l = np.r_[False, False, ll[2:-2] < np.minimum.reduce([ll[:-4], ll[1:-3], ll[3:-1], ll[4:]]), False, False]
            h1["sh"] = pd.Series(np.where(fr_h, hh, np.nan)).shift(2).ffill().values
            h1["sl_"] = pd.Series(np.where(fr_l, ll, np.nan)).shift(2).ffill().values
            sU = _cross_up(c, htf_map(b, h1, "sh"))
            sD = _cross_dn(c, htf_map(b, h1, "sl_"))
            d1 = bars(d, 1440)
            pU = _cross_up(c, htf_map(b, d1, "high"))
            pD = _cross_dn(c, htf_map(b, d1, "low"))
            U, D = {"round50": (rU, rD), "fractal": (sU, sD), "prior_day": (pU, pD),
                    "level_rs": (rU | sU, rD | sD)}[name]
        elif name in ("donchian48", "donchian288"):
            n = 48 if name == "donchian48" else 288
            U = _cross_up(c, b.high.rolling(n).max().shift(1).values)
            D = _cross_dn(c, b.low.rolling(n).min().shift(1).values)
        elif name == "asia_break":
            hr = b.hour.values
            hi, lo = _day_range(b, (hr >= 1) & (hr <= 8), hr >= 9)
            U, D = _cross_up(c, hi), _cross_dn(c, lo)
        elif name == "ny_or_break":
            hr, mi = b.hour.values, b.minute.values
            hi, lo = _day_range(b, (hr == 16) & (mi >= 30), hr >= 17)
            U, D = _cross_up(c, hi), _cross_dn(c, lo)
        elif name == "rsi_revert":
            dc = np.diff(c, prepend=np.nan)
            g = pd.Series(np.where(dc > 0, dc, 0.0)).ewm(alpha=1 / 14, adjust=False).mean().values
            s = pd.Series(np.where(dc < 0, -dc, 0.0)).ewm(alpha=1 / 14, adjust=False).mean().values
            rsi = 100 - 100 / (1 + g / np.where(s > 0, s, np.nan))
            U, D = _cross_up(rsi, np.full_like(rsi, 30.0)), _cross_dn(rsi, np.full_like(rsi, 70.0))
        elif name == "bb_reentry":
            m = b.close.rolling(20).mean().values
            sd = b.close.rolling(20).std(ddof=0).values
            lo, hi = m - 2 * sd, m + 2 * sd
            plo, phi = np.r_[np.nan, lo[:-1]], np.r_[np.nan, hi[:-1]]
            pc = np.r_[np.nan, c[:-1]]
            U = (pc < plo) & (c > lo)
            D = (pc > phi) & (c < hi)
        elif name in ("impulse_follow", "impulse_fade"):
            pa = np.r_[np.nan, a[:-1]]
            rng = h - l
            pos = (c - l) / np.where(rng > 0, rng, np.nan)
            big = rng > 2 * pa
            U, D = big & (pos >= 0.75), big & (pos <= 0.25)
            if name == "impulse_fade":
                U, D = D, U
        else:
            raise ValueError(f"unknown trigger {name}")
    U = np.nan_to_num(U, nan=0).astype(bool) & hrs
    D = np.nan_to_num(D, nan=0).astype(bool) & hrs & ~U
    return U, D


def filter_masks(X: dict, idx: np.ndarray, dirs: np.ndarray) -> dict:
    """{group: {option: mask over the signals idx (M5 rows) with directions dirs}}."""
    h4 = X["h4up"][idx]
    tvr, vr, hr = X["tvr"][idx], X["vr"][idx], X["b"].hour.values[idx]
    with np.errstate(invalid="ignore"):
        trend_with = (dirs > 0) == h4
        out = {"trend": {"none": np.ones(len(idx), bool), "with": trend_with, "against": ~trend_with},
               "volume": {"none": np.ones(len(idx), bool), "v15": tvr > 1.5, "v20": tvr > 2.0},
               "regime": {"none": np.ones(len(idx), bool), "hv": vr > 1.2, "lv": vr < 0.8},
               "session": {"none": np.ones(len(idx), bool)}}
    for s, (a, z) in SESSIONS.items():
        out["session"][s] = (hr >= a) & (hr <= z)
    return out


# ------------------------------------------------------------------ simulation
def simulate(d: pd.DataFrame, sig_i: np.ndarray, dirs: np.ndarray, sl: np.ndarray, tp: np.ndarray, hold_min: int,
             news: np.ndarray, flat_hm: int = 2340, chunk: int = 2000) -> tuple[np.ndarray, ...]:
    """research/gold_lib.simulate for every signal on its own (no one-position rule; one_at_a_time adds it):
    (ok, e, x, R) per signal. ok is False where the loop skips the signal (no next bar within 10 min, news at the
    entry) or where the data end before the trade does."""
    O, H, L, S, T = (d[k].values for k in ("open", "high", "low", "spr", "sts"))
    HM = np.where(d.flat.values, 2400, d.hour.values * 100 + d.minute.values)
    n = len(d)
    sig_i = np.asarray(sig_i, dtype=np.int64)
    m = len(sig_i)
    e = sig_i + 1
    ok = e < n
    eo = np.where(ok, e, n - 1)
    ok &= (T[eo] - T[np.minimum(sig_i, n - 1)] <= 10 * 60000) & ~news[eo]
    x = np.full(m, -1, dtype=np.int64)
    R = np.full(m, np.nan)
    W = int(hold_min) + 2
    cols = np.arange(W)
    for s0 in range(0, m, chunk):
        sl_ = slice(s0, min(m, s0 + chunk))
        k_ok = np.where(ok[sl_])[0] + s0
        if not len(k_ok):
            continue
        ee = e[k_ok]
        idx = ee[:, None] + cols[None, :]
        inside = idx < n
        ix = np.minimum(idx, n - 1)
        Ow, Hw, Lw, Sw, Tw, HMw, Nw = O[ix], H[ix], L[ix], S[ix], T[ix], HM[ix], news[ix]
        gap = np.zeros_like(inside)
        gap[:, 1:] = (Tw[:, 1:] - Tw[:, :-1]) > 3 * 3_600_000
        t_ex = ((Tw - Tw[:, :1]) >= hold_min * 60000) | (HMw >= flat_hm) | Nw | gap
        t_ex[:, 0] = (HMw[:, 0] >= flat_hm) | Nw[:, 0]
        dr = dirs[k_ok]
        lg = dr > 0
        cost = S[ee] + EXTRA
        ent = np.where(lg, O[ee] + cost, O[ee])
        sd, td = sl[k_ok], tp[k_ok]
        slp = np.where(lg, ent - sd, ent + sd)
        tpp = np.where(lg, ent + td, ent - td)
        s_hit = np.where(lg[:, None], Lw <= slp[:, None], (Hw + Sw) >= slp[:, None])
        p_hit = np.where(lg[:, None], Hw >= tpp[:, None], (Lw + Sw) <= tpp[:, None])
        for arr in (t_ex, s_hit, p_hit):
            arr &= inside

        def first(arr):
            return np.where(arr.any(1), arr.argmax(1), W)

        kt, ks, kp = first(t_ex), first(s_hit), first(p_hit)
        k = np.minimum(kt, np.minimum(ks, kp))
        done = k < W
        kk = np.minimum(k, W - 1)
        r = np.arange(len(k_ok))
        Oj, Sj = Ow[r, kk], Sw[r, kk]
        res_t = np.where(lg, Oj - ent, ent - (Oj + Sj))
        later = kk > 0
        res_s = np.where(lg, np.where(later, np.minimum(Oj, slp), slp) - ent,
                         ent - np.where(later, np.maximum(Oj + Sj, slp), slp))
        res_p = np.where(lg, tpp - ent, ent - tpp)
        res = np.where(kt == k, res_t, np.where(ks == k, res_s, res_p))
        good = done
        x[k_ok[good]] = (ee + kk)[good]
        R[k_ok[good]] = (res / sd)[good]
        ok[k_ok[~good]] = False
    return ok, e, x, R


def one_at_a_time(e: np.ndarray, x: np.ndarray) -> np.ndarray:
    """Keep a signal only when the combination's previous trade has exited (e sorted ascending)."""
    keep = np.zeros(len(e), bool)
    busy = -1
    for k in range(len(e)):
        if e[k] > busy:
            keep[k] = True
            busy = x[k]
    return keep


# ------------------------------------------------------------------ stats
def _stats(R: np.ndarray) -> dict:
    n = len(R)
    if not n:
        return {"n": 0, "R": 0.0, "avg": float("nan"), "pf": float("nan"), "t": float("nan")}
    pos, neg = R[R > 0].sum(), -R[R < 0].sum()
    sd = R.std(ddof=1) if n > 1 else float("nan")
    return {"n": int(n), "R": float(R.sum()), "avg": float(R.mean()), "pf": float(pos / neg) if neg > 0 else float("inf"),
            "t": float(R.mean() / sd * math.sqrt(n)) if sd and sd > 0 else float("nan")}


def _overlap(e, dr, day, R, ref) -> tuple[float, float]:
    """Share of the trades entered while the reference had a trade open in the same direction; correlation of
    daily R (days where either traded)."""
    if ref is None or not len(e) or not len(ref["e"]):
        return float("nan"), float("nan")
    e0, x0, d0 = ref["e"], ref["x"], ref["dir"]
    k = np.searchsorted(e0, e, side="right") - 1
    hit = (k >= 0) & (e < x0[np.maximum(k, 0)]) & (d0[np.maximum(k, 0)] == dr)
    a = pd.Series(R).groupby(day[e]).sum()
    b = pd.Series(ref["R"]).groupby(day[e0]).sum()
    j = pd.concat([a, b], axis=1).fillna(0.0)
    corr = float(j.iloc[:, 0].corr(j.iloc[:, 1])) if len(j) > 2 else float("nan")
    return float(hit.mean()), corr


# ------------------------------------------------------------------ the screen
def run_screen(cfg: dict, g: dict, root: Path | None = None, today: date | None = None, spec_path: Path | None = None,
               loader=db_loader) -> dict:
    today = today or datetime.now(timezone.utc).date()
    P = paths(root)
    spec = load_spec(spec_path or P.strategies / SPEC)
    end_ms = visible_end_ms(g, today)
    raw, releases = loader(end_ms)
    raw = raw[raw.ts < end_ms]
    if len(raw) < 50_000:
        raise ValueError(f"only {len(raw)} M1 bars before {end_ms}: run `botterter fx gold worker` (m1 bars) first")
    rule = g.get("server_time") or cfg.get("server_time") or "eet"
    d = prepare(raw, rule)
    news = news_mask(d, releases)
    X = context(d)
    b = X["b"]
    T = d.sts.values
    check_start = int(T[-1]) - int(spec["check_months"]) * 30 * 86_400_000
    day = d.day.values
    half = (pd.to_datetime(T, unit="ms").year.values * 2 + (pd.to_datetime(T, unit="ms").month.values > 6)).astype(int)

    rows = []
    combos = list(itertools.product(*[spec["filters"][grp] for grp in FILTERS]))
    sims = {}
    for tname in sorted(set(spec["triggers"]) | {r["trigger"] for r in spec["reference"].values()}):
        U, D = trigger(X, tname)
        idx = np.where((U | D) & np.isfinite(X["a"]) & (X["a"] > 0))[0]
        dirs = np.where(U[idx], 1, -1)
        fm = filter_masks(X, idx, dirs)
        per_exit = {}
        for (slk, tpk, hold) in set(spec["exits"]) | {r["exit"] for r in spec["reference"].values()}:
            a = X["a"][idx]
            per_exit[(slk, tpk, hold)] = simulate(d, b.last_i.values[idx], dirs, slk * a, tpk * a, hold, news)
        sims[tname] = (idx, dirs, fm, per_exit)

    def trades(tname, f, ex):
        idx, dirs, fm, per_exit = sims[tname]
        ok, e, x, R = per_exit[ex]
        msk = ok.copy()
        for grp, opt in zip(FILTERS, f):
            msk &= fm[grp][opt]
        k = np.where(msk)[0]
        k = k[np.argsort(e[k], kind="stable")]
        k = k[one_at_a_time(e[k], x[k])]
        return {"e": e[k], "x": x[k], "dir": dirs[k], "R": R[k], "m5": idx[k]}

    refs = {name: trades(r["trigger"], tuple(r["filters"][grp] for grp in FILTERS), r["exit"])
            for name, r in spec["reference"].items()}

    # placebo pools: random M5 bars inside the trading hours, both directions, per exit
    rng = np.random.default_rng(int(spec["seed"]))
    pool = np.where(X["hrs"] & np.isfinite(X["a"]) & (X["a"] > 0) & (b.sts.values < check_start))[0]
    pool = np.sort(rng.choice(pool, min(len(pool), int(spec["placebo_bars"])), replace=False))
    pl = {}
    for ex in spec["exits"]:
        slk, tpk, hold = ex
        a = X["a"][pool]
        both = {}
        for dr in (1, -1):
            ok, e, x, R = simulate(d, b.last_i.values[pool], np.full(len(pool), dr), slk * a, tpk * a, hold, news)
            both[dr] = (ok, R)
        pl[ex] = both
    pfm_up = filter_masks(X, pool, np.ones(len(pool), int))
    h4p = X["h4up"][pool]

    def placebo_R(f, ex):
        trend, vol, reg, ses = f
        base = pfm_up["volume"][vol] & pfm_up["regime"][reg] & pfm_up["session"][ses]
        (okL, RL), (okS, RS) = pl[ex][1], pl[ex][-1]
        if trend == "none":
            return np.r_[RL[base & okL], RS[base & okS]]
        long_side = h4p if trend == "with" else ~h4p
        return np.r_[RL[base & okL & long_side], RS[base & okS & ~long_side]]

    reps = int(spec["reps"])
    for tname in spec["triggers"]:
        for f in combos:
            for ex in spec["exits"]:
                tr = trades(tname, f, ex)
                fit = T[tr["e"]] < check_start
                sf, sc = _stats(tr["R"][fit]), _stats(tr["R"][~fit])
                hs = pd.Series(tr["R"][fit]).groupby(half[tr["e"][fit]]).sum()
                row = {"trigger": tname, **dict(zip(FILTERS, f)), "stop": ex[0], "target": ex[1], "hold": ex[2],
                       "fit_n": sf["n"], "fit_R": sf["R"], "fit_avg": sf["avg"], "fit_pf": sf["pf"], "fit_t": sf["t"],
                       "halves_pos": int((hs > 0).sum()), "halves": int(len(hs)),
                       "check_n": sc["n"], "check_R": sc["R"], "check_avg": sc["avg"], "beats": float("nan")}
                if sf["n"] >= int(spec["min_trades"]):
                    pr = placebo_R(f, ex)
                    if len(pr) >= 50:
                        draws = pr[rng.integers(0, len(pr), size=(reps, sf["n"]))].mean(1)
                        row["beats"] = float((draws < sf["avg"]).mean())
                rows.append(row)
    df = pd.DataFrame(rows)
    ev = df[df.fit_n >= int(spec["min_trades"])]
    beat = ev[ev.beats >= 0.9]
    short = beat[(beat.fit_avg > 0) & (beat.halves_pos >= np.ceil(beat.halves * 0.6))]
    short = short.sort_values("fit_t", ascending=False).drop_duplicates(list(("trigger",) + tuple(FILTERS)))
    # new leads: < NEW_OVERLAP with every reference and with the leads above them (greedy by fit t); the rest are
    # variants of what the forward modules already trade (their own table)
    new, near, chosen = [], [], []
    for _, r in short.iterrows():
        tr = trades(r.trigger, tuple(r[g_] for g_ in FILTERS), (float(r.stop), float(r.target), int(r.hold)))
        best = (float("nan"), float("nan"), "")
        for name, ref in refs.items():
            o, c_ = _overlap(tr["e"], tr["dir"], day, tr["R"], ref)
            if not np.isnan(o) and (np.isnan(best[0]) or o > best[0]):
                best = (o, c_, name)
        row = {**r.to_dict(), "overlap": best[0], "daily_corr": best[1], "ref": best[2]}
        if (np.isnan(best[0]) or best[0] < NEW_OVERLAP) and all(
                _overlap(tr["e"], tr["dir"], day, tr["R"], ch)[0] < NEW_OVERLAP for ch in chosen):
            if len(new) < int(spec["top"]):
                new.append(row)
                chosen.append(tr)
        elif len(near) < NEAR_ROWS:
            near.append(row)
        if len(new) >= int(spec["top"]) and len(near) >= NEAR_ROWS:
            break
    cols = list(df.columns) + ["overlap", "daily_corr", "ref"]
    new_df, near_df = pd.DataFrame(new, columns=cols), pd.DataFrame(near, columns=cols)
    ev_check = ev[ev.check_n >= int(spec["min_check_trades"])]
    sc = new_df[new_df.check_n >= int(spec["min_check_trades"])]
    info = {
        "day": str(today), "spec": spec["hash"], "first": str(pd.to_datetime(T[0], unit="ms").date()),
        "last": str(pd.to_datetime(T[-1], unit="ms").date()),
        "check_from": str(pd.to_datetime(check_start, unit="ms").date()),
        "holdout_from": str(pd.to_datetime(end_ms + 3 * 3_600_000, unit="ms").date()),
        "combos": int(len(df)), "evaluated": int(len(ev)), "beat90": int(len(beat)),
        "chance90": round(0.1 * len(ev), 1), "candidates": int(len(short)), "shortlist": int(len(new_df)),
        "near": int(len(near_df)),
        "check_pos": int((sc.check_R > 0).sum()), "check_n": int(len(sc)),
        "check_base": float((ev_check.check_R > 0).mean()) if len(ev_check) else float("nan"),
        "news": int(len(releases)), "triggers": len(spec["triggers"]), "filter_combos": len(combos),
        "exits": len(spec["exits"]),
    }
    out = P.reports / "screen"
    out.mkdir(parents=True, exist_ok=True)
    df.to_csv(out / f"{today}.csv", index=False, float_format="%.4f")
    md = out / f"{today}.md"
    md.write_text(render(info, new_df, near_df, refs), encoding="utf-8")
    info["report"] = str(md.relative_to(P.root)) if md.is_relative_to(P.root) else str(md)
    return info


def _f(v, fmt):
    return "—" if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))) else format(v, fmt)


HEAD = ("| # | trigger | trend | volume | regime | session | exit (stop/target ATR, hold) | fit n | fit R | R/trade | PF "
        "| placebo beats | halves + | check n | check R | check R/trade | overlap (ref) | daily corr |",
        "|---:|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|")


def _rows(df: pd.DataFrame) -> list[str]:
    out = []
    for i, (_, r) in enumerate(df.iterrows(), 1):
        out.append(f"| {i} | {r.trigger} | {r.trend} | {r.volume} | {r.regime} | {r.session} | "
                   f"{r.stop:g}/{r.target:g}, {int(r.hold)} min | {int(r.fit_n)} | {r.fit_R:+.1f} | {r.fit_avg:+.3f} | "
                   f"{_f(r.fit_pf, '.2f')} | {r.beats:.0%} | {int(r.halves_pos)}/{int(r.halves)} | {int(r.check_n)} | "
                   f"{r.check_R:+.1f} | {_f(r.check_avg, '+.3f')} | {_f(r.overlap, '.0%')}"
                   f"{' (' + r.ref + ')' if r.ref else ''} | {_f(r.daily_corr, '+.2f')} |")
    return out or ["| — | none | | | | | | | | | | | | | | | | |"]


def render(info: dict, new: pd.DataFrame, near: pd.DataFrame, refs: dict) -> str:
    L = [f"# GOLD screen {info['day']}", "",
         f"- data: XM GOLD# M1 {info['first']} .. {info['last']}, everything before the gate's holdout "
         f"(from {info['holdout_from']}); fit part before {info['check_from']}, check part from {info['check_from']} "
         "(the screen's own check: not used to rank)",
         f"- spec strategies/gold/screen_spec.yaml ({info['spec']}): {info['triggers']} triggers x "
         f"{info['filter_combos']} filter combinations x {info['exits']} exits = {info['combos']} combinations; "
         f"with enough fit trades: {info['evaluated']}; USD high-impact releases for the news exits: {info['news']}",
         f"- over-selection guide (what luck alone gives, not the bar of a new idea: that is in agents/prompts/"
         f"research_gold.md): beat >= 90 % of the placebo draws in the fit part: {info['beat90']} of "
         f"{info['evaluated']} (chance alone: about {info['chance90']}); candidates (also positive average and >= 60 % "
         f"positive half-years, best exit per trigger + filters): {info['candidates']}; new leads: {info['shortlist']}, "
         f"their check part positive: {info['check_pos']} of {info['check_n']} (all evaluated combinations: "
         f"{_f(info['check_base'], '.0%')})",
         "- a lead, not evidence: M1 bars flatter tight stops and far targets; a lead becomes a module, a tester run "
         "before the holdout, then the gate. Many combinations were tried: prefer leads that make sense and whose "
         "check part holds.",
         f"- overlap: share of the trades entered while a reference ({', '.join(refs) or 'none'}) had a trade open in "
         f"the same direction; daily corr: correlation of daily R with that reference. New leads share < "
         f"{NEW_OVERLAP:.0%} with every reference and with the leads above them.", "",
         "## New leads (different from the forward modules and from each other)", "", *HEAD, *_rows(new), "",
         "## Variants of the forward modules (overlap >= 30 %: exits / filters of what already trades)", "",
         *HEAD, *_rows(near)]
    return "\n".join(L) + "\n"


def main(cfg: dict, g: dict, root: Path | None = None, spec_path: str | None = None) -> str:
    info = run_screen(cfg, g, root, spec_path=Path(spec_path) if spec_path else None)
    return (f"screen {info['day']}: {info['combos']} combinations, {info['evaluated']} with enough trades, "
            f"{info['beat90']} beat 90 % of the placebo (chance ~{info['chance90']}), {info['shortlist']} leads -> "
            f"{info['report']}\n" + json.dumps(info))
