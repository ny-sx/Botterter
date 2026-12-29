"""Forward lane of the GOLD EA lane (human decision 2026-12-20): one host EA on a KIWAMI demo account.

The host (mql5/Experts/Botterter/Gold/GoldHost.mq5.tmpl) runs every module version that passed the gate, each pinned
to its file hash (state/fx/gold/modules/), at the parameters the gate chose before its holdout, with its own magic
number (78000 + its forward_slots id). A human attaches GoldHostFwd to a GOLD chart of the forward terminal once
(config gold.forward_bridge, role ea_host); the worker regenerates and recompiles it when the set of versions
changes. The running terminal does NOT reload it (found 2026-12-22): the worker's "host load" step compares the
build the EA last initialised (its line in MQL5/Logs) with the newest one; a build not loaded yet gets one restart of
the forward demo terminal (gold.forward.restart, human request 2026-12-22) once the host is flat (its status file; human
decision 2026-12-23: a position adopted after a restart loses its stop distance in the log, so R = 0), and 30 min
later it reports FAILED, which
the ops service posts on the GOLD channel, so the human attaches GoldHostFwd again.

Slots (human decision 2026-12-24: strong passes go into the forward at once, one after another): at most
gold.forward.max_modules versions that still have to show something (status forward / candidate; approved and live ones
keep running here without taking a slot). A strong pass that finds no free slot takes the one of the weakest version:
weak passes before standard ones, the worst forward result first (plan_host). A new version of a module enters beside
the old one; only the live account keeps one of the versions that make the same trades (same_trades).
Limits on this account (forward_* in config/fx_gold_risk_limits.yaml): a smaller risk per trade, a daily limit per
module and none for all of them together, so no module misses an entry because of another one.

Daily (first worker cycle of a server day), per version, on server days since it entered (since 2026-12-23, human
decision: the entry day too, with what closed after the entry; was: from the next complete day):
  - P&L from the account's deals (bridge POST /deals, read only) / the account balance at the day's start;
  - e(edge) = self_scaled_e of those daily returns; e(far below the backtest) = sequential test that its R per trade
    is below half the gate's out-of-sample R per trade (days with closes, scaled by the gate's R volatility);
  - real entry cost (fill vs the signal's mid, the host's trade log) / the tester's.
Live candidate (pre-registered, gold.forward; human decision 2026-12-22: the forward confirms the gate instead of
proving the edge again): the business days and closes of its evidence tier (tier_needs), cost <= max_cost_ratio x the
tester's, drawdown in R within the gate's out-of-sample maximum, e(far below the backtest) < confirm_e_short_max, its
own net in R > 0, and (since 2026-12-24, human decision) the closes and the R also on the trades a live trial on the
planned capital would take, with unseen_t (the holdout's and the forward's trades together) >= min_unseen_t, or >=
min_unseen_t_recent for a version without a clear edge in 2021-2023 (needed_t, 2026-12-27). For a version marked
SEEN: yes (human decision 2026-12-29: its idea came from looking at the demo's trades or gold's newest 90 days) the
holdout is no evidence: only its own forward trades count in unseen_t. Judged
when the days are there and then every look_every_days business days (look_due; human decision 2026-12-25, was every
morning), from late_from_days on every late_look_every_days (human decision 2026-12-28, with the longer max_days) -> one
`alarm` record (e(edge) and e-BH are still computed and stored, no longer part of the rule; the live trial
guards the rest: the first live_trial_trades live closes under a loss budget, config/fx_gold_risk_limits.yaml);
the ops service asks once on the GOLD approvals channel (本番に昇格 / 見送り, admins only; since 2026-12-22 an approval
goes live automatically: fx/gold/live.py; at most gold.live.max_modules at a time).
Removal: drawdown in R beyond remove_dd_mult x the gate's, e(far below) >= remove_e_short, while every slot is taken
its own net in R <= 0 after early_remove_days business days (human decision 2026-12-25; before, whether slots were
free or not), no candidacy after max_days (364 calendar days; 120, slow ones 180, before 2026-12-28), a human's
見送り, a human's replacement by a waiting version (replace_version), or a strong pass that takes its slot (plan_host)
-> `removed`; the next host build drops it.
A slow pass (15 .. 49 holdout trades, old_years.py) has days, closes and limits of its own: gold.forward.slow.

Live: since 2026-12-22 (human decision) the worker builds the approved versions into the live terminal itself
(fx/gold/live.py). Python never sends an order to the real account.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

import numpy as np
import pandas as pd

from ...discovery.estats import batch_evidence, e_bh, self_scaled_e
from ..servertime import utc_to_server_ms
from . import old_years, short
from .excluded import excluded_positions, without
from .gate import GoldRefused, evaluate, job_results, research_ideas, research_lock_held, research_session
from .mql import FRAMEWORK_FILES, Module, framework_hash, load_pinned
from .registry import GoldRegistry
from .settings import MAGIC_BASE, MAGIC_MAX, common_files, limits_hash, load_gold_limits, paths, render_limits_mqh
from .summaries import summary_line
from .tester import (LOG_DIR, CompileError, Launcher, Tester, TesterUnavailable, _copy_checked, _write_checked,
                     compile_expert, read_text_any, read_trades, weekdays)

log = logging.getLogger(__name__)
FWD_EXPERT = "GoldHostFwd"
# live versions keep running on the demo too, and so do those on the bench (renewal.py)
ACTIVE = ("forward", "candidate", "approved", "live", "bench", "bench ready")
IN_A_SLOT = ("forward", "candidate")                    # they take one of the max_modules slots
OUT_ENTRIES = (1, 2, 3)          # DEAL_ENTRY_OUT, _INOUT, _OUT_BY
# what the framework builds: a live build may trade a real account, a forward build has the forward demo's limits, a
# rehearsal (rehearse.py) is a live build for a demo account
HOST_DEFINES = {"live": "#define BOTTERTER_GOLD_LIVE", "forward": "#define BOTTERTER_GOLD_FORWARD",
                "rehearse": "#define BOTTERTER_GOLD_LIVE\n#define BOTTERTER_GOLD_REHEARSE"}


# ------------------------------------------------------------------ host generation
def host_class(m: Module) -> str:
    return f"{m.class_name}_{m.version}"


def host_module_text(m: Module) -> str:
    """The module with its class renamed per version (two versions of one module can share a host)."""
    return re.sub(rf"\b{re.escape(m.class_name)}\b", host_class(m), m.text)


def host_module_file(m: Module) -> str:
    return f"host_{m.name}_{m.version}.mqh"


def _fmt(v: float) -> str:
    return repr(float(v))


def host_template(root: Path | None = None) -> Path:
    return paths(root).mql5 / "Experts" / "Botterter" / "Gold" / "GoldHost.mq5.tmpl"


def build_hash(entries: list[dict], root: Path | None = None) -> str:
    """What a host is made of; a build with another hash replaces it."""
    h = hashlib.sha256((framework_hash(root) + limits_hash(root)).encode() + host_template(root).read_bytes())
    for e in sorted(entries, key=lambda e: e["magic"]):
        h.update(json.dumps([e["name"], e["version"], e["magic"], e["params"]], sort_keys=True).encode())
    return h.hexdigest()[:12]


def render_host(entries: list[dict], build_id: str, kind: str, root: Path | None = None) -> str:
    """entries: {name, version, magic, params, module: Module}. kind: one of HOST_DEFINES."""
    tmpl = host_template(root).read_text(encoding="utf-8")
    incs, adds = [], []
    for e in sorted(entries, key=lambda e: e["magic"]):
        m: Module = e["module"]
        if not MAGIC_BASE < int(e["magic"]) <= MAGIC_MAX:
            raise ValueError(f"magic {e['magic']} outside {MAGIC_BASE + 1} .. {MAGIC_MAX}")
        incs.append(f"#include <Botterter/Gold/Modules/{host_module_file(m)}>")
        sets = "".join(f'      if(!s.SetParam("{k}", {_fmt(v)}))\n'
                       "         { delete s; return INIT_PARAMETERS_INCORRECT; }\n"
                       for k, v in sorted(e["params"].items()))
        adds.append(f"     {{\n      {host_class(m)} *s = new {host_class(m)}();\n{sets}"
                    f'      if(!g_fw.Add(s, "{m.name}", "{m.version}", {m.tf_enum}, {int(e["magic"])}, '
                    f'{"true" if m.overnight else "false"}))\n'
                    "         return INIT_FAILED;\n     }")
    note = ", ".join(f"{e['name']} v{e['version']} #{e['magic']}" for e in sorted(entries, key=lambda e: e["magic"]))
    return (tmpl.replace("{{BUILD_ID}}", build_id).replace("{{BUILD_NOTE}}", note or "no modules")
            .replace("{{KIND}}", kind)
            .replace("{{HOST_DEFINE}}", HOST_DEFINES[kind])
            .replace("{{INCLUDES}}", "\n".join(incs)).replace("{{BUILD_HASH}}", build_hash(entries, root))
            .replace("{{ADD_MODULES}}", "\n".join(adds)))


def install_host_sources(entries: list[dict], mql5_dir: Path, root: Path | None = None,
                         limits: tuple[dict, str] | None = None) -> None:
    """limits: (values, hash) in place of the yaml's (a rehearsal that tries out a halt)."""
    src = paths(root).mql5 / "Include" / "Botterter" / "Gold"
    dst = Path(mql5_dir) / "Include" / "Botterter" / "Gold"
    for f in FRAMEWORK_FILES:
        _copy_checked(src / f, dst / f)
    _write_checked(render_limits_mqh(*(limits or (load_gold_limits(root), limits_hash(root)))),
                   dst / "GoldRiskLimits.mqh")
    for e in entries:
        _write_checked(host_module_text(e["module"]), dst / "Modules" / host_module_file(e["module"]))


def forward_terminal(cfg: dict, g: dict) -> Path | None:
    fb = g.get("forward_bridge")
    if not fb:
        return None
    t = (cfg.get("bridges") or {}).get(fb, {}).get("terminal")
    return Path(t).parent if t else None


def _gate_summary(reg: GoldRegistry, name: str, version: str) -> dict:
    """The gate's figures of a version, with its later grading (grade_passes) on top."""
    r = reg.gate_result(name, version)
    if r is None:
        return {}
    graded = next((json.loads(e["detail_json"] or "{}") for e in reversed(reg.forward_events(name, version))
                   if e["event"] == GRADED), {})
    return {**json.loads(r["summary_json"] or "{}"), **{k: graded[k] for k in GRADE_KEYS if k in graded}}


# ------------------------------------------------------------------ the evidence of a pass (human decision 2026-12-24)
GRADED = "regraded"                              # forward_events: does not change a version's status
GRADE_KEYS = ("dsr", "n_eff", "unseen", "seen")  # what a grading replaces in, or adds to, the gate's summary
LIVE_RULE = "min_lot"                            # what live_risk calls taken; another name = graded again
TRIALS = "gates+ideas"                           # what the DSR counts as tried; another name = graded again


def live_risk(trades: pd.DataFrame, balance: float, lim: dict) -> pd.DataFrame:
    """The trades with a known risk, and what each would be on a live account of this balance, with the EA's lots
    (Risk.mqh): live_risk (% of the balance lost at the stop) and live_traded. (human decision 2026-12-24) The capital
    refuses no entry any more: one too large for its risk per trade goes in with the minimum lot, in the live trial too.
    Only what the gate does not trade either is left out (0.01 lots x a conviction below 0.5)."""
    t = trades[(pd.to_numeric(trades["risk_money"], errors="coerce") > 0) & (trades["lots"] > 0)].copy() \
        if len(trades) else trades.copy()
    if not len(t) or balance <= 0:
        return t.iloc[:0].assign(live_risk=[], live_traded=[])
    per_lot = (t["risk_money"] / t["lots"]).to_numpy(dtype=float)
    conviction = t["conviction"].to_numpy(dtype=float)
    want = balance * lim["risk_per_trade_pct"] / 100 * conviction / per_lot
    lots = np.maximum(np.floor(np.minimum(want, lim["max_lots"]) * 100 + 1e-9) / 100, 0.01)
    t["live_risk"] = lots * per_lot / balance * 100
    t["live_traded"] = (want >= 0.005) | (conviction >= 0.5)
    return t


def _taken(trades: pd.DataFrame, g: dict, lim: dict) -> tuple[int, float]:
    """(number, net R) of the trades a live account with the planned capital (gold.tester.deposit) would take."""
    t = live_risk(trades, float(g["tester"]["deposit"]), lim)
    r = t.loc[t["live_traded"].astype(bool), "r"].fillna(0.0) if len(t) else pd.Series(dtype=float)
    return int(len(r)), float(r.sum())


def unseen_t(unseen: dict | None, n: int, r: float, sd_r: float | None) -> float | None:
    """How strong the trades are that no research run saw: the gate's holdout plus the forward demo, their net R / (the
    gate's SD of R x sqrt(number of trades)). None = not known (no grading yet, no trades). A version marked SEEN: yes is
    graded with n 0 and r 0 for the holdout: None, so no candidacy, until it has forward trades of its own."""
    if not unseen or not sd_r or sd_r <= 0 or int(unseen["n"]) + n <= 0:
        return None
    return (float(unseen["r"]) + r) / (float(sd_r) * (int(unseen["n"]) + n) ** 0.5)


def needed_t(old: dict | None, fw: dict) -> float:
    """The unseen_t a version needs for a candidacy. (2026-12-27) One look at 2021-2023, which no research run sees
    (old_years.py): with t >= old_years_min_t there its edge is older than the market it was chosen on and min_unseen_t
    is enough; else, and while those years are not measured, it is min_unseen_t_recent."""
    proven = bool(old) and "hidden" in old and float(old["hidden"]["t"]) >= float(fw["old_years_min_t"])
    return float(fw["min_unseen_t" if proven else "min_unseen_t_recent"])


def grade_passes(g: dict, root: Path | None = None) -> list[str]:
    """Worker step, once per gate pass: its recorded tester logs go through the gate's evaluation again with what the
    whole lane has tried counted (its evidence tier follows): the gate's grid points and, since 2026-12-25 (human
    decision), the research ideas. Its holdout trades that the live account would take are added up for unseen_t; none for
    a version whose pinned file says SEEN: yes (human decision 2026-12-29), read again at every grading. A
    `regraded` record; gate_results stays as it was and no tester runs. The holdout's figures stay in state/ (research
    runs read reports/ and the wiki).

    When something else counts as tried (TRIALS) or the live account begins to take other trades (LIVE_RULE), a version
    is graded once more. For LIVE_RULE alone the DSR and the tier stay: what the lane has tried since says nothing
    about this version."""
    if research_lock_held(root):
        return ["a gold research run is going on: the grading waits"]
    out: list[str] = []
    lim, tester = load_gold_limits(root), None
    with GoldRegistry(root=root) as reg:
        for r in reg.gate_results(passed=True):
            name, version = r["name"], r["version"]
            before = next((json.loads(e["detail_json"] or "{}") for e in reversed(reg.forward_events(name, version))
                           if e["event"] == GRADED), {})
            counted = before.get("trials") == TRIALS
            if reg.status(name, version) not in (*ACTIVE, "waiting") or \
                    (counted and before.get("live_rule") == LIVE_RULE):
                continue
            try:
                old = json.loads(r["summary_json"] or "{}")
                m = load_pinned(name, version, root)
                tester = tester or Tester({}, g, root)
                gg = {**g, "tester": {**g["tester"], "deposit": old["deposit"]}}      # as its gate ran
                results = job_results(reg.job(int(r["job_id"])), m, gg, tester)
                from_d, to_d = (date.fromisoformat(x) for x in old["window"])
                h_start = date.fromisoformat(old["holdout_start"])
                _ok, _checks, new = evaluate(results, m.grid(), gg, reg.lane_trials(name, version), from_d, to_d,
                                             h_start, n_ideas=research_ideas(reg, root))
                if new.get("params") != old["params"]:
                    raise ValueError(f"the logs now choose {new.get('params')}, the gate chose {old['params']}")
                t = results[new["chosen"]].trades
                n, net_r = (0, 0.0) if m.seen else _taken(t[t["close_time"] >= pd.Timestamp(h_start)], g, lim)
            except Exception as e:  # noqa: BLE001 - one version must not stop the others; ungraded = no candidacy
                log.exception("gold grading of %s v%s failed", name, version)
                out.append(f"FAILED {name} v{version}: not graded: {e!r}")
                continue
            was = {**old, **before}                  # the evidence until now: the gate's, or the last grading's
            dsr = {k: before[k] for k in ("dsr", "n_eff", "n_ideas", "was")} if counted else {
                **{k: new[k] for k in ("dsr", "n_eff", "n_ideas")},
                "was": {"dsr": was.get("dsr"), "n_eff": was.get("n_eff"), "tier": evidence_tier(was, g["forward"])}}
            d = {**dsr, "unseen": {"n": n, "r": net_r}, "live_rule": LIVE_RULE, "trials": TRIALS,
                 **({"seen": True} if m.seen else {})}
            d["tier"] = evidence_tier({**old, **d}, g["forward"])
            reg.forward_event(name, version, GRADED, d)
            out.append(f"{name} v{version}: {d['was']['tier']} -> {d['tier']} (DSR {d['dsr']:.2f}, N {d['n_eff']})")
    return out


TIER_JA = {"strong": "強い合格", "standard": "標準", "weak": "弱い合格"}
SEEN_JA = "見て生まれた案"                       # the header's SEEN: yes, in the texts


def tier_text(tier: str | None, slow: bool = False) -> str:
    return TIER_JA[tier or "standard"] + ("・取引が少ない戦略" if slow else "")


def evidence_tier(summ: dict, fw: dict) -> str:
    """'strong' | 'standard' | 'weak' from the gate's walk-forward figures (human decision 2026-12-23): the recent-
    weighted gate passes modules whose whole out of sample lost (gold_lowvol_fade -12.7 R, DSR 0.01), and the forward
    confirmation (positive R after 30 closes) lets ~half of the modules without an edge through, so the weak ones run
    longer and the strong ones reach a live trial sooner. A summary without the figures is 'standard'."""
    net, r, dsr, folds = (summ.get(k) for k in ("oos_net", "oos_r", "dsr", "positive_folds"))
    if net is None or r is None or dsr is None:
        return "standard"
    if net <= 0 or r <= 0 or dsr < float(fw.get("weak_max_dsr", 0.2)):
        return "weak"
    if dsr >= float(fw.get("strong_min_dsr", 0.5)) and (folds or 0) >= int(fw.get("strong_min_folds", 4)):
        return "strong"
    return "standard"


def rules_for(slow: bool, fw: dict) -> dict:
    """gold.forward as it holds for a version. (human decision 2026-12-25) A slow pass (the gate's `slow`: 15 .. 49
    holdout trades) makes the usual closes too slowly: what gold.forward.slow holds takes their place."""
    return {**fw, **fw["slow"]} if slow else fw


def tier_needs(tier: str | None, fw: dict) -> tuple[int, int]:
    """(business days, closes) a version of this tier needs before it can be a live candidate; fw: rules_for."""
    if tier in ("strong", "weak"):
        return int(fw.get(f"{tier}_min_days", fw["min_days"])), int(fw.get(f"{tier}_min_trades", fw["min_trades"]))
    return int(fw["min_days"]), int(fw["min_trades"])


def look_days(tier: str | None, fw: dict, days: int) -> tuple[int | None, int]:
    """(the newest look day of a tier up to business day `days`, None before the first; the one after it); fw: rules_for.
    With the days of the tier, then every look_every_days up to late_from_days, from the last of those every
    late_look_every_days: weak 40, 50, 60, 70, 80, 100, 120 ... (human decision 2026-12-28: up to 52 weeks on the demo;
    rarer looks, because each one is another chance for a module without an edge)."""
    need, every, late = tier_needs(tier, fw)[0], int(fw["look_every_days"]), int(fw["late_look_every_days"])
    if days < need:
        return None, need
    turn = need + max(int(fw["late_from_days"]) - need, 0) // every * every      # the last look of the first series
    start, step = (need, every) if days < turn else (turn, late)
    look = start + (days - start) // step * step
    return look, look + step


def next_look(last: int | None, tier: str | None, fw: dict) -> int:
    """The business day of the next look of a forward version; last: the day of the last one judged; fw: rules_for."""
    return look_days(tier, fw, last or 0)[1]


def look_due(row: dict, fw: dict) -> int | None:
    """The business day of the look at which a forward version is judged now, None between two looks; fw: rules_for.
    (human decision 2026-12-25) Only on the days of look_days: judged every morning, a module without an edge got a new
    chance each day. row["look_day"] is the last one judged, so a look that fell on a day without an evaluation is made
    up for, and a version whose tier changes (grade_passes) neither waits longer nor gets an extra look. Not graded yet: the look waits."""
    tier, days = row.get("tier"), row["days"]
    if days < next_look(row.get("look_day"), tier, fw) or row.get("unseen_t") is None:
        return None
    return look_days(tier, fw, days)[0]


TIERS = ("strong", "standard", "weak")          # the order in which waiting versions enter


def _priority(summ: dict, fw: dict) -> tuple:
    return TIERS.index(evidence_tier(summ, fw)), -float(summ.get("dsr") or 0.0), -float(summ.get("oos_r") or 0.0)


def last_rows(root: Path | None = None) -> dict[tuple[str, str], dict]:
    """What the last daily evaluation wrote per version (state/fx/gold/forward_state.json)."""
    try:
        rows = json.loads(forward_state_path(root).read_text(encoding="utf-8")).get("rows") or []
    except (OSError, ValueError):
        return {}
    return {(r["name"], r["version"]): r for r in rows}


def forward_r(root: Path | None = None) -> dict[tuple[str, str], float]:
    """The forward's own net in R per version, from the last daily evaluation."""
    return {k: float(r.get("r") or 0.0) for k, r in last_rows(root).items()}


def plan_host(reg: GoldRegistry, g: dict, root: Path | None = None
              ) -> tuple[list[dict], list[tuple[str, str]], dict[tuple[str, str], tuple[str, str]]]:
    """(the versions the forward host should run, the versions that enter now, the versions that leave for one of
    those: {leaving: entering}). Waiting versions enter while there is room: first the ones a human put in the place of
    a removed version (replace_version), then the strongest gate evidence (evidence_tier, then DSR, then out-of-sample
    R; human decision 2026-12-23; before, in the order they passed).

    (human decision 2026-12-24) Without room a strong pass takes the slot of the weakest version instead of waiting:
    weak passes before standard ones, the lowest forward R (the last daily evaluation) first. Never a strong one, and
    never one a human is asked about (candidate)."""
    fw = g["forward"]
    passed = [r for r in reg.gate_results(passed=True)]
    seen, active, waiting = set(), [], []
    for r in passed:
        key = (r["name"], r["version"])
        if key in seen:
            continue
        seen.add(key)
        st = reg.status(*key)
        if st in ACTIVE:
            active.append(key)
        elif st == "waiting":
            waiting.append(key)
    status = {k: reg.status(*k) for k in active}
    room = max(int(fw["max_modules"]) - sum(st in IN_A_SLOT for st in status.values()), 0)
    chosen = {json.loads(e["detail_json"] or "{}").get("replaced_by")
              for e in reg.forward_events() if e["event"] == "removed"}
    rank = {k: _priority(_gate_summary(reg, *k), fw) for k in active + waiting}
    waiting.sort(key=lambda k: ("@".join(k) not in chosen, *rank[k]))  # stable: equal ones keep their order
    entering, late = waiting[:room], [k for k in waiting[room:] if rank[k][0] == TIERS.index("strong")]
    r_now = forward_r(root)
    weaker = sorted((k for k in active if status[k] == "forward" and rank[k][0] > TIERS.index("strong")),
                    key=lambda k: (-rank[k][0], r_now.get(k, 0.0), [-x for x in rank[k][1:]]))
    leaving = dict(zip(weaker, late))
    entering += leaving.values()
    entries = []
    for name, version in [k for k in active if k not in leaving] + entering:
        m = load_pinned(name, version, root)
        summ = _gate_summary(reg, name, version)
        params = summ.get("params") or m.defaults()
        magic = reg.slot(name, version) if (name, version) in entering else _magic_of(reg, name, version)
        entries.append({"name": name, "version": version, "module": m, "params": params, "magic": magic})
    return entries, entering, leaving


def _magic_of(reg: GoldRegistry, name: str, version: str) -> int:
    for magic, nv in reg.slots().items():
        if nv == (name, version):
            return magic
    return reg.slot(name, version)


def replace_version(spec: str, root: Path | None = None) -> str:
    """A human's decision to run a waiting version instead of one in the forward host. spec: "<old>:<new>", module names
    (<module>@<version> when a name has several). `old` gets its `removed` record, and the next host build gives `new`
    the first free slot. For a human who wants `old` out: without it an improved version runs beside the old one
    (human decision 2026-12-24)."""
    sides = [x.strip().partition("@") for x in spec.split(":")]
    if len(sides) != 2 or not all(name for name, _, _ in sides):
        raise GoldRefused(f"<old module>:<new module> is needed, got {spec!r}")
    if research_lock_held(root):
        raise GoldRefused("a gold research run is going on and its end would remove the record: try again after it")
    with GoldRegistry(root=root) as reg:
        found = []
        for (name, _, ver), want in zip(sides, ("forward", "waiting")):
            have = {r["version"]: reg.status(name, r["version"]) for r in reg.gate_results(passed=True)
                    if r["name"] == name and ver in ("", r["version"])}
            hit = [v for v, st in have.items() if st == want]
            if len(hit) != 1:
                raise GoldRefused(f"{name}: exactly one version with the status `{want}` is needed, found " + (
                    ", ".join(f"v{v} {st}" for v, st in have.items()) or "none that passed the gate"))
            found.append((name, hit[0]))
        old, new = found
        reg.forward_event(*old, "removed", {"why": f"人間の判断で `{new[0]}` v{new[1]} に入れ替えます",
                                            "replaced_by": "@".join(new)})
    return (f"{old[0]} v{old[1]} is out of the forward host and {new[0]} v{new[1]} takes the next free slot: the next "
            "worker run builds the host, and the EA loads it once the demo account is flat (at most 6 h later)")


def host_state_path(root: Path | None = None) -> Path:
    return paths(root).state / "host_fwd.json"


def update_host(cfg: dict, g: dict, root: Path | None = None, launcher: Launcher | None = None) -> str:
    """Regenerate and recompile the forward host when its set of versions changed. Records `entered` for the
    versions that joined, once their build compiled."""
    term = forward_terminal(cfg, g)
    if term is None:
        return "no gold.forward_bridge configured"
    if research_lock_held(root):
        return "a gold research run is going on: the host waits"
    with GoldRegistry(root=root) as reg:
        entries, entering, leaving = plan_host(reg, g, root)
        of_now, new_of_now = short.host_entries(reg, root)      # the short lane: its own slots beside the others
        entries += of_now
        bh = build_hash(entries, root)
        sp = host_state_path(root)
        prev = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
        if prev.get("build_hash") == bh and not entering and not new_of_now:
            return f"host up to date ({len(entries)} modules, build {bh})"
        if not (term / "terminal64.exe").exists() and not (term / "MQL5").exists():
            return f"the forward terminal is not installed ({term})"
        build_id = f"fwd-{bh}"
        text = render_host(entries, build_id, "forward", root)
        mql5 = term / "MQL5"
        install_host_sources(entries, mql5, root)
        gfwd = {"tester": {"metaeditor": str(term / "MetaEditor64.exe")}}
        launcher = launcher or Launcher()
        try:
            compile_expert(text, FWD_EXPERT, {**g, **gfwd, "tester": {**g["tester"], **gfwd["tester"],
                                                                      "terminal": str(term / "terminal64.exe")}},
                           launcher, bh)
        except CompileError as e:
            return "FAILED the forward host does not compile (the old build keeps running): " + "; ".join(e.errors[:5])
        except TesterUnavailable as e:
            return f"FAILED the forward host was not compiled (the old build keeps running, tried again every run): {e}"
        r_now = forward_r(root)
        for old, new in leaving.items():
            tier = TIER_JA[evidence_tier(_gate_summary(reg, *old), g["forward"])]
            reg.forward_event(*old, "removed", {
                "why": f"枠がいっぱいなので、強い合格の `{new[0]}` v{new[1]} に譲ります（{tier}、フォワードの損益 "
                       f"{r_now.get(old, 0.0):+.1f}R）", "displaced_by": "@".join(new)})
        for e in entries:
            if (e["name"], e["version"]) in entering:
                reg.forward_event(e["name"], e["version"], "entered", {
                    "magic": e["magic"], "params": e["params"], "build": build_id,
                    "tier": evidence_tier(_gate_summary(reg, e["name"], e["version"]), g["forward"])})
        short.entered(reg, new_of_now, build_id)
        now = time.time()
        # a build that replaces one the EA has not loaded yet keeps its place in the wait for a flat host
        got = loaded_host(term)
        since = now if not prev or (got and got["build_id"] == prev.get("build_id")) \
            else float(prev.get("waiting_since") or prev.get("ts") or now)
        sp.parent.mkdir(parents=True, exist_ok=True)
        sp.write_text(json.dumps({"build_hash": bh, "build_id": build_id, "ts": now, "waiting_since": since,
                                  "modules": [{k: e[k] for k in ("name", "version", "magic", "params")}
                                              for e in entries]}, indent=1), encoding="utf-8")
        return f"host {build_id} compiled with {len(entries)} modules" + (
            f" ({len(entering) + len(new_of_now)} entered)" if entering or new_of_now else "") + (
            f", {len(leaving)} left for a stronger one" if leaving else "")


# ------------------------------------------------------------------ is the new build running? (2026-12-22)
# A build compiled by botterter's own MetaEditor call is NOT reloaded by the running terminal (found 2026-12-22: the
# chart kept the 0-module build for 11 h until the human attached GoldHostFwd again). The host prints one line per
# OnInit into the terminal's MQL5/Logs/<yyyymmdd>.log; the worker compares its newest build id with host_fwd.json.
HOST_LINE = re.compile(r"botterter gold: (\d+) module\(s\), run (fwd-[0-9a-f]+)")
HOST_LOAD_GRACE_S = 30 * 60


def loaded_host(term: Path, max_files: int = 14) -> dict | None:
    """The newest host build the forward terminal initialised: {build_id, modules, file}, or None."""
    files = sorted((term / "MQL5" / "Logs").glob("*.log"), key=lambda f: f.name, reverse=True)[:max_files]
    for f in files:
        try:
            text = read_text_any(f)
        except OSError:
            continue
        found = list(HOST_LINE.finditer(text))
        if found:
            m = found[-1]
            return {"build_id": m.group(2), "modules": int(m.group(1)), "file": f.name}
    return None


FLAT_WAIT_MAX_S = 6 * 3600       # a host that never gets flat is restarted anyway this long after the first build
                                 # it has not loaded


def forward_positions(g: dict, now_s: float | None = None) -> int | None:
    """Open positions of the forward host from its status file (kind=forward), None when it has none or it is stale
    (an older build that writes none, or a terminal that is down)."""
    from .live import read_statuses, status_age_min       # live.py imports this module

    rows = read_statuses(g, "forward")
    if not rows:
        return None
    age = status_age_min(rows[0], now_s)
    if age is None or age > float((g.get("live") or {}).get("stale_min", 5)):
        return None
    try:
        return int(rows[0].get("positions") or 0)
    except ValueError:
        return None


def demo_read_to(g: dict, now_s: float | None = None) -> date | None:
    """The server day of the forward host's last price while it runs and is connected: up to there its log holds every
    close. None: it is down, and closes of that time are still to be logged."""
    from .live import read_statuses, status_age_min       # live.py imports this module

    rows = read_statuses(g, "forward")
    age = status_age_min(rows[0], now_s) if rows else None
    if age is None or age > float(g["live"]["stale_min"]) or rows[0].get("connected") != "1":
        return None
    try:
        return datetime.fromtimestamp(int(rows[0]["server_time"]), tz=timezone.utc).date()
    except (KeyError, ValueError):
        return None


def _restart_forward(term: Path) -> str:
    from .live import restart_terminal       # live.py imports this module

    return restart_terminal(term, label="forward")


def check_host_loaded(cfg: dict, g: dict, root: Path | None = None, now_s: float | None = None,
                      restarter: Callable[[Path], str] | None = None) -> str:
    """One worker line: the forward EA runs the newest build, waits for it, or FAILED (the ops service posts that
    on the GOLD channel) with what the human has to do.

    gold.forward.restart (human request 2026-12-22): a build the EA has not loaded yet gets one restart of the
    forward demo terminal (closed like its close button, started again portable; its chart comes back with the new
    .ex5 and the host adopts open positions). The grace then counts from the restart; FAILED only after that.
    Since 2026-12-23 (human decision) the restart waits until the host is flat (an adopted position is logged
    without its stop distance), at most FLAT_WAIT_MAX_S after the build; no FAILED while it waits."""
    term = forward_terminal(cfg, g)
    if term is None:
        return "no gold.forward_bridge configured"
    sp = host_state_path(root)
    if not sp.exists():
        return "no host build yet"
    st = json.loads(sp.read_text(encoding="utf-8"))
    want, n = str(st.get("build_id")), len(st.get("modules", []))
    got = loaded_host(term)
    if got and got["build_id"] == want:
        return f"the forward EA runs {want} ({got['modules']} modules)"
    now = now_s if now_s is not None else time.time()
    if (g.get("forward") or {}).get("restart") and "restarted" not in st and not research_session() \
            and (term / "terminal64.exe").exists():
        held = forward_positions(g, now)
        since = float(st.get("waiting_since") or st.get("ts", 0))
        if held and now - since < FLAT_WAIT_MAX_S:
            return (f"waiting until the forward host is flat ({held} position(s)) to restart it for {want} "
                    f"(waiting for {(now - since) / 60:.0f} min)")
        try:
            msg = (restarter or _restart_forward)(term)
        except Exception as e:  # noqa: BLE001 - the build stands; the FAILED line below follows after the grace
            msg = f"FAILED the forward terminal was not restarted: {e!r}"
        st["restarted"] = now
        st["restart_result"] = msg
        sp.write_text(json.dumps(st, indent=1), encoding="utf-8")
        return f"the forward EA did not run {want} yet: {msg}"
    since = max(float(st.get("ts", 0)), float(st.get("restarted") or 0))
    age = now - since
    what = "restarted" if st.get("restarted") else "built"
    if age < HOST_LOAD_GRACE_S:
        return f"waiting for the forward EA to load {want} ({what} {age / 60:.0f} min ago)"
    runs = f"{got['build_id']} ({got['modules']} modules)" if got else "no botterter build"
    return (f"FAILED the forward EA still runs {runs}, not {want} ({n} modules, {what} {age / 3600:.1f} h ago"
            + (f"; restart: {st.get('restart_result')}" if st.get("restarted") else "")
            + f"): in the terminal {term.name} remove "
            "GoldHostFwd from its GOLD# chart and attach it again (Navigator > Expert Advisors > Botterter > Gold)")


# ------------------------------------------------------------------ evaluation
def server_date(utc_s: float, rule: str) -> date:
    ms = int(utc_to_server_ms(np.array([int(utc_s * 1000)], dtype="int64"), rule)[0])
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date()


def deals_frame(deals: list[dict]) -> pd.DataFrame:
    cols = ["ticket", "position_id", "time", "entry", "magic", "profit", "commission", "swap", "fee", "volume", "price"]
    d = pd.DataFrame(deals or [], columns=cols)
    if d.empty:
        d["net"], d["day"] = pd.Series(dtype=float), pd.Series(dtype="datetime64[ns]")
        return d
    for c in ("profit", "commission", "swap", "fee"):
        d[c] = pd.to_numeric(d[c], errors="coerce").fillna(0.0)
    d["net"] = d["profit"] + d["commission"] + d["swap"] + d["fee"]
    d["day"] = pd.to_datetime(d["time"].astype("int64"), unit="s").dt.normalize()   # server clock
    d["magic"] = d["magic"].astype("int64")
    return d


def fetch_deals(bridge, from_day: date, to_day: date, chunk_days: int = 30) -> list[dict]:
    """Every deal of the forward account that belongs to a GOLD-lane magic number, [from_day, to_day] in server days.
    (2026-12-25) A close by hand (phone, web) has the magic 0: it is the module's that opened the position, as in the EA
    (Framework.mqh, Opener)."""
    out, d = [], from_day
    while d <= to_day:
        e = min(d + timedelta(days=chunk_days - 1), to_day)
        f_s = int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp())
        t_s = int(datetime(e.year, e.month, e.day, tzinfo=timezone.utc).timestamp()) + 86399
        out += bridge.deals(f_s, t_s)
        d = e + timedelta(days=1)
    opener = {x["position_id"]: x["magic"] for x in out if x["entry"] not in OUT_ENTRIES}
    out = [x if x["magic"] else {**x, "magic": opener.get(x["position_id"], 0)} for x in out]
    return [x for x in out if MAGIC_BASE < int(x["magic"]) <= MAGIC_MAX]


def host_trades(g: dict, prefix: str = "fwd-") -> pd.DataFrame:
    """The host EAs' own trade logs (Common\\Files\\botterter_gold\\host_<login>.csv), the builds whose id starts with
    prefix (fwd- forward, live- live). A log is empty while its account has no trade yet: the EA's first start there
    writes the header, which reaches the disk with the first trade or when the EA ends."""
    d = common_files(g) / LOG_DIR
    logs = [p for p in sorted(d.glob("host_*.csv")) if p.stat().st_size] if d.exists() else []
    frames = [f for f in map(read_trades, logs) if len(f)]
    if not frames:
        return pd.DataFrame()
    t = pd.concat(frames, ignore_index=True)
    return t[t["run_id"].astype(str).str.startswith(prefix)]


SKIP_SHARED = ("open_risk", "account_loss")     # skips caused by the other modules on the shared account


def host_skips(g: dict, prefix: str = "fwd-") -> pd.DataFrame:
    """Skipped entry signals the host EAs logged per module (Common\\Files\\botterter_gold\\skips_<login>.csv, since
    2026-12-23), the builds whose id starts with prefix: run_id, module, version, magic, time (server clock), reason."""
    d = common_files(g) / LOG_DIR
    frames = []
    for p in sorted(d.glob("skips_*.csv")) if d.exists() else []:
        try:
            f = pd.read_csv(p, keep_default_na=False, na_values=[""])
        except (OSError, ValueError, pd.errors.ParserError):
            continue
        if len(f) and {"run_id", "magic", "time", "reason"} <= set(f.columns):
            frames.append(f)
    if not frames:
        return pd.DataFrame(columns=["run_id", "module", "version", "magic", "time", "reason"])
    t = pd.concat(frames, ignore_index=True)
    t["time"] = pd.to_datetime(t["time"], format="%Y.%m.%d %H:%M:%S", errors="coerce")
    t["magic"] = pd.to_numeric(t["magic"], errors="coerce").fillna(0).astype("int64")
    return t[t["run_id"].astype(str).str.startswith(prefix)]


SAME_TRADE = np.timedelta64(15, "m")   # two entries on the same side at most this far apart are the same trade
SAME_TRADES_MIN_N = 5                  # fewer trades of a version say nothing about how much it shares


def same_trades(trades: pd.DataFrame, a: int, b: int, since: pd.Timestamp | None = None) -> float | None:
    """How much two versions (magic numbers) make the same trades in the host's log: the share of the one's entries that
    the other makes too, the larger of the two directions (a rare module whose every trade a busy one makes as well adds
    nothing beside it). None when neither has SAME_TRADES_MIN_N trades since `since` (server clock)."""
    if not len(trades):
        return None
    t = trades[trades["open_time"].notna()]
    if since is not None:
        t = t[t["open_time"] >= since]
    of = {m: {s: np.sort(v["open_time"].to_numpy(dtype="datetime64[ns]")) for s, v in
              t[t["magic"].astype("int64") == m].groupby("side")} for m in (a, b)}
    shares = []
    for mine, other in ((of[a], of[b]), (of[b], of[a])):
        n = sum(len(v) for v in mine.values())
        if n < SAME_TRADES_MIN_N:
            continue
        hit = 0
        for side, x in mine.items():
            y = other.get(side)
            if y is None or not len(y):
                continue
            i = np.searchsorted(y, x)
            gap = np.minimum(np.abs(x - y[np.clip(i, 0, len(y) - 1)]), np.abs(x - y[np.clip(i - 1, 0, len(y) - 1)]))
            hit += int((gap <= SAME_TRADE).sum())
        shares.append(hit / n)
    return max(shares) if shares else None


def same_as(reg: GoldRegistry, g: dict, name: str, version: str, statuses: tuple[str, ...] = ("approved", "live"),
            trades: pd.DataFrame | None = None) -> list[dict]:
    """The versions in one of `statuses` that make at least gold.live.same_trades_max of their trades together with this
    one on the forward demo since both entered it (live versions run on there too): [{name, version, status, share}],
    the largest share first. (human decision 2026-12-24) Only one of them may be on the real account."""
    trades = host_trades(g) if trades is None else trades
    slots = {nv: magic for magic, nv in reg.slots().items()}
    me = slots.get((name, version))
    if me is None:
        return []
    rule = g.get("server_time", "ny_close")

    def entered(nv: tuple[str, str]) -> float:
        return next((float(e["ts"]) for e in reg.forward_events(*nv) if e["event"] == "entered"), 0.0)

    out = []
    for nv, magic in slots.items():
        if nv == (name, version) or reg.status(*nv) not in statuses:
            continue
        ts = max(entered(nv), entered((name, version)))
        since = pd.Timestamp(int(utc_to_server_ms(np.array([int(ts * 1000)], dtype="int64"), rule)[0]), unit="ms")
        share = same_trades(trades, me, magic, since)
        if share is not None and share >= float(g["live"]["same_trades_max"]):
            out.append({"name": nv[0], "version": nv[1], "status": reg.status(*nv), "share": share})
    return sorted(out, key=lambda r: -r["share"])


def _e_short(r_days: list[tuple[int, float]], avg_r: float | None, sd_r: float | None) -> float:
    """Sequential evidence that R per trade is below half the gate's: one batch per day with closes."""
    if avg_r is None or not sd_r or sd_r <= 0 or not r_days:
        return 1.0
    gross = np.array([0.5 * avg_r * n - s for n, s in r_days], dtype=float)
    se = np.array([sd_r * np.sqrt(n) for n, _s in r_days], dtype=float)
    return float(batch_evidence(gross, np.zeros(len(gross)), se).e_follow)


def _start_balances(daily_all: pd.Series, idx: pd.DatetimeIndex, start_bal: float) -> np.ndarray:
    """The account balance at the start of each day of idx: the start balance plus every host deal before it."""
    s = daily_all.sort_index()
    cum = np.r_[0.0, s.cumsum().to_numpy(dtype=float)]
    pos = np.searchsorted(s.index.to_numpy(), idx.to_numpy(), side="left")
    return start_bal + cum[pos]


def _dd_r(r: np.ndarray) -> float:
    if not len(r):
        return 0.0
    c = np.cumsum(r)
    return float((c - np.maximum.accumulate(np.r_[0.0, c])[1:]).min())


def entry_cost(tt: pd.DataFrame, summ: dict) -> tuple[float | None, float | None]:
    """(mean entry cost: fill vs the signal's mid, in price; that / the tester's) of a host's trades. Trades without a
    signal price (a position adopted after a restart) stay out; None = not measured."""
    if not len(tt):
        return None, None
    t = tt[(pd.to_numeric(tt["signal_bid"], errors="coerce").fillna(0.0) > 0)
           & (pd.to_numeric(tt["signal_ask"], errors="coerce").fillna(0.0) > 0)]
    s = ((t["open_price"] - (t["signal_bid"] + t["signal_ask"]) / 2) * np.where(t["side"] == "buy", 1.0, -1.0)).dropna()
    slip = float(s.mean()) if len(s) else None
    t_slip = summ.get("tester_slippage")
    return slip, (slip / t_slip) if (slip is not None and t_slip and t_slip > 0) else None


def evaluate_versions(reg: GoldRegistry, deals: pd.DataFrame, trades: pd.DataFrame, g: dict, today_srv: date,
                      skips: pd.DataFrame | None = None, lim: dict | None = None) -> list[dict]:
    """One row per version that ever entered the forward host, on server days before today_srv.

    Since 2026-12-23 (human decision) the day it entered counts too, with only what closed after it entered (was: from
    the next complete server day). Trades of the host's log without a stop distance (a position adopted after a
    terminal restart, logged with no risk) stay out of the R figures, and trades without a signal price out of the
    entry cost. live_closes / live_r / unseen_t (human decision 2026-12-24) count only what the live account would take
    (live_risk)."""
    fw = g["forward"]
    lim = lim or load_gold_limits()
    start_bal = float(fw["start_balance"])
    rule = g.get("server_time", "ny_close")
    daily_all = deals.groupby("day")["net"].sum() if len(deals) else pd.Series(dtype=float)
    # 2026-12-24 (human request): what a human closed does not count for its version; the balance above keeps it
    left_out = excluded_positions(reg)
    deals, trades = without(deals, left_out), without(trades, left_out)
    rows = []
    for magic, (name, version) in sorted(reg.slots().items()):
        evs = reg.forward_events(name, version)
        entered = [e for e in evs if e["event"] == "entered"]
        if not entered:
            continue
        removed = [e for e in evs if e["event"] == "removed"]
        ent_ts = float(entered[0]["ts"])
        d0 = server_date(ent_ts, rule)
        ent_srv = pd.Timestamp(int(utc_to_server_ms(np.array([int(ent_ts * 1000)], dtype="int64"), rule)[0]),
                               unit="ms")                                   # server clock, like the deals and the log
        d1 = server_date(removed[0]["ts"], rule) if removed else today_srv
        days = weekdays(d0, d1)
        mine = deals[(deals["magic"] == magic)] if len(deals) else deals
        if len(mine):
            mine = mine[pd.to_datetime(mine["time"].astype("int64"), unit="s") >= ent_srv]
        idx = pd.DatetimeIndex([pd.Timestamp(d) for d in days])
        pnl = mine.groupby("day")["net"].sum().reindex(idx).fillna(0.0) if len(idx) else pd.Series(dtype=float)
        rets = (pnl.to_numpy(dtype=float) / _start_balances(daily_all, idx, start_bal)) if len(idx) else np.array([])
        closes = mine[mine["entry"].isin(OUT_ENTRIES)] if len(mine) else mine
        closes = closes[closes["day"].isin(idx)] if len(closes) else closes
        summ = _gate_summary(reg, name, version)
        tt = trades[(trades["magic"].astype("int64") == magic)] if len(trades) else trades
        if len(tt):
            tt = tt[tt["close_time"].dt.normalize().isin(idx) & (tt["close_time"] >= ent_srv)]
        sk = skips[(skips["magic"] == magic) & (skips["time"] >= ent_srv) & skips["time"].dt.normalize().isin(idx)] \
            if skips is not None and len(skips) else None
        skip_counts = {str(k): int(v) for k, v in sk["reason"].value_counts().items()} if sk is not None else {}
        rt = tt[pd.to_numeric(tt["risk_money"], errors="coerce").fillna(0.0) > 0] \
            if len(tt) and "risk_money" in tt.columns else tt               # adopted positions carry no risk
        r_days = [(int(len(v)), float(v["r"].sum())) for _, v in rt.groupby(rt["close_time"].dt.normalize())] \
            if len(rt) else []
        live_n, live_r = _taken(rt, g, lim)
        slip, ratio = entry_cost(tt, summ)
        dd_r = _dd_r(rt.sort_values("close_time")["r"].to_numpy(dtype=float)) if len(rt) else 0.0
        rows.append({
            "name": name, "version": version, "magic": magic, "status": reg.status(name, version),
            "entered": d0.isoformat(), "days": len(days), "closes": int(len(closes)),
            "net": float(pnl.sum()) if len(pnl) else 0.0, "ret": float(np.sum(rets)),
            "e_edge": self_scaled_e(rets), "e_short": _e_short(r_days, summ.get("avg_r_per_trade"),
                                                                 summ.get("sd_r_per_trade")),
            "slippage": slip, "tester_slippage": summ.get("tester_slippage"), "cost_ratio": ratio, "dd_r": dd_r,
            "r": float(rt["r"].sum()) if len(rt) else 0.0, "r_trades": int(len(rt)),
            "live_closes": live_n, "live_r": live_r,
            "unseen_t": unseen_t(summ.get("unseen"), live_n, live_r, summ.get("sd_r_per_trade")),
            "need_t": needed_t(old_years.of(reg, name, version), fw),
            "gate_dd_r": summ.get("oos_max_dd_r"), "calendar_days": (d1 - d0).days,
            "tier": evidence_tier(summ, fw), "slow": bool(summ.get("slow")), "seen": bool(summ.get("seen")),
            "removed": bool(removed), "log_trades": int(len(tt)), "skips": skip_counts,
            "excluded": sum((x["name"], x["version"]) == (name, version) for x in left_out.values()),
            "skips_shared": int(sum(skip_counts.get(k, 0) for k in SKIP_SHARED))})
    if rows:
        rej = e_bh([r["e_edge"] for r in rows], float(fw["fdr_alpha"]))
        for r, ok in zip(rows, rej):
            r["e_bh"] = bool(ok)
    return rows


# why a version became a candidate or left the demo: (how it was recorded until 2026-12-25, the words since then)
_WHY = {
    "drawdown": (r"drawdown (?P<dd>\S+) R beyond (?P<mult>\S+) x the gate's (?P<gate>\S+) R",
                 "下落 {dd} R が、ゲートの {gate} R の {mult} 倍を超えました"),
    "below": (r"e\(far below the backtest\) .+", "バックテストを大きく下回っています"),
    "candidate": (r"(?P<tier>\D*)(?P<days>\d+) days, (?P<closes>\d+) closes, (?P<r>\S+) R, cost (?P<cost>\S+) x the "
                  r"tester's, drawdown (?P<dd>\S+) R \(gate (?P<gate>\S+) R\), e\(far below\) \S+",
                  "{tier}{days} 営業日・決済 {closes} 回・{r} R。取引コストはバックテストの {cost} 倍、下落 {dd} R"
                  "（ゲートでは {gate} R）"),
    "candidate by e": (r"(?P<days>\d+) days, (?P<closes>\d+) closes, e \S+, e-BH at \S+, cost (?P<cost>\S+) x the "
                       r"tester's", "{days} 営業日・決済 {closes} 回。取引コストはバックテストの {cost} 倍"),
    "early": (r"forward net (?P<r>\S+) R <= 0 after (?P<days>\d+) business days \((?P<closes>\d+) closes; .+\)",
              "{days} 営業日たっても R が 0 以下でした（{r} R、決済 {closes} 回）"),
    "early, full": (r"every slot is taken, and forward net (?P<r>\S+) R <= 0 after (?P<days>\d+) business days "
                    r"\((?P<closes>\d+) closes; .+\)",
                    "枠が満員で、{days} 営業日たっても R が 0 以下でした（{r} R、決済 {closes} 回）"),
    "late": (r"no live candidacy after (?P<days>\d+) days \((?P<fit>\d+) of (?P<all>\d+) trades fit the live \w+, "
             r"unseen t (?P<t>\S+)\)",
             "{days} 日たっても本番候補になりませんでした（本番でも取れる取引 {fit}/{all} 回、強さ t {t}）"),
    "late, no figures": (r"no live candidacy after (?P<days>\d+) days", "{days} 日たっても本番候補になりませんでした"),
    "declined": (r"declined by a human on Discord", "見送りと答えました"),
    "review": (r"(?s)\[independent reviewer \S+\] (?P<titles>.*)", "独立レビューで却下されました: {titles}"),  # agent/review.py
}


def _why(key: str, **figures: str) -> str:
    text = _WHY[key][1].format(**figures)
    return text.replace("（ゲートでは +nan R）", "").replace("強さ t n/a", "強さ t は未計算").rstrip(": ")


def reason_ja(why: str | None) -> str | None:
    """A recorded reason in Japanese (the records stay as they were written: in English until 2026-12-25)."""
    for key, (recorded, _) in _WHY.items():
        if m := re.fullmatch(recorded, why or ""):
            return _why(key, **m.groupdict())
    return why


def need_t(row: dict, fw: dict) -> float:
    """needed_t of an evaluated version; a row written before 2026-12-27 has none: the stricter one."""
    return float(row.get("need_t") or fw["min_unseen_t_recent"])


def decide(row: dict, g: dict, full: bool = False) -> tuple[str | None, str]:
    """('alarm' | 'removed' | None, why) for an active version. full: every slot of the host is taken."""
    fw = rules_for(row.get("slow", False), g["forward"])
    if row["removed"] or row["status"] not in ACTIVE:
        return None, ""
    gdd = row.get("gate_dd_r")
    if gdd is not None and gdd < 0 and row["dd_r"] < float(fw["remove_dd_mult"]) * gdd:
        return "removed", _why("drawdown", dd=f"{row['dd_r']:+.1f}", mult=f"{fw['remove_dd_mult']:g}",
                               gate=f"{gdd:+.1f}")
    if row["e_short"] >= float(fw["remove_e_short"]):
        return "removed", _why("below")
    if row["status"] == "forward":
        # (human decision 2026-12-22) the forward demo confirms the gate, it does not prove the edge again: an
        # e-value on a few months of a ~0.1 R edge almost never reached 20 within 120 days (simulated: 13 % for the
        # best module at its backtest's strength). The live trial (first live_trial_trades closes, loss budget,
        # fx_gold_risk_limits.yaml) guards what this lets through.
        ok_cost = row["cost_ratio"] is not None and row["cost_ratio"] <= float(fw["max_cost_ratio"])
        gdd = row.get("gate_dd_r")
        ok_dd = gdd is None or gdd >= 0 or row["dd_r"] >= gdd
        ok_short = row["e_short"] < float(fw["confirm_e_short_max"])
        # (human decision 2026-12-22, same day) the forward's own net in R must be positive: e(far below) measures
        # against the gate's R per trade, which the recent-weighted gate lets be <= 0 (gold_lowvol_fade: -0.02 R), so
        # a break-even module passed it
        ok_net = row.get("r", 0.0) > 0
        # (human decision 2026-12-23) how long depends on the gate's evidence (evidence_tier; rows without it: standard)
        need_closes = tier_needs(row.get("tier"), fw)[1]
        # (human decision 2026-12-24) the same on the trades live would take, and all trades no research run saw
        # (the holdout and the forward) together strong enough: "R > 0" alone let 22 % of the modules without an edge
        # through, from the holdout on. Not graded yet (grade_passes) = not a candidate
        ok_live = row.get("live_closes", 0) >= need_closes and row.get("live_r", 0.0) > 0
        if (look_due(row, fw) is not None and row["unseen_t"] >= need_t(row, fw)
                and row["closes"] >= need_closes and ok_cost and ok_dd and ok_short and ok_net and ok_live):
            return "alarm", _why(
                "candidate", tier=f"{tier_text(row.get('tier'), row.get('slow', False))}: ", days=str(row["days"]),
                closes=str(row["closes"]), r=f"{row['r']:+.1f}", cost=f"{row['cost_ratio']:.2f}",
                dd=f"{row['dd_r']:+.1f}", gate=f"{gdd if gdd is not None else float('nan'):+.1f}")
        # (human decision 2026-12-23) a version whose own net in R is not positive after early_remove_days business days
        # leaves, so a newer pass gets its slot. Since 2026-12-25 only while every slot is taken: a module as good as
        # its backtest is often negative after 20 days, and with 19 free slots its place helped nobody
        early = int(fw["early_remove_days"])
        if full and early and row["days"] >= early and row.get("r", 0.0) <= 0:
            return "removed", _why("early, full", r=f"{row.get('r', 0.0):+.1f}", days=str(row["days"]),
                                   closes=str(row["closes"]))
        if row["calendar_days"] >= int(fw["max_days"]):
            t = row.get("unseen_t")
            return "removed", _why("late", days=str(fw["max_days"]), fit=str(row.get("live_closes", 0)),
                                   all=str(row.get("r_trades", 0)), t="n/a" if t is None else f"{t:.2f}")
    return None, ""


def forward_state_path(root: Path | None = None) -> Path:
    return paths(root).state / "forward_state.json"


def evaluate_forward(cfg: dict, g: dict, root: Path | None = None, bridge=None, now_s: float | None = None,
                     force: bool = False) -> list[str]:
    """The daily evaluation (once per server day unless force). Writes alarm / removed records and the summaries."""
    if research_lock_held(root):
        return ["a gold research run is going on: the forward evaluation waits"]
    rule = g.get("server_time", "ny_close")
    now_s = time.time() if now_s is None else now_s
    today_srv = server_date(now_s, rule)
    sp = forward_state_path(root)
    st = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
    if not force and st.get("day") == today_srv.isoformat():
        return []
    out = []
    with GoldRegistry(root=root) as reg:
        # a human's 見送り frees the slot
        for (name, version) in {v for v in reg.slots().values()}:
            a = reg.approval(name, version)
            if a is not None and a["decision"] == "decline" and reg.status(name, version) == "declined":
                reg.forward_event(name, version, "removed", {"reason": _why("declined")})
                out.append(f"{name} v{version}: removed (declined)")
        entered = [r for r in reg.forward_events() if r["event"] == "entered"]
        if not entered:
            _save_state(sp, today_srv, [])
            return out
        if bridge is None:
            from ..client import FxBridge

            bridge = FxBridge.from_cfg(cfg, g["forward_bridge"])
        first = min(server_date(r["ts"], rule) for r in entered)
        try:
            deals = deals_frame(fetch_deals(bridge, first, today_srv))
        except Exception as e:  # noqa: BLE001 - the bridge may be down: try again next cycle
            return out + [f"forward deals not read: {e}"]
        rows = evaluate_versions(reg, deals, host_trades(g), g, today_srv, host_skips(g), load_gold_limits(root))
        before = last_rows(root)
        full = sum(r["status"] in IN_A_SLOT for r in rows) >= int(g["forward"]["max_modules"])
        for r in rows:
            r["look_day"] = before.get((r["name"], r["version"]), {}).get("look_day")
            ev, why = decide(r, g, full)
            due = look_due(r, rules_for(r["slow"], g["forward"]))
            if due is not None:
                r["look_day"] = due                 # judged: the next one on the next of its look_days
            if ev:
                reg.forward_event(r["name"], r["version"], ev, {"why": why, **{k: r[k] for k in (
                    "days", "closes", "net", "ret", "e_edge", "e_short", "cost_ratio", "dd_r", "r_trades",
                    "live_closes", "live_r", "unseen_t", "need_t")}, **({"seen": True} if r.get("seen") else {})})
                r["status"] = reg.status(r["name"], r["version"])
                out.append(f"{r['name']} v{r['version']}: {ev} ({why})")
        _save_state(sp, today_srv, rows)
        write_forward_report(rows, g, root)
    return out


def _save_state(p: Path, day: date, rows: list[dict]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"day": day.isoformat(), "ts": time.time(), "rows": rows}, indent=1, default=float),
                 encoding="utf-8")


def rules_ja(g: dict) -> list[str]:
    """When a version is asked for live and when it leaves the demo (lines for forward.md and the status post)."""
    fw, gt = g["forward"], g["gate"]
    slow = rules_for(True, fw)

    def needs(f: dict) -> str:
        return "、".join(f"{TIER_JA[t]} {tier_needs(t, f)[0]} 日・{tier_needs(t, f)[1]} 回" for t in TIERS)
    return ["**本番候補になる条件**",
            f"- 営業日と決済の回数: {needs(fw)}",
            f"- 取引が少ない戦略（ゲートの最終確認期間で {gt['slow_holdout_min_trades']}〜"
            f"{int(gt['holdout_min_trades']) - 1} 回）: {needs(slow)}",
            f"- 強さ t が {fw['min_unseen_t']:g} 以上（研究が見ていない取引、つまりゲートの最終確認期間とフォワードの合計で計算）。"
            f"2021〜2023 年の強さ t が {fw['old_years_min_t']:g} に届かない戦略と、まだ測っていない戦略は "
            f"{fw['min_unseen_t_recent']:g} 以上",
            f"- {SEEN_JA}（デモの取引や最新 90 日の相場を見て作った戦略）は、t をフォワードの取引だけで計算",
            f"- R がプラス、下落がゲートの想定内、コストがバックテストの {fw['max_cost_ratio']:g} 倍以内、バックテストを大きく"
            "下回っていない",
            f"- 調べるのは、必要な営業日に達した日と、その後 {fw['look_every_days']} 営業日ごと。{fw['late_from_days']} 営業日"
            f"（取引が少ない戦略は {slow['late_from_days']} 営業日）を過ぎたら {fw['late_look_every_days']} 営業日ごと",
            f"- 回数・R・t は、残高 "
            f"{float(g['tester']['deposit']):,.0f} 円の本番でも取れる取引で数えます",
            "", "**デモから外れる条件**",
            f"- 下落がゲートの想定の {fw['remove_dd_mult']:g} 倍を超えた、またはバックテストを大きく下回った",
            f"- {fw['max_days']} 日" + ("" if slow["max_days"] == fw["max_days"] else
                                      f"（取引が少ない戦略は {slow['max_days']} 日）") + "たっても候補にならない",
            f"- 枠が満員の間だけ: {fw['early_remove_days']} 営業日たって R が 0 以下（取引が少ない戦略を除く）。強い合格が"
            "出ると、弱い合格・標準の順に、R の低いものと入れ替わります"]


def write_forward_report(rows: list[dict], g: dict, root: Path | None = None) -> Path:
    """reports/fx_gold/forward.md: what research sessions see of the forward lane (status, days, closes, alarms;
    no P&L, like the FX lab)."""
    lim = load_gold_limits(root)
    in_slot = sum(r["status"] in IN_A_SLOT for r in rows)
    lines = ["# GOLD フォワード（KIWAMI デモ）", "",
             f"枠（2026-12-24 から）: {in_slot} / {g['forward']['max_modules']} 本。本番に上がった戦略は数えません。満員でも"
             "強い合格はすぐ入ります。改良版は旧版と並べて動かします。1 回のリスクは残高の "
             f"{lim['forward_risk_per_trade_pct']:g}%、モジュールごとの 1 日の損失上限は "
             f"{lim['forward_module_daily_loss_pct']:g}% で、全モジュール共有の上限はありません", "",
             *rules_ja(g), "",
             "強さ t の値はここには出しません（最終確認期間の結果が分かってしまうため）。本番では、最初の決済の一定回数が"
             f"試用期間で、同時に動かすのは {g['live']['max_modules']} 本までです", "",
             "見送り: エントリーのシグナルが出たのに入らなかった回数（2026-12-23 から記録）。「共有口座」は、ほかの"
             "モジュールのせいで見送った分（同時リスクの上限、口座全体の 1 日の損失上限）で、共有の上限をなくした "
             "2026-12-24 からは増えません", "",
             "| module | version | magic | 状態 | 証拠 | 開始 | 営業日 | 決済 | 本番でも取れる | 見送り（うち共有口座） |",
             "|---|---|---:|---|---|---|---:|---:|---:|---:|"]
    for r in rows:
        sk = r.get("skips") or {}
        lines.append(f"| {r['name']} | {r['version']} | {r['magic']} | {r['status']} | "
                     f"{tier_text(r.get('tier'), r.get('slow', False))}{'・' + SEEN_JA if r.get('seen') else ''} | {r['entered']} | {r['days']} | "
                     f"{r['closes']} | {r.get('live_closes', 0)}/{r.get('r_trades', 0)} | "
                     f"{sum(sk.values())}（{r.get('skips_shared', 0)}） |")
    if not rows:
        lines.append("| (なし) | | | | | | | | | |")
    hand = [f"{r['name']} {r['excluded']} 回" for r in rows if r.get("excluded")]
    if hand:
        lines += ["", "人が強制決済した取引は決済の数に入れません（`fx gold exclude`）: " + "、".join(hand)]
    p = paths(root).reports / "forward.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


STATUS_JA = {"forward": "フォワード中", "candidate": "本番候補", "approved": "昇格済み", "live": "本番稼働中",
             "bench": "本番の控え", "bench ready": "本番の控え（復帰の質問中）",
             "retired": "本番から外したもの", "removed": "終了", "declined": "見送り", "tainted": "無効"}


def forward_status_path(started: float, root: Path | None = None) -> Path:
    """state/fx/gold/forward_status/<JST stamp>.md: kept out of reports/ because research sessions never see forward
    P&L (like the FX lab); the ops service posts it to the GOLD forward channel after the research run's 日報."""
    from ...agent.report import JST

    stamp = datetime.fromtimestamp(started, tz=JST).strftime("%Y-%m-%d_%H%M")
    return paths(root).state / "forward_status" / f"{stamp}.md"


def warnings_ja(r: dict, fw: dict) -> list[str]:
    """What is out of its bounds in an evaluated version (a row of evaluate_versions)."""
    out, gdd = [], r.get("gate_dd_r")
    if r["status"] == "forward" and r["r_trades"] >= 5 and r["live_closes"] < 0.7 * r["r_trades"]:
        out.append(f"本番で取れるのは {r['r_trades']} 回中 {r['live_closes']} 回")
    if gdd is not None and gdd < 0 and r["dd_r"] < gdd:
        out.append(f"下落 {r['dd_r']:.1f}R（ゲートでは {gdd:.1f}R）")
    if r.get("cost_ratio") is not None and r["cost_ratio"] > float(fw["max_cost_ratio"]):
        out.append(f"コストがバックテストの {r['cost_ratio']:.1f} 倍")
    if r.get("skips_shared"):
        out.append(f"ほかの戦略のために見送り {r['skips_shared']} 回")
    return out


def _positions(deals: pd.DataFrame, magic: int, ent_s: float) -> pd.DataFrame:
    """Closed positions of one magic after it entered: position_id, close time (server s), net (all its deals)."""
    if not len(deals):
        return pd.DataFrame(columns=["position_id", "time", "net"])
    mine = deals[deals["magic"] == magic]
    closed = mine[mine["entry"].isin(OUT_ENTRIES)].groupby("position_id")["time"].max()
    net = mine.groupby("position_id")["net"].sum()
    out = pd.DataFrame({"time": closed, "net": net.reindex(closed.index)}).reset_index()
    return out[out["time"] >= ent_s]


def forward_status_text(cfg: dict, g: dict, root: Path | None = None, bridge=None, now_s: float | None = None,
                        recent_days: int = 7) -> str:
    """Each forward version's trades and P&L so far (today's closes included), read-only: no state, no decisions.

    Human request 2026-12-23: posted to the GOLD forward channel after each research run's 日報, like the backtest
    channel. The official counts (business days, candidacy) stay those of the daily evaluation."""
    from ...agent.report import JST

    rule = g.get("server_time", "ny_close")
    now_s = time.time() if now_s is None else now_s
    fw = g["forward"]
    today_srv = server_date(now_s, rule)
    when = datetime.fromtimestamp(now_s, tz=JST)
    head = f"📈 **GOLD フォワードの状況**（KIWAMI デモ、{when:%m/%d %H:%M}）"
    with GoldRegistry(root=root) as reg:
        entered = [r for r in reg.forward_events() if r["event"] == "entered"]
        if not entered:
            return head + "\n\nフォワードに入った戦略はまだありません。\n"
        if bridge is None:
            from ..client import FxBridge

            bridge = FxBridge.from_cfg(cfg, g["forward_bridge"])
        first = min(server_date(r["ts"], rule) for r in entered)
        try:
            deals = deals_frame(fetch_deals(bridge, first, today_srv))
        except Exception as e:  # noqa: BLE001 - the bridge may be down
            return head + f"\n\nデモ口座の取引記録を読めませんでした（{e}）。次の回にもう一度読みます。\n"
        rows = evaluate_versions(reg, deals, host_trades(g), g, today_srv + timedelta(days=1), host_skips(g),
                                 load_gold_limits(root))
        left_out = excluded_positions(reg)
        deals = without(deals, left_out)
        ent_ts = {}
        for r in entered:
            ent_ts.setdefault((r["name"], r["version"]), float(r["ts"]))
        removed_at = {}
        for r in reg.forward_events():
            if r["event"] == "removed":
                try:
                    det = json.loads(r["detail_json"] or "{}")
                except (TypeError, ValueError):
                    det = {}
                removed_at.setdefault((r["name"], r["version"]), (float(r["ts"]), det))
    try:
        acct = bridge.account()
    except Exception:  # noqa: BLE001
        acct = {}
    day0 = datetime(today_srv.year, today_srv.month, today_srv.day, tzinfo=timezone.utc).timestamp()
    groups: dict[str, list[tuple[float, str]]] = {"live": [], **{t: [] for t in TIERS}}
    gone, tot_net, tot_closes, tot_today = [], 0.0, 0, 0.0
    names = [r["name"] for r in rows if not r["removed"] and r["status"] in ACTIVE]
    before = last_rows(root)
    for r in rows:
        key = (r["name"], r["version"])
        e_srv = int(utc_to_server_ms(np.array([int(ent_ts[key] * 1000)], dtype="int64"), rule)[0]) / 1000
        pos = _positions(deals, r["magic"], e_srv)
        wins = int((pos["net"] > 0).sum())
        n = int(len(pos))
        today = pos[pos["time"] >= day0]
        t_net, t_n = float(today["net"].sum()), int(len(today))
        if r["removed"] or r["status"] not in ACTIVE:
            ts, det = removed_at.get(key, (0.0, {}))
            if now_s - ts <= recent_days * 86400:
                why = reason_ja(det.get("why") or det.get("reason"))
                gone.append(f"- `{r['name']}` v{r['version']}：{STATUS_JA.get(r['status'], r['status'])}"
                            f"（決済 {n} 回、{r['net']:+,.0f} 円、{r['r']:+.1f}R）{('：' + why) if why else ''}")
            continue
        tot_net += r["net"]
        tot_closes += n
        tot_today += t_net
        days = len(weekdays(date.fromisoformat(r["entered"]), today_srv))
        rules, last = rules_for(r["slow"], fw), before.get(key, {}).get("look_day")
        need_days, need_closes = tier_needs(r.get("tier"), rules)
        # one line of figures per module since 2026-12-24 (up to 30 modules and more; what is out of its bounds is said
        # with ⚠), and under it what the module does (human request 2026-12-24)
        line = (f"- `{r['name']}`" + (f" v{r['version']}" if names.count(r["name"]) > 1 else "")
                + ("（取引が少ない戦略）" if r["slow"] else "") + (f"（{SEEN_JA}）" if r.get("seen") else "")
                + f"：{r['r']:+.1f}R、{r['net']:+,.0f} 円、決済 {n} 回" + (f"（勝ち {wins}）" if n else "")
                + (f"、今日 {t_net:+,.0f} 円" if t_n else ""))
        hand = [x["net"] for x in left_out.values() if (x["name"], x["version"]) == key]
        if hand:
            line += f"、ほかに強制決済 {len(hand)} 回（集計外、{sum(hand):+,.0f} 円）"
        if r["status"] != "forward":
            line += f"。{STATUS_JA.get(r['status'], r['status'])}"
        elif days < need_days and last is None:
            line += f"。最初の判定まで {days}/{need_days} 営業日・決済 {r['live_closes']}/{need_closes} 回"
        else:
            left = next_look(last, r.get("tier"), rules) - days
            line += (f"。次の判定は{f' {left} 営業日後' if left > 0 else '明朝'}・決済 {r['live_closes']}/{need_closes} 回")
        if r["status"] == "forward":
            ut = r["unseen_t"]
            line += "・強さ t " + ("未計算" if ut is None else f"{ut:.1f}") + f"/{need_t(r, fw):.1f}" + \
                ("（フォワードの取引だけ）" if r.get("seen") else "")
        line += "".join(f" ⚠ {w}" for w in warnings_ja(r, fw))
        groups["live" if r["status"] != "forward" else r.get("tier") or "standard"].append(
            (r["r"], f"{line}\n  {summary_line(r['name'], root)}"))
    out = [head, ""]
    if acct:
        out.append(f"口座残高 {float(acct.get('balance') or 0):,.0f} 円（有効証拠金 {float(acct.get('equity') or 0):,.0f} 円）")
    in_slot = sum(not r["removed"] and r["status"] in IN_A_SLOT for r in rows)
    out.append(f"動いている戦略 {len(names)} 本（枠 {in_slot}/{fw['max_modules']}）：決済 {tot_closes} 回、合計 "
               f"{tot_net:+,.0f} 円（今日 {tot_today:+,.0f} 円）")
    for k, title in (("live", "本番候補・本番"), *TIER_JA.items()):
        if groups[k]:
            out += ["", f"**{title}（{len(groups[k])} 本）**"] + [x for _, x in sorted(groups[k], key=lambda x: -x[0])]
    if not names:
        out += ["", "動いている戦略はありません。"]
    if gone:
        out += ["", f"**直近 {recent_days} 日に外れた戦略**"] + gone
    out += ["", *rules_ja(g), "", "日数は今日を含めません。"]
    return "\n".join(out) + "\n"


def write_forward_status(started: float, cfg: dict | None = None, g: dict | None = None, root: Path | None = None,
                         bridge=None, now_s: float | None = None) -> Path:
    if cfg is None or g is None:
        from ..settings import load_fx_settings
        from .settings import load_gold_settings

        cfg = load_fx_settings(root)
        g = load_gold_settings(cfg, root)
    p = forward_status_path(started, root)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(forward_status_text(cfg, g, root, bridge, now_s), encoding="utf-8")
    return p
