"""`botterter fx majors status | bars | test <file> | seal <file>`."""
from __future__ import annotations

from pathlib import Path

from ...config import load_settings
from ...data.query import research_cutoff_ms
from ..jp225.lab import IdeaError
from . import bars, lab
from .registry import MajorsRegistry, Refused
from .settings import load_majors_settings


def result_text(name: str, r: dict) -> str:
    out = [f"{name}: {'PASSED the research bars' if r['passed'] else 'not passed'}",
           f"  {r['trades']} trades on {r['days']} days, mean {r['mean_r']:+.3f} R after costs, t of the group's days "
           f"{r['t']:+.2f}, better than {r['placebo']:.0%} of the same trades on other days"]
    for era, e in r["eras"].items():
        years = ", ".join(f"{y}: {m:+.2f}/{n}" for y, (n, m) in e["by_year"].items())
        out.append(f"  {era}: {e['trades']} trades on {e['days']} days, mean {e['mean_r']:+.3f} R, with stressed costs "
                   f"{e['stressed_r']:+.3f} R ({years})")
    out.append("  pairs: " + ", ".join(f"{p} {m:+.2f}/{n}" for p, (n, m) in r["by_pair"].items())
               + f"; without {r['best_pair']} {r['without_best_r']:+.3f} R")
    out += [f"  all {'dollar' if c == 'USD' else 'yen'} instead: {held:+.3f} R before costs, the idea {own:+.3f} R"
            for c, (held, own) in r["basket_r"].items()]
    return "\n".join([*out, *(f"  [{'x' if ok else ' '}] {k}" for k, ok in r["checks"].items())])


def status_text(reg: MajorsRegistry, j: dict, data_dir: Path) -> str:
    t, s, lim = reg.trials(), reg.seals(), j["limits"]
    age = bars.age_days(data_dir)
    out = [f"trials {len(t)} of {lim['tests']}, seals {len(s)} of {lim['seals']}, "
           f"bars {'never read' if age is None else f'{age:.0f} days old'}"]
    why = reg.stop_reason(lim)
    if why:
        out.append(f"STOPPED: {why}")
    sealed = {r["version"]: "seal passed" if r["passed"] else "seal failed" for r in s}
    out += [f"  {r['name']} {r['version']} {r['kind']}: {'passed' if r['passed'] else 'not passed'}"
            + (f", {sealed[r['version']]}" if r["version"] in sealed else "") for r in t]
    return "\n".join(out)


def run(args, cfg: dict) -> None:
    j, data_dir = load_majors_settings(), load_settings().data_dir
    if args.arg == "bars":
        if research_cutoff_ms() is not None:
            raise SystemExit("research runs do not start the terminal: the wrapper reads the bars before the run")
        print(bars.update(cfg, j, data_dir))
        return
    if args.arg not in ("status", "test", "seal"):
        raise SystemExit("usage: botterter fx majors status | bars | test <file> | seal <file>")
    with MajorsRegistry() as reg:
        if args.arg == "status":
            print(status_text(reg, j, data_dir))
            return
        if not args.arg2:
            raise SystemExit(f"usage: botterter fx majors {args.arg} strategies/majors/mj_<idea>.py")
        try:
            idea = lab.load_idea(Path(args.arg2), j)
            if args.arg == "seal":
                print(f"{idea.name}: sealed years {'合格' if reg.seal(idea, j, data_dir) else '不合格'}")
                return
            res, new = reg.test(idea, Path(args.arg2).read_text(encoding="utf-8"), j, data_dir)
        except (IdeaError, Refused) as e:
            raise SystemExit(f"not measured, not counted: {e}") from None
        print(result_text(idea.name, res))
        if not new:
            print("  (measured before: from the record, not counted again)")
