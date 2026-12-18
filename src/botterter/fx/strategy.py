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

Several timeframes: a strategy trades on TIMEFRAME and may read others declared in EXTRA_TIMEFRAMES ({"D1": 200}:
the trend on D1, the entry on H1). `bars.tf_bars("D1")` gives those bars (closed ones only) and `bars.align(x, "D1")`
puts a D1 series on the strategy's rows: row t sees the last D1 bar that had closed by the close of bar t. Use align
for every other-timeframe value; reindexing by hand can look ahead.

Indicators: fx/indicators.py (`from botterter.fx import indicators as ta`) has the classic ones, causal and tested
(human decision 2026-12-18: FX strategies build on long-used technical methods).
"""
from __future__ import annotations

import hashlib
import importlib.util
import itertools
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .settings import TIMEFRAMES_S

STRATEGY_TIMEFRAMES = ("M5", "M15", "M30", "H1", "H4", "D1")   # swing and day first (decision 2026-12-18)
FX_FAMILIES = ("fx_trend", "fx_reversion", "fx_carry", "fx_session", "fx_pattern", "fx_pairs", "fx_event", "fx_ml",
               "fx_other")


BAR_FIELDS = ("open", "high", "low", "close", "spread", "volume")


@dataclass
class FxBars:
    """Closed bars of one timeframe, wide: index = bar open time (UTC ms, ascending), columns = canonical symbols.
    Prices are the broker's bid bars (MT5 convention); `spread` is in price units (ask - bid of the bar). `volume` is
    tick volume: XM's ticks per bar live, Dukascopy's volume in history. The two scales differ, so use it only
    relative to its own recent average (fx/indicators.py volume_ratio, obv, mfi); it is empty when no source has it."""
    tf: str
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    spread: pd.DataFrame
    volume: pd.DataFrame = field(default_factory=pd.DataFrame)
    extra: dict = field(default_factory=dict)     # timeframe -> FxBars of the strategy's EXTRA_TIMEFRAMES

    @property
    def index(self) -> pd.Index:
        return self.close.index

    def asof(self, ts: int, n: int | None = None, extra_n: dict | None = None) -> "FxBars":
        """What the engine would pass right after the close of bar `ts`: rows up to ts (the last n), and of each other
        timeframe the bars closed by then (the last extra_n[tf]). The FX gate's causality and LOOKBACK checks."""
        def cut(f: pd.DataFrame, last_open: int, k: int | None) -> pd.DataFrame:
            f = f.loc[f.index <= last_open] if len(f) else f
            return f.iloc[-k:] if k and len(f) > k else f

        end_close = int(ts) + bar_ms(self.tf)
        extra = {}
        for tf, b in self.extra.items():
            last_open = end_close - bar_ms(tf)
            k = (extra_n or {}).get(tf)
            extra[tf] = FxBars(tf, *(cut(getattr(b, c), last_open, k) for c in BAR_FIELDS))
        return FxBars(self.tf, *(cut(getattr(self, c), int(ts), n) for c in BAR_FIELDS), extra=extra)

    def tf_bars(self, tf: str) -> "FxBars":
        """The closed bars of another timeframe declared in EXTRA_TIMEFRAMES (or these bars for their own tf)."""
        if tf == self.tf:
            return self
        if tf not in self.extra:
            raise KeyError(f"timeframe {tf} is not in the strategy's EXTRA_TIMEFRAMES")
        return self.extra[tf]

    def align(self, frame: pd.DataFrame | pd.Series, tf: str) -> pd.DataFrame | pd.Series:
        """Values indexed by bar open times of timeframe `tf` -> these bars' rows: row t gets the last value whose
        bar had closed by the close of bar t (NaN before the first). The same rule live and in the gate."""
        return align_to(frame, tf, self.index, self.tf)

    def returns(self) -> pd.DataFrame:
        return self.close.pct_change(fill_method=None)

    def hour_utc(self) -> pd.Series:
        """Hour (UTC) of each bar's open, for session filters."""
        return pd.Series(pd.to_datetime(self.close.index, unit="ms").hour, index=self.close.index)

    @classmethod
    def from_rows(cls, tf: str, rows: dict[str, pd.DataFrame], extra: dict | None = None) -> "FxBars":
        """rows: symbol -> DataFrame(ts, open, high, low, close, spread_price[, volume]) of closed bars; extra:
        timeframe -> FxBars of other timeframes."""
        def wide(col: str) -> pd.DataFrame:
            parts = {s: d.set_index("ts")[col] for s, d in rows.items() if len(d) and col in d.columns}
            return pd.DataFrame(parts).sort_index() if parts else pd.DataFrame()
        close = wide("close")
        vol = wide("volume")
        return cls(tf, wide("open"), wide("high"), wide("low"), close, wide("spread_price"),
                   vol.reindex(index=close.index, columns=close.columns).astype(float) if len(vol.columns)
                   else pd.DataFrame(),
                   dict(extra or {}))


def align_to(frame: pd.DataFrame | pd.Series, tf: str, index: pd.Index, index_tf: str) -> pd.DataFrame | pd.Series:
    """Values indexed by bar open times of timeframe `tf` -> rows `index` of bars of timeframe `index_tf`: row t gets
    the last value whose bar had closed by the close of bar t (NaN before the first). FxBars.align; the sweep."""
    my_close = np.asarray(index, dtype="int64") + bar_ms(index_tf)
    if not len(frame):
        return frame.reindex(index)
    their_close = frame.index.to_numpy(dtype="int64") + bar_ms(tf)
    if (np.diff(their_close) < 0).any():
        raise ValueError("align: the frame's index must be ascending bar open times")
    pos = np.searchsorted(their_close, my_close, side="right") - 1
    out = frame.iloc[np.clip(pos, 0, None)].copy()
    out.index = index
    bad = pos < 0
    if bad.any():
        out = out.mask(bad if out.ndim == 1 else np.repeat(bad[:, None], out.shape[1], axis=1))
    return out


class FxStrategy:
    SYMBOLS: list[str] = []          # canonical names as in fx_symbols (XM's, suffix dropped)
    TIMEFRAME: str = "H1"            # one of STRATEGY_TIMEFRAMES: the strategy decides at each close of this tf
    LOOKBACK: int = 300              # closed bars the strategy needs
    EXTRA_TIMEFRAMES: dict = {}      # other timeframes it reads -> their lookback, e.g. {"D1": 200} (at most 3)
    PARAMS: dict = {}                # the values the engine trades until the FX gate chose others
    PARAM_GRID: dict = {}            # FX gate: name -> values; every combination is a trial (deflated Sharpe)
    FAMILY: str = "fx_other"         # FX gate: one of FX_FAMILIES (trials are counted per family)

    def __init__(self, **params):
        self.params = {**self.PARAMS, **params}

    @classmethod
    def grid(cls) -> list[dict]:
        if not cls.PARAM_GRID:
            return [{}]
        keys = list(cls.PARAM_GRID)
        return [dict(zip(keys, vals)) for vals in itertools.product(*(cls.PARAM_GRID[k] for k in keys))]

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

    @property
    def extra_tfs(self) -> dict[str, int]:
        return dict(self.strategy.EXTRA_TIMEFRAMES)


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
    ex = s.EXTRA_TIMEFRAMES
    if not isinstance(ex, dict) or len(ex) > 3 or any(
            tf not in STRATEGY_TIMEFRAMES or tf == s.TIMEFRAME or not (isinstance(n, int) and 2 <= n <= 5000)
            for tf, n in ex.items()):
        raise StrategyError(f"{path.name}: EXTRA_TIMEFRAMES must map at most 3 timeframes of {STRATEGY_TIMEFRAMES} "
                            "other than TIMEFRAME to a lookback in 2..5000")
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
