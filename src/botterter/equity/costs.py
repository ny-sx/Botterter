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


def build_cost_model(md, ccfg: dict, gcfg: dict) -> CostModel:
    tiers = ccfg.get("spread_tiers_bps") or [[0, 8]]
    frame = tier_bps(md.dollar_volume_median(20), tiers)
    last = frame.ffill().iloc[-1] if len(frame) else pd.Series(dtype=float)
    return CostModel(
        fee_bps=float(ccfg.get("commission_bps", 13.2)) + float(ccfg.get("fx_bps", 0.0)),
        slippage_bps=float(max(b for _, b in tiers)),
        slippage_by_symbol={k: float(v) for k, v in last.dropna().items()},
        slippage_frame=frame,
        delay_bars=int(gcfg.get("delay_bars", 1)),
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
    res = run_backtest(weights, md.close, cost, None)
    borrow = borrow_per_bar(res.positions, borrow_annual)
    if not np.any(borrow.to_numpy()):
        return res
    return dataclasses.replace(res, pnl=res.pnl - borrow, funding=borrow)
