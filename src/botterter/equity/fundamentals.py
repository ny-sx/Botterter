"""Point-in-time US fundamentals from SEC EDGAR (added 2026-12-15, human request: strategies may use fundamentals).

Sources (public, no key; SEC asks for a descriptive User-Agent and <= 10 requests/s):
- https://www.sec.gov/files/company_tickers.json        ticker -> CIK (ETFs and most foreign issuers are absent)
- https://data.sec.gov/submissions/CIK##########.json   every filing with its acceptance time (UTC) and 8-K items
- https://data.sec.gov/api/xbrl/companyfacts/CIK##########.json  every XBRL fact of 10-K / 10-Q filings

Point in time: a fact is KNOWN from the acceptance time of the filing that carried it (accession -> submissions),
or, when that time is missing, from 00:00 New York time of the day after the filing date. Later filings repeat and
sometimes restate earlier periods: each restatement is a new row known from ITS filing, so the past never sees it.

Files (data/eq_fund/):
- facts.parquet    raw facts: ts (known ms), symbol, cik, field, start, end, value, accn, form
- filings.parquet  filings: ts (accepted ms), symbol, cik, accn, form, items, report_date
- pit.parquet      derived point-in-time values: ts (known ms), symbol, field, value. A field's value changes only
                   when a filing of that symbol is accepted; it depends only on rows known by then.

Derived fields (pit.parquet):
- stock items (balance sheet, shares): `<f>` = the value at the latest period end known; `<f>_prev` = the value at
  the period end about one year before it.
- flow items (income / cash flow): discrete quarters are taken from 3-month facts; a missing fiscal Q4 = fiscal year
  minus the 9-month year-to-date (or minus the three known quarters). `<f>` = trailing twelve months (sum of the 4
  latest consecutive quarters), `<f>_prev` = the TTM one year earlier, `<f>_q` = the latest quarter, `<f>_q_yoy` =
  that quarter minus the same quarter a year before, `<f>_sue` = q_yoy / std of the previous 8 quarters' q_yoy (>= 4
  needed): the standardized unexpected earnings of a seasonal random walk (no analyst consensus is available).
  EPS Q4 derived from FY - 9M is approximate (share counts change during the year).
Multi-class issuers (GOOGL / GOOG, BRK.B) share one CIK: `shares` is the sum over classes, so market cap from one
class's price is approximate.
"""
from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

log = logging.getLogger(__name__)

DIR = "eq_fund"
FACTS = f"{DIR}/facts.parquet"
FILINGS = f"{DIR}/filings.parquet"
PIT = f"{DIR}/pit.parquet"
STATE = f"{DIR}/state.json"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
SUB_FILE_URL = "https://data.sec.gov/submissions/{name}"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
DEFAULT_UA = "botterter-research/0.1 (research client)"
FILING_FORMS = ("8-K", "8-K/A", "10-Q", "10-Q/A", "10-K", "10-K/A")

# field -> (kind, [(taxonomy, tag)] in priority order; the first tag that has a value for a period wins)
FIELDS: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "revenue": ("flow", [("us-gaap", "Revenues"), ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"),
                         ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"),
                         ("us-gaap", "SalesRevenueNet"),
                         # banks / brokers report net revenue (after interest expense) under this tag only: GS had no
                         # revenue at all, JPM / MS only some periods (2026-12-20 auto-fix); lowest priority, so it
                         # fills only periods no other tag covers
                         ("us-gaap", "RevenuesNetOfInterestExpense")]),
    "net_income": ("flow", [("us-gaap", "NetIncomeLoss"), ("us-gaap", "ProfitLoss")]),
    "eps_diluted": ("flow", [("us-gaap", "EarningsPerShareDiluted"), ("us-gaap", "EarningsPerShareBasicAndDiluted"),
                             ("us-gaap", "EarningsPerShareBasic")]),
    "gross_profit": ("flow", [("us-gaap", "GrossProfit")]),
    "op_income": ("flow", [("us-gaap", "OperatingIncomeLoss")]),
    "ocf": ("flow", [("us-gaap", "NetCashProvidedByUsedInOperatingActivities"),
                     ("us-gaap", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")]),
    "capex": ("flow", [("us-gaap", "PaymentsToAcquirePropertyPlantAndEquipment")]),
    "rnd": ("flow", [("us-gaap", "ResearchAndDevelopmentExpense")]),
    "dividends": ("flow", [("us-gaap", "PaymentsOfDividends"), ("us-gaap", "PaymentsOfDividendsCommonStock")]),
    "buybacks": ("flow", [("us-gaap", "PaymentsForRepurchaseOfCommonStock")]),
    "assets": ("stock", [("us-gaap", "Assets")]),
    "liabilities": ("stock", [("us-gaap", "Liabilities")]),
    "equity": ("stock", [("us-gaap", "StockholdersEquity"),
                         ("us-gaap", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest")]),
    "cash": ("stock", [("us-gaap", "CashAndCashEquivalentsAtCarryingValue"),
                       ("us-gaap", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents")]),
    "lt_debt": ("stock", [("us-gaap", "LongTermDebtNoncurrent"), ("us-gaap", "LongTermDebt")]),
    "shares": ("stock", [("dei", "EntityCommonStockSharesOutstanding"), ("us-gaap", "CommonStockSharesOutstanding")]),
}
FLOW_SUFFIXES = ("", "_prev", "_q", "_q_yoy", "_sue")
STOCK_SUFFIXES = ("", "_prev")
NY = "America/New_York"
MIN_END = "2012-01-01"          # periods before this are not needed (daily bars start 2015; TTM / yoy look back)
DAY_MS = 86_400_000


def pit_fields() -> list[str]:
    out = []
    for f, (kind, _) in FIELDS.items():
        out += [f + s for s in (FLOW_SUFFIXES if kind == "flow" else STOCK_SUFFIXES)]
    return out


# ------------------------------------------------------------------------------------------------ fetching
class Sec:
    def __init__(self, user_agent: str = DEFAULT_UA, min_interval: float = 0.15, retries: int = 3):
        self.ua = user_agent or DEFAULT_UA
        self.min_interval = min_interval
        self.retries = retries
        self._last = 0.0

    def get(self, url: str) -> dict:
        for attempt in range(self.retries):
            wait = self.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            req = urllib.request.Request(url, headers={"User-Agent": self.ua, "Accept-Encoding": "identity"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    raise
                if attempt == self.retries - 1:
                    raise
                time.sleep(2.0 * (attempt + 1))
            except (urllib.error.URLError, TimeoutError):
                if attempt == self.retries - 1:
                    raise
                time.sleep(2.0 * (attempt + 1))
        raise RuntimeError("unreachable")


def sec_ticker(code: str) -> str:
    """moomoo code -> SEC ticker: US.BRK.B -> BRK-B."""
    return code.split(".", 1)[1].replace(".", "-").upper()


def ticker_map(raw: dict) -> dict[str, int]:
    return {str(v["ticker"]).upper(): int(v["cik_str"]) for v in raw.values()}


def _iso_ms(s: str) -> int | None:
    if not s:
        return None
    try:
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return int((t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp() * 1000)


def next_day_ny_ms(date: str) -> int:
    """00:00 New York time of the day after `date` (a filing date without a time: known after that day)."""
    d = pd.Timestamp(date) + pd.Timedelta(days=1)
    return int(d.tz_localize(NY).tz_convert("UTC").value // 1_000_000)


def parse_submissions(sub: dict, extra: list[dict] | None = None) -> pd.DataFrame:
    """Filings (8-K / 10-Q / 10-K incl. amendments) with acceptance time."""
    blocks = [sub.get("filings", {}).get("recent", {})] + list(extra or [])
    rows = []
    for b in blocks:
        n = len(b.get("accessionNumber", []))
        for i in range(n):
            rows.append({"accn": b["accessionNumber"][i], "form": b["form"][i],
                         "items": (b.get("items") or [""] * n)[i] or "",
                         "filed": b["filingDate"][i], "report_date": (b.get("reportDate") or [""] * n)[i] or "",
                         "accepted": (b.get("acceptanceDateTime") or [""] * n)[i] or ""})
    df = pd.DataFrame(rows, columns=["accn", "form", "items", "filed", "report_date", "accepted"])
    if df.empty:
        return df.assign(ts=pd.Series(dtype="int64"))
    ts = [(_iso_ms(a) or next_day_ny_ms(f)) for a, f in zip(df["accepted"], df["filed"])]
    return df.assign(ts=np.asarray(ts, dtype="int64")).drop_duplicates("accn")


def parse_facts(cf: dict, accepted: dict[str, int]) -> pd.DataFrame:
    """Raw facts of FIELDS. Within one filing and period the highest-priority tag wins; `shares` sums share
    classes reported for the same filing and date."""
    facts = cf.get("facts", {})
    out = []
    for field, (_, tags) in FIELDS.items():
        rows = []
        for prio, (tax, tag) in enumerate(tags):
            units = (facts.get(tax, {}).get(tag) or {}).get("units") or {}
            for unit, vals in units.items():
                if field == "shares" and unit != "shares":
                    continue
                if field != "shares" and not (unit == "USD" or unit == "USD/shares"):
                    continue
                for v in vals:
                    if "val" not in v or "end" not in v or "accn" not in v:
                        continue
                    if not str(v.get("form", "")).startswith("10-") or v["end"] < MIN_END:
                        continue
                    rows.append((prio, v.get("start") or "", v["end"], float(v["val"]), v["accn"], v.get("form", ""),
                                 v.get("filed", "")))
        if not rows:
            continue
        d = pd.DataFrame(rows, columns=["prio", "start", "end", "value", "accn", "form", "filed"])
        if field == "shares":
            d = d[d["prio"] == d.groupby("accn")["prio"].transform("min")]
            d = d.groupby(["accn", "end", "start"], as_index=False).agg(
                value=("value", "sum"), prio=("prio", "min"), form=("form", "first"), filed=("filed", "first"))
        else:
            d = d.sort_values("prio").drop_duplicates(["accn", "start", "end"])
        d["field"] = field
        out.append(d)
    if not out:
        return pd.DataFrame(columns=["ts", "field", "start", "end", "value", "accn", "form"])
    df = pd.concat(out, ignore_index=True)
    df["ts"] = [accepted.get(a) or next_day_ny_ms(f) for a, f in zip(df["accn"], df["filed"])]
    df["ts"] = df["ts"].astype("int64")
    return df[["ts", "field", "start", "end", "value", "accn", "form"]].sort_values(["field", "ts"]).reset_index(drop=True)


# ------------------------------------------------------------------------------------------------ point in time
# Dates are handled as day numbers (days since 1970-01-01); a missing start (instant facts) is -1.
def _day(s) -> int:
    if not s:
        return -1
    return int(pd.Timestamp(s).value // (DAY_MS * 1_000_000))


Fact = tuple  # (start_day, end_day, value)


def _latest(known: list[Fact]) -> dict[tuple[int, int], float]:
    """(start, end) -> value; `known` is in knowledge order, so a later restatement overwrites."""
    out: dict[tuple[int, int], float] = {}
    for s, e, v in known:
        out[(s, e)] = v
    return out


def _quarters(known: list[Fact]) -> dict[int, float]:
    """Discrete fiscal quarters (period end day -> value) from the facts known so far."""
    per = _latest(known)
    q = {e: v for (s, e), v in per.items() if s >= 0 and 80 <= e - s <= 100}
    # year-to-date reports (cash flow statements: 6 and 9 months from the fiscal year start): consecutive
    # cumulative periods with the same start differ by one quarter (2026-12-15: TTM OCF / capex were missing)
    cum = sorted(((s, e, v) for (s, e), v in per.items() if s >= 0 and 80 <= e - s <= 380), key=lambda x: (x[0], x[1]))
    for (s1, e1, v1), (s2, e2, v2) in zip(cum, cum[1:]):
        if abs(s2 - s1) <= 3 and 80 <= e2 - e1 <= 100 and e2 not in q:
            q[e2] = v2 - v1
    fy = [(s, e, v) for (s, e), v in per.items() if s >= 0 and 350 <= e - s <= 380]
    ytd = [(s, e, v) for (s, e), v in per.items() if s >= 0 and 260 <= e - s <= 285]
    for s, e, v in sorted(fy, key=lambda x: x[1]):
        if e in q:
            continue
        nine = [(e9, v9) for s9, e9, v9 in ytd if abs(s9 - s) <= 3 and e - e9 >= 80]
        if nine:
            q[e] = v - max(nine)[1]
            continue
        inside = [x for x in q if s < x < e]
        if len(inside) == 3:
            q[e] = v - sum(q[x] for x in inside)
    return q


def _near(d: dict[int, float], when: int, tol: int = 10) -> float | None:
    best = None
    for k, v in d.items():
        gap = abs(k - when)
        if gap <= tol and (best is None or gap < best[0]):
            best = (gap, v)
    return None if best is None else best[1]


def _ttm(q: dict[int, float], end: int) -> float | None:
    ends = sorted(x for x in q if x <= end and end - x < 345)
    if len(ends) < 4 or ends[-1] != end:
        return None
    last4 = ends[-4:]
    if last4[-1] - last4[0] > 300:
        return None
    return float(sum(q[x] for x in last4))


def flow_values(known: list[Fact]) -> dict[str, float]:
    q = _quarters(known)
    if not q:
        return {}
    end = max(q)
    out = {"_q": q[end]}
    prev_end = end - 364
    p = _near(q, prev_end)
    if p is not None:
        out["_q_yoy"] = q[end] - p
        diffs = []
        for x in sorted(q):
            if x >= end:
                continue
            px = _near(q, x - 364)
            if px is not None:
                diffs.append(q[x] - px)
        diffs = diffs[-8:]
        if len(diffs) >= 4:
            sd = float(np.std(diffs, ddof=1))
            if sd > 0:
                out["_sue"] = out["_q_yoy"] / sd
    t = _ttm(q, end)
    if t is not None:
        out[""] = t
        cands = [x for x in q if abs(x - prev_end) <= 10]
        if cands:
            tp = _ttm(q, min(cands, key=lambda x: abs(x - prev_end)))
            if tp is not None:
                out["_prev"] = tp
    return out


def stock_values(known: list[Fact]) -> dict[str, float]:
    by_end: dict[int, float] = {}
    for _, e, v in known:
        by_end[e] = v
    if not by_end:
        return {}
    end = max(by_end)
    out = {"": by_end[end]}
    p = _near(by_end, end - 364, tol=20)
    if p is not None:
        out["_prev"] = p
    return out


def build_pit(facts: pd.DataFrame) -> pd.DataFrame:
    """facts (with `symbol`) -> point-in-time values at every knowledge time. Each value uses only facts with
    ts <= that time."""
    rows = []
    f = facts.assign(sd=[_day(x) for x in facts["start"]], ed=[_day(x) for x in facts["end"]])
    for (sym, field), g in f.groupby(["symbol", "field"], sort=False):
        kind = FIELDS[field][0]
        g = g.sort_values("ts", kind="stable")
        ts_arr, sd, ed, val = g["ts"].to_numpy(), g["sd"].to_numpy(), g["ed"].to_numpy(), g["value"].to_numpy()
        last: dict[str, float] = {}
        known: list[Fact] = []
        i, n = 0, len(g)
        while i < n:
            t = ts_arr[i]
            while i < n and ts_arr[i] == t:
                known.append((int(sd[i]), int(ed[i]), float(val[i])))
                i += 1
            vals = flow_values(known) if kind == "flow" else stock_values(known)
            for suf, v in vals.items():
                if v is None or not np.isfinite(v):
                    continue
                if last.get(suf) != v:
                    rows.append((int(t), sym, field + suf, float(v)))
                    last[suf] = v
    return pd.DataFrame(rows, columns=["ts", "symbol", "field", "value"])

# ------------------------------------------------------------------------------------------------ update
def _load_state(data_dir: Path) -> dict:
    p = data_dir / STATE
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _read(p: Path) -> pd.DataFrame | None:
    return pd.read_parquet(p) if p.exists() else None


def update(data_dir: Path, codes: list[str], fcfg: dict | None = None, sec: Sec | None = None,
           now: datetime | None = None) -> dict:
    """Refresh filings (daily) and facts (when a new 10-Q / 10-K appeared or every `facts_refresh_days`) for the
    US codes, then rebuild pit.parquet. Returns {"symbols", "facts_fetched", "errors"}."""
    fcfg = fcfg or {}
    sec = sec or Sec(str(fcfg.get("user_agent") or DEFAULT_UA))
    now = now or datetime.now(timezone.utc)
    refresh_days = float(fcfg.get("facts_refresh_days", 30))
    (data_dir / DIR).mkdir(parents=True, exist_ok=True)
    st = _load_state(data_dir)
    errors: list[str] = []
    if not st.get("tickers") or (now - datetime.fromisoformat(st.get("tickers_at", "2000-01-01T00:00:00+00:00"))
                                 ).days >= 7:
        st["tickers"] = ticker_map(sec.get(TICKERS_URL))
        st["tickers_at"] = now.isoformat(timespec="seconds")
    tick = st["tickers"]
    old_facts, old_filings = _read(data_dir / FACTS), _read(data_dir / FILINGS)
    facts_parts, filing_parts = [], []
    fetched = 0
    per = st.setdefault("symbols", {})
    us = [c for c in codes if c.startswith("US.")]
    extra_ciks = {str(k): [int(x) for x in (v if isinstance(v, list) else [v])]
                  for k, v in (fcfg.get("extra_ciks") or {}).items()}
    for i, code in enumerate(us):
        cik = tick.get(sec_ticker(code))
        if cik is None:
            continue                                     # ETF or foreign issuer: no SEC fundamentals
        ciks = [cik] + [c for c in extra_ciks.get(code, []) if c != cik]   # predecessor registrants (re-domiciled)
        try:
            fls, accs = [], {}
            for c in ciks:
                sub = sec.get(SUBMISSIONS_URL.format(cik=c))
                extra = [sec.get(SUB_FILE_URL.format(name=f["name"])) for f in sub.get("filings", {}).get("files", [])
                         if str(f.get("filingTo", "")) >= MIN_END]
                fl = parse_submissions(sub, extra)
                accs.update(zip(fl["accn"], fl["ts"]))
                fl = fl[fl["form"].isin(FILING_FORMS) & (fl["filed"] >= MIN_END)]
                fls.append(fl.assign(symbol=code, cik=c)[["ts", "symbol", "cik", "accn", "form", "items", "report_date"]])
            fl = pd.concat(fls, ignore_index=True)
            periodic = set(fl.loc[fl["form"].str.startswith("10-"), "accn"])
            info = per.get(code, {})
            stale = (now.timestamp() - float(info.get("facts_at", 0))) / 86400 >= refresh_days
            if stale or info.get("ciks") != ciks or not periodic.issubset(set(info.get("accns", []))):
                parts = []
                for c in ciks:
                    try:
                        parts.append(parse_facts(sec.get(FACTS_URL.format(cik=c)), accs).assign(symbol=code, cik=c))
                    except urllib.error.HTTPError as e:
                        if e.code != 404:                # 404: the registrant files no XBRL (trusts, funds)
                            raise
                fetched += 1
                new_facts = pd.concat(parts, ignore_index=True) if parts else None
                per[code] = {"facts_at": now.timestamp(), "accns": sorted(periodic), "ciks": ciks}
            else:
                new_facts = None if old_facts is None else old_facts[old_facts["symbol"] == code]
            filing_parts.append(fl)
            facts_parts.append(new_facts)
        except Exception as e:  # noqa: BLE001 - one issuer must not stop the rest
            errors.append(f"{code} fundamentals: {e}")
            if old_facts is not None:
                facts_parts.append(old_facts[old_facts["symbol"] == code])
            if old_filings is not None:
                filing_parts.append(old_filings[old_filings["symbol"] == code])
        if (i + 1) % 50 == 0:
            log.info("fundamentals: %d / %d symbols", i + 1, len(us))
    done = set(us)                                       # symbols not in this run keep their stored rows
    if old_facts is not None:
        facts_parts.append(old_facts[~old_facts["symbol"].isin(done)])
    if old_filings is not None:
        filing_parts.append(old_filings[~old_filings["symbol"].isin(done)])
    facts_parts = [p for p in facts_parts if p is not None and len(p)]
    filing_parts = [p for p in filing_parts if p is not None and len(p)]
    facts = pd.concat(facts_parts, ignore_index=True) if facts_parts else None
    filings = pd.concat(filing_parts, ignore_index=True) if filing_parts else None
    if facts is not None and len(facts):
        facts.to_parquet(data_dir / FACTS, index=False)
        build_pit(facts).to_parquet(data_dir / PIT, index=False)
    if filings is not None and len(filings):
        filings.to_parquet(data_dir / FILINGS, index=False)
    st["last_update"] = now.isoformat(timespec="seconds")
    st["last_errors"] = errors[:50]
    (data_dir / STATE).write_text(json.dumps(st, indent=1), encoding="utf-8")
    return {"symbols": len(us), "facts_fetched": fetched, "errors": errors}


# ------------------------------------------------------------------------------------------------ alignment
def close_ms(index: pd.DatetimeIndex) -> np.ndarray:
    """16:00 New York time of each trading-day label (the daily bar's close)."""
    d = pd.DatetimeIndex(index).tz_localize(None).normalize() + pd.Timedelta(hours=16)
    return d.tz_localize(NY).tz_convert("UTC").as_unit("ms").asi8.astype("int64")


def align(pit: pd.DataFrame, field: str, index: pd.DatetimeIndex, symbols: list[str],
          max_age_days: float = 400) -> pd.DataFrame:
    """index x symbols frame of `field` as known at each day's close (NaN when unknown or older than max_age_days)."""
    out = pd.DataFrame(np.nan, index=index, columns=symbols)
    if pit is None or pit.empty or len(index) == 0:
        return out
    cm = close_ms(index)
    sub = pit[pit["field"] == field]
    for sym, g in sub.groupby("symbol"):
        if sym not in out.columns:
            continue
        ts = g["ts"].to_numpy()
        order = np.argsort(ts, kind="stable")
        ts, vals = ts[order], g["value"].to_numpy()[order]
        pos = np.searchsorted(ts, cm, side="right") - 1
        ok = pos >= 0
        v = np.full(len(cm), np.nan)
        v[ok] = vals[pos[ok]]
        age = np.where(ok, (cm - ts[np.maximum(pos, 0)]) / DAY_MS, np.inf)
        v[age > max_age_days] = np.nan
        out[sym] = v
    return out


EARNINGS_ITEM = "2.02"


def select_filings(filings: pd.DataFrame | None, items=None, forms=("8-K",)) -> pd.DataFrame | None:
    """Rows whose form starts with one of `forms` (so "8-K" includes "8-K/A"; None = every form) and, when `items` is
    given, that list at least one of those 8-K item numbers (exact tokens such as "2.02", "5.02")."""
    if filings is None or filings.empty:
        return filings
    m = pd.Series(True, index=filings.index)
    if forms:
        m &= filings["form"].astype(str).str.startswith(tuple(forms))
    if items:
        want = {str(i).strip() for i in ([items] if isinstance(items, str) else items)}
        m &= filings["items"].astype(str).map(lambda s: bool(want & {t.strip() for t in s.split(",")}))
    return filings[m]


def earnings_frame(filings: pd.DataFrame | None, index: pd.DatetimeIndex, symbols: list[str]) -> pd.DataFrame:
    """1.0 on the first day whose close is at or after an earnings release (8-K item 2.02) was accepted (the reaction
    day: a release after the close reacts the next day), else 0."""
    return filings_frame(filings, index, symbols, items=(EARNINGS_ITEM,))


def filings_frame(filings: pd.DataFrame | None, index: pd.DatetimeIndex, symbols: list[str], items=None,
                  forms=("8-K",)) -> pd.DataFrame:
    """1.0 on the reaction day (first close at or after the SEC acceptance) of each matching filing, else 0."""
    out = pd.DataFrame(0.0, index=index, columns=symbols)
    if filings is None or filings.empty or len(index) == 0:
        return out
    cm = close_ms(index)
    e = select_filings(filings, items, forms)
    for sym, g in e.groupby("symbol"):
        if sym not in out.columns:
            continue
        pos = np.searchsorted(cm, np.sort(g["ts"].to_numpy()), side="left")
        pos = pos[pos < len(cm)]
        col = out[sym].to_numpy().copy()
        col[np.unique(pos)] = 1.0
        out[sym] = col
    return out


def load(data_dir: Path, end_ms: int | None) -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    """pit and filings cut at end_ms (rows known later are dropped)."""
    pit, fl = _read(data_dir / PIT), _read(data_dir / FILINGS)
    if end_ms is not None:
        pit = None if pit is None else pit[pit["ts"] <= end_ms]
        fl = None if fl is None else fl[fl["ts"] <= end_ms]
    return pit, fl


def status_line(data_dir: Path) -> str:
    st = _load_state(data_dir)
    pit = _read(data_dir / PIT)
    n = 0 if pit is None else pit["symbol"].nunique()
    return (f"fundamentals (SEC): last update {st.get('last_update', 'never')}, {n} issuers with data, "
            f"errors {len(st.get('last_errors') or [])}")
