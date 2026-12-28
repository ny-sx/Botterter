"""config/fx_majors.yaml and the folders of the major currencies lane (human-owned; every key is required)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ...config import PROJECT_ROOT

SETTINGS_FILE = "fx_majors.yaml"
KEYS = {"pairs", "material", "symbol_suffix", "server_time", "limits", "costs", "entries", "bars"}
LIMITS = {"tests_per_run", "tests", "weeks", "seals"}
COSTS = {"spread_bps", "real_over_recorded", "slippage_share", "release_factor"}
ENTRIES = {"closed_ny", "release_min", "max_hold_min"}
BARS = {"min_days_per_era", "min_t", "cost_stress", "min_placebo", "seal_min_days", "seal_min_t"}


@dataclass(frozen=True)
class MajorsPaths:
    root: Path

    @property
    def state(self) -> Path:
        return self.root / "state" / "majors"

    @property
    def registry(self) -> Path:
        return self.state / "registry.sqlite"

    @property
    def stopped(self) -> Path:
        return self.state / "stopped.json"


def paths(root: Path | None = None) -> MajorsPaths:
    return MajorsPaths(Path(root) if root else PROJECT_ROOT)


def load_majors_settings(root: Path | None = None) -> dict[str, Any]:
    path = (Path(root) if root else PROJECT_ROOT) / "config" / SETTINGS_FILE
    return check(yaml.safe_load(path.read_text(encoding="utf-8")))


def check(j: Any) -> dict[str, Any]:
    """The settings, or an error for a missing or unknown key: no limit or cost of the lane has a silent default."""
    if not isinstance(j, dict):
        raise ValueError(f"{SETTINGS_FILE} is empty")
    for name, want, have in ((SETTINGS_FILE, KEYS, j), ("limits", LIMITS, j.get("limits")),
                             ("costs", COSTS, j.get("costs")), ("entries", ENTRIES, j.get("entries")),
                             ("bars", BARS, j.get("bars"))):
        have = set(have) if isinstance(have, dict) else set()
        if have != want:
            raise ValueError(f"{name}: missing {sorted(want - have)}, unknown {sorted(have - want)}")
    if any(not isinstance(v, (int, float)) or v <= 0 for v in [*j["limits"].values(), *j["bars"].values()]):
        raise ValueError("limits and bars must be positive numbers")
    c = j["costs"]
    for k in ("spread_bps", "real_over_recorded"):
        if set(c[k]) != set(j["pairs"]):
            raise ValueError(f"costs.{k} must name exactly the traded pairs")
    if any("day" not in t or min(t.values()) <= 0 for t in c["spread_bps"].values()):
        raise ValueError("costs.spread_bps: every pair needs `day`, and every spread is above 0")
    return j
