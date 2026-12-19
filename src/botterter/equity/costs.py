"""Costs of trading US stocks through moomoo証券 (config/moomoo.yaml `costs`), on the shared backtest engine.

Per side: commission (0.132 %) + FX (0 today) + a spread/impact tier from the symbol's trailing 20-day median dollar
volume AT THAT DAY (point in time).

Commission course (`costs.commission_course`, 2026-12-19): `basic` = a flat share of traded value (commission_bps).
`advanced` = moomoo's per-share schedule with per-order minimums (`costs.advanced_course`): the cost of an order then
depends on its size in USD and shares, so the gate charges it outside the engine's per-side bps, per order of
|change in weight| x the app's smallest live equity (capital_jpy x pilot_fraction at that day's USD/JPY, as
md.affordable()) at that day's unadjusted price. Hypothesis screens, the sweep and the forward watch keep the flat
commission_bps: they judge a signal on a stylised book, not orders of a sized one. Shorts also pay borrow: |short| x borrow_annual x calendar days held / 360
(dividends a short owes are already in the adjusted returns). The engine's funding slot is not used: it would credit
longs with what shorts pay.
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from ..backtest.engine import BacktestResult, CostModel, clean_weights, run_backtest
from . import sessions

# moomoo証券 advanced course (アドバンスコース), USD incl. tax, read 2026-12-19 from https://www.moomoo.com/jp/pricing
ADVANCED_DEFAULTS = {"per_share": 0.00539, "min_per_order": 1.08,              # 取引手数料
                     "system_per_share": 0.0055, "system_min_per_order": 1.1,  # システム利用料
                     "clearing_per_share": 0.006}                              # 現地清算費用


@dataclasses.dataclass
class EqCostModel(CostModel):
    """CostModel + the advanced course's per-order commission (None under the basic course, which sits in fee_bps).
    fee_mult scales that commission in the cost stress like fee_bps (stress())."""
    advanced: dict | None = None
    equity_usd: pd.Series | None = None          # USD per unit of weight, by day
    raw_price: pd.DataFrame | None = None        # unadjusted price: shares = USD / price
    fee_mult: float = 1.0


def commission_course(ccfg: dict) -> str:
    c = str(ccfg.get("commission_course", "basic")).strip().lower()
    if c not in ("basic", "advanced"):
        raise ValueError(f"costs.commission_course must be basic or advanced, not {c!r}")
    return c


def advanced_schedule(ccfg: dict) -> dict:
    return {**ADVANCED_DEFAULTS, **{k: float(v) for k, v in (ccfg.get("advanced_course") or {}).items()}}


def order_fee_usd(notional: float, shares: float, ccfg: dict) -> float:
    """Commission of ONE order of `notional` USD / `shares` shares under the configured course."""
    notional, shares = abs(float(notional)), abs(float(shares))
    if not notional:
        return 0.0
    if commission_course(ccfg) == "advanced":
        a = advanced_schedule(ccfg)
        return (max(shares * a["per_share"], a["min_per_order"]) + max(shares * a["system_per_share"],
                a["system_min_per_order"]) + shares * a["clearing_per_share"])
    return max(0.01, notional * float(ccfg.get("commission_bps", 13.2)) / 1e4)


def advanced_fee_frac(trade: pd.DataFrame, cost: "EqCostModel") -> pd.DataFrame:
    """Advanced-course commission as a fraction of equity, one order per nonzero cell of `trade` (|weight change|)."""
    a = cost.advanced
    eq = cost.equity_usd.reindex(trade.index).ffill().bfill()
    usd = trade.abs().mul(eq, axis=0)
    px = cost.raw_price.reindex(index=trade.index, columns=trade.columns).ffill()
    sh = (usd / px.where(px > 0)).fillna(0.0)
    fee = (np.maximum(sh * a["per_share"], a["min_per_order"]) + np.maximum(sh * a["system_per_share"],
           a["system_min_per_order"]) + sh * a["clearing_per_share"])
    return fee.where(usd > 1e-9, 0.0).div(eq, axis=0).fillna(0.0) * cost.fee_mult


def live_equity_usd(md) -> pd.Series:
    """USD per unit of weight: the app's smallest live size of one strategy at each day's USD/JPY (md.affordable())."""
    from .settings import load_moomoo_limits

    lim = load_moomoo_limits()
    return lim.capital_jpy * lim.rt("pilot_fraction") / md.fx().bfill().fillna(150.0)


def stress(cost: CostModel, mult: float) -> CostModel:
    """The gate's cost stress: commission (either course), spread and slippage x mult."""
    from ..backtest.gate import scaled_costs

    out = scaled_costs(cost, mult)
    if isinstance(out, EqCostModel) and out.advanced is not None:
        out = dataclasses.replace(out, fee_mult=cost.fee_mult * mult)
    return out


def tier_bps(dv: pd.DataFrame, tiers: list[list[float]]) -> pd.DataFrame:
    """bps per side by dollar volume; tiers = [[min_usd, bps], ...] in any order. NaN volume -> the worst tier."""
    tiers = sorted(([float(a), float(b)] for a, b in tiers), key=lambda x: -x[0])
    out = pd.DataFrame(tiers[-1][1], index=dv.index, columns=dv.columns)
    for lo, bps in reversed(tiers):
        out = out.where(~(dv >= lo), bps)
    return out


def session_mult(ccfg: dict, point: str, exit: str | None = None) -> float:
    """Spread multiplier at `point`; with a session-holding exit, the mean of the entry and exit sides."""
    m = (ccfg.get("session_spread_mult") or {})
    if exit is None:
        return float(m.get(point, 1.0))
    return (float(m.get(point, 1.0)) + float(m.get(exit, 1.0))) / 2


def per_side_bps(md, ccfg: dict) -> pd.DataFrame:
    """Commission + FX + spread tier x the session multiplier of md.execution, per side, by day and symbol."""
    tiers = ccfg.get("spread_tiers_bps") or [[0, 8]]
    sp = tier_bps(md.dollar_volume_median(20), tiers) * session_mult(ccfg, getattr(md, "execution", "close"),
                                                                       getattr(md, "exit", None))
    return sp + float(ccfg.get("commission_bps", 13.2)) + float(ccfg.get("fx_bps", 0.0))


def build_cost_model(md, ccfg: dict, gcfg: dict, equity_usd: pd.Series | None = None) -> EqCostModel:
    """equity_usd (USD per unit of weight by day) only matters under the advanced course; default live_equity_usd()."""
    tiers = ccfg.get("spread_tiers_bps") or [[0, 8]]
    point = getattr(md, "execution", "close")
    m = session_mult(ccfg, point, getattr(md, "exit", None))
    frame = tier_bps(md.dollar_volume_median(20), tiers) * m
    last = frame.ffill().iloc[-1] if len(frame) else pd.Series(dtype=float)
    adv = commission_course(ccfg) == "advanced"
    return EqCostModel(
        fee_bps=(0.0 if adv else float(ccfg.get("commission_bps", 13.2))) + float(ccfg.get("fx_bps", 0.0)),
        advanced=advanced_schedule(ccfg) if adv else None,
        equity_usd=(equity_usd if equity_usd is not None else live_equity_usd(md)) if adv else None,
        raw_price=md.raw_close if adv else None,
        slippage_bps=float(max(b for _, b in tiers)) * m,
        slippage_by_symbol={k: float(v) for k, v in last.dropna().items()},
        slippage_frame=frame,
        delay_bars=int(gcfg.get("delay_bars", 1)) if point == "close" and getattr(md, "exit", None) is None else 0,
        include_funding=False,
        max_gross=float(gcfg.get("max_gross", 1.0)),
    )


def run_session_backtest(weights: pd.DataFrame, md, cost: CostModel, borrow_annual: float) -> BacktestResult:
    """Session holding (md.exit set): the book decided at row t is opened at md.execution and closed at the next
    md.exit point (md.round_trip()); every row pays both sides. Row t's P&L is that trip. Shorts pay borrow for the
    calendar days between the entry day and the exit day, at least one."""
    entry, exit_ = md.round_trip()
    w = clean_weights(weights, md.close, cost.max_gross)
    ok = entry.notna() & exit_.notna() & (entry > 0)
    w = w.where(ok, 0.0)
    r = (exit_ / entry - 1).where(ok, 0.0)
    per_side = cost.per_side_frame(md.close.index, md.close.columns)
    per_side = per_side if isinstance(per_side, pd.DataFrame) else pd.DataFrame(
        np.broadcast_to(np.asarray(per_side, dtype=float), w.shape), index=w.index, columns=w.columns)
    trade = 2 * w.abs()
    cost_df = trade * per_side.reindex_like(w).fillna(per_side.max().max())
    if getattr(cost, "advanced", None) is not None:                  # an entry order and an exit order per row
        cost_df = cost_df + 2 * advanced_fee_frac(w, cost)
    gross_df = w * r
    off = sessions.ENTRY_DAY[md.execution]
    off_x = off + (0 if sessions.ORDER[md.exit] > sessions.ORDER[md.execution] else 1)
    days_idx = pd.Series(md.index, index=md.index)
    e_day, x_day = days_idx.shift(-off), days_idx.shift(-off_x)
    nights = ((x_day - e_day).dt.total_seconds() / 86400.0).fillna(1.0).clip(lower=1.0)
    borrow = (-w.clip(upper=0.0)).sum(axis=1) * borrow_annual * nights / 360.0
    contrib = gross_df
    pnl = (contrib - cost_df).sum(axis=1) - borrow
    st = w.stack()
    st = st[st != 0]
    if len(st):
        c = (contrib - cost_df).stack().reindex(st.index)
        trades = pd.DataFrame({"symbol": st.index.get_level_values(1), "side": np.sign(st.to_numpy()).astype(int),
                               "entry": st.index.get_level_values(0), "exit": st.index.get_level_values(0), "bars": 1,
                               "ret": c.to_numpy(), "notional": st.abs().to_numpy()})
        trades["ret_notional"] = trades["ret"] / trades["notional"]
    else:
        trades = pd.DataFrame(columns=["symbol", "side", "entry", "exit", "bars", "ret", "notional", "ret_notional"])
    return BacktestResult(pnl=pnl, gross=gross_df.sum(axis=1), costs=cost_df.sum(axis=1), funding=borrow,
                          positions=w, trades=trades, turnover=trade.sum(axis=1))


def borrow_per_bar(pos: pd.DataFrame, borrow_annual: float) -> pd.Series:
    """Borrow paid on bar u for the short positions held from close u-1 to close u (calendar days between)."""
    if borrow_annual <= 0 or pos.empty:
        return pd.Series(0.0, index=pos.index)
    days = pd.Series(pos.index, index=pos.index).diff().dt.total_seconds().div(86400.0).fillna(1.0)
    short = (-pos.clip(upper=0.0)).sum(axis=1)
    return short * borrow_annual * days / 360.0


def run_equity_backtest(weights: pd.DataFrame, md, cost: CostModel, borrow_annual: float) -> BacktestResult:
    """close: decided at the close of t, traded at the close of t+1 (delay 1). Other execution points: traded at the
    fill price of row t (after the close of t; md.fill_prices()), held to the same point of the next rows."""
    if getattr(md, "exit", None) is not None:
        return run_session_backtest(weights, md, cost, borrow_annual)
    fills = md.fill_prices() if hasattr(md, "fill_prices") else None
    if fills is not None:
        closed = fills.isna().all(axis=1)            # no session (half-day post, no history): keep the book
        weights = weights.reindex(index=fills.index).fillna(0.0).mask(closed, np.nan).ffill().fillna(0.0)
        fills = fills.ffill(limit=2).where(md.close.notna())     # an hour without trades: the last fill price
    prices = md.close if fills is None else fills
    res = run_backtest(weights, prices, cost, None)
    if getattr(cost, "advanced", None) is not None:
        # the engine's trades (same weights, delay and gross cap), each nonzero cell = one order
        w = clean_weights(weights, prices, cost.max_gross)
        trade = w.diff().fillna(w).shift(cost.delay_bars).fillna(0.0).abs()
        fee = advanced_fee_frac(trade, cost).sum(axis=1)
        res = dataclasses.replace(res, pnl=res.pnl - fee, costs=res.costs + fee)
    borrow = borrow_per_bar(res.positions, borrow_annual)
    if not np.any(borrow.to_numpy()):
        return res
    return dataclasses.replace(res, pnl=res.pnl - borrow, funding=borrow)
