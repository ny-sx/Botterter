"""`botterter fx gold profile` -> reports/fx_gold/profile.md: what GOLD does by hour, session and around US releases.

Shared material for the GOLD research run and the human's comments (human decision 2026-12-20). From XM's GOLD#
M1 (fx_gold_m1; Dukascopy XAUUSD from fx_duka only without it), XM's recorded quotes (fx_quotes, the Standard account:
KIWAMI's spreads are tighter) and MT5's calendar (fx_calendar). Hours are XM's server clock.
Research reads the report, so every table ends where a research session's data end (screen.visible_end_ms), whoever runs
the command (2026-12-25: a human's run on the operating PC took in the holdout's days).
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from ..servertime import utc_to_server_ms
from .screen import visible_end_ms
from .settings import paths

log = logging.getLogger(__name__)
DUKA_SYMBOL = "XAUUSD"
XM_POINT = 0.01                   # GOLD#: 2 digits
SESSIONS_UTC = {"asia": (0, 7), "london": (7, 13), "new_york": (13, 21)}


def load_m1(con, years: float, end_ms: int) -> pd.DataFrame:
    """GOLD M1 before end_ms as ts, o/h/l/c (bid) and a (ask close); attrs["source"] names where it came from.

    XM's own GOLD# bars (fx_gold_m1, the tester's prices and spreads) come first; Dukascopy XAUUSD (fx_duka) only when
    they are missing (auto-fix 2026-12-21: the profile read fx_duka alone, which this PC never got, so the report said
    "no data" next to ~900k GOLD# bars)."""
    d = _load_xm_m1(con, years, end_ms)
    if d.empty:
        d = _load_duka_m1(con, years, end_ms)
    return d


def _since(con, sql: str, args: list, years: float) -> int | None:
    try:
        end = con.execute(sql, args).fetchone()[0]
    except Exception:  # noqa: BLE001 - no such view on this machine
        return None
    return None if end is None else int(end) - int(years * 365 * 86_400_000)


def _load_xm_m1(con, years: float, end_ms: int) -> pd.DataFrame:
    start = _since(con, "select max(ts) from fx_gold_m1 where ts < ?", [end_ms], years)
    if start is None:
        return pd.DataFrame()
    d = con.execute("select ts, open o, high h, low l, close c, spread from fx_gold_m1 where ts >= ? and ts < ? "
                    "order by ts", [start, end_ms]).df()
    d["a"] = d["c"] + d["spread"] * XM_POINT            # MT5 bars keep the spread in points
    d = d.drop(columns="spread").drop_duplicates("ts", keep="last").reset_index(drop=True)
    d.attrs["source"] = "xm"
    return d


def _load_duka_m1(con, years: float, end_ms: int) -> pd.DataFrame:
    start = _since(con, "select max(ts) from fx_duka where tf = 'M1' and symbol = ? and ts < ?", [DUKA_SYMBOL, end_ms],
                   years)
    if start is None:
        return pd.DataFrame()
    d = con.execute("select ts, bid_open o, bid_high h, bid_low l, bid_close c, ask_close a from fx_duka "
                    "where tf = 'M1' and symbol = ? and ts >= ? and ts < ? order by ts",
                    [DUKA_SYMBOL, start, end_ms]).df()
    d = d.drop_duplicates("ts", keep="last").reset_index(drop=True)
    d.attrs["source"] = "duka"
    return d


def hourly_table(m1: pd.DataFrame, rule: str) -> pd.DataFrame:
    srv = utc_to_server_ms(m1["ts"].to_numpy(dtype="int64"), rule)
    d = m1.assign(srv=pd.to_datetime(srv, unit="ms"))
    d["hour"] = d["srv"].dt.hour
    d["spread"] = d["a"] - d["c"]
    d["range"] = d["h"] - d["l"]
    h1 = d.set_index("srv").resample("1h").agg({"o": "first", "h": "max", "l": "min", "c": "last"}).dropna()
    h1["hour"] = h1.index.hour
    h1["range"] = h1["h"] - h1["l"]
    h1["move"] = (h1["c"] - h1["o"]).abs()
    by = pd.DataFrame({
        "spread_med": d.groupby("hour")["spread"].median(),
        "m1_range_med": d.groupby("hour")["range"].median(),
        "h1_range_med": h1.groupby("hour")["range"].median(),
        "h1_move_mean": h1.groupby("hour")["move"].mean(),
        "minutes": d.groupby("hour").size(),
    })
    by["spread_vs_m1_range"] = by["spread_med"] / by["m1_range_med"]
    return by


def session_table(m1: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    d = m1.assign(t=pd.to_datetime(m1["ts"], unit="ms"))
    d["day"] = d["t"].dt.normalize()
    d["hr"] = d["t"].dt.hour
    rows, moves = [], {}
    for name, (a, b) in SESSIONS_UTC.items():
        s = d[(d["hr"] >= a) & (d["hr"] < b)].groupby("day").agg(o=("o", "first"), h=("h", "max"), l=("l", "min"),
                                                                  c=("c", "last"))
        s = s[s.index.dayofweek < 5]
        mv = s["c"] - s["o"]
        moves[name] = mv
        rows.append({"session": name, "utc": f"{a:02d}-{b:02d}", "days": len(s),
                     "range_med": float((s["h"] - s["l"]).median()), "abs_move_mean": float(mv.abs().mean()),
                     "up_share": float((mv > 0).mean())})
    m = pd.DataFrame(moves).dropna()
    corr = {"asia->london": float(np.corrcoef(m["asia"], m["london"])[0, 1]) if len(m) > 30 else float("nan"),
            "london->new_york": float(np.corrcoef(m["london"], m["new_york"])[0, 1]) if len(m) > 30 else float("nan")}
    return pd.DataFrame(rows), corr


def release_table(m1: pd.DataFrame, cal: pd.DataFrame | None) -> pd.DataFrame:
    if cal is None or cal.empty or m1.empty:
        return pd.DataFrame()
    c = cal[(cal["currency"] == "USD") & (cal["importance"] >= 3) & (cal["time_mode"] == 0)]
    c = c[(c["ts"] >= m1["ts"].iloc[0] + 3_600_000) & (c["ts"] <= m1["ts"].iloc[-1] - 3_600_000)]
    if c.empty:
        return pd.DataFrame()
    ts = m1["ts"].to_numpy(dtype="int64")
    mid = ((m1["c"] + m1["a"]) / 2).to_numpy(dtype=float)
    spr = (m1["a"] - m1["c"]).to_numpy(dtype=float)

    def at(t):
        i = np.searchsorted(ts, t, side="right") - 1
        return i if 0 <= i < len(ts) and t - ts[i] < 5 * 60_000 else -1

    rows = []
    name_col = "event" if "event" in c.columns else ("name" if "name" in c.columns else None)
    for r in c.itertuples():
        t0 = int(r.ts)
        idx = {k: at(t0 + k * 60_000) for k in (-15, -1, 0, 1, 15, 60)}
        if min(idx.values()) < 0:
            continue
        rows.append({"event": getattr(r, name_col) if name_col else "?",
                     "pre15": abs(mid[idx[-1]] - mid[idx[-15]]), "post1": abs(mid[idx[1]] - mid[idx[-1]]),
                     "post15": abs(mid[idx[15]] - mid[idx[-1]]), "post60": abs(mid[idx[60]] - mid[idx[-1]]),
                     "spread_at": spr[idx[0]], "spread_before": spr[idx[-15]]})
    d = pd.DataFrame(rows)
    if d.empty:
        return d
    g = d.groupby("event").agg(n=("post1", "size"), pre15=("pre15", "mean"), post1=("post1", "mean"),
                               post15=("post15", "mean"), post60=("post60", "mean"),
                               spread_at=("spread_at", "median"), spread_before=("spread_before", "median"))
    return g[g["n"] >= 5].sort_values("post15", ascending=False).head(15)


def xm_spreads(con, rule: str, symbol: str, end_ms: int) -> pd.DataFrame:
    try:
        d = con.execute("select ts, bid, ask, exchange from fx_quotes where symbol = ? and ask > bid and ts < ?",
                        [symbol, end_ms]).df()
    except Exception:  # noqa: BLE001 - no quotes collected here
        return pd.DataFrame()
    if d.empty:
        return d
    d["hour"] = pd.to_datetime(utc_to_server_ms(d["ts"].to_numpy(dtype="int64"), rule), unit="ms").hour
    d["spread"] = d["ask"] - d["bid"]
    return d.groupby(["exchange", "hour"])["spread"].median().unstack(0)


def _md(df: pd.DataFrame, fmt: str = "{:.3g}") -> list[str]:
    if df is None or df.empty:
        return ["(データなし)"]
    cols = [str(c) for c in df.columns]
    out = ["| " + " | ".join([str(df.index.name or "")] + cols) + " |", "|" + "---|" * (len(cols) + 1)]
    for k, r in df.iterrows():
        cells = [fmt.format(v) if isinstance(v, (float, np.floating)) else str(v) for v in r.to_numpy()]
        out.append("| " + " | ".join([str(k)] + cells) + " |")
    return out


def build(cfg: dict, g: dict, years: float = 3.0, root: Path | None = None, hist=None) -> Path:
    from ..history import FxHistory

    h = hist or FxHistory.load(cfg)
    rule = g.get("server_time") or cfg["server_time"]
    end = visible_end_ms(g, datetime.now(timezone.utc).date())
    m1 = load_m1(h.con, years, end)
    hidden = f"研究に見せない新しい部分（{pd.Timestamp(end, unit='ms'):%Y-%m-%d} 以降）は、どの表にも入れない。"
    if m1.attrs.get("source") == "duka":
        src = (f"Dukascopy {DUKA_SYMBOL} M1、{years:g} 年分。{hidden}時刻は XM のサーバー時刻。"
               "スプレッドは Dukascopy（ECN）の値で、XM の値は下の表（Standard 口座の記録。KIWAMI はさらに狭い）。")
    else:
        src = (f"XM の GOLD# M1（fx_gold_m1、テスターと同じ価格）、{years:g} 年分。{hidden}"
               "時刻は XM のサーバー時刻。価格は bid、スプレッドは MT5 の足が持つ値（ポイント × 0.01 ドル）。")
    lines = ["# GOLD プロファイル", "", src, ""]
    if m1.empty:
        lines.append("GOLD M1 のデータがありません（fx_gold_m1 も fx_duka の XAUUSD M1 も空。"
                     "運用 PC の worker が fx_gold_m1 を取り込むまで待つ）。")
    else:
        first = pd.Timestamp(int(m1["ts"].iloc[0]), unit="ms")
        last = pd.Timestamp(int(m1["ts"].iloc[-1]), unit="ms")
        lines += [f"期間: {first:%Y-%m-%d} .. {last:%Y-%m-%d}（{len(m1):,} 本）", "",
                  "## 時間帯ごと（価格の単位: ドル）", ""] + _md(hourly_table(m1, rule))
        st, corr = session_table(m1)
        lines += ["", "## セッション（UTC）", ""] + _md(st.set_index("session"))
        lines += ["", "前のセッションの値動きと次のセッションの値動きの相関: "
                  + ", ".join(f"{k} {v:+.3f}" for k, v in corr.items())]
        lines += ["", "## 米国の重要指標（重要度 3）の前後: 中値の平均の絶対変化とスプレッド", ""] + \
            _md(release_table(m1, h.calendar()))
    from ..symbols import canonical

    xs = xm_spreads(h.con, cfg["server_time"], canonical(str(g["symbol"])), end)     # canonical names (GOLD# -> GOLD)
    lines += ["", f"## XM の記録したスプレッド（{g['symbol']}、時間帯ごとの中央値）", ""] + _md(xs)
    out = paths(root).reports / "profile.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
