"""Transaction-cost analysis: measured fills vs the cost model (survey proposal #8, human decision 2026-12-16).

The gate and the screens charge a modelled HL cost (fee + slippage tier by 24h volume, wiki/markets/hyperliquid.md).
This report compares it with what our own fills paid: per ledger (paper / live), strategy and coin, the notional-
weighted one-way cost = slippage vs mid + fee, against half the modelled round trip. A ratio well above 1 means the
gate is optimistic for that coin; evidence for a human to recalibrate config/costs (the gate's inputs stay human-
owned). The ledgers live in secrets/runtime (SYSTEM only), so the ops service writes reports/tca.md once a day
(ops/app.py Monitor.check_tca); `botterter tca` from a normal account reports which ledgers it cannot read.
Since 2026-12-17 the equity ledgers too (run_eq -> reports/eq_tca.md, by execution point and stock).
"""
from __future__ import annotations

import sqlite3
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import PROJECT_ROOT, load_settings
from .protected import RUNTIME_DIR

LEDGERS = {"paper": "paper.sqlite", "live": "live_books.sqlite"}


class Unreadable(Exception):
    pass


def fills_frame(path: Path) -> pd.DataFrame:
    try:
        if not path.exists():
            return pd.DataFrame()
    except PermissionError as e:
        raise Unreadable(str(path)) from e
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


def run(runtime_dir: Path = RUNTIME_DIR, root: Path = PROJECT_ROOT) -> tuple[Path, str]:
    """(report path, text). The file is written only when every ledger was readable (i.e. by the ops service)."""
    from ..discovery.screen import hl_costs

    s = load_settings(root)
    frames, unreadable = {}, []
    for k, v in LEDGERS.items():
        try:
            frames[k] = fills_frame(runtime_dir / v)
        except (Unreadable, PermissionError, sqlite3.OperationalError):
            frames[k] = pd.DataFrame()
            unreadable.append(k)
    coins = sorted({c for f in frames.values() if len(f) for c in f["symbol"].unique()})
    model = hl_costs(s.data_dir, coins, root) if coins else {}
    L = ["# Transaction-cost analysis (measured fills vs the cost model)", "",
         f"- updated {time.strftime('%Y-%m-%d %H:%M')}; one-way cost = slippage vs mid + fee, notional-weighted; "
         "model = half the gate's round-trip cost for the coin's current volume tier", ""]
    for k, f in frames.items():
        t = summarize(f, model)
        L += [f"## {k}", ""]
        if k in unreadable:
            L += ["(ledger not readable from this account: the ops service, which runs as SYSTEM, writes this report "
                  "daily)", ""]
            continue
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
    text = "\n".join(L) + "\n"
    if not unreadable:              # never overwrite the ops service's full report with a partial one
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return p, text


# ---- equity (moomoo), 2026-12-17: cross-domain adoption #4 ----------------------------------------------------------
# The equity gate charges commission + FX + a spread tier by the stock's 20-day median dollar volume x the session
# multiplier of the strategy's execution point (config/moomoo.yaml costs; pre / post x4 and open x2 are assumptions
# "to recalibrate from paper fills"). This compares them with the equity ledgers' fills: slippage vs the arrival mid
# (the quote when the order was sent) + commission. A separate report (equity reports stay apart from HL).
# Caveat: SIMULATE (paper) fills are moomoo's simulation and may be optimistic; only REAL fills measure the market.
EQ_LEDGERS = {"paper (SIMULATE)": "paper", "live (REAL)": "live"}


def eq_point(ts_s: float) -> str:
    """Execution point of an order from its submission time in New York (the runtime's windows: pre 08:00-08:50,
    open 09:31-09:45, close shortly before 16:00, post 19:00-19:50)."""
    from ..equity.sessions import NY

    t = datetime.fromtimestamp(float(ts_s), NY)
    m = t.hour * 60 + t.minute
    return "pre" if m < 9 * 60 + 30 else "open" if m < 12 * 60 else "close" if m < 16 * 60 + 30 else "post"


def eq_fills_frame(path: Path) -> pd.DataFrame:
    """Priced fills with an arrival mid (split adjustments have px 0 and no mid) and their order's submission time."""
    try:
        if not path.exists():
            return pd.DataFrame()
    except PermissionError as e:
        raise Unreadable(str(path)) from e
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        return pd.read_sql("select f.ts, f.strategy, f.code, f.qty, f.px, f.fee, f.arrival_mid, o.order_ts "
                           "from fills f left join (select order_id, min(ts) as order_ts from orders group by order_id) o "
                           "on o.order_id = f.order_id where f.px > 0 and f.arrival_mid > 0 and f.qty <> 0", con)
    finally:
        con.close()


def eq_spread_bps(data_dir: Path, codes: list[str], tiers: list[list[float]]) -> dict[str, float]:
    """Per-side spread tier of each stock from its latest 20 daily bars' median dollar volume (the tier the gate would
    charge today; codes without daily bars are left out and get the worst tier)."""
    import duckdb

    files = sorted((Path(data_dir) / "eq_klines" / "ktype=1d").glob("year=*/*.parquet"))
    if not files or not codes:
        return {}
    flist = ", ".join(f"'{p.as_posix()}'" for p in files)
    quoted = ", ".join("'" + c.replace("'", "''") + "'" for c in codes)
    df = duckdb.connect().execute(f"select symbol, date, turnover from read_parquet([{flist}], union_by_name=true) "
                                  f"where symbol in ({quoted})").df()
    if df.empty:
        return {}
    med = df.sort_values("date").groupby("symbol").tail(20).groupby("symbol")["turnover"].median()
    ts = sorted(([float(a), float(b)] for a, b in tiers), key=lambda x: -x[0])
    return {s: next((b for lo, b in ts if v >= lo), ts[-1][1]) for s, v in med.items() if v == v}


def eq_summarize(f: pd.DataFrame, spread: dict[str, float], ccfg: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(by execution point, by strategy x stock): fills, notional, slippage vs arrival mid (weighted and median),
    commission, measured one-way cost vs the gate's model for that stock and point (bps per side)."""
    if f.empty:
        return pd.DataFrame(), pd.DataFrame()
    f = f.copy()
    f["w"] = f["qty"].abs() * f["px"]
    f = f[f["w"] > 0]
    f["slip_bps"] = (f["px"] / f["arrival_mid"] - 1) * 1e4 * np.sign(f["qty"])
    f["fee_bps"] = f["fee"].fillna(0.0) / f["w"] * 1e4
    f["point"] = [eq_point(o if o == o and o else t) for o, t in zip(f["order_ts"], f["ts"])]
    tiers = ccfg.get("spread_tiers_bps") or [[0, 8]]
    worst = float(max(b for _, b in tiers))
    mult = ccfg.get("session_spread_mult") or {}
    from ..equity.costs import order_fee_usd

    fx_bps = float(ccfg.get("fx_bps", 0.0))
    comm = [order_fee_usd(w, q, ccfg) / w * 1e4 for w, q in zip(f["w"], f["qty"])]     # the configured course
    f["model_bps"] = [k + fx_bps + spread.get(c, worst) * float(mult.get(p, 1.0))
                      for k, c, p in zip(comm, f["code"], f["point"])]

    def agg(keys):
        rows = []
        for k, g in f.groupby(keys):
            w = g["w"].sum()
            slip, fee = float((g["slip_bps"] * g["w"]).sum() / w), float((g["fee_bps"] * g["w"]).sum() / w)
            model = float((g["model_bps"] * g["w"]).sum() / w)
            rows.append({**dict(zip(keys, k if isinstance(k, tuple) else (k,))), "fills": len(g), "notional": float(w),
                         "slip_bps": slip, "median_slip_bps": float(g["slip_bps"].median()), "fee_bps": fee,
                         "one_way_bps": slip + fee, "model_one_way_bps": model,
                         "ratio": (slip + fee) / model if model > 0 else float("nan")})
        return pd.DataFrame(rows).sort_values("notional", ascending=False)

    return agg(["point"]), agg(["strategy", "code"])


def run_eq(runtime_dir: Path = RUNTIME_DIR, root: Path = PROJECT_ROOT) -> tuple[Path, str]:
    """(report path, text) of the equity TCA -> reports/eq_tca.md, written only when both ledgers were readable."""
    from ..equity.settings import load_moomoo_settings

    s = load_settings(root)
    ccfg = (load_moomoo_settings(root).get("costs") or {})
    paths = {"paper": root / "state" / "eq_paper.sqlite", "live": runtime_dir / "eq_live.sqlite"}
    frames, unreadable = {}, []
    for k, v in paths.items():
        try:
            frames[k] = eq_fills_frame(v)
        except (Unreadable, PermissionError, sqlite3.OperationalError, pd.errors.DatabaseError):
            frames[k] = pd.DataFrame()
            unreadable.append(k)
    codes = sorted({c for f in frames.values() if len(f) for c in f["code"].unique()})
    try:
        spread = eq_spread_bps(s.data_dir, codes, ccfg.get("spread_tiers_bps") or [[0, 8]])
    except Exception:  # noqa: BLE001 - without daily bars every stock gets the worst tier (said in the report)
        spread = {}
    L = ["# 株の約定コスト分析（実測 vs コストモデル）", "",
         f"- 更新 {time.strftime('%Y-%m-%d %H:%M')}。片道コスト = 発注時の気配仲値（arrival mid）からのスリッページ + "
         "手数料（約定金額加重）。モデル = gate が課す片道（手数料 + FX + 20 日中央売買代金のスプレッド段階 x 執行時点の倍率"
         f" {ccfg.get('session_spread_mult') or {}}）。執行時点は発注時刻（NY）から判定。",
         "- ratio が 1 を大きく超える執行時点・銘柄は、gate のコストが楽観的です（config/moomoo.yaml の costs を人間が"
         "見直す材料。gate の入力は人間が管理）。**SIMULATE の約定は moomoo のシミュレーションで、実際より有利な可能性が"
         "あります**。市場を測るのは REAL の約定だけです。",
         f"- スプレッド段階が分からない銘柄（日足なし）は最も悪い段階で計算: {len([c for c in codes if c not in spread])} 銘柄",
         ""]
    for label, k in EQ_LEDGERS.items():
        L += [f"## {label}", ""]
        if k in unreadable:
            L += ["（このアカウントからは台帳を読めません。SYSTEM で動く ops サービスが毎日このレポートを書きます）", ""]
            continue
        by_point, by_name = eq_summarize(frames[k], spread, ccfg)
        if by_point.empty:
            L += ["（約定なし）", ""]
            continue
        L += ["| 執行時点 | 約定 | 金額 $ | スリッページ bps（加重 / 中央値） | 手数料 bps | 片道 | モデル | ratio |",
              "|---|---|---|---|---|---|---|---|"]
        L += [f"| {r.point} | {r.fills} | {r.notional:,.0f} | {r.slip_bps:+.2f} / {r.median_slip_bps:+.2f} | "
              f"{r.fee_bps:.2f} | {r.one_way_bps:+.2f} | {r.model_one_way_bps:.2f} | {r.ratio:.2f} |"
              for r in by_point.itertuples()]
        L += ["", "| 戦略 | 銘柄 | 約定 | 金額 $ | スリッページ bps（加重 / 中央値） | 手数料 bps | 片道 | モデル | ratio |",
              "|---|---|---|---|---|---|---|---|---|"]
        L += [f"| {r.strategy} | {r.code} | {r.fills} | {r.notional:,.0f} | {r.slip_bps:+.2f} / "
              f"{r.median_slip_bps:+.2f} | {r.fee_bps:.2f} | {r.one_way_bps:+.2f} | {r.model_one_way_bps:.2f} | "
              f"{r.ratio:.2f} |" for r in by_name.head(60).itertuples()]
        L.append("")
    p = root / "reports" / "eq_tca.md"
    text = "\n".join(L) + "\n"
    if not unreadable:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return p, text
