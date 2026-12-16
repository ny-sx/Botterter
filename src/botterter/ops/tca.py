"""Transaction-cost analysis: measured fills vs the cost model (survey proposal #8, human decision 2026-12-16).

The gate and the screens charge a modelled HL cost (fee + slippage tier by 24h volume, wiki/markets/hyperliquid.md).
This report compares it with what our own fills paid: per ledger (paper / live), strategy and coin, the notional-
weighted one-way cost = slippage vs mid + fee, against half the modelled round trip. A ratio well above 1 means the
gate is optimistic for that coin; evidence for a human to recalibrate config/costs (the gate's inputs stay human-
owned). `botterter tca` -> reports/tca.md.
"""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

import pandas as pd

from ..config import PROJECT_ROOT, load_settings
from .protected import RUNTIME_DIR

LEDGERS = {"paper": "paper.sqlite", "live": "live_books.sqlite"}


def fills_frame(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        return pd.read_sql("select ts, strategy, symbol, qty, px, mid, fee, slip_bps, notional from fills", con)
    finally:
        con.close()


def summarize(f: pd.DataFrame, model_rt_bps: dict[str, float]) -> pd.DataFrame:
    """One row per (strategy, symbol): fills, notional, one-way cost (bps) measured vs modelled."""
    if f.empty:
        return pd.DataFrame()
    f = f[f["notional"].abs() > 0].copy()
    f["w"] = f["notional"].abs()
    f["fee_bps"] = f["fee"] / f["w"] * 1e4
    rows = []
    for (s, c), g in f.groupby(["strategy", "symbol"]):
        w = g["w"].sum()
        slip = float((g["slip_bps"] * g["w"]).sum() / w)
        fee = float((g["fee_bps"] * g["w"]).sum() / w)
        model = model_rt_bps.get(c, float("nan")) / 2
        rows.append({"strategy": s, "symbol": c, "fills": len(g), "notional": float(w), "slip_bps": slip,
                     "fee_bps": fee, "one_way_bps": slip + fee, "model_one_way_bps": model,
                     "ratio": (slip + fee) / model if model and model == model else float("nan")})
    return pd.DataFrame(rows).sort_values("notional", ascending=False)


def run(runtime_dir: Path = RUNTIME_DIR, root: Path = PROJECT_ROOT) -> Path:
    from ..discovery.screen import hl_costs

    s = load_settings(root)
    frames = {k: fills_frame(runtime_dir / v) for k, v in LEDGERS.items()}
    coins = sorted({c for f in frames.values() if len(f) for c in f["symbol"].unique()})
    model = hl_costs(s.data_dir, coins, root) if coins else {}
    L = ["# Transaction-cost analysis (measured fills vs the cost model)", "",
         f"- updated {time.strftime('%Y-%m-%d %H:%M')}; one-way cost = slippage vs mid + fee, notional-weighted; "
         "model = half the gate's round-trip cost for the coin's current volume tier", ""]
    for k, f in frames.items():
        t = summarize(f, model)
        L += [f"## {k}", ""]
        if t.empty:
            L += ["(no fills)", ""]
            continue
        tot_w = t["notional"].sum()
        L += [f"all: {int(t['fills'].sum())} fills, ${tot_w:,.0f}; measured {float((t['one_way_bps'] * t['notional']).sum() / tot_w):+.2f} "
              f"bps vs model {float((t['model_one_way_bps'] * t['notional']).sum() / tot_w):.2f} bps one-way", "",
              "| strategy | coin | fills | notional $ | slip bps | fee bps | one-way | model | ratio |",
              "|---|---|---|---|---|---|---|---|---|"]
        L += [f"| {r.strategy} | {r.symbol} | {r.fills} | {r.notional:,.0f} | {r.slip_bps:+.2f} | {r.fee_bps:.2f} | "
              f"{r.one_way_bps:+.2f} | {r.model_one_way_bps:.2f} | {r.ratio:.2f} |" for r in t.head(60).itertuples()]
        L.append("")
    p = root / "reports" / "tca.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(L) + "\n", encoding="utf-8")
    return p
