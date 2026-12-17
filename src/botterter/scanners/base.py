"""Scanner framework: cheap, deterministic anomaly detection that feeds the research agent."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

import duckdb
import numpy as np
import pandas as pd
import yaml

from ..config import PROJECT_ROOT, load_settings
from ..data.query import range_sql

log = logging.getLogger(__name__)
HOUR = 3_600_000
DAY = 86_400_000


@dataclass
class Candidate:
    scanner: str
    family: str
    symbol: str
    score: float                      # z-like strength; comparable within a scanner
    headline: str                     # one line a human / agent can read
    metrics: dict[str, Any] = field(default_factory=dict)
    ts: float = field(default_factory=time.time)
    direction: int = 0                # +1 / -1 = the side the hit points to (Scanner.direction_of); 0 = none


class ScanContext:
    """Data access for scanners. Every loader reads only the partitions it needs."""

    def __init__(self, data_dir: Path | None = None, now_ms: int | None = None):
        self.data_dir = data_dir or load_settings().data_dir
        self.now_ms = now_ms or int(time.time() * 1000)
        self.con = duckdb.connect()
        self._cache: dict = {}

    def query(self, dataset: str, hours: float, sql_tail: str = "", exchange: str | None = None,
              cols: str = "*", end_ms: int | None = None) -> pd.DataFrame:
        end = end_ms or self.now_ms
        src = range_sql(self.data_dir, dataset, end - int(hours * HOUR), end, exchange)
        if src is None:
            return pd.DataFrame()
        return self.con.execute(f"select {cols} from {src} t {sql_tail}").df()

    def cached(self, key, fn):
        if key not in self._cache:
            self._cache[key] = fn()
        return self._cache[key]

    # ---- common panels ------------------------------------------------------
    def latest_ctx(self, exchange: str, max_age_minutes: float = 15) -> pd.DataFrame:
        """Most recent market_ctx row per symbol (only if fresh)."""
        def load():
            df = self.query("market_ctx", max_age_minutes / 60, exchange=exchange,
                            sql_tail="qualify row_number() over (partition by symbol order by ts desc) = 1")
            return df.set_index("symbol") if not df.empty else df
        return self.cached(("latest_ctx", exchange), load)

    def ctx_history(self, exchange: str, hours: float) -> pd.DataFrame:
        return self.cached(("ctx_hist", exchange, hours),
                           lambda: self.query("market_ctx", hours, exchange=exchange, sql_tail="order by ts"))

    def funding_history(self, exchange: str, days: float) -> pd.DataFrame:
        """Settled funding with per-hour normalised rate column `r_h`."""
        return self.cached(("funding", exchange, days), lambda: self.query(
            "funding", days * 24, exchange=exchange,
            cols="ts, symbol, rate, interval_h, rate / coalesce(nullif(interval_h, 0), 8) as r_h",
            sql_tail="order by ts"))

    def close_1m(self, exchange: str, hours: float) -> pd.DataFrame:
        """Wide 1m close panel (index = bar open UTC)."""
        def load():
            df = self.query("candles", hours, exchange=exchange, cols="ts, symbol, close, volume")
            if df.empty:
                return df, df
            c = df.pivot_table(index="ts", columns="symbol", values="close", aggfunc="last").sort_index()
            v = df.pivot_table(index="ts", columns="symbol", values="volume", aggfunc="last").sort_index()
            c.index = pd.to_datetime(c.index, unit="ms", utc=True)
            v.index = pd.to_datetime(v.index, unit="ms", utc=True)
            return c, v
        return self.cached(("close_1m", exchange, hours), load)


def sign_of(x: Any) -> int:
    """+1 / -1 / 0 for a number (0 for NaN, None or non-numbers)."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return 0
    return 0 if not np.isfinite(v) or v == 0 else (1 if v > 0 else -1)


NOISE_REL = 1e-9   # a spread below this fraction of the values' magnitude is float noise, not variation


def noise_floor(*values) -> float:
    """Smallest spread that is not floating-point noise for numbers of this magnitude (0 if they are all 0)."""
    vals = [abs(float(v)) for v in values if v is not None and np.isfinite(v)]
    return NOISE_REL * max(vals, default=0.0)


def robust_z(x: float, hist: pd.Series | np.ndarray) -> float:
    """(x - median) / (1.4826 * MAD): outlier-robust z-score.

    When more than half the history sits on one value (HL funding pinned at its baseline rate, flat OI), the MAD is 0:
    fall back to the mean absolute deviation (x 1.2533, normal-consistent). If that is also at float-noise level the
    history has no variation to judge against and the result is NaN (before 2026-12-17 the fallback was the standard
    deviation, which float rounding leaves at ~1e-18 instead of 0: funding_extreme logged z = -3.2e18)."""
    h = pd.Series(hist, dtype=float).dropna()
    if len(h) < 10 or not np.isfinite(x):
        return float("nan")
    med = float(h.median())
    dev = (h - med).abs()
    scale = float(dev.median()) * 1.4826
    if scale <= 0:
        scale = float(dev.mean()) * 1.2533
    if not np.isfinite(scale) or scale <= noise_floor(x, med, float(h.abs().max())):
        return float("nan")
    return (x - med) / scale


class Scanner:
    NAME: ClassVar[str] = "unnamed"
    FAMILY: ClassVar[str] = "other"
    DESCRIPTION: ClassVar[str] = ""
    # True if every hit has a direction (direction_of). Directional scanners are hypotheses in the forward ledger
    # (botterter.discovery.ledger): "after this hit, the coin moves with (follow) or against (fade) the direction".
    DIRECTIONAL: ClassVar[bool] = False

    def __init__(self, cfg: dict):
        self.cfg = cfg

    def scan(self, ctx: ScanContext) -> list[Candidate]:  # pragma: no cover - abstract
        raise NotImplementedError

    @classmethod
    def direction_of(cls, metrics: dict) -> int:
        """The side a hit points to, from its metrics: +1 up, -1 down, 0 = not a directional event.
        Conventions (follow = this side): with the crowd that pays funding, with the price move (OI surge,
        liquidation, volume spike), HL rich = +1 vs Binance (basis), long (new listing). The forward ledger tests
        both follow and fade, so this only fixes the sign; it does not claim which side wins."""
        return 0

    def cand(self, symbol: str, score: float, headline: str, **metrics) -> Candidate:
        clean = {k: (round(float(v), 6) if isinstance(v, (float, np.floating)) else v) for k, v in metrics.items()}
        return Candidate(self.NAME, self.FAMILY, symbol, round(float(score), 3), headline, clean,
                         direction=self.direction_of(clean))


def load_scanner_config(root: Path = PROJECT_ROOT) -> dict:
    return yaml.safe_load((root / "config" / "scanners.yaml").read_text(encoding="utf-8"))
