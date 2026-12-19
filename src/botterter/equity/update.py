"""`botterter eq update | status | probe`: the moomoo domain's data jobs (stage 1, quotes only)."""
from __future__ import annotations

import json
import logging
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import duckdb
import pandas as pd

from ..fsutil import replace_atomic
from ..config import PROJECT_ROOT
from . import klines, refdata, universe
from .markets import SESSIONS, market_of

log = logging.getLogger(__name__)

STATE_FILE = "eq_state.json"
CALENDAR_REFRESH_DAYS = 7


def _now_ms() -> int:
    return int(time.time() * 1000)


def load_state(data_dir: Path) -> dict:
    p = data_dir / STATE_FILE
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_state(data_dir: Path, st: dict) -> None:
    p = data_dir / STATE_FILE
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")
    replace_atomic(tmp, p)


def _age_days(iso: str | None, today: date) -> float:
    return float("inf") if not iso else (today - date.fromisoformat(iso[:10])).days


def run_update(client, data_dir: Path, mcfg: dict, now_ms: int | None = None, symbols: list[str] | None = None,
               ktypes: list[str] | None = None, refresh_universe: bool = False) -> dict:
    now_ms = now_ms or _now_ms()
    today = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).date()
    data_dir.mkdir(parents=True, exist_ok=True)
    st = load_state(data_dir)
    errors: list[str] = []
    kcfg = mcfg.get("klines") or {}
    starts = {k: str(v.get("start", "2015-01-01")) for k, v in kcfg.items()}
    markets = list(mcfg.get("markets", ["JP", "US"]))

    if _age_days(st.get("calendar_refreshed"), today) >= CALENDAR_REFRESH_DAYS:
        try:
            first = min(starts.values()) if starts else "2015-01-01"
            n = refdata.refresh_calendar(client, data_dir, markets, first, (today + timedelta(days=365)).isoformat())
            st["calendar_refreshed"] = today.isoformat()
            log.info("calendar: %d trading days", n)
        except Exception as e:  # noqa: BLE001
            errors.append(f"calendar: {e}")
    if st.get("fx_refreshed") != today.isoformat():
        try:
            n = refdata.refresh_usdjpy(data_dir)
            st["fx_refreshed"] = today.isoformat()
            log.info("usdjpy: %d days", n)
        except Exception as e:  # noqa: BLE001 - FRED down: keep the old file
            errors.append(f"usdjpy: {e}")
    sel = universe.load_selected(data_dir)
    if refresh_universe or not sel or _age_days(st.get("universe_refreshed"), today) >= int(
            (mcfg.get("universe") or {}).get("refresh_days", 7)):
        try:
            frame, sel = universe.refresh(client, data_dir, mcfg, now_ms, today.isoformat())
            st["universe_refreshed"] = today.isoformat()
            log.info("universe: %d listed, %d selected", len(frame), sum(v.get("active", True) for v in sel.values()))
        except Exception as e:  # noqa: BLE001
            errors.append(f"universe: {e}")

    codes = symbols if symbols is not None else sorted(c for c, v in sel.items() if v.get("active", True))
    order = [k for k in ("1d",) if k in starts] + [k for k in starts if k != "1d"]   # daily first (adj factors)
    if ktypes:
        order = [k for k in order if k in ktypes]
    rows = {k: 0 for k in order}
    events, changed = None, set()
    if "1d" in order and codes:
        # corporate actions first: the daily bars' adjustment factors are built from them (equity/adjust.py)
        from . import adjust

        try:
            changed, errs = adjust.refresh(client, data_dir, codes)
            errors += errs[:20]
            rows["rehab_changed"] = len(changed)
        except Exception as e:  # noqa: BLE001 - keep the stored events
            errors.append(f"rehab: {e}")
        events = adjust.load(data_dir)

    def fetch(k: str) -> None:
        from . import adjust

        for i, code in enumerate(codes):
            try:
                ev = adjust.events_of(events, code) if k == "1d" else None
                rows[k] += klines.update_symbol(client, data_dir, code, k, starts[k], today + timedelta(days=1),
                                                now_ms, label=mcfg.get("intraday_time_key", "end"), events=ev)
                if k == "1d" and code in changed:       # an event was added or revised: intraday factors follow
                    day = klines.daily_factors(data_dir, code)
                    adjust.apply_intraday(data_dir, code, day)
            except Exception as e:  # noqa: BLE001 - one symbol must not stop the rest
                errors.append(f"{code} {k}: {e}")
            if (i + 1) % 50 == 0:
                log.info("klines %s: %d / %d symbols", k, i + 1, len(codes))

    # daily bars and filings first: the signal worker starts on daily_update (the post-market execution point
    # trades the same evening, equity/sessions.py); intraday bars follow
    if "1d" in order:
        fetch("1d")
    fcfg = mcfg.get("fundamentals") or {}
    if codes and fcfg.get("enabled", False) and symbols is None:      # off unless config/moomoo.yaml enables it
        rows["fundamentals"] = 0
        try:
            from . import fundamentals

            fr = fundamentals.update(data_dir, codes, fcfg)
            rows["fundamentals"] = fr["facts_fetched"]
            errors += fr["errors"][:20]
            log.info("fundamentals: %d issuers, %d fact files fetched, %d errors", fr["symbols"], fr["facts_fetched"],
                     len(fr["errors"]))
        except Exception as e:  # noqa: BLE001 - SEC down: keep the old files
            errors.append(f"fundamentals: {e}")
        gcfg = mcfg.get("guidance") or {}
        if gcfg.get("enabled", False):                    # earnings press releases -> guidance (design review A)
            try:
                from . import guidance

                gr = guidance.daily(data_dir, gcfg)
                rows["guidance"] = gr["extracted"] if isinstance(gr.get("extracted"), int) else 0
                log.info("guidance: %s", gr)
            except Exception as e:  # noqa: BLE001 - text data must not fail the update
                errors.append(f"guidance: {e}")
    if "1d" in order and codes and symbols is None:
        st["daily_update"] = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).isoformat(timespec="seconds")
        save_state(data_dir, st)
    for k in order:
        if k != "1d":
            fetch(k)
    if "60m_ext" in order and codes:
        try:
            from .sessions import build_ext_daily

            rows["ext_daily"] = build_ext_daily(data_dir)       # daily pre / post / overnight summary (features)
        except Exception as e:  # noqa: BLE001
            errors.append(f"ext_daily: {e}")
    scfg = mcfg.get("sweep") or {}
    sweep_rows = None
    if codes and symbols is None and scfg.get("enabled", False):
        rep = PROJECT_ROOT / "reports" / "eq_factors.md"
        age = (time.time() - rep.stat().st_mtime) / 86400 if rep.exists() else 1e9
        if age >= float(scfg.get("every_days", 1)) - 0.1:
            try:                     # the factor sweep on explore data (reports/eq_factors.md), daily
                from . import forward, sweep

                prev = sweep.previous_candidates()
                res = sweep.run(mcfg)
                sweep.write(res)
                sweep_rows = res["rows"]
                rows["factor_tests"] = res["tests"]
                forward.event("eq_sweep", sweep.summary_text(res, prev))
            except Exception as e:  # noqa: BLE001
                errors.append(f"factor sweep: {e}")
    if codes and symbols is None and (mcfg.get("forward") or {}).get("enabled", False):
        try:                         # forward watch of short-term edges (reports/eq_leads.md)
            from . import forward

            fr = forward.run(mcfg, sweep_rows)
            rows["forward_watched"] = fr["watched"]
            rows["forward_alarms"] = fr["alarms"]
        except Exception as e:  # noqa: BLE001
            errors.append(f"forward watch: {e}")
    st["last_update"] = datetime.fromtimestamp(now_ms / 1000, tz=timezone.utc).isoformat(timespec="seconds")
    st["last_rows"] = rows
    st["last_errors"] = errors[:50]
    st["last_error_count"] = len(errors)
    save_state(data_dir, st)
    return {"symbols": len(codes), "rows": rows, "errors": errors}


def coverage(data_dir: Path) -> pd.DataFrame:
    g = (data_dir / klines.DATASET).as_posix() + "/ktype=*/year=*/*.parquet"
    if not list((data_dir / klines.DATASET).glob("ktype=*/year=*/*.parquet")):
        return pd.DataFrame()
    return duckdb.sql(
        f"select ktype, market, count(distinct symbol) as symbols, min(date) as first, max(date) as last, "
        f"count(*) as rows from read_parquet('{g}', hive_partitioning=true) group by 1, 2 order by 1, 2").df()


def status_text(data_dir: Path, mcfg: dict, limits, client=None) -> str:
    out = ["moomoo domain (research + paper on SIMULATE + approved live on REAL; see wiki/markets/moomoo.md)",
           f"  allotment: {limits.capital_jpy:,.0f} JPY   trading_enabled={limits.trading_enabled}   "
           f"trd_env={limits.trd_env}",
           f"  OpenD: {mcfg['opend']['host']}:{mcfg['opend']['port']}   markets: {', '.join(mcfg['markets'])}"]
    if client is not None:
        try:
            gs = client.global_state()
            keys = ("qot_logined", "trd_logined", "market_us", "market_jp", "server_ver")
            out.append("  OpenD state: " + ", ".join(f"{k}={gs[k]}" for k in keys if k in gs))
        except Exception as e:  # noqa: BLE001
            out.append(f"  OpenD state: error {e}")
        try:
            used, remain = client.quota()
            out.append(f"  history quota (distinct symbols, 30 d): used {used}, remaining {remain}")
        except Exception as e:  # noqa: BLE001
            out.append(f"  history quota: error {e}")
    else:
        out.append("  OpenD: not connected")
    st = load_state(data_dir)
    sel = universe.load_selected(data_dir)
    act = [v for v in sel.values() if v.get("active", True)]
    by_mk = {mk: sum(v["market"] == mk for v in act) for mk in SESSIONS}
    out.append(f"  selected symbols: {len(act)} ({', '.join(f'{k} {v}' for k, v in by_mk.items())}); "
               f"universe refreshed {st.get('universe_refreshed', 'never')}")
    try:
        from . import fundamentals

        out.append("  " + fundamentals.status_line(data_dir))
    except Exception as e:  # noqa: BLE001
        out.append(f"  fundamentals: {e}")
    out.append(f"  last update: {st.get('last_update', 'never')}  rows {st.get('last_rows', {})}  "
               f"errors {st.get('last_error_count', 0)}")
    for e in (st.get("last_errors") or [])[:5]:
        out.append(f"    ! {e}")
    cov = coverage(data_dir)
    if not cov.empty:
        out.append("  eq_klines coverage:")
        out += ["    " + line for line in cov.to_string(index=False).splitlines()]
    return "\n".join(out)


def probe_text(client, code: str, ktype: str, label: str, days: int = 7) -> str:
    """Raw time keys next to the stored timestamps, to check the intraday label convention once."""
    mk = market_of(code)
    s = SESSIONS[mk]
    end = datetime.now(timezone.utc).date() + timedelta(days=1)
    raw = client.history(code, ktype, (end - timedelta(days=days)).isoformat(), end.isoformat())
    if raw is None or raw.empty:
        return f"{code} {ktype}: no bars"
    df = klines.normalize(raw, code, ktype, label, keep_key=True)
    loc = lambda ms: pd.to_datetime(ms, unit="ms", utc=True).dt.tz_convert(s.tz).dt.strftime("%m-%d %H:%M")  # noqa: E731
    show = pd.DataFrame({"time_key": df["time_key"], "open(local)": loc(df["ts"]), "close(local)": loc(df["ts_close"]),
                         "close": df["close"], "volume": df["volume"]})
    last_day = show[df["date"] == df["date"].max()]
    return (f"{code} {ktype}, intraday_time_key={label}, session {s.open}-{s.close} {s.tz}\n"
            f"last session ({len(last_day)} bars):\n{last_day.to_string(index=False)}\n"
            "With the right label, the first bar opens at the session open and the last closes at the close.")
