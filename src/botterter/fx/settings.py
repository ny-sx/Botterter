"""Loading config/fx.yaml (the MT5 domain's settings; human-owned like config/moomoo.yaml)."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from ..config import PROJECT_ROOT
from .servertime import check_rule
from .symbols import CLASSES

SETTINGS_FILE = "fx.yaml"
TIMEFRAMES_S = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600, "H4": 14400, "D1": 86400}
_NAME = re.compile(r"^[a-z][a-z0-9_]{1,31}$")
BRIDGE_ROLES = (None, "ea_host")

_DEFAULTS: dict[str, dict[str, Any]] = {
    "symbols": {"include": ["*"], "exclude": [], "suffixes": [], "class_overrides": {}},
    "quotes": {"interval_s": 10, "slow_interval_s": 60, "slow_classes": ["stock"], "flush_s": 300},
    "bars": {"timeframes": ["M1", "H1", "D1"], "refresh_minutes": 15, "overlap_bars": 3,
             "backfill_days": {"M1": 60, "H1": 1825, "D1": 7300}},
    "specs": {"refresh_hours": 6},
    "dukascopy": {"start": "2015-01-01", "m1_start": "2024-01-01", "sleep_s": 2.0, "instruments": {}, "m1": [],
                  "xm_map": {}},
    # the engine (fx/engine.py, stage 3): operational settings; its money rules are in config/fx_risk_limits.yaml
    "engine": {"bridge": None, "strategies_dir": "strategies/fx", "magic": 77001, "poll_s": 5, "settle_s": 3,
               "decide_retry_s": 60, "cov_bars": 600, "cov_halflife_h": 120, "refresh_min": 60, "quote_stale_s": 120,
               "spread_guard_mult": 4.0, "spread_guard_min_samples": 30, "rollover_quiet_min": [5, 10],
               "retry_after_s": 60, "deviation_points": 30, "max_strategy_errors": 3,
               # economic calendar (fx/calendar.py): the bridge's terminal MQL5/Files unless a file is named
               "calendar_file": None, "calendar_refresh_min": 10, "calendar_stale_h": 36,
               # without a lab: a file version the FX gate failed (or its reviewer rejected) is not traded; never-gated
               # files trade at the probe Sharpe (demo only)
               "trade_rejected": False},
    # the demo lab (fx/lab.py; human decision 2026-12-18): a second DEMO account for everything not proven yet, each
    # strategy at the same fixed size, judged by sequential e-values; bridge null = no lab (one engine as before)
    "lab": {"bridge": None, "strategies_dir": "strategies/fx/lab", "magic": 77002, "main_patterns": ["seed_*"],
            "promoted": {}, "strategy_leverage": 0.5, "max_strategies": 60,
            "eval_min_days": 20, "eval_min_trades": 30, "eval_e_alarm": 20.0, "eval_fdr_alpha": 0.10,
            "sweep_top_n": 20, "sweep_per_rule": 3, "sweep_min_days": 90, "sweep_max_days": 180},
}
LIMITS_FILE = "fx_risk_limits.yaml"
LIMIT_KEYS = {             # key: (lowest, highest) allowed
    "kelly_fraction": (0.0, 2.0),
    "sharpe_haircut": (0.0, 1.0),
    "probe_sharpe": (0.0, 3.0),
    "max_gross_leverage": (0.0, 1000.0),
    "max_symbol_leverage": (0.0, 1000.0),
    "max_currency_leverage": (0.0, 1000.0),
    "min_margin_level_pct": (100.0, 100000.0),
    "catastrophe_loss_frac": (0.01, 1.0),
    "strategy_loss_limit": (0.01, 1.0),
    "account_stop_frac": (0.0, 0.99),
    # around economic releases (fx/calendar.py)
    "event_min_importance": (1.0, 3.0),
    "event_before_min": (0.0, 240.0),
    "event_after_min": (0.0, 240.0),
    "event_scale": (0.0, 1.0),
    # by timeframe (human decision 2026-12-19, design review C): strategies on bars of at least
    # event_slow_min_tf_hours hours keep event_scale_slow x their target inside a window instead (1 = keep, add nothing)
    "event_scale_slow": (0.0, 1.0),
    "event_slow_min_tf_hours": (1.0, 24.0),
}
OPTIONAL_LIMIT_KEYS = {"event_scale_slow", "event_slow_min_tf_hours"}   # absent = event_scale for every timeframe


def load_fx_limits(root: Path | None = None) -> dict[str, float]:
    """config/fx_risk_limits.yaml (human-only). Strict: every key must be present and in range, unknown keys are an
    error (a typo must not fall back to a default)."""
    p = (root or PROJECT_ROOT) / "config" / LIMITS_FILE
    if not p.exists():
        raise FileNotFoundError(f"{p} is missing: the FX money rules must be set by a human")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    unknown = set(raw) - set(LIMIT_KEYS)
    missing = set(LIMIT_KEYS) - set(raw) - OPTIONAL_LIMIT_KEYS
    if unknown or missing:
        raise ValueError(f"{LIMITS_FILE}: unknown keys {sorted(unknown)}, missing keys {sorted(missing)}")
    out = {}
    for k, (lo, hi) in LIMIT_KEYS.items():
        if k not in raw:
            continue
        v = raw[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not (lo <= v <= hi):
            raise ValueError(f"{LIMITS_FILE}: {k} must be a number in [{lo}, {hi}], got {v!r}")
        out[k] = float(v)
    if out["max_symbol_leverage"] > out["max_gross_leverage"]:
        raise ValueError(f"{LIMITS_FILE}: max_symbol_leverage must not exceed max_gross_leverage")
    return out


def load_fx_settings(root: Path | None = None) -> dict[str, Any]:
    p = (root or PROJECT_ROOT) / "config" / SETTINGS_FILE
    if not p.exists():
        raise FileNotFoundError(f"{p} is missing (the MT5 domain is not set up on this machine)")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    for k, d in _DEFAULTS.items():
        sec = raw.get(k) or {}
        if not isinstance(sec, dict):
            raise ValueError(f"{k} must be a mapping")
        raw[k] = {**d, **sec}
    bridges = raw.get("bridges") or {}
    if not isinstance(bridges, dict) or not bridges:
        raise ValueError("bridges: at least one MT5 terminal is needed")
    ports = set()
    for name, b in bridges.items():
        if not _NAME.match(str(name)):
            raise ValueError(f"bridge name {name!r}: lower case letters, digits and _ only")
        if not isinstance(b, dict) or not b.get("terminal"):
            raise ValueError(f"bridges.{name}.terminal (path of terminal64.exe) is required")
        port = b.get("port")
        if isinstance(port, bool) or not isinstance(port, int) or not 1024 < port < 65536 or port in ports:
            raise ValueError(f"bridges.{name}.port must be a free port number, unique per bridge")
        ports.add(port)
        b.setdefault("account_type", "unknown")
        b.setdefault("collect", True)          # false: the collector skips it (the lab's account: trading only)
        if not isinstance(b["collect"], bool):
            raise ValueError(f"bridges.{name}.collect must be true or false")
        # role ea_host (2026-12-20, the GOLD EA lane): the terminal runs MQL5 expert advisors (the host EA); its bridge
        # only reads. The collector, the engine and the lab must never use it.
        b.setdefault("role", None)
        if b["role"] not in BRIDGE_ROLES:
            raise ValueError(f"bridges.{name}.role must be one of {sorted(r for r in BRIDGE_ROLES if r)} or absent")
        if b["role"] == "ea_host" and b["collect"]:
            raise ValueError(f"bridges.{name}: an ea_host bridge needs collect: false (its terminal runs the EAs)")
    raw["server_time"] = check_rule(str(raw.get("server_time", "ny_close")))
    tfs = raw["bars"]["timeframes"]
    if not tfs or any(t not in TIMEFRAMES_S for t in tfs):
        raise ValueError(f"bars.timeframes must be among {sorted(TIMEFRAMES_S)}")
    bad = [c for c in list(raw["quotes"]["slow_classes"]) + list(raw["symbols"]["class_overrides"].values())
           if c not in CLASSES]
    if bad:
        raise ValueError(f"unknown asset classes {bad}; use {CLASSES}")
    for k in ("interval_s", "slow_interval_s", "flush_s"):
        if not float(raw["quotes"][k]) > 0:
            raise ValueError(f"quotes.{k} must be > 0")
    inst = raw["dukascopy"]["instruments"] or {}
    for n, scale in inst.items():
        if isinstance(scale, bool) or not isinstance(scale, (int, float)) or scale <= 0:
            raise ValueError(f"dukascopy.instruments.{n}: the price scale (raw integer / price) must be > 0")
    missing = [n for n in raw["dukascopy"]["m1"] if n not in inst]
    if missing:
        raise ValueError(f"dukascopy.m1 names must also be in dukascopy.instruments: {missing}")
    eng = raw["engine"]
    if eng["bridge"] is not None and eng["bridge"] not in bridges:
        raise ValueError(f"engine.bridge {eng['bridge']!r} is not one of the bridges {sorted(bridges)}")
    if not (isinstance(eng["magic"], int) and eng["magic"] > 0):
        raise ValueError("engine.magic must be a positive integer")
    _check_lab(raw["lab"], eng, bridges)
    for k, b in (("engine.bridge", eng["bridge"]), ("lab.bridge", raw["lab"]["bridge"])):
        if b and bridges[b].get("role") == "ea_host":
            raise ValueError(f"{k} {b!r} is an ea_host bridge (the GOLD EA lane's forward account): the engine and "
                             "the lab need an account of their own")
    return raw


def _check_lab(lab: dict, eng: dict, bridges: dict) -> None:
    if lab["bridge"] is None:
        return
    if lab["bridge"] not in bridges:
        raise ValueError(f"lab.bridge {lab['bridge']!r} is not one of the bridges {sorted(bridges)}")
    if not eng["bridge"] or lab["bridge"] == eng["bridge"]:
        raise ValueError("lab.bridge needs its own account: set engine.bridge to the main account and lab.bridge "
                         "to another one")
    if not (isinstance(lab["magic"], int) and lab["magic"] > 0 and lab["magic"] != eng["magic"]):
        raise ValueError("lab.magic must be a positive integer other than engine.magic")
    v = lab["strategy_leverage"]
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= 10:
        raise ValueError(f"lab.strategy_leverage must be a number in (0, 10], got {v!r}")
    if not isinstance(lab["promoted"], dict) or any(
            not isinstance(k, str) or not isinstance(p, str) or not re.fullmatch(r"[0-9a-f]{12,64}", p)
            for k, p in lab["promoted"].items()):
        raise ValueError("lab.promoted maps a strategy name to the version a human moved to the main account: 12 "
                         "hex from `botterter fx engine-status --lane lab`, in quotes")
    if not isinstance(lab["main_patterns"], list) or not all(isinstance(p, str) for p in lab["main_patterns"]):
        raise ValueError("lab.main_patterns must be a list of file-name patterns")
    for k in ("max_strategies", "eval_min_days", "eval_min_trades", "sweep_top_n", "sweep_per_rule",
              "sweep_min_days", "sweep_max_days"):
        if isinstance(lab[k], bool) or not isinstance(lab[k], int) or lab[k] < 0:
            raise ValueError(f"lab.{k} must be a non-negative integer")
    if lab["sweep_max_days"] < lab["sweep_min_days"]:
        raise ValueError("lab.sweep_max_days must be >= lab.sweep_min_days")
    if not (float(lab["eval_e_alarm"]) >= 1 and 0 < float(lab["eval_fdr_alpha"]) < 1):
        raise ValueError("lab.eval_e_alarm must be >= 1 and lab.eval_fdr_alpha in (0, 1)")
