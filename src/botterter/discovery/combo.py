"""Composite lane (added 2026-12-16, human decision; wiki/methods/ml_discovery.md).

Weak cross-sectional hypotheses (t ~ 2-3) die one at a time in the confirmation queue. This module combines them
into ONE pre-registered composite that is confirmed once, as one trial, like any other cross hypothesis
(survey proposal #1, wiki/sources/global_survey_2026-12-16.md).

Rules that keep it honest:
- Members are chosen by a fixed rule, never by hand: `members_by_rule(cutoff, t_min)` = every cross hypothesis file
  with CONFIRM and a MECHANISM, explored (at its current file version, full universe) before `cutoff` (UTC date),
  whose explore t_day at its pre-registered (horizon, side) is >= t_min; minus files whose newest-year result was
  already seen (a confirmation before the cutoff, or a gated strategy `hypothesis: <name> gate-direct`) and minus
  files of the combination family itself.
- A composite file pins its members ({name: {version, side}}): scoring refuses a member whose file changed, and
  `botterter ml check` verifies that the pin equals the rule's output. Members were selected on explore data only, so
  the hidden newest year stays clean for the composite's one confirmation.
- Signs come from each member's pre-registered side; weights are equal in rank space (each member's score becomes a
  cross-sectional percentile rank - 0.5, so every member carries the same risk). No weight is fitted.
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT, load_settings

COMBO_FAMILY = "ml"          # the combination family (composites and ML combiners): never a member itself


def source_db(root: Path = PROJECT_ROOT) -> Path:
    """The hypothesis ledger the rule reads. `discovery.combo.source_db` (config/local.yaml) lets a development
    worktree read the real ledger read-only; default = <root>/state/hypotheses.sqlite."""
    s = load_settings(root)
    p = s.get("discovery.combo.source_db")
    return Path(p) if p else root / "state" / "hypotheses.sqlite"


def _connect_ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{Path(path).resolve().as_posix()}?mode=ro", uri=True)


def _cutoff_ms(cutoff: str) -> float:
    return pd.Timestamp(cutoff, tz="UTC").value / 1e6


def _gated(root: Path) -> set[str]:
    out = set()
    for f in sorted((root / "strategies").glob("*.py")):
        try:
            text = f.read_text(encoding="utf-8")
        except OSError:
            continue
        out.update(m.group(1) for m in re.finditer(r"hypothesis:\s*([A-Za-z0-9_]+)\s+gate-direct", text))
    return out


def members_by_rule(cutoff: str, t_min: float = 2.0, root: Path = PROJECT_ROOT,
                    db_path: Path | None = None) -> dict[str, dict]:
    """{name: {version, side, horizon, t_day}} of the hypotheses the rule admits (see the module docstring).
    cutoff: 'YYYY-MM-DD' (UTC); only screens and confirmations recorded before its 00:00 UTC count."""
    from .screen import load_hypothesis, mechanism_problems

    cut_s = _cutoff_ms(cutoff) / 1000.0
    gated = _gated(root)
    con = _connect_ro(db_path or source_db(root))
    try:
        confirmed = {r[0] for r in con.execute("select distinct name from confirmations where ts < ?", (cut_s,))}
        out = {}
        for f in sorted((root / "hypotheses").glob("*.py")):
            if f.name.startswith("_"):
                continue
            try:
                hyp = load_hypothesis(f, root)
            except Exception:
                continue
            mod = hyp.module
            if getattr(mod, "KIND", "event") != "cross" or mod.FAMILY == COMBO_FAMILY:
                continue
            spec = getattr(mod, "CONFIRM", None)
            if not isinstance(spec, dict) or spec.get("side") not in ("follow", "fade") or mechanism_problems(mod):
                continue
            if hyp.name in confirmed or hyp.name in gated:
                continue
            row = None
            for (rj,) in con.execute("select result_json from screens where name = ? and version = ? and "
                                     "mode = 'explore' and ts < ? order by id desc", (hyp.name, hyp.version, cut_s)):
                r = json.loads(rj or "{}")
                if r.get("subset"):
                    continue
                row = next((x for x in r.get("table", []) if int(x.get("horizon", -1)) == int(spec["horizon"])
                            and x.get("side") == spec["side"]), None)
                break
            if row is None:
                continue
            t = float(row.get("t_day", float("nan")))
            if np.isfinite(t) and t >= t_min:
                out[hyp.name] = {"version": hyp.version, "side": spec["side"], "horizon": int(spec["horizon"]),
                                 "t_day": round(t, 3)}
        return out
    finally:
        con.close()


def pin_problems(members: dict[str, dict], cutoff: str, t_min: float, root: Path = PROJECT_ROOT,
                 db_path: Path | None = None) -> list[str]:
    """Differences between a composite's pinned members and what the rule admits."""
    want = members_by_rule(cutoff, t_min, root, db_path)
    out = []
    for n in sorted(set(want) | set(members)):
        if n not in members:
            out.append(f"{n}: admitted by the rule but not pinned")
        elif n not in want:
            out.append(f"{n}: pinned but not admitted by the rule")
        elif (members[n].get("version"), members[n].get("side")) != (want[n]["version"], want[n]["side"]):
            out.append(f"{n}: pinned {members[n].get('version')}/{members[n].get('side')} != rule "
                       f"{want[n]['version']}/{want[n]['side']}")
    return out


def xrank(frame: pd.DataFrame) -> pd.DataFrame:
    """Cross-sectional percentile rank - 0.5 per row (NaN stays NaN)."""
    return frame.replace([np.inf, -np.inf], np.nan).rank(axis=1, pct=True) - 0.5


def member_ranks(panel: dict[str, pd.DataFrame], members: dict[str, dict], root: Path = PROJECT_ROOT,
                 rows: np.ndarray | None = None) -> dict[str, pd.DataFrame]:
    """{name: signed cross-sectional rank of the member's score} (+ = the member's pre-registered side says buy).
    rows: keep only these panel rows (ranks are per row, so slicing first gives the same values)."""
    from .cross import _scores
    from .screen import load_hypothesis

    out = {}
    for name, spec in members.items():
        hyp = load_hypothesis(root / "hypotheses" / f"{name}.py", root)
        if hyp.version != spec["version"]:
            raise ValueError(f"composite member {name} changed (file version {hyp.version}, pinned "
                             f"{spec['version']}): write a new composite version")
        if hyp.module.FAMILY == COMBO_FAMILY:
            raise ValueError(f"{name}: a combination-family file cannot be a member")
        sign = 1.0 if spec["side"] == "follow" else -1.0
        s = _scores(hyp.module, panel)
        out[name] = sign * xrank(s if rows is None else s.iloc[rows])
    return out


def composite(panel: dict[str, pd.DataFrame], members: dict[str, dict], root: Path = PROJECT_ROOT,
              min_frac: float = 0.6) -> pd.DataFrame:
    """Equal-weight mean of the members' signed ranks; NaN where fewer than ceil(min_frac x members) have a score."""
    if not members:
        raise ValueError("a composite needs at least one member")
    ranks = member_ranks(panel, members, root)
    stack = np.stack([r.to_numpy(dtype=float) for r in ranks.values()])
    n_ok = np.isfinite(stack).sum(axis=0)
    total = np.where(np.isfinite(stack), stack, 0.0).sum(axis=0)
    mean = total / np.maximum(n_ok, 1)
    need = max(1, int(np.ceil(min_frac * len(members))))
    ref = panel["close"]
    return pd.DataFrame(np.where(n_ok >= need, mean, np.nan), index=ref.index, columns=ref.columns)
