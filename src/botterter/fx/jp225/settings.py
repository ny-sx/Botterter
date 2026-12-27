"""The `jp225:` section of config/fx.yaml and the lane's folders (human-owned; every key is required)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...config import PROJECT_ROOT

KEYS = {"symbol", "context", "server_time", "history_from", "limits", "costs", "bars"}
LIMITS = {"tests_per_run", "tests", "weeks", "seals"}
COSTS = {"range_share", "slippage_share", "morning_excess"}
BARS = {"min_trades_per_era", "min_t", "cost_stress", "min_placebo", "seal_min_trades", "seal_min_t"}


@dataclass(frozen=True)
class Jp225Paths:
    root: Path

    @property
    def state(self) -> Path:
        return self.root / "state" / "jp225"

    @property
    def registry(self) -> Path:
        return self.state / "registry.sqlite"

    @property
    def stopped(self) -> Path:
        return self.state / "stopped.json"

    @property
    def strategies(self) -> Path:
        return self.root / "strategies" / "jp225"


def paths(root: Path | None = None) -> Jp225Paths:
    return Jp225Paths(Path(root) if root else PROJECT_ROOT)


def load_jp225_settings(cfg: dict[str, Any]) -> dict[str, Any]:
    """cfg: load_fx_settings(). A missing or unknown key is an error: no limit of the lane has a silent default."""
    j = cfg.get("jp225")
    if not isinstance(j, dict):
        raise ValueError("config/fx.yaml has no jp225 section")
    for name, want, have in (("jp225", KEYS, j), ("jp225.limits", LIMITS, j.get("limits")),
                             ("jp225.costs", COSTS, j.get("costs")), ("jp225.bars", BARS, j.get("bars"))):
        have = set(have) if isinstance(have, dict) else set()
        if have != want:
            raise ValueError(f"{name}: missing {sorted(want - have)}, unknown {sorted(have - want)}")
    if any(not isinstance(v, (int, float)) or v <= 0 for v in [*j["limits"].values(), *j["bars"].values()]):
        raise ValueError("jp225.limits and jp225.bars must be positive numbers")
    return j
