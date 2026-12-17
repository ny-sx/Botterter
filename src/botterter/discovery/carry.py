"""Base-yield measurement (2026-12-17, human request: "the improvements top botters make, all that can be built"):
what delta-neutral funding carry would have earned on our own data. MEASUREMENT ONLY: nothing here trades, and it
is input for two human decisions the code cannot make (a spot leg in ops, a trading account on a second venue).

A. HL short perp + spot hedge ("cash and carry"). The short receives HL funding; the spot leg cancels the price.
   Shown per coin: annualised funding to the short (all days / 90 / 30), share of days it was negative, the worst
   7-day sum, and the days of carry needed to pay one round trip (`spot_round_trip_bps`, both legs). Coins with an
   HL spot market (`hl_spot_coins`) can be built on HL alone; with standard margin the two legs do not net, so the
   return on capital is about half the funding APR (wiki/sources/global_survey_2026-12-16.md section 2).
B. HL vs reference venue (Binance) funding spread on the same coin. A pair (short the venue that pays more, long the
   other) earns the daily spread minus the change of the price basis between the venues. Fixed rule, decided from
   data up to the previous day: hold +1 (short HL, long ref) or -1 when the trailing `signal_days` mean spread x
   `signal_days` exceeds one round trip (`cross_round_trip_bps`, four taker fills); keep it while the trailing mean
   keeps its sign and covers half a round trip. Daily P&L = side x spread - side x change of ln(HL / ref close) - half
   a round trip per entry or exit, per unit of notional on EACH leg.

Different from the rejected `funding_carry` / `xs_funding_carry_neutral` (wiki/failed/): those were perp-only books
across coins on one venue; these hedge the same coin. Funding: settled rates from the `funding` dataset (HL hourly,
Binance 4 h / 8 h), summed per UTC day (a settlement stamped a few ms after midnight belongs to the day before).
Prices: last `candles_1h` close of the day per venue. Refreshed by the daily bulk update; `botterter carry`.
"""
from __future__ import annotations

import math
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT, load_settings
from ..data.query import range_sql

DAY = 86_400_000
REPORT = PROJECT_ROOT / "reports" / "carry.md"
DEFAULTS = {"lookback_days": 200, "hl_spot_coins": ["BTC", "ETH", "SOL", "HYPE"], "spot_round_trip_bps": 23.0,
            "cross_round_trip_bps": 27.0, "signal_days": 7, "ref_exchange": "binanceusdm", "min_days": 30}


def config(settings=None) -> dict:
    s = settings or load_settings()
    return {**DEFAULTS, **(s.get("carry", {}) or {})}


def daily_funding(con, data_dir: Path, exchange: str, start_ms: int, end_ms: int) -> pd.DataFrame:
    """Sum of settled funding rates per UTC day (rows = day start ms, columns = symbol; positive = longs paid)."""
    src = range_sql(data_dir, "funding", start_ms, end_ms, exchange)
    if src is None:
        return pd.DataFrame()
    df = con.execute(f"select ts, symbol, rate from {src} t").df()
    if df.empty:
        return pd.DataFrame()
    df["day"] = (((df["ts"] // 1000) * 1000 - 1) // DAY) * DAY
    return df.pivot_table(index="day", columns="symbol", values="rate", aggfunc="sum").sort_index()


def daily_close(con, data_dir: Path, exchange: str, start_ms: int, end_ms: int) -> pd.DataFrame:
    """Close of the last 1h bar of each UTC day (rows = day start ms, columns = symbol)."""
    src = range_sql(data_dir, "candles_1h", start_ms, end_ms, exchange)
    if src is None:
        return pd.DataFrame()
    df = con.execute(f"select ts, symbol, close from {src} t").df()
    if df.empty:
        return pd.DataFrame()
    df["day"] = (df["ts"] // DAY) * DAY
    df = df.sort_values("ts").groupby(["day", "symbol"], as_index=False)["close"].last()
    return df.pivot_table(index="day", columns="symbol", values="close", aggfunc="last").sort_index()


def hl_short_carry(f: pd.DataFrame, cfg: dict, complete_before: int) -> pd.DataFrame:
    """Per coin: funding received by a hedged HL short (daily sums of settled rates)."""
    rows = []
    f = f[f.index < complete_before]
    cost = float(cfg["spot_round_trip_bps"]) / 1e4
    for c in f.columns:
        s = f[c].dropna()
        if len(s) < int(cfg["min_days"]):
            continue
        mean = float(s.mean())
        rows.append({"coin": c, "days": len(s), "apr": mean * 365, "apr_90": float(s.iloc[-90:].mean()) * 365,
                     "apr_30": float(s.iloc[-30:].mean()) * 365, "neg_days": float((s < 0).mean()),
                     "worst_7d": float(s.rolling(7).sum().min()) if len(s) >= 7 else float("nan"),
                     "breakeven_days": cost / mean if mean > 0 else float("inf"),
                     "hl_spot": c in set(cfg["hl_spot_coins"])})
    return pd.DataFrame(rows)


def cross_pair(spread: pd.Series, basis: pd.Series, cfg: dict) -> pd.DataFrame:
    """Daily book of the fixed cross-venue rule on one coin. spread = HL daily funding - ref daily funding (a short HL
    / long ref pair earns it); basis = ln(HL close) - ln(ref close) at each day's end."""
    n = int(cfg["signal_days"])
    rt = float(cfg["cross_round_trip_bps"]) / 1e4
    s = spread.astype(float)
    trail = s.rolling(n, min_periods=n).mean().shift(1)          # known at the start of the day
    side = np.zeros(len(s))
    cur = 0
    for i, m in enumerate(trail.to_numpy()):
        if not np.isfinite(m):
            cur = 0
        elif cur != 0 and np.sign(m) == cur and abs(m) * n >= rt / 2:
            pass                                                   # keep while the carry still pays
        elif abs(m) * n > rt:
            cur = int(np.sign(m))
        else:
            cur = 0
        side[i] = cur
    side = pd.Series(side, index=s.index)
    dbasis = basis.reindex(s.index).diff()
    out = pd.DataFrame({"side": side, "funding": side * s.fillna(0.0),
                        "basis": (-side * dbasis).fillna(0.0),
                        "cost": side.diff().abs().fillna(side.abs()) * rt / 2})
    out["pnl"] = out["funding"] + out["basis"] - out["cost"]
    out["trail"] = trail
    return out


def cross_venue(hl_f, ref_f, hl_px, ref_px, cfg: dict, complete_before: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(per-coin summary, pooled daily P&L) of the fixed rule over every coin with both venues' funding."""
    coins = sorted(set(hl_f.columns) & set(ref_f.columns))
    rows, books = [], []
    for c in coins:
        both = pd.concat([hl_f[c], ref_f[c]], axis=1, keys=["hl", "ref"])
        both = both[both.index < complete_before].dropna()
        if len(both) < int(cfg["min_days"]):
            continue
        basis = pd.Series(dtype=float)
        if c in getattr(hl_px, "columns", []) and c in getattr(ref_px, "columns", []):
            basis = np.log(hl_px[c] / ref_px[c])
        b = cross_pair(both["hl"] - both["ref"], basis, cfg)
        books.append(b["pnl"].rename(c))
        held = b[b["side"] != 0]
        last = b["trail"].iloc[-1]
        rows.append({"coin": c, "days": len(b), "days_held": len(held), "funding": b["funding"].sum(),
                     "basis": b["basis"].sum(), "cost": b["cost"].sum(), "net": b["pnl"].sum(),
                     "net_apr_held": float(held["pnl"].mean()) * 365 if len(held) else float("nan"),
                     "spread_apr": float((both["hl"] - both["ref"]).mean()) * 365,
                     "now_spread_apr": float(last) * 365 if np.isfinite(last) else float("nan"),
                     "now_side": int(b["side"].iloc[-1])})
    pooled = pd.concat(books, axis=1) if books else pd.DataFrame()
    return pd.DataFrame(rows), pooled


def run(now_ms: int | None = None, data_dir: Path | None = None, out: Path | None = REPORT, settings=None,
        lookback_days: int | None = None) -> dict:
    s = settings or load_settings()
    cfg = config(s)
    if lookback_days:
        cfg["lookback_days"] = int(lookback_days)
    now = int(now_ms or time.time() * 1000)
    data_dir = data_dir or s.data_dir
    start = now - int(cfg["lookback_days"]) * DAY
    today = now // DAY * DAY
    con = duckdb.connect()
    try:
        hl_f = daily_funding(con, data_dir, "hyperliquid", start, now)
        ref_f = daily_funding(con, data_dir, cfg["ref_exchange"], start, now)
        hl_px = daily_close(con, data_dir, "hyperliquid", start, now)
        ref_px = daily_close(con, data_dir, cfg["ref_exchange"], start, now)
    finally:
        con.close()
    a = hl_short_carry(hl_f, cfg, today) if not hl_f.empty else pd.DataFrame()
    b, pooled = (cross_venue(hl_f, ref_f, hl_px, ref_px, cfg, today) if not hl_f.empty and not ref_f.empty
                 else (pd.DataFrame(), pd.DataFrame()))
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render(a, b, pooled, cfg, now), encoding="utf-8")
    return {"coins": int(len(a)), "pairs": int(len(b)), "days": int(len(hl_f[hl_f.index < today])) if len(hl_f) else 0}


def _p(v, fmt=".1%") -> str:
    return "" if v is None or (isinstance(v, float) and not math.isfinite(v)) else format(v, fmt)


def render(a: pd.DataFrame, b: pd.DataFrame, pooled: pd.DataFrame, cfg: dict, now_ms: int) -> str:
    lines = [
        "# Carry measurement — base yield (`botterter carry`)", "",
        f"_Generated {pd.Timestamp(now_ms, unit='ms', tz='UTC'):%Y-%m-%d %H:%M} UTC over the last "
        f"{int(cfg['lookback_days'])} days of our own data. Measurement only: a spot leg in ops or an account on "
        f"a second venue is a human decision; this is its input. Method: `src/botterter/discovery/carry.py`, "
        f"`wiki/methods/carry.md`._", "",
        "## A. Hedged HL short (short perp + spot): funding received", "",
        f"APR = mean daily funding x 365 on the short leg's notional (with standard margin the spot leg needs its own "
        f"capital: return on capital ~ half). Break-even = days of average carry to pay one round trip "
        f"({float(cfg['spot_round_trip_bps']):.0f} bps, both legs). `HL spot` = buildable on HL alone.", ""]
    if a.empty:
        lines += ["No HL funding history.", ""]
    else:
        lines += ["| coin | HL spot | days | APR | APR 90d | APR 30d | negative days | worst 7d | break-even days |",
                  "|---|---|---|---|---|---|---|---|---|"]
        show = pd.concat([a[a["hl_spot"]].sort_values("apr", ascending=False),
                          a[~a["hl_spot"]].sort_values("apr", ascending=False).head(15)])
        for r in show.itertuples():
            be = "never" if not math.isfinite(r.breakeven_days) else f"{r.breakeven_days:.0f}"
            lines.append(f"| {r.coin} | {'yes' if r.hl_spot else ''} | {r.days} | {_p(r.apr)} | {_p(r.apr_90)} | "
                         f"{_p(r.apr_30)} | {_p(r.neg_days, '.0%')} | {_p(r.worst_7d, '.2%')} | {be} |")
        lines += ["", f"All {len(a)} coins: median APR {_p(float(a['apr'].median()))}, "
                      f"{int((a['apr'] > 0).sum())} positive. Risks: negative funding stretches, ADL of the short leg "
                      f"(2025-10-10), the spot token's custody (Unit uBTC / uETH / uSOL), margin calls on the short.", ""]
    ref = cfg["ref_exchange"]
    lines += [f"## B. HL vs {ref} funding spread (same coin, delta-neutral pair)", "",
              f"Fixed rule (not tuned): hold the pair when the trailing {int(cfg['signal_days'])}-day mean spread x "
              f"{int(cfg['signal_days'])} > one round trip ({float(cfg['cross_round_trip_bps']):.0f} bps, four taker "
              f"fills); keep it while the sign holds and it covers half. Sums per unit notional on each leg; basis = "
              f"P&L from ln(HL / {ref}) moving against the pair. Side now: +1 = short HL / long {ref}.", ""]
    if b.empty:
        lines += ["No coin with both venues' funding history.", ""]
    else:
        lines += ["| coin | days | days held | funding | basis | cost | net | net APR while held | mean spread APR | "
                  "spread APR now | side now |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for r in b.sort_values("net", ascending=False).itertuples():
            lines.append(f"| {r.coin} | {r.days} | {r.days_held} | {_p(r.funding, '.2%')} | {_p(r.basis, '.2%')} | "
                         f"{_p(r.cost, '.2%')} | {_p(r.net, '.2%')} | {_p(r.net_apr_held)} | {_p(r.spread_apr)} | "
                         f"{_p(r.now_spread_apr)} | {r.now_side:+d} |")
        if not pooled.empty:
            held = pooled.where(pooled != 0)
            daily = held.mean(axis=1).dropna()
            t = (daily.mean() / daily.std(ddof=1) * math.sqrt(len(daily))) if len(daily) > 2 and daily.std() > 0 \
                else float("nan")
            lines += ["", f"Pooled (equal weight over the coins held each day): {len(daily)} days with a position, "
                          f"mean {_p(float(daily.mean()) * 365 if len(daily) else float('nan'))} a year per unit "
                          f"notional per leg, t {t:.2f} (display only: overlapping, not a confirmation)."]
        lines += ["", f"Needs an account and API trading on {ref} (human decision: CLAUDE.md rule 2), a hedge "
                      "runtime that keeps both legs equal, and a transfer path between venues. A cross-venue book "
                      "cannot be judged by the single-venue gate."]
    return "\n".join(lines) + "\n"
