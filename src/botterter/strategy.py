"""Strategy interface shared by backtest and (Phase 4) live runtime.

A strategy maps market data to **target weights**: a DataFrame indexed by bar open time (UTC),
one column per symbol, value = fraction of the bot's capital (+ long / - short).
Row t may use only information available at the CLOSE of bar t. The engine executes it later
(delay_bars), so the same code is safe live. The validation gate checks causality automatically.

Write new strategies as files in `strategies/` (one class per file), see strategies/funding_carry.py.
"""
from __future__ import annotations

import importlib.util
import inspect
import itertools
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

import pandas as pd

if TYPE_CHECKING:
    from .backtest.data import MarketData


class Strategy:
    NAME: ClassVar[str] = "unnamed"
    FAMILY: ClassVar[str] = "other"          # funding_oi | wallet | listing_event | lead_lag | other
    TIMEFRAME: ClassVar[str] = "1h"           # bar size the strategy runs on
    REF_EXCHANGES: ClassVar[list[str]] = []   # extra venues whose data the strategy reads
    PARAM_GRID: ClassVar[dict[str, list]] = {}  # every combination counts as one trial (DSR)
    LOOKBACK_BARS: ClassVar[int] = 200        # history needed before the first valid signal
    DESCRIPTION: ClassVar[str] = ""
    SOURCE_FILE: ClassVar[str | None] = None  # set by load_strategy(); used for the gate's code hash

    def __init__(self, **params: Any):
        defaults = {k: v[0] for k, v in self.PARAM_GRID.items()}
        unknown = set(params) - set(defaults)
        if unknown:
            raise ValueError(f"unknown params {unknown}")
        self.params = {**defaults, **params}

    def weights(self, md: MarketData) -> pd.DataFrame:  # pragma: no cover - abstract
        raise NotImplementedError

    @classmethod
    def grid(cls) -> list[dict[str, Any]]:
        if not cls.PARAM_GRID:
            return [{}]
        keys = list(cls.PARAM_GRID)
        return [dict(zip(keys, vals)) for vals in itertools.product(*(cls.PARAM_GRID[k] for k in keys))]

    def __repr__(self) -> str:
        return f"{self.NAME}({', '.join(f'{k}={v}' for k, v in self.params.items())})"


def strategy_file(path: str | Path, root: Path | None = None) -> Path:
    """Resolve a registry path and refuse anything outside <project>/strategies/*.py (the registry is writable by
    the research agent, so a path could otherwise point at any file on the machine)."""
    from .config import PROJECT_ROOT

    base = ((root or PROJECT_ROOT) / "strategies").resolve()
    p = Path(path)
    p = (p if p.is_absolute() else (root or PROJECT_ROOT) / p).resolve()
    if p.suffix != ".py" or p.parent != base:
        raise PermissionError(f"strategy path must be strategies/<name>.py, got {path}")
    return p


def file_hash(data: bytes) -> str:
    import hashlib

    return hashlib.sha256(data).hexdigest()[:16]


def load_strategy_verified(path: str | Path, root: Path | None = None) -> tuple[type[Strategy], str]:
    """Read the file ONCE, hash those bytes and execute exactly those bytes. The returned hash therefore names
    the code that produced the weights (no window between hashing and importing in which the file can change)."""
    p = strategy_file(path, root)
    src = p.read_bytes()
    import types

    mod = types.ModuleType(f"strategies.{p.stem}")
    mod.__file__ = str(p)
    exec(compile(src, str(p), "exec"), mod.__dict__)
    found = [obj for obj in mod.__dict__.values()
             if inspect.isclass(obj) and issubclass(obj, Strategy) and obj is not Strategy
             and obj.__module__ == mod.__name__]
    if len(found) != 1:
        raise ValueError(f"{p} must define exactly one Strategy subclass, found {len(found)}")
    found[0].SOURCE_FILE = str(p)
    return found[0], file_hash(src)


def load_strategy(path: str | Path) -> type[Strategy]:
    """Import a strategy file and return the single Strategy subclass defined in it."""
    path = Path(path).resolve()
    spec = importlib.util.spec_from_file_location(f"strategies.{path.stem}", path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    found = [obj for _, obj in inspect.getmembers(mod, inspect.isclass)
             if issubclass(obj, Strategy) and obj is not Strategy and obj.__module__ == mod.__name__]
    if len(found) != 1:
        raise ValueError(f"{path} must define exactly one Strategy subclass, found {len(found)}")
    # the module is not in sys.modules, so inspect.getfile() cannot find the file: remember it here
    # (before 2026-12-07 this made the gate's code hash None, and no gate call was ever logged)
    found[0].SOURCE_FILE = str(path)
    return found[0]
