from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from ..config import PROJECT_ROOT
from .gate import GateReport
from .metrics import fmt_metrics


def _robustness_lines(rep: GateReport) -> list[str]:
    r = rep.robustness or {}
    if not r:
        return []
    out = ["## Robustness", ""]
    st = r.get("stressed")
    if st:
        out.append(f"- costs x{st['mult']:g}: {fmt_metrics(st['oos'])}")
    lg = r.get("long") or {}
    if lg.get("status") == "ok":
        out += [f"- long history ({lg['venue']}, from {lg['start'][:10]}, {lg['years']:.2f}y OOS): {fmt_metrics(lg['oos'])}",
                "", "| long-history window | params | test return | trades |", "|---|---|---|---|",
                *[f"| {f['test_start'][:10]} .. {f['test_end'][:10]} | `{json.dumps(f['params'])}` | "
                  f"{f['test_return'] * 100:.2f}% | {f['test_trades']} |" for f in lg["folds"]], ""]
    else:
        out.append(f"- long history: {lg.get('status')} {lg.get('reason', '')}")
    need = r.get("minbtl_years")
    out += [f"- evidence: {r['evidence_years']:.2f} years ({r['evidence_source']}); MinBTL for N={r['n_trials']} trials: "
            f"{'inf' if need is None else f'{need:.2f}'} years -> data confidence {r['data_confidence']:.0%} "
            "(scales live size)", ""]
    return out


def is_reference(msg: str) -> bool:
    """A check gate.yaml sets to `required: false`: it counts as ok for the pass, its own result is in the text."""
    return str(msg).startswith("reference only")


def check_mark(ok: bool, msg: str) -> str:
    return "参考" if is_reference(msg) else "✅" if ok else "❌"


def write_report(rep: GateReport, strategy_path: str, out_dir: Path | None = None) -> Path:
    out_dir = out_dir or PROJECT_ROOT / "reports" / "backtests"
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    path = out_dir / f"{rep.strategy}_{stamp}.md"
    verdict = "PASS → paper" if rep.passed else "FAIL → rejected"
    lines = [
        f"# Gate report: {rep.strategy} — **{verdict}**",
        "",
        f"- strategy file: `{strategy_path}`",
        f"- family: {rep.family} / timeframe: {rep.timeframe} / symbols: {rep.n_symbols}",
        f"- period: {rep.period[0]} → {rep.period[1]}",
        f"- trials (grid size): {rep.n_trials}",
        f"- costs: `{json.dumps(rep.cost)}`",
        f"- deployment params (best on full period): `{json.dumps(rep.final_params)}`",
        "",
        "## Checks",
        "| check | ok | detail |",
        "|---|---|---|",
        *[f"| {k} | {check_mark(ok, msg)} | {msg} |" for k, (ok, msg) in rep.checks.items()],
        "",
        "## Out-of-sample (walk-forward, stitched)",
        fmt_metrics(rep.oos),
        "",
        f"Deflated Sharpe: `{json.dumps({k: round(v, 5) for k, v in rep.dsr.items()})}`",
        "",
        "| test window | params (chosen on past) | train SR/bar | test return | test trades |",
        "|---|---|---|---|---|",
        *[f"| {f['test_start'][:16]} → {f['test_end'][:16]} | `{json.dumps(f['params'])}` | "
          f"{f['train_sharpe_bar']:.4f} | {f['test_return'] * 100:.2f}% | {f['test_trades']} |" for f in rep.folds],
        "",
        *_robustness_lines(rep),
        "## Best params on full period (in-sample, optimistic — not evidence)",
        f"`{json.dumps(rep.best_full_params)}`: {fmt_metrics(rep.best_full)}",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path
