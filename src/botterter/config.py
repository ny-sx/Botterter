"""Settings loading. Paths in settings are resolved relative to the project root."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _deep_merge(base: dict, over: dict) -> dict:
    out = dict(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


@dataclass(frozen=True)
class Settings:
    raw: dict[str, Any]
    root: Path

    @property
    def data_dir(self) -> Path:
        return (self.root / self.raw["data_dir"]).resolve()

    @property
    def log_dir(self) -> Path:
        return (self.root / self.raw["log_dir"]).resolve()

    def get(self, dotted: str, default: Any = None) -> Any:
        cur: Any = self.raw
        for part in dotted.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur


def load_settings(root: Path | None = None) -> Settings:
    root = root or PROJECT_ROOT
    raw = yaml.safe_load((root / "config" / "settings.yaml").read_text(encoding="utf-8"))
    local = root / "config" / "local.yaml"  # machine-specific overrides, git-ignored
    if local.exists():
        raw = _deep_merge(raw, yaml.safe_load(local.read_text(encoding="utf-8")) or {})
    return Settings(raw=raw, root=root)
