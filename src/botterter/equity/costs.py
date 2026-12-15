"""Costs of trading US stocks through moomoo証券 (config/moomoo.yaml `costs`), on the shared backtest engine.

Per side: commission (0.132 %) + FX (0 today) + a spread/impact tier from the symbol's trailing 20-day median dollar
volume AT THAT DAY (point in time). Shorts also pay borrow: |short| x borrow_annual x calendar days held / 360
(dividends a short owes are already in the adjusted returns). The engine's funding slot is not used: it would credit
longs with what shorts pay.
"""
from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd

from ..backtest.engine import BacktestResult, CostModel, run_backtest


def tier_bps(dv: pd.DataFrame, tiers: list[list[float]]) -> pd.DataFrame:
    """bps per side by dollar volume; tiers = [[min_usd, bps], ...] in any order. NaN volume -> the worst tier."""
    tiers = sorted(([float(a), float(b)] for a, b in tiers), key=lambda x: -x[0])
    out = pd.DataFrame(tiers[-1][1], index=dv.index, columns=dv.columns)
    for lo, bps in reversed(tiers):
        out = out.where(~(dv >= lo), bps)
    return out


def session_mult(ccfg: dict, point: str) -> float:
    return float((ccfg.get("session_spread_mult") or {}).get(point, 1.0))


def per_side_bps(md, ccfg: dict) -> pd.DataFrame:
    """Commission + FX + spread tier x the session multiplier of md.execution, per side, by day and symbol."""
    tiers = ccfg.get("spread_tiers_bps") or [[0, 8]]
    sp = tier_bps(md.dollar_volume_median(20), tiers) * session_mult(ccfg, getattr(md, "execution", "close"))
    return sp + float(ccfg.get("commission_bps", 13.2)) + float(ccfg.get("fx_bps", 0.0))


def build_cost_model(md, ccfg: dict, gcfg: dict) -> CostModel:
    tiers = ccfg.get("spread_tiers_bps") or [[0, 8]]
    point = getattr(md, "execution", "close")
    m = session_mult(ccfg, point)
    frame = tier_bps(md.dollar_volume_median(20), tiers) * m
    last = frame.ffill().iloc[-1] if len(frame) else pd.Series(dtype=float)
    return CostModel(
        fee_bps=float(ccfg.get("commission_bps", 13.2)) + float(ccfg.get("fx_bps", 0.0)),
        slippage_bps=float(max(b for _, b in tiers)) * m,
        slippage_by_symbol={k: float(v) for k, v in last.dropna().items()},
        slippage_frame=frame,
        delay_bars=int(gcfg.get("delay_bars", 1)) if point == "close" else 0,   # others: fill prices are shifted
        include_funding=False,
        max_gross=float(gcfg.get("max_gross", 1.0)),
    )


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
    fills = md.fill_prices() if hasattr(md, "fill_prices") else None
    if fills is not None:
        closed = fills.isna().all(axis=1)            # no session (half-day post, no history): keep the book
        weights = weights.reindex(index=fills.index).fillna(0.0).mask(closed, np.nan).ffill().fillna(0.0)
        fills = fills.ffill(limit=2).where(md.close.notna())     # an hour without trades: the last fill price
    res = run_backtest(weights, md.close if fills is None else fills, cost, None)
    borrow = borrow_per_bar(res.positions, borrow_annual)
    if not np.any(borrow.to_numpy()):
        return res
    return dataclasses.replace(res, pnl=res.pnl - borrow, funding=borrow)
