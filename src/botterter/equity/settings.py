"""Loading config/moomoo.yaml (domain settings) and config/moomoo_risk_limits.yaml (money limits, human-only)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from ..config import PROJECT_ROOT

SETTINGS_FILE = "moomoo.yaml"
LIMITS_FILE = "moomoo_risk_limits.yaml"


def load_moomoo_settings(root: Path | None = None) -> dict[str, Any]:
    p = (root or PROJECT_ROOT) / "config" / SETTINGS_FILE
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    raw.setdefault("opend", {}).setdefault("host", "127.0.0.1")
    raw["opend"].setdefault("port", 11111)
    raw.setdefault("markets", ["JP", "US"])
    raw.setdefault("universe", {})
    raw.setdefault("klines", {"1d": {"start": "2015-01-01"}})
    raw.setdefault("intraday_time_key", "end")
    raw.setdefault("costs", {})
    raw.setdefault("gate", {})
    raw.setdefault("research", {})
    if raw["intraday_time_key"] not in ("end", "start"):
        raise ValueError("intraday_time_key must be 'end' or 'start'")
    return raw


@dataclass(frozen=True)
class MoomooLimits:
    capital_jpy: float          # the most the app may have at work in the moomoo account (its allotment)
    trading_enabled: bool
    trd_env: str
    order_remark_prefix: str
    allow_short: bool = False


def load_moomoo_limits(root: Path | None = None) -> MoomooLimits:
    """Strict: a missing or malformed allotment is an error, never a default (the account holds the human's money)."""
    p = (root or PROJECT_ROOT) / "config" / LIMITS_FILE
    if not p.exists():
        raise FileNotFoundError(f"{p} is missing: the moomoo allotment must be set by a human")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    cap = raw.get("capital_jpy")
    if isinstance(cap, bool) or not isinstance(cap, (int, float)) or not cap > 0:
        raise ValueError(f"capital_jpy must be a positive number of yen, got {cap!r}")
    env = str(raw.get("trd_env", "SIMULATE")).upper()
    if env not in ("SIMULATE", "REAL"):
        raise ValueError(f"trd_env must be SIMULATE or REAL, got {env!r}")
    enabled = raw.get("trading_enabled", False)
    if not isinstance(enabled, bool):
        raise ValueError("trading_enabled must be true or false")
    prefix = str(raw.get("order_remark_prefix") or "botterter")
    short = raw.get("allow_short", False)
    if not isinstance(short, bool):
        raise ValueError("allow_short must be true or false")
    return MoomooLimits(capital_jpy=float(cap), trading_enabled=enabled, trd_env=env, order_remark_prefix=prefix,
                        allow_short=short)
