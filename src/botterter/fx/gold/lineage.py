"""Is a new GOLD idea a new trade at all, and where does it come from? Asked before anyone looks at its profit (human
decision 2026-12-29; counts and reasons: wiki/fx_gold/lineage.md).

Of 37 ideas that were above 0 on both eras, 25 entered at least 40 % of their trades while a forward module already held
the same side: other words for the same trade, found out only after the whole measurement. So a research script asks
`precheck` first, with the frames of its rule on both eras. It prints and records the overlap and the number of trades,
never a result, and answers False above LIMIT: the idea is noted as "same trades" and its R is not looked at. After the
measurement `result` notes on which eras the idea was above 0.

Every answer is one line of wiki/fx_gold/lineage.jsonl, with the idea's family and the idea it came from. The 日報 shows
the counts per family and warns when most new ideas are old trades (report_lines). Nothing stops a family by itself:
slow trend following overlaps most and is the human's own priority (2026-12-24).

Here and not in research/ (which research runs write and git does not keep), so that a run cannot move its own bar."""
from __future__ import annotations

import contextlib
import io
import json
import re
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from .gate import research_run_id
from .settings import FAMILIES, paths

LIMIT = 0.40                      # the bundle's limit since 2026-12-26: share of trades with a module on the same side
ERAS = ("old", "new")             # the bars of 2015-08 .. 2020 and those since 2024 (research/gold_lib.py `eras`)
NEW = "new"                       # parent of an idea that comes from no other
WINDOW_DAYS = 28
WARN_IDEAS = 8                    # fewer ideas say nothing about a family
WARN_SHARE = 0.5
FAMILY_JA = {"gold_breakout": "ブレイク", "gold_reversion": "逆張り", "gold_session": "時間帯", "gold_trend": "トレンド",
             "gold_pattern": "値動きの形", "gold_other": "その他"}


def lineage_path(root: Path | None = None) -> Path:
    return paths(root).root / "wiki" / "fx_gold" / "lineage.jsonl"


def rows(path: Path | None = None) -> list[dict]:
    """Every readable line. A line that is no record is left out: agents can write this file."""
    path = path or lineage_path()
    out = []
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        try:
            row = json.loads(line)
            if row["kind"] in ("check", "result") and isinstance(row["idea"], str) and float(row["ts"]) > 0:
                out.append(row)
        except (ValueError, KeyError, TypeError):
            continue
    return out


def _append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")


# ------------------------------------------------------------------ the two questions before the profit
def overlap(new: pd.DataFrame, module: pd.DataFrame, bars: int) -> float:
    """Share of the new trades entered while the module held the same side (`same_dir_open` of research/gold_lib.py).
    Both are simulate() frames on the same `bars` M1 bars: e, x = the bars of entry and exit, dir = 1 / -1."""
    if not len(new):
        return 0.0
    hit = np.zeros(len(new), dtype=bool)
    for side in (1, -1):
        m = module[module["dir"] == side]
        held = np.zeros(bars + 1, dtype=int)
        np.add.at(held, m["e"].to_numpy(dtype=int), 1)
        np.add.at(held, m["x"].to_numpy(dtype=int), -1)
        held = held.cumsum()
        mine = (new["dir"] == side).to_numpy()
        hit[mine] = held[new["e"].to_numpy(dtype=int)[mine]] > 0
    return float(hit.mean())


def silent(rule: Callable[..., pd.DataFrame], *args) -> pd.DataFrame:
    """rule(*args) without what it prints: `run_sig` of research/gold_lib.py shows the R of every rule it runs."""
    with contextlib.redirect_stdout(io.StringIO()):
        return rule(*args)


def _both_eras(name: str, given: dict) -> None:
    if set(given) != set(ERAS):
        raise ValueError(f"{name} needs both eras {ERAS}, got {tuple(given)}")


def precheck(idea: str, family: str, parent: str, frames: dict[str, pd.DataFrame],
             forward: dict[str, dict[str, pd.DataFrame]], bars: dict[str, pd.DataFrame], *, improves: str = "",
             path: Path | None = None, now: float | None = None) -> bool:
    """True: measure the idea. False: the same trades as a module, write that down and do not look at its R.

    frames, forward, bars: {"old": .., "new": ..} with the rule's simulate() frame, forward_all(d, news) and d.
    parent: the idea or module it was made from, or "new". improves: the forward module that this idea is meant to
    replace (a better exit or filter); the overlap with that one module is expected and does not stop it."""
    path = path or lineage_path()
    if family not in FAMILIES:
        raise ValueError(f"family must be one of {FAMILIES}, got {family!r}")
    if not idea.strip() or not parent.strip():
        raise ValueError(f"the idea and its parent need a name (parent {NEW!r} when it comes from no other)")
    for name, given in (("frames", frames), ("forward", forward), ("bars", bars)):
        _both_eras(name, given)
    if any(not f for f in forward.values()) or set(forward["old"]) != set(forward["new"]):
        raise ValueError("forward needs the frames of all forward modules on both eras")
    if improves and improves not in forward["new"]:
        raise ValueError(f"improves must be a forward module, got {improves!r}: {', '.join(forward['new'])}")

    share = {m: max(overlap(frames[k], forward[k][m], len(bars[k])) for k in ERAS) for m in forward["new"]}
    others = {m: v for m, v in share.items() if m != improves} or {"-": 0.0}
    top = max(others, key=others.get)
    span = {k: (bars[k]["ts"].iloc[-1] - bars[k]["ts"].iloc[0]) / 86_400_000 for k in ERAS}
    row = {"kind": "check", "ts": round(now or time.time()), "run": research_run_id() or "interactive", "idea": idea.strip(),
           "family": family, "parent": parent.strip(), "improves": improves, "overlap": round(others[top], 3),
           "module": top, "trades": {k: len(frames[k]) for k in ERAS},
           "trades_90d": round(len(frames["new"]) / span["new"] * 90, 1), "same_trades": others[top] > LIMIT}
    before = next((r for r in rows(path) if r["kind"] == "check" and r["idea"] == row["idea"]), None)
    if before is None:
        _append(path, row)
    elif any(before.get(k) != row[k] for k in ("overlap", "trades", "family", "parent", "improves")):
        raise ValueError(f"{idea!r} was checked before with other trades: a changed rule is a new idea with a new name "
                         f"and parent={idea!r}")
    print(f"  before the profit: {row['overlap']:.0%} of the trades with {top} on the same side (limit {LIMIT:.0%})"
          + (f", {share[improves]:.0%} with {improves}, which it improves" if improves else "")
          + f", {row['trades_90d']:.0f} trades in 90 days since 2024 "
          + ("SAME TRADES: do not measure" if row["same_trades"] else "NEW: measure it"))
    return not row["same_trades"]


def result(idea: str, frames: dict[str, pd.DataFrame], *, path: Path | None = None, now: float | None = None) -> None:
    """After the measurement: notes on which eras the idea was above 0 after costs. Once per idea."""
    path = path or lineage_path()
    _both_eras("frames", frames)
    known = [r for r in rows(path) if r["idea"] == idea.strip()]
    check = next((r for r in known if r["kind"] == "check"), None)
    if check is None or check.get("same_trades"):
        raise ValueError(f"{idea!r} " + ("was not checked with precheck()" if check is None else "has the same trades "
                                         "as a module and is not measured"))
    if not any(r["kind"] == "result" for r in known):
        _append(path, {"kind": "result", "ts": round(now or time.time()), "run": research_run_id() or "interactive",
                       "idea": idea.strip(), "above": {k: bool(len(frames[k]) and frames[k]["R"].mean() > 0)
                                                       for k in ERAS}})


# ------------------------------------------------------------------ the counts for the 日報
def origin(idea: str, parents: dict[str, str]) -> str:
    """The first idea or module of the line that `idea` comes from."""
    seen = {idea}
    while (up := parents.get(idea, NEW)) != NEW and up not in seen:
        seen.add(up)
        idea = up
    return idea


def _counts(checks: list[dict], above: set[str]) -> dict[str, int]:
    return {"ideas": len(checks), "same": sum(bool(r.get("same_trades")) for r in checks),
            "above": sum(r["idea"] in above for r in checks)}


def counts(all_rows: list[dict], now: float, days: float = WINDOW_DAYS) -> dict[str, dict]:
    """{"all": .., "families": {family: ..}, "origins": {origin: ..}} of the ideas checked in the last `days` days:
    how many, how many were the same trades as a module, how many were above 0 on both eras."""
    checks = [r for r in all_rows if r["kind"] == "check"]
    parents = {r["idea"]: str(r.get("parent") or NEW) for r in checks}
    above = {r["idea"] for r in all_rows if r["kind"] == "result" and isinstance(r.get("above"), dict)
             and all(r["above"].get(k) for k in ERAS)}
    recent = [r for r in checks if now - days * 86_400 <= float(r["ts"]) <= now]
    by = {"families": lambda r: str(r.get("family")), "origins": lambda r: origin(r["idea"], parents)}
    return {"all": _counts(recent, above),
            **{k: {g: _counts([r for r in recent if of(r) == g], above) for g in dict.fromkeys(map(of, recent))}
               for k, of in by.items()}}


def _too_alike(c: dict[str, int]) -> bool:
    return c["ideas"] >= WARN_IDEAS and c["same"] >= WARN_SHARE * c["ideas"]


def unchecked(run_id: str, all_rows: list[dict], hypotheses: str) -> tuple[int, int]:
    """(idea lines of that run in wiki/hypotheses.md, ideas it checked first)."""
    lines = len(re.findall(rf"^- gold:[^|\n]*\b(?:gold-)?{re.escape(run_id)}\b", hypotheses, re.M))
    return lines, sum(r["kind"] == "check" and r.get("run") == run_id for r in all_rows)


def report_lines(run_id: str, root: Path | None = None, now: float | None = None) -> list[str]:
    """The lines of the 日報 about how new the ideas are, in Japanese."""
    all_rows = rows(lineage_path(root))
    c = counts(all_rows, now or time.time())
    a = c["all"]
    out = []
    if a["ideas"]:
        out.append(f"- 案の新しさ（直近 {WINDOW_DAYS} 日）: {a['ideas']} 本のうち {a['same']} 本は、デモで動いている戦略とほぼ同じ取引"
                   f"でした（損益は測っていません）。両期間でプラスは {a['above']} 本")
        out.append("- 系統ごと（案 / 同じ取引 / 両期間でプラス）: " + "、".join(
            f"{FAMILY_JA.get(f, f)} {v['ideas']} / {v['same']} / {v['above']}"
            for f, v in sorted(c["families"].items(), key=lambda q: -q[1]["ideas"])))
    if _too_alike(a):
        out.append(f"- ⚠ 新しい案が足りません。直近 {WINDOW_DAYS} 日の案の {a['same'] / a['ideas']:.0%} が、今の戦略と同じ取引でした")
    alike = [FAMILY_JA.get(f, f) for f, v in c["families"].items() if _too_alike(v)]
    alike += [f"「{o}」から作った案" for o, v in c["origins"].items() if _too_alike(v)]
    if alike:
        out.append(f"- ⚠ 同じ取引の案が半分以上の系統: {'、'.join(alike)}。自動では止めません")
    hyp = paths(root).root / "wiki" / "hypotheses.md"
    lines, checked = unchecked(run_id, all_rows, hyp.read_text(encoding="utf-8") if hyp.exists() else "")
    if lines or checked:
        out.append(f"- 今回の案の記録 {lines} 行のうち、損益の前に重なりを確かめた案は {checked} 本"
                   "（注文や決済の改良、取引の見直しは対象外）")
    return out
