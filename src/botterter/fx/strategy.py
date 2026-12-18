"""FX strategies: one file per strategy in strategies/fx/, one FxStrategy subclass (template strategies/fx/_template.py).

A strategy says WHAT to hold and HOW SURE it is, never how much money: `weights(bars)` returns signed, unlevered
exposures per symbol (notional / the strategy's capital at leverage 1). Their sum |w| is the strategy's conviction:
1 = its full size, 0.3 = 30 % of it (a weak signal, a first entry before adding), capped at 1. The engine's allocator
(fx/allocator.py) turns them into money: the Kelly multiplier of the strategy's full book from its expected Sharpe and
the current volatility and correlation of what it holds, times the conviction, then the account's caps (human
decisions 2026-12-18: leverage per instrument, dynamic; one account for every strategy; strategies are code, never
an LLM's discretion).

Timing: row t of weights() may use bars up to the close of bar t; the engine trades it right after that close (the
same rule as the HL and equity strategies). The engine passes closed bars only, so live trading is causal by
construction; the FX gate (stage 2) will check the same rule on history.
"""
from __future__ import annotations

import hashlib
import importlib.util
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .settings import TIMEFRAMES_S

STRATEGY_TIMEFRAMES = ("M5", "M15", "M30", "H1", "H4", "D1")   # swing and day first (decision 2026-12-18)


@dataclass
class FxBars:
    """Closed bars of one timeframe, wide: index = bar open time (UTC ms, ascending), columns = canonical symbols.
    Prices are the broker's bid bars (MT5 convention); `spread` is in price units (ask - bid of the bar)."""
    tf: str
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    spread: pd.DataFrame

    @property
    def index(self) -> pd.Index:
        return self.close.index

    def returns(self) -> pd.DataFrame:
        return self.close.pct_change(fill_method=None)

    def hour_utc(self) -> pd.Series:
        """Hour (UTC) of each bar's open, for session filters."""
        return pd.Series(pd.to_datetime(self.close.index, unit="ms").hour, index=self.close.index)

    @classmethod
    def from_rows(cls, tf: str, rows: dict[str, pd.DataFrame]) -> "FxBars":
        """rows: symbol -> DataFrame(ts, open, high, low, close, spread_price) of closed bars."""
        def wide(col: str) -> pd.DataFrame:
            parts = {s: d.set_index("ts")[col] for s, d in rows.items() if len(d)}
            return pd.DataFrame(parts).sort_index() if parts else pd.DataFrame()
        return cls(tf, wide("open"), wide("high"), wide("low"), wide("close"), wide("spread_price"))


class FxStrategy:
    SYMBOLS: list[str] = []          # canonical names as in fx_symbols (XM's, suffix dropped)
    TIMEFRAME: str = "H1"            # one of STRATEGY_TIMEFRAMES
    LOOKBACK: int = 300              # closed bars the strategy needs
    PARAMS: dict = {}

    def __init__(self, **params):
        self.params = {**self.PARAMS, **params}

    def weights(self, bars: FxBars) -> pd.DataFrame:   # pragma: no cover - abstract
        raise NotImplementedError


class StrategyError(RuntimeError):
    pass


@dataclass
class LoadedStrategy:
    name: str
    path: Path
    version: str                     # sha256 of the file (first 12 hex): a changed file is a new strategy version
    strategy: FxStrategy

    @property
    def tf(self) -> str:
        return self.strategy.TIMEFRAME

    @property
    def symbols(self) -> list[str]:
        return list(self.strategy.SYMBOLS)


def load(path: Path) -> LoadedStrategy:
    path = Path(path)
    code = path.read_bytes()
    spec = importlib.util.spec_from_file_location(f"fx_strategy_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as e:  # noqa: BLE001 - a broken file must not stop the engine
        raise StrategyError(f"{path.name}: {e!r}") from e
    classes = [v for v in vars(mod).values() if isinstance(v, type) and issubclass(v, FxStrategy)
               and v is not FxStrategy and v.__module__ == mod.__name__]
    if len(classes) != 1:
        raise StrategyError(f"{path.name}: needs exactly one FxStrategy subclass, found {len(classes)}")
    s = classes[0]()
    if s.TIMEFRAME not in STRATEGY_TIMEFRAMES:
        raise StrategyError(f"{path.name}: TIMEFRAME must be one of {STRATEGY_TIMEFRAMES}")
    if not s.SYMBOLS or len(set(s.SYMBOLS)) != len(s.SYMBOLS):
        raise StrategyError(f"{path.name}: SYMBOLS must be a non-empty list without duplicates")
    if not (isinstance(s.LOOKBACK, int) and 2 <= s.LOOKBACK <= 5000):
        raise StrategyError(f"{path.name}: LOOKBACK must be an int in 2..5000")
    return LoadedStrategy(path.stem, path, hashlib.sha256(code).hexdigest()[:12], s)


def discover(folder: Path) -> list[Path]:
    """strategies/fx/*.py except templates and helpers (names starting with '_')."""
    return sorted(p for p in Path(folder).glob("*.py") if not p.name.startswith("_"))


def last_weights(ls: LoadedStrategy, bars: FxBars) -> pd.Series:
    """The strategy's targets after the last closed bar: one value per symbol, NaN -> 0, unknown columns dropped."""
    w = ls.strategy.weights(bars)
    if not isinstance(w, pd.DataFrame):
        raise StrategyError(f"{ls.name}: weights() must return a DataFrame")
    extra = set(w.columns) - set(ls.symbols)
    if extra:
        raise StrategyError(f"{ls.name}: weights for symbols not in SYMBOLS: {sorted(extra)}")
    if not len(w) or (len(bars.index) and w.index[-1] != bars.index[-1]):
        raise StrategyError(f"{ls.name}: weights() must have a row for the last closed bar")
    row = w.iloc[-1].reindex(ls.symbols).astype(float)
    row = row.where(np.isfinite(row), 0.0)
    return row


def bar_ms(tf: str) -> int:
    return TIMEFRAMES_S[tf] * 1000
