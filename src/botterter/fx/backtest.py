"""FX backtest (stage 2, 2026-12-18): a strategy's UNLEVERED returns on Dukascopy history, charged what the engine
would pay on XM. The engine's Kelly leverage multiplies these returns and their costs alike, so the gate judges
the strategy at leverage 1 (fx/gate.py).

Timing (the engine's): weights row t is decided at the close of bar t and held during bar t+1; P&L row t = the
weights held during bar t x the bar's close-to-close return, minus the cost of the trades at its close.

Costs, per unit of turnover (fraction of notional):
- half the spread: max(Dukascopy's spread x `spread_mult`, the class floor `spread_floor_bps`, XM's measured median
  spread from fx_quotes when at least 1,000 quotes exist), / 2, plus `slippage_bps`. Dukascopy is an ECN feed with
  tighter spreads than XM's: the floors are XM Standard-like estimates until fx_quotes measures them.
- swaps at every rollover the position is held over (server midnight, Mon .. Fri; the triple-swap day x 3) from the
  newest fx_symbols snapshot (XM's swaps are not known for the past), as a fraction of that snapshot's price, the
  same for the whole history (human decision 2026-12-21, swap_rates). Swaps that would be paid are charged; swaps
  that would be received are not credited unless `swap_credit` (carry must not pass on today's rates applied to
  2015-2021's near-zero rates).
- the engine's release rule (config/fx_risk_limits.yaml event_*, fx/calendar.py) on fx_calendar: inside a window
  the position is taken to event_scale x itself, which loses the return of the source candles (H1, or M1 for M5 ..
  M30 strategies) that overlap the window and pays a round trip of the spread x `event_cost_mult` (spreads widen at
  releases) per window. Hour granularity removes the whole hour around a release: an approximation. The scale is
  the strategy's timeframe's (fx/calendar.event_scale_for, human decision 2026-12-19: H4 / D1 keep their position,
  event_scale_slow = 1, and pay nothing here; the engine's "add nothing inside a window" is not modelled).
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from .calendar import EXACT, event_scale_for
from .history import SOURCE, FxHistory
from .servertime import server_to_utc_ms, utc_to_server_ms
from .settings import TIMEFRAMES_S
from .strategy import FxBars
from .symbols import CURRENCIES as CCY
from .symbols import asset_class

DAY_MS = 86_400_000
GATE_DEFAULTS = {
    "wfo_folds": 6, "min_positive_fold_frac": 0.67, "holdout_days": 365, "min_history_years": 3.0,
    "cost_stress_mult": 2.0, "min_dsr": 0.5, "min_oos_sharpe": 0.0, "min_trades_oos": 30, "sign_flip_n": 1000,
    "sign_flip_max_p": 0.05, "min_required_t": 1.645, "max_grid": 24,
    "spread_mult": 1.5, "slippage_bps": 0.2, "event_cost_mult": 2.0, "swap_credit": False,
    "spread_floor_bps": {"forex": 1.5, "metal": 3.0, "index": 2.0, "energy": 6.0, "crypto": 15.0, "stock": 10.0,
                         "commodity": 6.0, "other": 10.0},
    "bridge": None,
}


def gate_config(cfg: dict) -> dict:
    g = {**GATE_DEFAULTS, **(cfg.get("gate") or {})}
    g["spread_floor_bps"] = {**GATE_DEFAULTS["spread_floor_bps"], **(g.get("spread_floor_bps") or {})}
    return g


def guess_class(sym: str, inst: str) -> tuple[str, str, str]:
    """(asset class, base, quote currency) from the names when XM's specs are not collected yet."""
    s, i = sym.upper(), inst.upper()
    cls = asset_class(s)
    if cls == "metal":
        return "metal", s[:3] if s[:3] in ("XAU", "XAG", "XPT", "XPD") else "XAU", "USD"
    if len(s) == 6 and s[:3] in CCY and s[3:] in CCY:
        return "forex", s[:3], s[3:]
    q = i[-3:] if i[-3:] in CCY else "USD"
    if "IDX" in i:
        return "index", q, q
    if "CMD" in i:
        return "energy", q, q
    if s.startswith(("BTC", "ETH")) or i.startswith(("BTC", "ETH")):
        return "crypto", s[:3], q
    return "other", q, q


@dataclass
class FxCostModel:
    half: pd.DataFrame             # cost per unit of turnover (bar x symbol)
    swap_long: pd.DataFrame        # cost per unit held per rollover (> 0 paid), bar x symbol
    swap_short: pd.DataFrame
    roll: pd.DataFrame             # rollover multiplier of each bar (0, 1, 3, ...) per symbol
    event_ret: pd.DataFrame        # return of the held position inside release windows, per bar
    event_runs: pd.DataFrame       # release windows starting in each bar
    event_scale: float = 0.0
    event_cost_mult: float = 2.0
    info: dict = field(default_factory=dict)

    def scaled(self, mult: float) -> "FxCostModel":
        """Costs x mult: spreads, slippage and the swaps that are paid (credits unchanged)."""
        return dataclasses.replace(self, half=self.half * mult,
                                   swap_long=self.swap_long.where(self.swap_long <= 0, self.swap_long * mult),
                                   swap_short=self.swap_short.where(self.swap_short <= 0, self.swap_short * mult))


@dataclass
class FxResult:
    pnl: pd.Series                 # DatetimeIndex (bar open UTC)
    costs: pd.Series               # spread + slippage + release round trips + swaps paid
    positions: pd.DataFrame        # weights held during each bar
    trades: pd.DataFrame           # entry (Timestamp), bars, ret: one row per run of a same-sign position


def rollover_mult(index_ms: np.ndarray, tf: str, rule: str, triple_mon0: int) -> np.ndarray:
    """For each bar: the swaps a position held during it pays, in days (server midnights crossed between the previous
    bar's close and this bar's close that end a trading day Mon .. Fri; the triple-swap day counts 3)."""
    if not len(index_ms):
        return np.zeros(0)
    opened = utc_to_server_ms(index_ms, rule)              # bars are cut on the server clock
    close = opened + TIMEFRAMES_S[tf] * 1000               # a bar closing at midnight pays that night's swap
    prev = np.empty_like(close)
    prev[0] = opened[0]
    prev[1:] = close[:-1]
    d0, d1 = prev // DAY_MS, close // DAY_MS
    out = np.zeros(len(index_ms))
    for k in range(1, 8):
        ended = d0 + k - 1                        # the server day that ends at the k-th midnight crossed
        wd = (ended + 3) % 7                      # Monday = 0 (1970-01-01 was a Thursday)
        crossed = d0 + k <= d1
        out += np.where(crossed & (wd < 5), np.where(wd == triple_mon0, 3.0, 1.0), 0.0)
    return out


def swap_ref_price(row, close) -> float | None:
    """The one price a snapshot's swap is divided by: the snapshot's own price; the newest known `close` where it is
    missing (research sessions hide it: the FX holdout year's prices); None without either."""
    p = pd.to_numeric(row.get("price"), errors="coerce")
    if pd.notna(p) and np.isfinite(p) and p > 0:
        return float(p)
    c = np.asarray(close, dtype=float)
    c = c[np.isfinite(c) & (c > 0)]
    return float(c[-1]) if len(c) else None


def swap_rates(row, close):
    """(long, short) swap per unit held per rollover (> 0 paid, < 0 received) of one fx_symbols row, as fractions of
    the notional that hold for the whole history; None for swap modes not modelled or without a price. Shared by the
    gate's cost model and the sweep (fx/sweep.py).
    auto-fix 2026-12-22 (human decision 2026-12-21, fx-swap-historical-scaling (a)): today's swap was divided by each
    bar's own close, so old years paid a multiple of today's rate (US500Cash long: 1.9 bps a night at 6800, 10.4 bps
    at 2011's 1258). It is now divided by one price, the snapshot's (swap_ref_price)."""
    mode, point = int(row.get("swap_mode") or 0), float(row.get("point") or 0.0)
    if mode in (5, 6):                                     # % a year of the price
        return -float(row["swap_long"]) / 100 / 360, -float(row["swap_short"]) / 100 / 360
    price = swap_ref_price(row, close)
    if price is None:
        return None
    if mode == 1 and point > 0:                            # points per lot: price units per unit held per day
        return -float(row["swap_long"]) * point / price, -float(row["swap_short"]) * point / price
    # auto-fix 2026-12-20: XM's index CFDs (35 of 45, e.g. US500Cash -1.31 a lot a night), 3 energy and 1 crypto
    # symbol quote swaps as money per lot in the margin currency (MT5 SYMBOL_SWAP_MODE_CURRENCY_MARGIN = 3) and were
    # charged nothing. One lot is contract_size x price in the profit currency; only when the margin currency is the
    # profit currency (true for all of them on 2026-12-20) is no FX conversion needed.
    size = float(row.get("contract_size") or 0.0)
    if mode == 3 and size > 0 and row.get("currency_margin") and \
            row.get("currency_margin") == row.get("currency_profit"):
        return -float(row["swap_long"]) / (size * price), -float(row["swap_short"]) / (size * price)
    return None


def triple_weekday(row) -> int:
    """Weekday of the triple swap (Monday = 0): MT5's swap_3day counts from Sunday = 0; XM's usual Wednesday when
    the snapshot has none."""
    return (int(row["swap_3day"]) + 6) % 7 if pd.notna(row.get("swap_3day")) else 2


def _event_frames(hist: FxHistory, bars: FxBars, cls_ccy: dict, limits: dict) -> tuple[pd.DataFrame, pd.DataFrame,
                                                                                         str]:
    idx, cols = bars.index, list(bars.close.columns)
    zero = pd.DataFrame(0.0, index=idx, columns=cols)
    cal = hist.calendar()
    if cal is None or cal.empty:
        return zero, zero.copy(), "no fx_calendar data: the release rule is NOT charged (optimistic)"
    cal = cal[(cal["importance"] >= limits["event_min_importance"]) & (cal["time_mode"] == EXACT)]
    before, after = limits["event_before_min"] * 60_000, limits["event_after_min"] * 60_000
    src = SOURCE[bars.tf]
    src_step, step = TIMEFRAMES_S[src] * 1000, TIMEFRAMES_S[bars.tf] * 1000
    ev_r, ev_n = zero.copy(), zero.copy()
    for s in cols:
        _, base, quote = cls_ccy[s]
        w = cal[cal["currency"].isin({base, quote, "ALL"})]
        d = hist.raw(s, src)
        if w.empty or d.empty:
            continue
        t = d["ts"].to_numpy(dtype="int64")
        r = d["bid_close"].pct_change(fill_method=None).fillna(0.0).to_numpy()
        lo = np.sort(w["ts"].to_numpy(dtype="int64") - int(before))
        hi = np.sort(w["ts"].to_numpy(dtype="int64") + int(after))
        # a candle [t, t + src_step) overlaps a window [lo, hi] when some window has lo < t + src_step and hi > t
        n_started = np.searchsorted(lo, t + src_step, side="left")
        n_ended = np.searchsorted(hi, t, side="right")
        mask = n_started > n_ended
        if not mask.any():
            continue
        start = mask & ~np.r_[False, mask[:-1]]            # first candle of a run of masked candles
        bucket = server_to_utc_ms(utc_to_server_ms(t, hist.rule) // step * step, hist.rule) if src != bars.tf else t
        g = pd.DataFrame({"b": bucket[mask], "r": r[mask], "n": start[mask].astype(float)}).groupby("b").sum()
        g = g[g.index.isin(idx)]
        ev_r.loc[g.index, s] = g["r"].to_numpy()
        ev_n.loc[g.index, s] = g["n"].to_numpy()
    return ev_r, ev_n, f"release rule charged: importance >= {limits['event_min_importance']:g}, " \
                       f"-{limits['event_before_min']:g} / +{limits['event_after_min']:g} min, scale " \
                       f"{event_scale_for(limits, bars.tf):g} ({bars.tf}), on {src} candles"


def build_cost_model(hist: FxHistory, bars: FxBars, cfg: dict, limits: dict) -> FxCostModel:
    g = gate_config(cfg)
    idx, cols = bars.index, list(bars.close.columns)
    specs = hist.latest_specs(g.get("bridge"))
    xm = hist.xm_spread_frac(cols, g.get("bridge"))
    close = bars.close.reindex(columns=cols).ffill()
    cls_ccy, notes = {}, []
    for s in cols:
        if len(specs) and s in specs.index:
            row = specs.loc[s]
            cls_ccy[s] = (row.get("asset_class") or guess_class(s, hist.instrument(s))[0],
                          row.get("currency_base") or "", row.get("currency_profit") or "")
        else:
            cls_ccy[s] = guess_class(s, hist.instrument(s))
    half = pd.DataFrame(index=idx, columns=cols, dtype=float)
    for s in cols:
        floor = float(g["spread_floor_bps"].get(cls_ccy[s][0], g["spread_floor_bps"]["other"])) * 1e-4
        floor = max(floor, xm.get(s, 0.0))
        duka = (bars.spread[s] / close[s]).where(lambda x: x > 0) if s in bars.spread else None
        full = (duka * float(g["spread_mult"])).clip(lower=floor).fillna(floor) if duka is not None else floor
        half[s] = full / 2 + float(g["slippage_bps"]) * 1e-4
    notes.append("XM measured spreads used for " + (", ".join(sorted(xm)) if xm else "no symbol (fx_quotes "
                 "missing): class floors"))
    swap_l = pd.DataFrame(0.0, index=idx, columns=cols)
    swap_s = swap_l.copy()
    roll = swap_l.copy()
    swapped = []
    for s in cols:
        triple = 2                                         # Wednesday (Monday = 0), XM's usual
        if len(specs) and s in specs.index:
            row = specs.loc[s]
            triple = triple_weekday(row)
            rates = swap_rates(row, close[s])
            if rates is not None:
                swap_l[s], swap_s[s] = rates
                swapped.append(s)
        roll[s] = rollover_mult(idx.to_numpy(dtype="int64"), bars.tf, hist.rule, triple)
    if not g["swap_credit"]:
        swap_l, swap_s = swap_l.clip(lower=0.0), swap_s.clip(lower=0.0)
    notes.append("swaps from the newest fx_symbols snapshot for " + (", ".join(swapped) if swapped else
                 "no symbol (fx_symbols missing or swap modes not modelled): swaps NOT charged (optimistic for "
                 "multi-day holds)")
                 + ("; credits counted" if g["swap_credit"] else "; credits not counted"))
    ev_r, ev_n, note = _event_frames(hist, bars, cls_ccy, limits)
    notes.append(note)
    return FxCostModel(half.fillna(0.0), swap_l.fillna(0.0), swap_s.fillna(0.0), roll, ev_r, ev_n,
                       event_scale_for(limits, bars.tf), float(g["event_cost_mult"]),
                       {"classes": {s: c[0] for s, c in cls_ccy.items()}, "notes": notes})


def _trades(held: pd.DataFrame, contrib: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for s in held.columns:
        sg = np.sign(held[s].to_numpy())
        if not sg.any():
            continue
        run = np.cumsum(np.r_[True, sg[1:] != sg[:-1]])
        df = pd.DataFrame({"run": run, "sg": sg, "c": contrib[s].to_numpy(), "t": held.index})
        df = df[df["sg"] != 0]
        agg = df.groupby("run").agg(entry=("t", "first"), bars=("c", "size"), ret=("c", "sum"))
        rows.append(agg.assign(symbol=s))
    if not rows:
        return pd.DataFrame(columns=["entry", "bars", "ret", "symbol"])
    return pd.concat(rows, ignore_index=True).sort_values("entry").reset_index(drop=True)


def run(w: pd.DataFrame, bars: FxBars, cm: FxCostModel) -> FxResult:
    idx, cols = bars.index, list(bars.close.columns)
    w = w.reindex(index=idx, columns=cols).astype(float).fillna(0.0)
    close = bars.close.reindex(columns=cols).ffill()
    r = close.pct_change(fill_method=None).fillna(0.0)
    held = w.shift(1).fillna(0.0)
    keep = 1.0 - cm.event_scale
    contrib = held * (r - keep * cm.event_ret)
    cost = ((w - held).abs() * cm.half
            + keep * held.abs() * 2.0 * cm.half * cm.event_cost_mult * cm.event_runs
            + (held.clip(lower=0.0) * cm.swap_long - held.clip(upper=0.0) * cm.swap_short) * cm.roll)
    ts = pd.to_datetime(idx.to_numpy(dtype="int64"), unit="ms")
    pnl = pd.Series((contrib - cost).sum(axis=1).to_numpy(), index=ts)
    costs = pd.Series(cost.sum(axis=1).to_numpy(), index=ts)
    held.index = ts
    contrib.index = ts
    return FxResult(pnl, costs, held, _trades(held, contrib - cost.set_axis(ts)))


def bars_per_year(bars: FxBars) -> float:
    idx = bars.index.to_numpy(dtype="int64")
    span = (idx[-1] - idx[0]) / (365.25 * DAY_MS) if len(idx) > 1 else 0.0
    return len(idx) / span if span > 0 else float(TIMEFRAMES_S["D1"] / TIMEFRAMES_S[bars.tf] * 260)
