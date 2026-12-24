"""Settings of the GOLD EA lane: `gold:` in config/fx.yaml (human-owned) and the money rules in
config/fx_gold_risk_limits.yaml (human-only, strict: every key required except news_extra_codes, unknown keys are an
error)."""
from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from ...config import PROJECT_ROOT
from ..servertime import check_rule

FAMILIES = ("gold_breakout", "gold_reversion", "gold_session", "gold_trend", "gold_pattern", "gold_other")
TIMEFRAMES = {"M1": "PERIOD_M1", "M5": "PERIOD_M5", "M15": "PERIOD_M15"}
MAGIC_BASE = 78000
MAGIC_MAX = 78999
LIMITS_FILE = "fx_gold_risk_limits.yaml"

_DEFAULTS: dict[str, Any] = {
    "symbol": "GOLD",
    # the GOLD lane's server-clock rule (2026-12-23: eet, checked on GOLD# M1); null = fx.yaml server_time
    "server_time": None,
    "tester": {"terminal": None, "metaeditor": None, "common_files": None, "deposit": 100000, "currency": "JPY",
               "leverage": 1000, "delay_ms": 250, "timeout_min": 120, "min_free_mb": 3000, "fixed_lots": 0.10,
               "history_from": "2020-01-01", "min_ticks_per_day": 2000},
    "forward_bridge": None,
    "holdout_days": 365,
    # plan 1 (human decision 2026-12-20, fx/gold/history.py): source dukascopy = walk-forward on a custom symbol of
    # Dukascopy real ticks from `from` to xm_real_from, holdout on XM's own real ticks (GOLD#) from xm_real_from
    "history": {"source": "xm", "custom_symbol": "GOLD_DK", "instrument": "XAUUSD", "scale": 1000,
                "from": "2025-01-01", "prehistory_days": 14, "xm_real_from": None, "spread_floor_points": 23, "sleep_s": 3.0,
                "files_per_run": 480, "download_budget_min": 6, "import_min_days": 20, "import_timeout_min": 30},
    # slow_*: (human decision 2026-12-24) a module with fewer holdout trades than holdout_min_trades, but at least
    # slow_holdout_min_trades, passes when 2021-2023 are above 0 as well (old_years.py), over at least
    # slow_old_min_trades trades. Defaults, not in fx.yaml: an ops process started before rejects a key it does not know
    "gate": {"max_grid": 8, "wfo_folds": 6, "min_trades_oos": 200, "min_positive_folds": 4, "min_dsr": 0.5,
             "holdout_min_trades": 50, "min_tick_quality": 0.95, "recent_folds": 2, "required": None,
             "slow_holdout_min_trades": 15, "slow_old_min_trades": 50},
    "budget": {"tests_per_run": 10, "tests_per_version": 6, "gates_per_run": 2},
    # forward.max_modules (30 since 2026-12-24, human decision; was 10): versions that still have to show something;
    # approved and live ones run on too without taking a slot, and a strong pass takes the slot of a weaker version
    "forward": {"start_balance": 100000, "max_modules": 30, "min_days": 20, "min_trades": 30, "e_alarm": 20,
                "fdr_alpha": 0.10, "max_cost_ratio": 1.5, "remove_dd_mult": 2.0, "remove_e_short": 20,
                "confirm_e_short_max": 5, "max_days": 120, "early_remove_days": 20, "restart": True,
                # (human decision 2026-12-23, evidence tiers) the gate's own evidence sets how long the forward runs:
                # strong (walk-forward out of sample > 0 in JPY and R, DSR >= strong_min_dsr, >= strong_min_folds of
                # the windows positive) -> strong_min_days / strong_min_trades; weak (out of sample <= 0 in JPY or R,
                # or DSR < weak_max_dsr) -> weak_min_days / weak_min_trades; the rest min_days / min_trades. Waiting
                # versions enter the host strongest first.
                # min_unseen_t (human decision 2026-12-24): the holdout's and the forward's trades together, net R / (SD of
                # R x sqrt(trades)). Simulated: 22 -> 15 % of the modules without an edge become a candidate, 46 -> 40 %
                # of those as good as their backtest. A default, not in fx.yaml: an ops process started before that day
                # rejects a key it does not know
                "min_unseen_t": 1.0,
                "strong_min_dsr": 0.5, "strong_min_folds": 4, "strong_min_days": 10, "strong_min_trades": 20,
                "weak_max_dsr": 0.2, "weak_min_days": 40, "weak_min_trades": 60},
    # forward (human decision 2026-12-22): the candidate rule confirms the gate (days, closes, cost, drawdown within
    # the gate's, e(far below) < confirm_e_short_max); e_alarm / fdr_alpha are only shown
    # forward.restart (human request 2026-12-22): restart the forward demo terminal once per build it did not load
    # (human decision 2026-12-22, fx/gold/live.py) the real account's portable terminal: the worker builds GoldHostLive
    # into it; stale_min = the live host's status file older than this counts as not running; restart = restart the
    # live terminal after a new build (a running terminal does not reload a recompiled EA)
    # same_trades_max (human decision 2026-12-24): versions that make at least this share of their trades at the same
    # time on the same side may all run on the forward demo, but only one of them on the real account
    # (human decision 2026-12-24, 標準) when a module leaves the real account, from its first live close (live.py
    # decide_live): its R falls from its best by remove_dd_mult x the gate's largest drawdown or by remove_dd_max_r,
    # whichever is less, or its R is negative at the remove_check_from-th close and every remove_check_every closes
    # after. Simulated over a year at 300,000 JPY: 4 % of the modules without an edge are still live after it (55 % with
    # 2 x the gate's drawdown alone); 47 % of the good ones leave by bad luck, and come back only through the gate
    "live": {"terminal": None, "metaeditor": None, "stale_min": 5, "restart": True, "autostart": True,
             "same_trades_max": 0.5, "remove_dd_mult": 1.5, "remove_dd_max_r": 15.0, "remove_check_from": 60,
             "remove_check_every": 20},
}

# key: (lowest, highest, integer)
LIMIT_KEYS: dict[str, tuple[float, float, bool]] = {
    "risk_per_trade_pct": (0.01, 5.0, False),
    "max_open_risk_pct": (0.01, 20.0, False),
    "module_daily_loss_pct": (0.1, 50.0, False),
    "account_daily_loss_pct": (0.1, 50.0, False),
    "account_stop_pct": (1.0, 99.0, False),
    "max_lots": (0.01, 10.0, False),
    # (human decision 2026-12-24) the forward demo host: many modules on one account, none may stop another one
    "forward_risk_per_trade_pct": (0.01, 5.0, False),
    "forward_module_daily_loss_pct": (0.1, 50.0, False),
    "spread_guard_mult": (1.0, 20.0, False),
    "spread_guard_max_points": (1, 10000, True),
    "news_min_importance": (1, 3, True),
    "news_before_min": (0, 240, True),
    "news_after_min": (0, 240, True),
    # (human decision 2026-12-22) the major releases (news_major_codes) get a wider window; a chart whose calendar
    # could not be read for news_calendar_stale_min takes no new trade
    "news_major_before_min": (0, 240, True),
    "news_major_after_min": (0, 480, True),
    "news_calendar_stale_min": (10, 1440, True),
    "daily_close_hour": (0, 23, True),
    "daily_close_minute": (0, 59, True),
    "daily_open_hour": (0, 23, True),
    "daily_open_minute": (0, 59, True),
    "eod_flat_min": (0, 240, True),
    "no_entry_before_close_min": (0, 480, True),
    "open_quiet_min": (0, 240, True),
    "friday_flat_hour": (0, 23, True),
    "max_hold_min": (1, 1440, True),
    # (human decision 2026-12-23) modules with OVERNIGHT: yes keep a position over the weekday daily break (KIWAMI GOLD#
    # has no swap), at most this long; 0 = no module may hold overnight
    "overnight_max_hold_min": (0, 10080, True),
    # (human decision 2026-12-22) the live account only (live builds): halts that only a human lifts (Discord 再開)
    "live_account_stop_pct": (1.0, 99.0, False),
    "live_week_loss_pct": (0.1, 50.0, False),
    "live_month_loss_pct": (0.1, 80.0, False),
    "live_peak_dd_pct": (0.1, 90.0, False),
    # (human decision 2026-12-22) the live trial of each module: its first live_trial_trades live closes; a loss of
    # live_trial_loss_pct of the balance in them retires it
    "live_trial_trades": (1, 1000, True),
    "live_trial_loss_pct": (0.1, 50.0, False),
}
# (human decision 2026-12-24) no longer a rule: the live trial does not refuse a trade for its size any more. The yaml
# may keep the line, because a process started before that day refuses a file without it
RETIRED_KEYS = {"live_trial_max_risk_pct"}
# the one list-valued key: prefixes of MQL5 calendar event codes (fx_calendar.event_code) that are major releases
CODES_KEY = "news_major_codes"
# (human decision 2026-12-24) the only optional key, the same kind of list: releases that count whatever their
# importance, with the normal window (the FOMC minutes are only 2 in the calendar). Optional because a process started
# before that day refuses a key it does not know, and with it the live stop button: add it after ops was restarted
EXTRA_KEY = "news_extra_codes"
# exchange early closes on the server clock, "YYYY-MM-DD": "HH:MM" (2026-12-23): the EA is flat before them too
EARLY_KEY = "early_closes"
CODE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,60}$")


def _merge(d: dict, raw: dict, where: str) -> dict:
    out = {}
    for k, v in d.items():
        if isinstance(v, dict):
            sec = raw.get(k) or {}
            if not isinstance(sec, dict):
                raise ValueError(f"{where}.{k} must be a mapping")
            unknown = set(sec) - set(v)
            if unknown:
                raise ValueError(f"{where}.{k}: unknown keys {sorted(unknown)}")
            out[k] = {**v, **sec}
        else:
            out[k] = raw.get(k, v)
    unknown = set(raw) - set(d)
    if unknown:
        raise ValueError(f"{where}: unknown keys {sorted(unknown)}")
    return out


def load_gold_settings(cfg: dict | None = None, root: Path | None = None) -> dict:
    """The `gold:` section with defaults, checked. `cfg` = load_fx_settings() (read when not given)."""
    if cfg is None:
        from ..settings import load_fx_settings

        cfg = load_fx_settings(root)
    g = _merge(_DEFAULTS, cfg.get("gold") or {}, "gold")
    fb = g["forward_bridge"]
    if fb is not None:
        b = (cfg.get("bridges") or {}).get(fb)
        if b is None:
            raise ValueError(f"gold.forward_bridge {fb!r} is not one of the bridges")
        if b.get("role") != "ea_host":
            raise ValueError(f"gold.forward_bridge {fb!r} must be a bridge with role: ea_host")
    t = g["tester"]
    for k in ("deposit", "leverage", "delay_ms", "timeout_min", "min_free_mb", "min_ticks_per_day"):
        v = t[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0:
            raise ValueError(f"gold.tester.{k} must be a positive number, got {v!r}")
    if not 0 < float(t["fixed_lots"]) <= 10:
        raise ValueError("gold.tester.fixed_lots must be in (0, 10]")
    gt = g["gate"]
    if not 1 <= int(gt["max_grid"]) <= 8:
        raise ValueError("gold.gate.max_grid must be 1 .. 8 (human decision 2026-12-20)")
    if int(gt["min_positive_folds"]) > int(gt["wfo_folds"]):
        raise ValueError("gold.gate.min_positive_folds must be <= wfo_folds")
    if not 1 <= int(gt["recent_folds"]) <= int(gt["wfo_folds"]):
        raise ValueError("gold.gate.recent_folds must be 1 .. wfo_folds")
    if not 1 <= int(gt["slow_holdout_min_trades"]) <= int(gt["holdout_min_trades"]) or \
            int(gt["slow_old_min_trades"]) < 1:
        raise ValueError("gold.gate.slow_holdout_min_trades must be 1 .. holdout_min_trades, slow_old_min_trades >= 1")
    if gt["required"] is not None:
        from .gate import CHECK_NAMES

        bad = [k for k in gt["required"] if k not in CHECK_NAMES]
        if not isinstance(gt["required"], list) or bad:
            raise ValueError(f"gold.gate.required must be a list of {', '.join(CHECK_NAMES)} (unknown: {bad})")
    if not 30 <= int(g["holdout_days"]) <= 730:
        raise ValueError("gold.holdout_days must be 30 .. 730 (the holdout needs holdout_min_trades)")
    h = g["history"]
    if h["source"] not in ("xm", "dukascopy"):
        raise ValueError("gold.history.source must be xm or dukascopy")
    if h["source"] == "dukascopy":
        from datetime import date as _date

        if not h["xm_real_from"]:
            raise ValueError("gold.history.xm_real_from is required with source dukascopy (the first day of XM's "
                             "real ticks: `botterter fx gold probe`)")
        if _date.fromisoformat(str(h["from"])) >= _date.fromisoformat(str(h["xm_real_from"])):
            raise ValueError("gold.history.from must be before gold.history.xm_real_from")
        if str(h["custom_symbol"]) == str(g["symbol"]):
            raise ValueError("gold.history.custom_symbol must differ from gold.symbol")
        if not 0 <= float(h["spread_floor_points"]) <= 1000:
            raise ValueError("gold.history.spread_floor_points must be 0 .. 1000")
    lv = g["live"]
    if lv["terminal"] and fb is not None:
        ft = (cfg.get("bridges") or {}).get(fb, {}).get("terminal")
        if ft and Path(ft).resolve().parent == Path(lv["terminal"]).resolve().parent:
            raise ValueError("gold.live.terminal must not be the forward demo's terminal")
    if lv["terminal"] and Path(lv["terminal"]).resolve().parent == Path(t["terminal"] or "/nonexistent").resolve().parent:
        raise ValueError("gold.live.terminal must not be the tester's terminal")
    if not 1 <= float(lv["stale_min"]) <= 120:
        raise ValueError("gold.live.stale_min must be 1 .. 120")
    if not 0 < float(lv["same_trades_max"]) <= 1:
        raise ValueError("gold.live.same_trades_max must be in (0, 1]")
    if not 0 < float(lv["remove_dd_mult"]) <= 10 or not 0 < float(lv["remove_dd_max_r"]) <= 100:
        raise ValueError("gold.live.remove_dd_mult must be in (0, 10] and remove_dd_max_r in (0, 100]")
    if int(lv["remove_check_from"]) < 1 or int(lv["remove_check_every"]) < 1:
        raise ValueError("gold.live.remove_check_from and remove_check_every must be >= 1")
    if not 0 < float(g["forward"]["fdr_alpha"]) < 1:
        raise ValueError("gold.forward.fdr_alpha must be in (0, 1)")
    if not 0 <= float(g["forward"]["min_unseen_t"]) <= 5:
        raise ValueError("gold.forward.min_unseen_t must be 0 .. 5")
    if int(g["forward"]["early_remove_days"]) < 0:
        raise ValueError("gold.forward.early_remove_days must be >= 0 (0 = off)")
    g["server_time"] = check_rule(g["server_time"] or cfg.get("server_time", "ny_close"))
    return g


def limits_path(root: Path | None = None) -> Path:
    return (root or PROJECT_ROOT) / "config" / LIMITS_FILE


def _early_closes(raw) -> dict[str, str]:
    if not isinstance(raw, dict) or not raw:
        raise ValueError(f"{LIMITS_FILE}: {EARLY_KEY} must map days to closing times (\"2026-12-24\": \"20:00\")")
    out = {}
    for d, t in raw.items():
        try:
            day, hm = date.fromisoformat(str(d)), datetime.strptime(str(t), "%H:%M")
        except ValueError:
            raise ValueError(f"{LIMITS_FILE}: {EARLY_KEY} entry {d!r}: {t!r} is not \"YYYY-MM-DD\": \"HH:MM\"") from None
        if day.weekday() >= 5 or hm.hour < 2:
            raise ValueError(f"{LIMITS_FILE}: {EARLY_KEY} {d} {t}: a weekend, or before the day's open")
        out[day.isoformat()] = hm.strftime("%H:%M")
    return dict(sorted(out.items()))


def early_close_gap(limits: dict, today: date, ahead_days: int = 30) -> str | None:
    """Why the early-close table must be extended by a human, or None: no entry in the year of today + ahead_days."""
    y = (today + timedelta(days=ahead_days)).year
    if any(k.startswith(f"{y}-") for k in limits[EARLY_KEY]):
        return None
    return f"config/{LIMITS_FILE} {EARLY_KEY} has no day of {y}: positions would be held over that year's early closes"


def load_gold_limits(root: Path | None = None) -> dict:
    p = limits_path(root)
    if not p.exists():
        raise FileNotFoundError(f"{p} is missing: the GOLD lane's money rules must be set by a human")
    raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    keys = set(LIMIT_KEYS) | {CODES_KEY, EARLY_KEY}
    unknown, missing = set(raw) - keys - RETIRED_KEYS - {EXTRA_KEY}, keys - set(raw)
    if unknown or missing:
        raise ValueError(f"{LIMITS_FILE}: unknown keys {sorted(unknown)}, missing keys {sorted(missing)}")
    out: dict = {}
    for key in (CODES_KEY, EXTRA_KEY):
        codes = raw.get(key, [])
        if not isinstance(codes, list) or not all(isinstance(c, str) and CODE_RE.match(c) for c in codes):
            raise ValueError(f"{LIMITS_FILE}: {key} must be a list of calendar event codes (a-z, 0-9, -)")
        out[key] = list(codes)
    out[EARLY_KEY] = _early_closes(raw[EARLY_KEY])
    for k, (lo, hi, integer) in LIMIT_KEYS.items():
        v = raw[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
            raise ValueError(f"{LIMITS_FILE}: {k} must be a number in [{lo}, {hi}], got {v!r}")
        if integer and int(v) != v:
            raise ValueError(f"{LIMITS_FILE}: {k} must be a whole number, got {v!r}")
        out[k] = int(v) if integer else float(v)
    if out["daily_open_hour"] * 60 + out["daily_open_minute"] >= out["daily_close_hour"] * 60 + out["daily_close_minute"]:
        raise ValueError(f"{LIMITS_FILE}: the daily open must come before the daily close on the server clock")
    return out


def limits_hash(root: Path | None = None) -> str:
    return hashlib.sha256(limits_path(root).read_bytes()).hexdigest()[:12]


def render_limits_mqh(limits: dict, h: str) -> str:
    """GoldRiskLimits.mqh: the human-only values as #define, with the yaml's hash (written into every log)."""
    lines = ["// GENERATED by botterter (fx/gold/settings.py) from config/fx_gold_risk_limits.yaml: do not edit.",
             "#ifndef BOTTERTER_GOLD_RISK_LIMITS_MQH", "#define BOTTERTER_GOLD_RISK_LIMITS_MQH",
             f'#define BG_LIMITS_HASH "{h}"']
    for k, (_lo, _hi, integer) in LIMIT_KEYS.items():
        v = limits[k]
        lines.append(f"#define BG_{k.upper()} {int(v) if integer else repr(float(v))}")
    for key in (CODES_KEY, EXTRA_KEY):
        lines.append(f'#define BG_{key.upper()} "{",".join(limits.get(key) or [])}"')
    early = ",".join(f"{d.replace('-', '')}={t.replace(':', '')}" for d, t in limits[EARLY_KEY].items())
    lines.append(f'#define BG_{EARLY_KEY.upper()} "{early}"')
    lines += ["#endif", ""]
    return "\n".join(lines)


def common_files(g: dict) -> Path:
    """MetaQuotes' Common\\Files folder (FILE_COMMON in MQL5): the trade logs, the release file, the kill switch."""
    p = g["tester"].get("common_files")
    if p:
        return Path(p)
    return Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming"))) / "MetaQuotes" / "Terminal" / \
        "Common" / "Files"


@dataclass(frozen=True)
class GoldPaths:
    root: Path

    @property
    def state(self) -> Path:
        return self.root / "state" / "fx" / "gold"

    @property
    def runs(self) -> Path:            # raw tester output (holdout included): never shown to research agents
        return self.state / "runs"

    @property
    def registry(self) -> Path:
        return self.state / "registry.sqlite"

    @property
    def comments_db(self) -> Path:
        return self.state / "comments.sqlite"

    @property
    def manual(self) -> Path:
        return self.state / "manual"

    @property
    def live(self) -> Path:
        return self.state / "live"

    @property
    def research_lock(self) -> Path:   # held by the research wrapper during a gold run (the worker waits)
        return self.state / "research.lock"

    @property
    def worker_status(self) -> Path:
        return self.state / "worker_status.json"

    @property
    def tester_lock(self) -> Path:
        return self.state / "tester.lock"

    @property
    def reports(self) -> Path:
        return self.root / "reports" / "fx_gold"

    @property
    def strategies(self) -> Path:
        return self.root / "strategies" / "gold"

    @property
    def mql5(self) -> Path:
        return self.root / "mql5"


def paths(root: Path | None = None) -> GoldPaths:
    return GoldPaths(Path(root or PROJECT_ROOT))
