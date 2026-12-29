"""config/ai_trader.yaml, checked, the prompts, the places of the records and the fingerprint that names a version."""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import yaml

from ...config import PROJECT_ROOT

SETTINGS_FILE = "ai_trader.yaml"
SHAPE = {
    "version": None, "count_from": None, "model": None, "effort": {"trader", "news", "lessons"},
    "data": {"exchange", "symbol", "others", "server_time", "stale_min"},
    "times": {"minute", "hours", "news_hours", "lessons_saturday_hour", "late_min"},
    "rules": {"answer_s", "stop_atr", "max_hold_h", "day_loss_r", "before_forced_min", "friday_flat", "early_flat_min"},
    "costs": {"spread_min", "spread_of_recorded", "stop_slip"}, "lessons": {"max_chars"},
    "judge": {"looks", "pass_t", "baseline_days", "max_weeks"},
}
PROMPTS = {k: f"agents/prompts/ai_trader_{k}.md" for k in ("trader", "news", "lessons")}


def load(root: Path = PROJECT_ROOT) -> dict[str, Any]:
    return check(yaml.safe_load((root / "config" / SETTINGS_FILE).read_text(encoding="utf-8")))


def check(c: Any) -> dict[str, Any]:
    """A missing or unknown key ends the run: nothing is filled in."""
    if not isinstance(c, dict) or set(c) != set(SHAPE):
        raise ValueError(f"{SETTINGS_FILE}: the keys must be exactly {sorted(SHAPE)}")
    for k, inner in SHAPE.items():
        if inner is not None and (not isinstance(c[k], dict) or set(c[k]) != inner):
            raise ValueError(f"{SETTINGS_FILE}: {k} must have exactly {sorted(inner)}")
    date.fromisoformat(str(c["count_from"]))
    lo, hi = c["rules"]["stop_atr"]
    if not 0 < lo < hi:
        raise ValueError(f"{SETTINGS_FILE}: rules.stop_atr must be [low, high]")
    if min(c["costs"].values()) <= 0 or c["rules"]["day_loss_r"] <= 0:
        raise ValueError(f"{SETTINGS_FILE}: costs and rules.day_loss_r must be above 0")
    if c["judge"]["looks"] != sorted(set(c["judge"]["looks"])) or not set(c["times"]["news_hours"]) <= set(c["times"]["hours"]):
        raise ValueError(f"{SETTINGS_FILE}: judge.looks must rise and times.news_hours must be among times.hours")
    return c


def prompt(name: str, root: Path = PROJECT_ROOT) -> str:
    return (root / PROMPTS[name]).read_text(encoding="utf-8").replace("\r\n", "\n")


def fingerprint(c: dict, root: Path = PROJECT_ROOT) -> str:
    """What makes a version: every setting and prompt. The first counted decision writes it down; another one is refused."""
    text = json.dumps(c, sort_keys=True, ensure_ascii=False, default=str) + "".join(prompt(k, root) for k in PROMPTS)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class Paths:
    base: Path          # state/aitrader/<version> or state/aitrader/trial

    @property
    def events(self) -> Path:
        return self.base / "events.jsonl"

    @property
    def status(self) -> Path:
        return self.base / "status.json"

    @property
    def frozen(self) -> Path:
        return self.base / "frozen.json"

    @property
    def looks(self) -> Path:
        return self.base / "looks.json"

    @property
    def lock(self) -> Path:
        return self.base / "run.lock"


def paths(c: dict, trial: bool, root: Path = PROJECT_ROOT) -> Paths:
    return Paths(root / "state" / "aitrader" / ("trial" if trial else str(c["version"])))
