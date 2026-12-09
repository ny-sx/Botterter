"""Vectorised weight-based backtester with fees, slippage, execution delay and funding.

Timing model (per symbol s, bar u):
  w[t]           target decided at the close of bar t
  executed at    close of bar t + delay_bars          (cost charged on that bar)
  pos[u]         = w[u - 1 - delay_bars]               (held from close u-1 to close u)
  ret[u]         = close[u] / close[u-1] - 1
  pnl[u]         = sum_s pos*ret - cost - pos*funding_paid
Returns are fractions of the bot's capital per bar (no compounding inside a bar).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd


@dataclass
class CostModel:
    fee_bps: float = 4.5                    # taker fee per side
    slippage_bps: float = 5.0               # default per side when no per-symbol estimate
    slippage_by_symbol: dict[str, float] = field(default_factory=dict)
    delay_bars: int = 1
    include_funding: bool = True
    max_gross: float = 3.0                  # sum |w| cap (risk_limits.max_leverage)
    # point-in-time slippage (bps per side, bar x symbol), e.g. from trailing volume: a coin that was thin at the
    # time costs more then than today's measurement says. NaN / missing bars or symbols use slippage_by_symbol.
    slippage_frame: pd.DataFrame | None = None

    def per_side(self, columns) -> pd.Series:
        slip = pd.Series({c: self.slippage_by_symbol.get(c, self.slippage_bps) for c in columns}, dtype=float)
        return (self.fee_bps + slip) / 10_000.0

    def per_side_frame(self, index: pd.Index, columns) -> pd.DataFrame | pd.Series:
        """Per-side cost per bar and symbol (fraction). Falls back to the static per-symbol cost."""
        static = self.per_side(columns)
        if self.slippage_frame is None:
            return static
        f = self.slippage_frame.reindex(index=index, columns=columns)
        static_slip = static * 10_000.0 - self.fee_bps        # a Series fills a DataFrame column by column
        return (f.fillna(static_slip) + self.fee_bps) / 10_000.0


@dataclass
class BacktestResult:
    pnl: pd.Series                 # net return per bar
    gross: pd.Series               # before costs & funding
    costs: pd.Series
    funding: pd.Series
    positions: pd.DataFrame        # pos actually held per bar
    trades: pd.DataFrame           # one row per round trip
    turnover: pd.Series

    @property
    def equity(self) -> pd.Series:
        return (1.0 + self.pnl).cumprod()


def clean_weights(weights: pd.DataFrame, close: pd.DataFrame, max_gross: float) -> pd.DataFrame:
    w = weights.reindex(index=close.index, columns=close.columns).astype(float)
    w = w.where(close.notna(), 0.0).fillna(0.0)          # cannot hold what is not listed
    gross = w.abs().sum(axis=1)
    scale = (max_gross / gross).where(gross > max_gross, 1.0)
    return w.mul(scale, axis=0)


def extract_trades(pos: pd.DataFrame, contrib: pd.DataFrame, cost: pd.DataFrame) -> pd.DataFrame:
    """Round trips = maximal runs of same-sign non-zero position per symbol.
    `ret` = sum of (pos*ret - funding) over the run - entry/exit costs (as charged), in units of BOT CAPITAL.
    `notional` = mean |position| over the run (fraction of bot capital); `ret_notional = ret / notional` is the
    return per unit of notional traded -- the number to compare with a round-trip cost in bps."""
    rows = []
    idx = pos.index
    for s in pos.columns:
        p = np.sign(pos[s].to_numpy())
        c = contrib[s].to_numpy()
        k = cost[s].to_numpy()
        a = np.abs(pos[s].to_numpy())
        n = len(p)
        i = 0
        while i < n:
            if p[i] == 0:
                i += 1
                continue
            j = i
            while j + 1 < n and p[j + 1] == p[i]:
                j += 1
            # entry cost was charged on the bar before the position starts; exit cost on the last bar
            entry_cost = k[i - 1] if i > 0 else 0.0
            exit_cost = k[j] if j + 1 < n else 0.0
            ret = c[i:j + 1].sum() - entry_cost - exit_cost
            notional = float(a[i:j + 1].mean())
            rows.append({"symbol": s, "side": int(p[i]), "entry": idx[i], "exit": idx[j], "bars": j - i + 1,
                         "ret": ret, "notional": notional,
                         "ret_notional": ret / notional if notional > 0 else 0.0})
            i = j + 1
    return pd.DataFrame(rows, columns=["symbol", "side", "entry", "exit", "bars", "ret", "notional", "ret_notional"])


def run_backtest(weights: pd.DataFrame, close: pd.DataFrame, cost: CostModel,
                 funding_paid: pd.DataFrame | None = None) -> BacktestResult:
    w = clean_weights(weights, close, cost.max_gross)
    d = cost.delay_bars
    pos = w.shift(1 + d).fillna(0.0)
    ret = close.pct_change(fill_method=None).fillna(0.0)
    # trade happens at close of bar t+d -> cost on that bar
    trade = w.diff().fillna(w).shift(d).fillna(0.0).abs()
    per_side = cost.per_side_frame(close.index, close.columns)
    cost_df = trade * per_side if isinstance(per_side, pd.DataFrame) else trade.mul(per_side, axis=1)
    if cost.include_funding and funding_paid is not None:
        fund_df = pos * funding_paid.reindex_like(pos).fillna(0.0)
    else:
        fund_df = pos * 0.0
    gross_df = pos * ret
    contrib = gross_df - fund_df
    pnl = (contrib - cost_df).sum(axis=1)
    return BacktestResult(
        pnl=pnl, gross=gross_df.sum(axis=1), costs=cost_df.sum(axis=1), funding=fund_df.sum(axis=1),
        positions=pos, trades=extract_trades(pos, contrib, cost_df), turnover=trade.sum(axis=1),
    )
