"""Loading config/moomoo.yaml (domain settings) and config/moomoo_risk_limits.yaml (money limits, human-only)."""
from __future__ import annotations

from dataclasses import dataclass, field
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


# Runtime limits (stage 3/4, 2026-12-15). Keys of `runtime:` in config/moomoo_risk_limits.yaml; missing keys take these
# defaults, unknown keys are an error (a typo must not silently fall back to a default).
RUNTIME_DEFAULTS: dict[str, float] = {
    "max_strategies": 3,               # strategies trading at once per environment; the allotment is split equally
    "max_gross": 1.0,                  # sum |position| / strategy equity (no leverage beyond 1x)
    "max_weight_per_name": 0.35,       # |position| / strategy equity per stock
    "max_daily_turnover": 2.0,         # traded notional per day / strategy equity
    "min_position_usd": 20.0,          # smaller targets are dropped (whole shares only)
    "min_target_survival": 0.5,        # skip the day if less than this share of the target gross survives rounding
    "pilot_fraction": 0.5,             # live_small trades this fraction of its full-size capital
    "exec_minutes_before_close": 15,   # orders go out this many minutes before the close
    "order_deadline_minutes_before_close": 3,   # unfilled remainders are cancelled then
    "limit_offset_bps": 20.0,          # marketable limit: ask + offset (buy) / bid - offset (sell)
    "ext_limit_offset_bps": 50.0,      # the same in pre / post market (thinner book)
    "strategy_max_drawdown": 0.20,     # strategy equity below its peak by this much -> stop it (live: flatten, retire)
    "daily_loss_pct": 0.05,            # REAL: the app's total loss in one day beyond this share of the allotment -> kill
    "paper_min_days": 20,              # trading days of paper before a live approval is asked
    "paper_min_rebalances": 4,         # days with at least one fill
    "paper_min_z": -1.0,               # paper daily mean vs backtest, z (not significantly worse)
    "paper_max_slippage_bps": 15.0,    # median fill vs arrival mid
    # sequential paper evidence (ops/eq_monitor.paper_sequential, 2026-12-17: the HL gate.yaml paper_seq_* rule)
    "paper_seq_alpha": 0.05,           # e >= 1/alpha: e(edge) may replace the floors; e(below backtest) blocks + alerts
    "paper_seq_min_days": 7,           # trading days of paper before e(edge) can replace paper_min_days
    "paper_seq_min_rebalances": 3,     # days with fills before e(edge) can replace paper_min_rebalances
    "pilot_min_days": 20,             # trading days at pilot size before full size is asked
    # short-term lane (equity/leads.py, forward-watch alarms traded without the gate; 2026-12-15)
    "max_paper_leads": 3,              # leads on SIMULATE at once (apart from max_strategies)
    "lead_live_enabled": 0,            # 1 = a lead that qualifies on paper may be proposed for live (human approval)
    "lead_min_days": 20,               # paper trading days before a lead can qualify
    "lead_min_e": 20.0,                # paper e-value (bets on its own daily returns) a lead needs
    "lead_max_paper_days": 60,         # a lead that has not qualified by then retires
    # live monitor (ops/eq_monitor.py, 2026-12-17: the HL lifecycle for equity)
    "monitor_expected_haircut": 0.5,   # live is expected to earn this share of the gate's out-of-sample alpha
    "monitor_cusum_k": 0.5,            # CUSUM allowance per day (in SDs of daily alpha)
    "monitor_cusum_h": 5.0,            # CUSUM threshold: above it the strategy is significantly below expectations
    "monitor_min_days": 5,             # live trading days before the monitor acts
    "monitor_half_mult": 0.5,          # size multiplier while warned
    "monitor_persist_days": 5,         # warned this many trading days and still below -> retire
    "hibernate_days": 180,             # a monitor-retired strategy keeps a SIMULATE book this many calendar days (0: off)
    "max_hibernating": 2,              # hibernating books on SIMULATE at once
    "hibernate_min_e": 20.0,           # e-value of the hibernating book's daily returns that asks the human again
    "reval_days": 7,                   # live strategies are re-gated on the newest data this often (signal worker)
}
JP_ACC_TYPES = ("JP_GENERAL", "JP_TOKUTEI")


@dataclass(frozen=True)
class MoomooLimits:
    capital_jpy: float          # the most the app may have at work in the moomoo account (its allotment)
    trading_enabled: bool
    trd_env: str
    order_remark_prefix: str
    allow_short: bool = False
    jp_acc_type: str = "JP_TOKUTEI"      # tax account of app orders in the margin account (shorts use <type>_SHORT)
    runtime: dict = field(default_factory=lambda: dict(RUNTIME_DEFAULTS))

    def rt(self, key: str) -> float:
        return float(self.runtime[key])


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
    jat = str(raw.get("jp_acc_type", "JP_TOKUTEI")).upper()
    if jat not in JP_ACC_TYPES:
        raise ValueError(f"jp_acc_type must be one of {JP_ACC_TYPES}, got {jat!r}")
    rt_raw = raw.get("runtime") or {}
    if not isinstance(rt_raw, dict):
        raise ValueError("runtime must be a mapping")
    unknown = set(rt_raw) - set(RUNTIME_DEFAULTS)
    if unknown:
        raise ValueError(f"unknown runtime keys {sorted(unknown)}")
    rt = dict(RUNTIME_DEFAULTS)
    for k, v in rt_raw.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v < (-10 if k == "paper_min_z" else 0):
            raise ValueError(f"runtime.{k} must be a number, got {v!r}")
        rt[k] = float(v)
    if not (0 < rt["max_gross"] <= 1.0) or not (0 < rt["max_weight_per_name"] <= rt["max_gross"]):
        raise ValueError("runtime: need 0 < max_weight_per_name <= max_gross <= 1 (no leverage)")
    if not (0 < rt["pilot_fraction"] <= 1) or rt["max_strategies"] < 1:
        raise ValueError("runtime: pilot_fraction in (0, 1], max_strategies >= 1")
    if rt["order_deadline_minutes_before_close"] >= rt["exec_minutes_before_close"]:
        raise ValueError("runtime: the order deadline must come after the order time")
    if not (0 < rt["monitor_half_mult"] <= 1) or rt["monitor_expected_haircut"] > 1 or rt["reval_days"] < 1:
        raise ValueError("runtime: monitor_half_mult in (0, 1], monitor_expected_haircut <= 1, reval_days >= 1")
    if not (0 < rt["paper_seq_alpha"] < 1):
        raise ValueError("runtime: paper_seq_alpha in (0, 1)")
    return MoomooLimits(capital_jpy=float(cap), trading_enabled=enabled, trd_env=env, order_remark_prefix=prefix,
                        allow_short=short, jp_acc_type=jat, runtime=rt)
