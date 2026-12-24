"""The US releases ahead with the windows the GOLD EAs keep around them (News.mqh), for people and for checks: the
Discord panel, the daily report and the comparison with the live host's own calendar (human decision 2026-12-24).

Read from the calendar the collecting terminal exports every 10 minutes (fx/calendar.py). The EAs read MT5's calendar
themselves: nothing here decides a trade.
"""
from __future__ import annotations

import re

import pandas as pd

from ..calendar import EXACT, load_rolling

CURRENCY = "USD"


def load(cfg: dict) -> tuple[pd.DataFrame | None, float | None]:
    """The newest rolling export of the terminals: (rows, its time in s), or (None, None)."""
    have = [load_rolling(cfg, name) for name in cfg.get("bridges") or {}]
    have = [x for x in have if x[0] is not None]
    return max(have, key=lambda x: x[1]) if have else (None, None)


def _name(rows: pd.DataFrame) -> str:
    """The best known of the releases at one time, and how many there are besides."""
    top = rows[rows["major"]] if rows["major"].any() else rows[rows["importance"] == rows["importance"].max()]
    names = [re.sub(r"\s*（[A-Za-z].*?）", "", str(n)).strip() or c for n, c in zip(top["name"], top["event_code"])]
    return min(names, key=len) + (f" ほか {len(rows) - 1} 件" if len(rows) > 1 else "")


def ahead(cal: pd.DataFrame | None, lim: dict, now_s: float, hours: float = 72.0) -> list[dict]:
    """The release times whose window is not over yet, in order: {ts, from, to (UTC s), major, name}."""
    if cal is None or cal.empty:
        return []
    c = cal[(cal["currency"] == CURRENCY) & (cal["time_mode"] == EXACT)]
    code = c["event_code"].fillna("").astype(str)
    c = c.assign(event_code=code, major=code.str.startswith(tuple(lim["news_major_codes"])))
    extra = code.str.startswith(tuple(lim.get("news_extra_codes") or ()))
    c = c[(c["importance"] >= lim["news_min_importance"]) | extra]
    out = []
    for ts, rows in c.groupby("ts"):
        major = bool(rows["major"].any())
        before, after = lim["news_before_min"], lim["news_after_min"]
        if major:
            before, after = max(before, lim["news_major_before_min"]), max(after, lim["news_major_after_min"])
        t = int(ts) // 1000
        w = {"ts": t, "from": t - 60 * before, "to": t + 60 * after, "major": major}
        if w["to"] >= now_s and w["from"] <= now_s + hours * 3600:
            out.append({**w, "name": _name(rows)})
    return out
